"""Deterministic hiring logic. The LLM judges evidence; code does the arithmetic and the rules.

Keeping these pure makes them unit-testable and auditable — a recruiter can always see exactly
why a candidate got 72/100 or failed a knockout.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from typing import Any

# 40 = "related work on every criterion" (all 2s): worth a look, not an outright no
BANDS = [(80, "strong_yes"), (65, "yes"), (40, "maybe"), (0, "no")]


# ── overall score ─────────────────────────────────────────────────────────────
def overall_score(criteria: list[dict], scores: dict[str, int]) -> tuple[float, str, list[str]]:
    """Weighted 0-100 score + recommendation band + notes explaining caps/penalties."""
    notes: list[str] = []
    num = den = 0.0
    penalty = 0.0
    capped = False
    for c in criteria:
        s = max(0, min(5, int(scores.get(c["id"], 0))))
        w = int(c.get("weight", 3))
        if c["kind"] == "red_flag":
            if s >= 3:
                penalty += 6 * w
                notes.append(f"Red flag '{c['name']}' present (−{6 * w})")
            continue
        num += w * s
        den += w * 5
        if c["kind"] == "must" and w >= 4 and s <= 1:
            capped = True
            notes.append(f"Missing must-have '{c['name']}' caps recommendation at maybe")
    score = 0.0 if den == 0 else 100 * num / den
    score = round(max(0.0, score - penalty), 1)
    band = next(b for threshold, b in BANDS if score >= threshold)
    if capped and band in ("strong_yes", "yes"):
        band = "maybe"
    return score, band, notes


# ── evidence verification (anti-hallucination) ───────────────────────────────
def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w%$+#./ -]", " ", s.lower())).strip()


def quote_in_text(quote: str, text: str, threshold: float = 0.86) -> bool:
    q, t = _norm(quote), _norm(text)
    if not q:
        return False
    if q in t:
        return True
    # fuzzy: best window match of the same length (handles PDF line-break artefacts)
    n = len(q)
    step = max(1, n // 4)
    best = 0.0
    for i in range(0, max(1, len(t) - n + 1), step):
        r = SequenceMatcher(None, q, t[i:i + n]).ratio()
        if r > best:
            best = r
            if best >= threshold:
                return True
    return False


def verify_evidence(scores: list[dict], text: str) -> tuple[list[dict], int]:
    """Drop quotes that are not in the CV; a criterion scored ≥3 with no surviving evidence is
    reduced to 2. Returns (scores, number_of_quotes_dropped)."""
    dropped = 0
    out = []
    for s in scores:
        kept = [q for q in s.get("evidence", []) if quote_in_text(q, text)]
        dropped += len(s.get("evidence", [])) - len(kept)
        s = {**s, "evidence": kept}
        if s["score"] >= 3 and not kept:
            s["score"] = 2
            s["rationale"] = (s.get("rationale", "") + " (score reduced: no verifiable quote)").strip()
        out.append(s)
    return out, dropped


# ── knockouts ─────────────────────────────────────────────────────────────────
@dataclass
class KnockoutResult:
    passed: bool
    reasons: list[str]
    checks: list[dict[str, Any]]


def _lower_set(xs: list[str] | None) -> set[str]:
    return {x.strip().lower() for x in (xs or []) if x and x.strip()}


def apply_knockouts(rules: dict, facts: dict) -> KnockoutResult:
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool | None, detail: str) -> None:
        checks.append({"rule": name, "ok": ok, "detail": detail})

    if (min_years := rules.get("min_years")) not in (None, "", 0):
        yrs = float(facts.get("years_experience") or 0)
        check("min_years", yrs >= float(min_years), f"{yrs:g} yrs vs required {float(min_years):g}")

    if req := _lower_set(rules.get("work_authorization")):
        have = _lower_set(facts.get("work_authorization"))
        loc = (facts.get("location") or "").lower()
        loc_match = any(r in loc for r in req)
        ok: bool | None
        if req & have:
            ok = True
        elif facts.get("needs_sponsorship") is True:
            ok = False
        elif have:  # states authorisation, but not for a required country
            ok = bool(loc_match and facts.get("needs_sponsorship") is False)
        else:  # not stated: unverified rather than an automatic rejection
            ok = None if not loc_match else True
        check("work_authorization", ok,
              f"authorised: {', '.join(sorted(have)) or 'not stated'}; required: {', '.join(sorted(req))}")

    if (max_notice := rules.get("max_notice_weeks")) not in (None, ""):
        nw = facts.get("notice_period_weeks")
        check("max_notice_weeks", None if nw is None else int(nw) <= int(max_notice),
              f"notice {nw if nw is not None else 'not stated'} wks vs max {max_notice}")

    if req_skills := _lower_set(rules.get("required_skills")):
        have = " ".join(_lower_set(facts.get("skills")))
        missing = [s for s in sorted(req_skills) if s not in have]
        check("required_skills", not missing, "missing: " + ", ".join(missing) if missing else "all present")

    if langs := _lower_set(rules.get("languages")):
        have = _lower_set(facts.get("languages"))
        missing = sorted(langs - have)
        check("languages", not missing if have else None,
              "missing: " + ", ".join(missing) if missing else "all present")

    failed = [c for c in checks if c["ok"] is False]
    return KnockoutResult(passed=not failed, reasons=[f"{c['rule']}: {c['detail']}" for c in failed], checks=checks)


# ── timeline red flags (deterministic) ────────────────────────────────────────
def _parse_ym(s: str, *, end: bool = False) -> date | None:
    s = (s or "").strip().lower()
    if not s:
        return None
    if s in {"present", "current", "now", "today"}:
        return date.today()
    m = re.match(r"(\d{4})(?:[-/.](\d{1,2}))?", s)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2) or (12 if end else 1))
    return date(y, max(1, min(12, mo)), 1)


def _months(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def timeline_flags(timeline: list[dict]) -> list[dict]:
    roles = []
    for r in timeline or []:
        s, e = _parse_ym(r.get("start", "")), _parse_ym(r.get("end", ""), end=True)
        if s and e and e >= s:
            roles.append({**r, "_s": s, "_e": e})
    roles.sort(key=lambda r: r["_s"])
    flags: list[dict] = []
    ft = [r for r in roles if r.get("employment_type") in ("full_time", "unknown")]
    for i, a in enumerate(ft):
        for b in ft[i + 1:]:
            overlap = _months(b["_s"], min(a["_e"], b["_e"]))
            if overlap > 3:
                flags.append({"kind": "inconsistent_dates", "severity": "medium",
                              "detail": f"Overlapping full-time roles for {overlap} months: "
                                        f"{a.get('title')} @ {a.get('company')} and {b.get('title')} @ {b.get('company')}",
                              "evidence": f"{a.get('start')}–{a.get('end')} vs {b.get('start')}–{b.get('end')}"})
    for a, b in zip(roles, roles[1:], strict=False):
        gap = _months(a["_e"], b["_s"])
        if gap > 9:
            flags.append({"kind": "employment_gap", "severity": "low",
                          "detail": f"{gap}-month gap between roles (ask for context — not a negative by itself)",
                          "evidence": f"{a.get('end')} → {b.get('start')}"})
    short = [r for r in roles if _months(r["_s"], r["_e"]) < 12 and r.get("employment_type") != "internship"]
    if len(short) >= 3:
        flags.append({"kind": "job_hopping", "severity": "low",
                      "detail": f"{len(short)} roles shorter than 12 months", "evidence": ", ".join(
                          f"{r.get('title')} ({r.get('start')}–{r.get('end')})" for r in short[:4])})
    return flags
