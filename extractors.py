import pdfplumber
import docx
from typing import Optional


def extract_text_from_pdf(file) -> Optional[str]:
    try:
        with pdfplumber.open(file) as pdf:
            return "\n".join(page.extract_text() or '' for page in pdf.pages)
    except Exception as e:
        return None

def extract_text_from_docx(file) -> Optional[str]:
    try:
        doc = docx.Document(file)
        return "\n".join([para.text for para in doc.paragraphs])
    except Exception as e:
        return None
