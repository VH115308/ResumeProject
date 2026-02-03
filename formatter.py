from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.pdfbase.pdfmetrics import stringWidth
import io
def wrap_text(text, max_width, font_name, font_size):
    words = text.split()
    lines = []
    current_line = ""
    for word in words:
        test_line = current_line + (" " if current_line else "") + word
        if stringWidth(test_line, font_name, font_size) <= max_width:
            current_line = test_line
        else:
            if current_line:
                lines.append(current_line)
            current_line = word
    if current_line:
        lines.append(current_line)
    return lines


def create_formatted_pdf(resume_json: dict) -> bytes:

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    margin = 40
    y = height - margin
    # Modern, HR-friendly styling
    header_color = colors.HexColor("#1565C0")  # Brighter blue for header
    section_title_color = colors.HexColor("#1976D2")  # Modern blue for section titles
    link_color = colors.HexColor("#0D47A1")  # Deep blue for links
    main_text_color = colors.HexColor("#263238")  # Blue-gray for main text
    bullet_color = colors.HexColor("#607D8B")  # Muted blue-gray for bullets/labels
    section_bg_color = colors.HexColor("#E3F2FD")  # Very light blue for section backgrounds
    section_title_font = "Helvetica-Bold"
    section_title_size = 14
    field_font = "Helvetica"
    field_size = 10
    name_font = "Helvetica-Bold"
    name_size = 20
    role_font = "Helvetica-Oblique"
    role_size = 12
    line_spacing = 20
    section_spacing = 14
    field_spacing = 8
    base_indent = 24
    indent_step = 24
    max_width = width - 2 * margin - 20  # Reduce width to prevent overflow

    def check_page_break(lines_needed=1):
        nonlocal y
        if y - (lines_needed * line_spacing) < margin:
            c.showPage()
            y = height - margin
            # Reset font and color after page break
            c.setFont(field_font, field_size)
            c.setFillColor(main_text_color)

    def draw_section_title(title):
        nonlocal y
        check_page_break(2)
        y -= section_spacing
        # Draw a subtle background for section title, vertically center text
        c.setFont(section_title_font, section_title_size)
        text_height = section_title_size + 8
        rect_y = y - text_height + 2
        c.setFillColor(section_bg_color)
        c.rect(margin - 6, rect_y, max_width + 12, text_height + 8, fill=1, stroke=0)
        c.setFillColor(section_title_color)
        # Perfectly center the text baseline in the rectangle
        ascent = section_title_size * 0.8  # Approximate ascent for Helvetica-Bold
        text_y = rect_y + (text_height + ascent) / 2 - (section_title_size / 2)
        c.drawString(margin, text_y, title)
        y = rect_y - field_spacing + 2
        c.setFillColor(main_text_color)

    def draw_wrapped_text(text, font_name=None, font_size=None, extra_space=True, left_indent=0):
        nonlocal y
        if font_name is None:
            font_name = field_font
        if font_size is None:
            font_size = field_size
        c.setFont(font_name, font_size)
        c.setFillColor(main_text_color)
        lines = wrap_text(str(text), max_width - left_indent, font_name, font_size)
        for line in lines:
            check_page_break(1)
            y -= line_spacing
            c.drawString(margin + left_indent, y, line)
        if extra_space:
            y -= int(field_spacing * 1.2)  # Slightly larger gap for better readability

    def draw_bullets(items, indent=None, numbered=False):
        nonlocal y
        if indent is None:
            indent = base_indent + indent_step  # Automated indent for bullets
        c.setFont(field_font, field_size)
        c.setFillColor(bullet_color)
        for idx, item in enumerate(items, 1):
            if isinstance(item, str):
                lines = list(wrap_text(item, max_width - indent - 10, field_font, field_size))
                for i, line in enumerate(lines):
                    check_page_break(1)
                    y -= line_spacing
                    prefix = f"{idx}. " if numbered and i == 0 else "    • " if not numbered and i == 0 else "      "
                    c.drawString(margin + indent, y, f"{prefix}{line}")
        y -= int(field_spacing * 1.1)
        c.setFillColor(main_text_color)

    def draw_link(label, url, left_indent=0):
        nonlocal y
        if not url:
            return
        check_page_break(1)
        c.setFont(field_font, field_size)
        c.setFillColor(link_color)
        y -= line_spacing
        # Only show label (not value) for LinkedIn, GitHub, Portfolio
        if label.lower().startswith("linkedin"):
            label = "LinkedIn"
        elif label.lower().startswith("github"):
            label = "GitHub"
        elif label.lower().startswith("portfolio"):
            label = "Portfolio"
        c.drawString(margin + left_indent, y, label)
        text_width = stringWidth(label, field_font, field_size)
        c.setLineWidth(0.5)
        c.line(margin + left_indent, y-2, margin + left_indent + text_width, y-2)
        url_full = url if str(url).startswith("http") else "https://" + str(url)
        c.linkURL(url_full, (margin + left_indent, y-2, margin + left_indent + text_width, y + field_size), relative=0)
        c.setFillColor(main_text_color)
        y -= field_spacing

    def draw_key_value(key, value, left_indent=0):
        nonlocal y
        if not value:
            return
        check_page_break(2)
        c.setFont(section_title_font, field_size)
        c.setFillColor(bullet_color)
        y -= line_spacing
        c.drawString(margin + left_indent, y, f"{key}:")
        draw_wrapped_text(value, extra_space=True, left_indent=left_indent + indent_step)

    def draw_extra_fields(section, data, known_fields, level=1):
        nonlocal y
        if not isinstance(data, dict):
            return
        extra = {k: v for k, v in data.items() if k not in known_fields and v}
        if extra:
            draw_section_title(f"Other {section} Info")
            for k, v in extra.items():
                if isinstance(v, dict):
                    draw_extra_fields(k.replace('_', ' ').title(), v, set(), level=level+1)
                elif isinstance(v, list):
                    for item in v:
                        if isinstance(item, dict):
                            draw_extra_fields(k.replace('_', ' ').title(), item, set(), level=level+1)
                        else:
                            draw_key_value(k.replace('_', ' ').title(), item, left_indent=level * indent_step)
                else:
                    draw_key_value(k.replace('_', ' ').title(), v, left_indent=level * indent_step)

    # HEADER
    header = resume_json.get("header", {})
    if header:
        c.setFillColor(header_color)
        full_name = header.get("full_name", "")
        if full_name:
            y -= int(line_spacing * 1.2)
            c.setFont(name_font, name_size)
            c.setFillColor(header_color)
            c.drawString(margin, y, full_name)
        role = header.get("role")
        if role:
            c.setFont(role_font, role_size)
            c.setFillColor(section_title_color)
            y -= int(line_spacing * 0.9)
            c.drawString(margin, y, str(role))
        c.setFont(field_font, field_size)
        c.setFillColor(main_text_color)
        for key, label in [("email", "Email"), ("phone", "Phone"), ("location", "Location")]:
            if header.get(key):
                draw_key_value(label, header.get(key), left_indent=base_indent)
        for key, label in [("linkedin", "LinkedIn"), ("github", "GitHub"), ("portfolio", "Portfolio")]:
            if header.get(key):
                draw_link(f"{label}: {header.get(key)}", header.get(key), left_indent=base_indent)
    draw_extra_fields("Header", header, {"full_name", "role", "email", "phone", "location", "linkedin", "github", "portfolio"}, level=1)

    # Summary
    summary = resume_json.get("summary")
    if summary:
        draw_section_title("Summary")
        draw_wrapped_text(summary)

        # Skills
        skills = resume_json.get("skills")
        if skills:
            draw_section_title("Skills")
            if isinstance(skills, dict):
                for category, items in skills.items():
                    if isinstance(items, list):
                        draw_key_value(category.replace("_", " ").title(), ", ".join(items))
                    else:
                        draw_key_value(category.replace("_", " ").title(), str(items))
                draw_extra_fields("Skills", skills, {"programming_languages", "tools_frameworks", "soft_skills"}, level=1)
            else:
                draw_wrapped_text(str(skills))

        # Experience
        experience = resume_json.get("experience")
        if experience:
            draw_section_title("Experience")
            if isinstance(experience, list):
                for idx, job in enumerate(experience, 1):
                    if isinstance(job, dict):
                        # Job header
                        job_title = f"{idx}. {job.get('company', '')}"
                        if job.get("designation"):
                            job_title += f" | {job.get('designation')}"
                        if job.get("start_date") or job.get("end_date"):
                            job_title += f" | {job.get('start_date', '')} - {job.get('end_date', '')}"
                        if job.get("location"):
                            job_title += f" | {job.get('location')}"
                        check_page_break(1)
                        y -= line_spacing
                        c.setFont(section_title_font, field_size)
                        c.setFillColor(colors.black)
                        draw_wrapped_text(job_title)
                        # Tech Stack
                        if job.get("tech_stack"):
                            check_page_break(1)
                            y -= line_spacing
                            c.setFont(field_font, field_size)
                            c.setFillColor(colors.black)
                            draw_wrapped_text(f"Tech Stack: {job.get('tech_stack')}", left_indent=12)
                        # Featured Project/important_description
                        if job.get("important_description"):
                            check_page_break(1)
                            y -= line_spacing
                            c.setFont(field_font, field_size)
                            c.setFillColor(colors.HexColor("#0A58C7"))
                            imp_desc = job.get("important_description", "")
                            label = "Featured Project:"
                            if not imp_desc.strip().lower().startswith(label.lower()):
                                c.drawString(margin + 12, y, label)
                                y -= int(field_spacing * 0.7)
                            c.setFillColor(main_text_color)
                            draw_wrapped_text(imp_desc, font_name=field_font, font_size=field_size, left_indent=36)
                        # Responsibilities
                        responsibilities = job.get("responsibilities", [])
                        if responsibilities:
                            check_page_break(1)
                            y -= line_spacing // 2
                            c.setFont(field_font, field_size)
                            c.drawString(margin + 12, y, "Responsibilities:")
                            draw_bullets(responsibilities, indent=24)
                        # Achievements
                        achievements = job.get("achievements", [])
                        if achievements:
                            check_page_break(1)
                            y -= line_spacing // 2
                            c.setFont(field_font, field_size)
                            c.drawString(margin + 12, y, "Achievements:")
                            draw_bullets(achievements, indent=24)
                        draw_extra_fields("Experience", job, {"company", "designation", "start_date", "end_date", "location", "tech_stack", "responsibilities", "achievements", "important_description"}, level=2)
                    else:
                        draw_wrapped_text(str(job))
            elif isinstance(experience, dict):
                for k, v in experience.items():
                    draw_key_value(k.replace('_', ' ').title(), v)
            else:
                draw_wrapped_text(str(experience))

        # Education (robust: handle string, list, dict, avoid empty braces)
        education = resume_json.get("education")
        if education:
            draw_section_title("Education")
            def clean_braces(s):
                return s.replace("()", "").replace("[]", "").replace("{}", "").strip()
            if isinstance(education, list):
                for idx, edu in enumerate(education, 1):
                    if isinstance(edu, dict):
                        line = ""
                        if edu.get("degree"): line += edu.get("degree")
                        if edu.get("field"): line += f" in {edu.get('field')}"
                        if edu.get("university"): line += f" at {edu.get('university')}"
                        if edu.get("period"): line += f" ({edu.get('period')})"
                        if line:
                            draw_wrapped_text(clean_braces(line))
                        draw_extra_fields("Education", edu, {"degree", "field", "university", "period"}, level=2)
                    else:
                        draw_wrapped_text(clean_braces(str(edu)))
            elif isinstance(education, dict):
                for k, v in education.items():
                    draw_key_value(k.replace('_', ' ').title(), clean_braces(str(v)))
            else:
                draw_wrapped_text(clean_braces(str(education)))

        # Projects
        projects = resume_json.get("projects")
        if projects:
            draw_section_title("Projects")
            if isinstance(projects, list):
                for idx, proj in enumerate(projects, 1):
                    if isinstance(proj, dict):
                        draw_key_value(f"{idx}. Name", proj.get("name", ""))
                        draw_key_value("Tech Stack", proj.get("tech_stack", ""))
                        draw_wrapped_text(proj.get("description", ""))
                        draw_key_value("Role", proj.get("role", ""))
                        if proj.get("github_link"):
                            draw_link(f"GitHub: {proj.get('github_link')}", proj.get("github_link"))
                        draw_extra_fields("Projects", proj, {"name", "tech_stack", "description", "role", "github_link"}, level=2)
                    else:
                        draw_wrapped_text(str(proj))
            elif isinstance(projects, dict):
                for k, v in projects.items():
                    draw_key_value(k.replace('_', ' ').title(), v)
            else:
                draw_wrapped_text(str(projects))

        # Certifications (avoid empty braces)
        certifications = resume_json.get("certifications")
        if certifications:
            draw_section_title("Certifications")
            def clean_braces(s):
                return s.replace("()", "").replace("[]", "").replace("{}", "").strip()
            if isinstance(certifications, list):
                for idx, cert in enumerate(certifications, 1):
                    if isinstance(cert, dict):
                        cert_text = f"{cert.get('name', '')} - {cert.get('platform', '')}"
                        if cert.get('year'): cert_text += f" ({cert.get('year')})"
                        draw_wrapped_text(clean_braces(cert_text))
                        if cert.get("link"):
                            draw_link(f"Link: {cert.get('link')}", cert.get("link"))
                        draw_extra_fields("Certifications", cert, {"name", "platform", "year", "link"}, level=2)
                    else:
                        draw_wrapped_text(clean_braces(str(cert)))
            elif isinstance(certifications, dict):
                for k, v in certifications.items():
                    draw_key_value(k.replace('_', ' ').title(), clean_braces(str(v)))
            else:
                draw_wrapped_text(clean_braces(str(certifications)))

        # Achievements
        achievements = resume_json.get("achievements")
        if achievements:
            draw_section_title("Achievements")
            if isinstance(achievements, list):
                draw_bullets(achievements)
            else:
                draw_wrapped_text(str(achievements))

        # Languages
        languages = resume_json.get("languages")
        if languages:
            draw_section_title("Languages")
            if isinstance(languages, list):
                draw_wrapped_text(", ".join(languages))
            else:
                draw_wrapped_text(str(languages))

        # Interests
        interests = resume_json.get("interests")
        if interests:
            draw_section_title("Interests")
            if isinstance(interests, list):
                draw_wrapped_text(", ".join(interests))
            else:
                draw_wrapped_text(str(interests))

        # AI Summary
        ai_summary = resume_json.get("ai_summary")
        if ai_summary:
            draw_section_title("AI Summary")
            draw_wrapped_text(ai_summary)

        # Any extra top-level fields
        known_top = {"header", "summary", "skills", "experience", "education", "projects", "certifications", "achievements", "languages", "interests", "ai_summary"}
        for k, v in resume_json.items():
            if k not in known_top and v:
                draw_section_title(k.replace('_', ' ').title())
                if isinstance(v, (str, int, float)):
                    draw_wrapped_text(str(v))
                elif isinstance(v, list):
                    draw_bullets([str(x) for x in v])
                elif isinstance(v, dict):
                    for subk, subv in v.items():
                        draw_key_value(subk.replace('_', ' ').title(), subv)

        c.showPage()
        c.save()
        buffer.seek(0)
        return buffer.getvalue()
    # (Optional: add a try/except around the whole function if you want error handling)