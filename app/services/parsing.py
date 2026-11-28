"""CV file → plain text, plus cheap deterministic signals (email, phone, links)."""
from __future__ import annotations

import io
import re
import unicodedata

from docx import Document
from pypdf import PdfReader

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
URL_RE = re.compile(r"(?:https?://|www\.)\S+|(?:linkedin|github)\.com/\S+", re.I)

SUPPORTED = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt",
}


class UnsupportedFile(ValueError):
    pass


def detect_kind(filename: str, content_type: str | None) -> str:
    if content_type in SUPPORTED:
        return SUPPORTED[content_type]
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext in {"pdf", "docx", "txt"}:
        return ext
    raise UnsupportedFile(f"Unsupported file type for {filename!r}. Upload a PDF, DOCX or TXT CV.")


def extract_text(data: bytes, kind: str) -> str:
    if kind == "pdf":
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((p.extract_text() or "") for p in reader.pages)
    elif kind == "docx":
        doc = Document(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        text = "\n".join(parts)
    else:
        text = data.decode("utf-8", errors="replace")
    return normalize(text)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def first_email(text: str) -> str | None:
    m = EMAIL_RE.search(text)
    return m.group(0) if m else None


def chunk(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    """Paragraph-aware chunks for candidate-pool search."""
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[A-Z][A-Za-z ]{2,30}:?\n)", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in paras:
        if len(buf) + len(p) + 1 <= size:
            buf = f"{buf}\n{p}" if buf else p
            continue
        if buf:
            chunks.append(buf)
        while len(p) > size:
            chunks.append(p[:size])
            p = p[size - overlap:]
        buf = p
    if buf:
        chunks.append(buf)
    return chunks or ([text[:size]] if text else [])
