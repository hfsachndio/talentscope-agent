"""Bias guard: produce the blind version of a CV that the scoring step sees.

Removes identity signals that must not influence a hiring score — name, contact details,
links, photo references, date of birth / age, gender markers, marital status, nationality
and religion — and reports what was removed so the UI can show a fairness receipt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .parsing import EMAIL_RE, PHONE_RE, URL_RE

_PATTERNS: dict[str, re.Pattern[str]] = {
    "date_of_birth": re.compile(
        r"\b(?:d\.?o\.?b\.?|date of birth|born(?: on)?)\s*[:\-]?\s*[\w ,./-]{4,30}", re.I),
    "age": re.compile(r"\b(?:age[d]?\s*[:\-]?\s*\d{2}|\d{2}\s*(?:years old|yrs old|y/o))\b", re.I),
    "gender": re.compile(r"\b(?:gender|sex)\s*[:\-]\s*\w+", re.I),
    "marital_status": re.compile(r"\bmarital status\s*[:\-]\s*\w+", re.I),
    "nationality": re.compile(r"\b(?:nationality|citizenship|religion)\s*[:\-]\s*[\w ]{2,30}", re.I),
    "photo": re.compile(r"\b(?:photo(?:graph)?|headshot|picture)\s*(?:attached|enclosed|included)?\b", re.I),
    "address": re.compile(
        r"\b\d{1,5}\s+[A-Za-z0-9.' ]{2,40}\s(?:street|st\.|road|rd\.|avenue|ave\.|lane|ln\.|block|sector)\b[^\n]*", re.I),
}
_PRONOUNS = re.compile(r"\b(?:he|she|him|her|his|hers|mr|mrs|ms|miss)\b\.?", re.I)


@dataclass
class Redaction:
    text: str
    removed: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.removed.values())


def redact(text: str, names: list[str] | None = None) -> Redaction:
    removed: dict[str, int] = {}

    def sub(label: str, pattern: re.Pattern[str], repl: str, s: str) -> str:
        out, n = pattern.subn(repl, s)
        if n:
            removed[label] = removed.get(label, 0) + n
        return out

    out = text
    # contact details first, so a name inside an email address doesn't break the email match
    out = sub("email", EMAIL_RE, "[EMAIL]", out)
    out = sub("link", URL_RE, "[LINK]", out)
    out = sub("phone", PHONE_RE, "[PHONE]", out)
    for name in sorted({n.strip() for n in (names or []) if n and len(n.strip()) > 1}, key=len, reverse=True):
        tokens = [re.escape(t) for t in name.split() if len(t) > 1]
        if not tokens:
            continue
        out = sub("name", re.compile(r"\b(?:" + r"\s+".join(tokens) + r")\b", re.I), "[CANDIDATE]", out)
        for t in tokens:  # also catch the surname or first name on its own
            if len(t) >= 3:
                out = sub("name", re.compile(rf"\b{t}\b", re.I), "[CANDIDATE]", out)
    for label, pat in _PATTERNS.items():
        out = sub(label, pat, f"[{label.upper()}]", out)
    out = sub("gendered_pronoun", _PRONOUNS, "they", out)
    return Redaction(text=out, removed=removed)
