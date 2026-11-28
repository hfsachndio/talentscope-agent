from pathlib import Path

import pytest

from app.services import parsing
from app.services.redact import redact

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


@pytest.mark.parametrize("name", sorted(str(p.relative_to(SAMPLES)) for p in SAMPLES.rglob("*.*")))
def test_sample_files_parse(name):
    p = SAMPLES / name
    text = parsing.extract_text(p.read_bytes(), parsing.detect_kind(p.name, None))
    assert len(text) > 300
    assert "EXPERIENCE" in text.upper()


def test_detect_kind_rejects_images():
    with pytest.raises(parsing.UnsupportedFile):
        parsing.detect_kind("photo.png", "image/png")


def test_chunking_keeps_all_text():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(10))
    chunks = parsing.chunk(text, size=500, overlap=50)
    assert len(chunks) > 3 and all(len(c) <= 500 for c in chunks)
    assert "Paragraph 9" in chunks[-1]


def test_redaction_removes_identity_signals():
    cv = ("Ayesha Rahman\nayesha@example.com · +92 300 1234567 · github.com/ayesha\n"
          "Date of birth: 12/04/1996 · Gender: Female · Marital status: Married · Nationality: Pakistani\n"
          "She led the team. Rahman shipped a LangGraph agent. Single-page app experience.")
    r = redact(cv, names=["Ayesha Rahman"])
    for leaked in ("Ayesha", "Rahman", "ayesha@example.com", "1234567", "1996", "Female", "Married", "Pakistani", "She "):
        assert leaked not in r.text, leaked
    assert "LangGraph agent" in r.text and "Single-page app" in r.text  # skills survive
    assert r.removed["name"] >= 2 and r.removed["email"] == 1 and r.total >= 7
