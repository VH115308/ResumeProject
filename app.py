import streamlit as st
from extractors import extract_text_from_pdf, extract_text_from_docx
from ai_extractor import extract_resume_data
from ai_extractor import OPENROUTER_API_KEY, OPENROUTER_API_URL, MODEL
from formatter import create_formatted_pdf
import hashlib
import json
import requests
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

st.title("Resume Formatter")

uploaded_files = st.file_uploader("Upload PDF or DOCX resumes", type=["pdf", "docx"], accept_multiple_files=True)

resume_cache = {}
results = []

def process_file(file):
    try:
        file_bytes = file.read()
        file_hash = hashlib.sha256(file_bytes).hexdigest()
        file.seek(0)
        if file_hash in resume_cache:
            return (file.name, resume_cache[file_hash], None)
        if file.type == "application/pdf":
            text = extract_text_from_pdf(file)
        elif file.type in ["application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/msword"]:
            text = extract_text_from_docx(file)
        else:
            return (file.name, None, "Unsupported file type")
        if not text:
            return (file.name, None, "Could not extract text")
        words = text.split()
        if len(words) > 1000:
            text = " ".join(words[:1000])
        try:
            ai_data = extract_resume_data(text)
            resume_cache[file_hash] = ai_data
            return (file.name, ai_data, None)
        except Exception as e:
            err_str = str(e)
            if "AI provider error" in err_str and ("timeout" in err_str.lower() or "524" in err_str):
                return (file.name, None, "The AI provider took too long to respond. Please try again later or with a smaller file.")
            return (file.name, None, f"Could not process this file: {err_str}")
    except Exception as e:
        print(f"Unexpected error for {file.name}: {e}\n{traceback.format_exc()}")
        return (file.name, None, "Unexpected error.")


if uploaded_files:
    error_log = []
    results = []
    with ThreadPoolExecutor(max_workers=2) as executor:
        future_to_file = {executor.submit(process_file, file): file for file in uploaded_files}
        for future in as_completed(future_to_file):
            fname, resume, err = future.result()
            if resume:
                results.append((fname, resume))
            else:
                error_log.append((fname, err))

    if error_log:
        st.warning("Some files could not be processed:")
        for fname, msg in error_log:
            st.write(f"- {fname}: {msg}")

