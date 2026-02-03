import re
import json
import demjson3
import os
import requests
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.getenv("API_KEY")
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"  


MODEL = os.getenv("AI_MODEL", "deepseek/deepseek-r1:free")  

def extract_clean_json(model_output: str) -> dict:
    """
    Extracts and cleans JSON from model output, even if wrapped in code blocks or with extra text.
    Attempts to fix common issues (trailing commas, single quotes, etc.).
    Returns a Python dict or raises ValueError if parsing fails.
    """
    code_block = re.search(r"```json(.*?)```", model_output, re.DOTALL | re.IGNORECASE)
    if code_block:
        json_str = code_block.group(1)
    else:
        brace_match = re.search(r"(\{.*\})", model_output, re.DOTALL)
        if brace_match:
            json_str = brace_match.group(1)
        else:
            json_str = model_output 

    json_str = json_str.strip()
    json_str = re.sub(r",\s*([\]}])", r"\1", json_str)
    json_str = re.sub(r"'", '"', json_str)
    json_str = re.sub(r"^[^\{]*", "", json_str)
    json_str = re.sub(r"[^\}]*$", "", json_str)

    def fix_unescaped_quotes(s):
        return re.sub(r'([a-zA-Z])"([a-zA-Z])', r"\1'\2", s)
    json_str = fix_unescaped_quotes(json_str)

    try:
        return json.loads(json_str)
    except Exception as e:
        print("Failed to parse JSON with stdlib. Trying demjson3. Raw string:", json_str)
        try:
            return demjson3.decode(json_str)
        except Exception as e2:
            print("demjson3 also failed. Raw string:", json_str)
            raise ValueError(f"Could not parse model output as JSON: {e2}")


def normalize_resume_data(ai_data: dict) -> dict:
    import copy
    data = copy.deepcopy(ai_data)
    if "certifications" in data:
        certs = data["certifications"]
        def is_link(val):
            return isinstance(val, str) and (re.search(r'https?://|www\\.', val))
        if isinstance(certs, list):
            for cert in certs:
                if isinstance(cert, dict):
                    for k, v in list(cert.items()):
                        if is_link(v):
                            cert['link'] = v
                            if k != 'link':
                                del cert[k]
        elif isinstance(certs, dict):
            for k, v in list(certs.items()):
                if is_link(v):
                    certs['link'] = v
                    if k != 'link':
                        del certs[k]

    if "header" in data and isinstance(data["header"], dict):
        for key in ["linkedin", "github", "portfolio"]:
            val = data["header"].get(key)
            if val and not (val.startswith("http://") or val.startswith("https://")):
                data["header"][key] = "https://" + val if not val.startswith("www.") else "https://" + val
    if "skills" in data and isinstance(data["skills"], str):
        data["skills"] = [s.strip() for s in data["skills"].split(",") if s.strip()]
    if "experience" in data:
        if isinstance(data["experience"], str):
            exp_str = data["experience"]
            jobs = [j.strip() for j in re.split(r'\n\n| at ', exp_str) if j.strip()]
            exp_list = []
            for job in jobs:
                if job:
                    exp_list.append({"raw": job})
            if exp_list:
                data["experience"] = exp_list
            else:
                data["experience"] = []
    if "education" in data:
        if isinstance(data["education"], str):
            edu_str = data["education"].strip()
            patterns = [
                re.compile(r"(?P<period>[A-Za-z]+ \d{4} - [A-Za-z]+ \d{4})?\s*(?P<degree>[A-Za-z ]+)?[,-]?\s*(?P<field>[A-Za-z ]+)?[,-]?\s*(?P<institution>[A-Za-zÀ-ÿ'’\- ]+)?[,-]?\s*(?P<location>[A-Za-zÀ-ÿ'’\- ]+)?"),
                re.compile(r"(?P<degree>[A-Za-z ]+),\s*(?P<field>[A-Za-z ]+),\s*(?P<institution>[A-Za-zÀ-ÿ'’\- ]+),\s*(?P<location>[A-Za-zÀ-ÿ'’\- ]+)?"),
                re.compile(r"(?P<degree>[A-Za-z ]+),\s*(?P<institution>[A-Za-zÀ-ÿ'’\- ]+),\s*(?P<location>[A-Za-zÀ-ÿ'’\- ]+)?")
            ]
            found = False
            for pattern in patterns:
                match = pattern.match(edu_str)
                if match:
                    degree = match.group('degree') or ''
                    field = match.group('field') or ''
                    institution = match.group('institution') or ''
                    period = match.group('period') or ''
                    location = match.group('location') or ''
                    parts = []
                    if degree:
                        parts.append(degree.strip())
                    if field:
                        if parts:
                            parts[-1] += f" in {field.strip()}"
                        else:
                            parts.append(field.strip())
                    if institution:
                        parts.append(f"at {institution.strip()}")
                    if location:
                        parts.append(location.strip())
                    if period:
                        parts.append(f"({period.strip()})")
                    data["education"] = " ".join(parts).strip()
                    found = True
                    break
            if not found:
                # Fallback: split by comma and assign by order
                tokens = [t.strip() for t in edu_str.split(",") if t.strip()]
                degree, field, institution, location, period = '', '', '', '', ''
                if len(tokens) >= 1:
                    degree = tokens[0]
                if len(tokens) >= 2:
                    field = tokens[1]
                if len(tokens) >= 3:
                    institution = tokens[2]
                if len(tokens) >= 4:
                    location = tokens[3]
                parts = []
                if degree:
                    parts.append(degree)
                if field:
                    if parts:
                        parts[-1] += f" in {field}"
                    else:
                        parts.append(field)
                if institution:
                    parts.append(f"at {institution}")
                if location:
                    parts.append(location)
                data["education"] = " ".join(parts).strip()
                if not any([degree, field, institution, location]):
                    print("[WARN] Could not parse education string:", edu_str)
        elif isinstance(data["education"], str):
            edu_str = data["education"]
            pattern = re.compile(r"(?P<period>[A-Za-z]+ \d{4} - [A-Za-z]+ \d{4})?\s*(?P<degree>[A-Za-z ]+)?[,\-]?\s*(?P<field>[A-Za-z ]+)?[,\-]?\s*(?P<institution>[A-Za-zÀ-ÿ'’\- ]+)?[,\-]?\s*(?P<location>[A-Za-zÀ-ÿ'’\- ]+)?")
            match = pattern.match(edu_str.strip())
            if match:
                degree = match.group('degree') or ''
                field = match.group('field') or ''
                institution = match.group('institution') or ''
                period = match.group('period') or ''
                parts = []
                if degree:
                    parts.append(degree.strip())
                if field:
                    if parts:
                        parts[-1] += f" in {field.strip()}"
                    else:
                        parts.append(field.strip())
                if institution:
                    parts.append(f"at {institution.strip()}")
                if period:
                    parts.append(f"({period.strip()})")
                data["education"] = " ".join(parts).strip()
            else:
                data["education"] = edu_str.strip()
    if "mail" in data and "email" not in data:
        data["email"] = data["mail"]
    if "fullname" in data and "name" not in data:
        data["name"] = data["fullname"]

    header = data.get("header") if isinstance(data.get("header"), dict) else None
    if header is None:
        header = {}
        if isinstance(data.get("header"), (str, list)):
            data["raw_header"] = data.get("header")
        data["header"] = header

    for alt in ["role", "position", "job_title", "role_applied", "position_applied", "title"]:
        if alt in data and data.get(alt) and not header.get("role"):
            header["role"] = data.pop(alt)

    if isinstance(data.get("header"), dict):
        for alt in ["role", "position", "job_title", "role_applied", "position_applied", "title"]:
            if alt in data and not data["header"].get("role"):
                data["header"]["role"] = data.pop(alt)

    return data

