"""Render the fictional sample CVs to real PDF/DOCX files (for upload demos and parser tests)."""
from pathlib import Path

from docx import Document
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.samples import SAMPLE_ROLES

SECTIONS = {"PROFILE", "SUMMARY", "EXPERIENCE", "SKILLS", "EDUCATION", "CERTIFICATIONS", "PROJECTS"}
OUT = Path(__file__).resolve().parent.parent / "samples"
OUT.mkdir(exist_ok=True)
styles = getSampleStyleSheet()
body = ParagraphStyle("b", parent=styles["BodyText"], fontSize=10, leading=13.5)
head = ParagraphStyle("h", parent=styles["Heading3"], fontSize=11, spaceBefore=8, spaceAfter=2)
name = ParagraphStyle("n", parent=styles["Title"], fontSize=18, alignment=0, spaceAfter=2)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


for role_key, cv in [(k, cv) for k, r in SAMPLE_ROLES.items() for cv in r["cvs"]]:
    lines = cv["text"].split("\n")
    (OUT / role_key).mkdir(exist_ok=True)
    path = OUT / role_key / cv["file_name"]
    if path.suffix == ".pdf":
        flow = [Paragraph(esc(lines[0]), name)]
        for ln in lines[1:]:
            if not ln.strip():
                flow.append(Spacer(1, 3 * mm))
            elif ln.strip() in SECTIONS:
                flow.append(Paragraph(esc(ln), head))
            else:
                flow.append(Paragraph(esc(ln), body))
        SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                          topMargin=16 * mm, bottomMargin=16 * mm, title=f"{lines[0]} — CV (fictional sample)").build(flow)
    else:
        d = Document()
        d.add_heading(lines[0], level=0)
        for ln in lines[1:]:
            if not ln.strip():
                continue
            if ln.strip() in SECTIONS:
                d.add_heading(ln.title(), level=2)
            else:
                p = d.add_paragraph(ln)
                p.runs[0].font.size = Pt(10.5)
        d.save(path)
    print("wrote", path.name)