if results:
    st.subheader("Extracted Resume Data")
    for fname, resume_json in results:
        st.markdown(f"**{fname}**")
        st.markdown("**Raw JSON from model:**")
        st.json(resume_json)
        pdf_bytes = create_formatted_pdf(resume_json)
        print("PDF-Byte:", pdf_bytes)
        if pdf_bytes:
            st.download_button(
                label=f"Download formatted PDF for {fname}",
                data=pdf_bytes,
                file_name=f"{fname}_formatted.pdf",
                mime="application/pdf"
            )
        else:
            st.warning(f"Could not generate PDF for {fname} (no data returned).")

        st.markdown("---")
        st.markdown(f"### HR Chatbot for {fname}")
        st.info("Ask any question about this candidate. The bot will answer using only the extracted resume data above.")
        if 'chat_history' not in st.session_state:
            st.session_state['chat_history'] = {}
        chat_key = f"chat_{fname}"
        if chat_key not in st.session_state['chat_history']:
            st.session_state['chat_history'][chat_key] = []
        section_options = [
            ("All", resume_json),
            ("Header", resume_json.get("header", {})),
            ("Summary", resume_json.get("summary", "")),
            ("Skills", resume_json.get("skills", {})),
            ("Experience", resume_json.get("experience", [])),
            ("Education", resume_json.get("education", [])),
            ("Projects", resume_json.get("projects", [])),
            ("Certifications", resume_json.get("certifications", [])),
            ("Achievements", resume_json.get("achievements", [])),
            ("Languages", resume_json.get("languages", [])),
            ("Interests", resume_json.get("interests", [])),
            ("AI Summary", resume_json.get("ai_summary", "")),
        ]
        section_labels = [s[0] for s in section_options]
        section_choice = st.selectbox(f"Select section for context ({fname})", section_labels, key=f"section_{fname}")
        user_q = st.text_input(f"Ask a question about {fname}", key=f"q_{fname}")
        if st.button(f"Ask", key=f"ask_{fname}") and user_q.strip():
            def local_answer(q, data):
                ql = q.lower().strip()
                header = data.get('header', {})
                if any(x in ql for x in ["name", "candidate's name", "full name"]):
                    return header.get('full_name') or header.get('name')
                if "email" in ql:
                    return header.get('email')
                if "phone" in ql or "contact" in ql:
                    return header.get('phone')
                if "linkedin" in ql:
                    return header.get('linkedin')
                if "github" in ql:
                    return header.get('github')
                if "portfolio" in ql:
                    return header.get('portfolio')
                if "location" in ql or "city" in ql:
                    return header.get('location')
                # Skills
                if "skill" in ql:
                    skills = data.get('skills')
                    if isinstance(skills, dict):
                        return ", ".join([f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in skills.items()])
                    elif isinstance(skills, list):
                        return ", ".join(skills)
                # Languages
                if "language" in ql:
                    langs = data.get('languages')
                    if isinstance(langs, list):
                        return ", ".join(langs)
                # Summary
                if "summary" in ql:
                    return data.get('summary')
                # Education
                if "education" in ql or "degree" in ql:
                    edu = data.get('education')
                    if isinstance(edu, list):
                        return "; ".join([str(e.get('degree', '')) for e in edu if isinstance(e, dict)])
                    elif isinstance(edu, str):
                        return edu
                # Experience
                if "experience" in ql or "work" in ql or "job" in ql:
                    exp = data.get('experience')
                    if isinstance(exp, list):
                        summaries = []
                        for e in exp:
                            if isinstance(e, dict):
                                parts = []
                                if e.get('company'):
                                    parts.append(e['company'])
                                if e.get('designation'):
                                    parts.append(e['designation'])
                                if e.get('start_date') or e.get('end_date'):
                                    parts.append(f"{e.get('start_date', '')} - {e.get('end_date', '')}")
                                if e.get('location'):
                                    parts.append(e['location'])
                                if e.get('important_description'):
                                    parts.append(f"Highlights: {e['important_description']}")
                                summaries.append(" | ".join([p for p in parts if p]))
                        return "\n".join(summaries)
                    elif isinstance(exp, str):
                        return exp
                # Achievements
                if "achievement" in ql:
                    ach = data.get('achievements')
                    if isinstance(ach, list):
                        return ", ".join(ach)
                # Certifications
                if "certification" in ql:
                    certs = data.get('certifications')
                    if isinstance(certs, list):
                        return ", ".join([c.get('name', '') for c in certs if isinstance(c, dict)])
                # Projects
                if "project" in ql:
                    projs = data.get('projects')
                    if isinstance(projs, list):
                        return ", ".join([p.get('name', '') for p in projs if isinstance(p, dict)])
                return None

            answer = local_answer(user_q, resume_json)
            if answer:
                st.session_state['chat_history'][chat_key].append((user_q, answer))
            else:
                section_idx = section_labels.index(section_choice)
                section_data = section_options[section_idx][1]
                prompt = f"""
                You are an HR assistant chatbot. Answer the following question using ONLY the provided resume section below. Do not make up any information. If the answer is not present, say 'Not found in resume.'

                Resume Section (JSON):
                {json.dumps(section_data, separators=(',', ':'))}

                Question: {user_q}
                """

                payload = {
                    "model": MODEL,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ]
                }
                headers = {
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json"
                }
                try:
                    resp = requests.post(OPENROUTER_API_URL, json=payload, headers=headers, timeout=60)
                    resp.raise_for_status()
                    data = resp.json()
                    answer = data.get("choices", [{}])[0].get("message", {}).get("content", "[No answer]")
                    if answer.strip() == "[No answer]":
                        st.error("No answer returned from the chatbot. Please check your API key, model, or try again later.")
                        st.write("Full response:", data)
                except Exception as e:
                    st.error(f"[Chatbot Error: {e}]")
                    try:
                        st.write("Full response:", resp.text)
                    except Exception:
                        pass
                    answer = f"[Error: {e}]"
                st.session_state['chat_history'][chat_key].append((user_q, answer))
        for q, a in st.session_state['chat_history'][chat_key]:
            st.markdown(f"**Q:** {q}")
            st.markdown(f"**A:** {a}")