def extract_resume_data(text: str) -> dict:
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    
    prompt = f"""
    You are an expert resume parser and HR assistant. Your job is to make life easy for HR by extracting and summarizing all important, quantitative, and unique details from the resume.

    Return ONLY a valid, well-structured JSON object with these keys if present (do not add any data not present in the resume, except ai_summary):

    - header (object): full_name, role, phone, email, linkedin, github, portfolio, location
    - summary (string): Include only if present in the resume. Do not paraphrase or modify—return word-for-word.
    - skills (object): Categorize into programming_languages, tools_frameworks, soft_skills
    - experience (list of objects): Each job must include company, designation, start_date, end_date, location, tech_stack, responsibilities (list), achievements (list), important_description (string)
    - education (list of objects): degree, field, university, location, start_date, end_date, cgpa, coursework_projects
    - projects (list of objects): name, tech_stack, description, role, github_link (ensure link is correctly placed under this key)
    - certifications (list of objects): name, platform, year, link (if available, place under separate key `link`)
    - achievements (list of strings)
    - languages (list of strings)
    - interests (list of strings)
    - ai_summary (string): A strong, HR-focused summary of the candidate, highlighting their best qualities, unique strengths, and what makes them stand out. Use 3-5 lines based on the entire resume. Include impressive, quantitative, or rare achievements.

    Strict Rules:
    - Do NOT return a text dump, markdown, or explanations.
    - Do NOT include any fields or sections that are missing, null, or empty.
    - Ensure all links are placed under the correct field (e.g., `github_link`, `link`, etc.).
    - Never mismatch data under the wrong section.
    - Highlight all important, quantitative, or unique details.
    - Follow the exact structure for each section.

    Example for experience:
    "experience": [
    {{
        "company": "BRQ Digital Solutions",
        "designation": "Software Engineer",
        "start_date": "Jan 2020",
        "end_date": "Present",
        "location": "São Paulo, Brazil",
        "tech_stack": "Angular, TypeScript, RxJS, NGRX",
        "responsibilities": [
        "Developed micro front-end architecture for banking apps",
        "Migrated legacy Angular apps from v6 to v15"
        ],
        "achievements": [
        "Mentored 3 junior developers",
        "Delivered WCAG-compliant landing page"
        ],
        "important_description": "Led front-end modernization for Latin America's largest bank, improving accessibility and performance."
    }}
    ]

    Resume:
    {text}
    """

    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ]
    }
    response = requests.post(OPENROUTER_API_URL, json=payload, headers=headers)
    try:
        response.raise_for_status()
        data = response.json()
        if "choices" in data and data["choices"]:
            choice = data["choices"][0]
            if "error" in choice and choice["error"]:
                print(f"Model error: {choice['error']}")
                raise Exception(f"Model error: {choice['error']['message']}" )
            content = choice["message"]["content"]
        elif "error" in data:
            err_msg = data["error"].get("message", "Unknown error from provider.")
            print(f"Provider error: {err_msg}")
            raise Exception(f"AI provider error: {err_msg}")
        else:
            print("No choices in response:", data)
            raise Exception("No valid response from model.")

        try:
            ai_data = extract_clean_json(content)
        except Exception as je:
            print("AI output could not be parsed as JSON:", je)
            raise Exception(f"AI returned invalid JSON: {je}")
        return normalize_resume_data(ai_data)
    except Exception as e:
        print("OpenRouter API error:", response.text)
        raise e
