"""Blind scoring of one candidate against the active rubric (used by the agent tool and evals)."""
from __future__ import annotations

import json

from .. import db
from ..agent import domain, prompts
from ..agent.schemas import ScreenResult
from ..llm import ModelConfig, structured


def rubric_brief(criteria: list[dict]) -> str:
    return json.dumps([{k: c[k] for k in ("id", "name", "description", "weight", "kind", "signals") if k in c}
                       for c in criteria], indent=1)


async def score_text(redacted_text: str, criteria: list[dict], cfg: ModelConfig,
                     preferences: list[str] | None = None, *, fast: bool = False) -> dict:
    """Pure-ish: LLM judgement + deterministic verification and arithmetic. No DB writes."""
    prefs = "\n".join(f"- {p}" for p in (preferences or [])) or "(none)"
    user = (f"RUBRIC (JSON):\n{rubric_brief(criteria)}\n\nHIRING-MANAGER PREFERENCES:\n{prefs}\n\n"
            f"REDACTED CV:\n<<<\n{redacted_text[:14000]}\n>>>")
    result: ScreenResult = await structured(ScreenResult, prompts.SCREENER, user, cfg, fast=fast)
    ids = {c["id"] for c in criteria}
    raw = [s.model_dump() for s in result.scores if s.criterion_id in ids]
    for c in criteria:  # criteria the model skipped count as "no evidence"
        if c["id"] not in {s["criterion_id"] for s in raw}:
            raw.append({"criterion_id": c["id"], "score": 0, "evidence": [], "rationale": "Not assessed — no evidence found."})
    verified, dropped = domain.verify_evidence(raw, redacted_text)
    overall, band, notes = domain.overall_score(criteria, {s["criterion_id"]: s["score"] for s in verified})
    return {
        "criteria": verified, "overall": overall, "recommendation": band, "notes": notes,
        "strengths": result.strengths, "gaps": result.gaps, "summary": result.summary,
        "llm_flags": [f.model_dump() for f in result.red_flags], "quotes_dropped": dropped,
        "relevant_years": result.relevant_years, "relevant_experience": result.relevant_experience,
    }


async def screen_candidate(owner_id: str, cand: dict, rubric: dict, cfg: ModelConfig,
                           preferences: list[str], run_id: str | None) -> dict:
    res = await score_text(cand["redacted_text"] or cand["raw_text"], rubric["criteria"], cfg, preferences)
    flags = res["llm_flags"] + domain.timeline_flags((cand.get("facts") or {}).get("timeline", []))
    async with db.conn() as c:
        async with c.transaction():
            await c.execute(
                """insert into public.scorecards (candidate_id, job_id, owner_id, rubric_version, overall,
                       recommendation, criteria, strengths, gaps, run_id, relevant_years, relevant_summary)
                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (cand["id"], cand["job_id"], owner_id, rubric["version"], res["overall"], res["recommendation"],
                 db.jb(res["criteria"]), db.jb(res["strengths"]), db.jb(res["gaps"]), run_id,
                 res["relevant_years"], res["relevant_experience"] or None))
            await c.execute("delete from public.red_flags where candidate_id = %s and owner_id = %s",
                            (cand["id"], owner_id))
            for f in flags:
                await c.execute(
                    """insert into public.red_flags (candidate_id, owner_id, kind, severity, detail, evidence, run_id)
                       values (%s,%s,%s,%s,%s,%s,%s)""",
                    (cand["id"], owner_id, f["kind"], f["severity"], f["detail"][:600], (f.get("evidence") or "")[:600], run_id))
            await c.execute(
                """update public.candidates set score = %s, recommendation = %s, summary = %s,
                          screened_at = now(), updated_at = now() where id = %s and owner_id = %s""",
                (res["overall"], res["recommendation"], res["summary"], cand["id"], owner_id))
    return {**res, "flags": flags}
