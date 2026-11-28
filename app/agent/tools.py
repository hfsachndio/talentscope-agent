"""Custom tools for the TalentScope Deep Agent.

Each tool is thin: validate input → call a service → return a compact, model-friendly result.
Tools receive the per-run context (user, job, run, model config) through LangGraph's ToolRuntime,
so a tool can never touch another tenant's data even if the model passes a foreign id.
"""
from __future__ import annotations

import asyncio
import json
from typing import Literal

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from .. import repo
from ..services import pool, screening
from . import domain
from .context import RunContext
from .schemas import Criterion, InterviewQuestion

Ctx = ToolRuntime[RunContext]


def _j(obj) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False)


def _emit(rt: Ctx, event: str, **data) -> None:
    try:
        rt.stream_writer({**data, "event": event})
    except Exception:  # noqa: BLE001 — streaming is best-effort
        pass


# ── context ──────────────────────────────────────────────────────────────────
@tool
async def get_job_context(runtime: Ctx) -> str:
    """Get the current job: description, knockout rules, active rubric and a summary of all candidates
    (id, name, stage, score, recommendation, knockout status). Call this before planning."""
    c = runtime.context
    job = await repo.get_job(c.user_id, c.job_id)
    rub = await repo.latest_rubric(c.user_id, c.job_id)
    cands = await repo.list_candidates(c.user_id, c.job_id)
    return _j({
        "job": {k: job[k] for k in ("id", "title", "department", "location", "description", "knockouts")},
        "rubric": {"version": rub["version"], "criteria": rub["criteria"]} if rub else None,
        "candidates": [{"id": x["id"], "name": x["display_name"], "stage": x["stage"],
                        "score": float(x["score"]) if x["score"] is not None else None,
                        "recommendation": x["recommendation"], "knockout_passed": x["knockout_passed"],
                        "screened": x["screened_at"] is not None} for x in cands],
        "hiring_manager_preferences": [m["content"] for m in await repo.memories(c.user_id)],
    })


@tool
async def get_candidate(candidate_id: str, runtime: Ctx) -> str:
    """Get one candidate's profile: name, email, extracted facts, latest scorecard, red flags and a CV
    excerpt. Use for outreach, interview kits and detailed questions."""
    c = runtime.context
    cand = await repo.get_candidate(c.user_id, candidate_id)
    if str(cand["job_id"]) != c.job_id:
        return "Error: candidate belongs to a different job."
    sc = await repo.latest_scorecard(c.user_id, candidate_id)
    facts = {k: v for k, v in (cand["facts"] or {}).items() if k not in ("redaction",)}
    return _j({"id": cand["id"], "name": cand["display_name"], "email": cand["email"], "stage": cand["stage"],
               "facts": facts, "summary": cand["summary"],
               "scorecard": sc and {"overall": float(sc["overall"]), "recommendation": sc["recommendation"],
                                    "criteria": sc["criteria"], "strengths": sc["strengths"], "gaps": sc["gaps"]},
               "cv_excerpt": cand["raw_text"][:3500]})


# ── rubric ───────────────────────────────────────────────────────────────────
class SaveRubricInput(BaseModel):
    criteria: list[Criterion] = Field(min_length=3, max_length=10)


@tool(args_schema=SaveRubricInput)
async def save_rubric(criteria: list[Criterion], runtime: Ctx) -> str:
    """Save a new version of the scoring rubric for the current job (5-8 criteria)."""
    c = runtime.context
    items = [x.model_dump() if hasattr(x, "model_dump") else dict(x) for x in criteria]
    ids = [i["id"] for i in items]
    if len(set(ids)) != len(ids):
        return "Error: criterion ids must be unique."
    if not any(i["kind"] == "must" for i in items):
        return "Error: include at least one 'must' criterion."
    row = await repo.save_rubric(c.user_id, c.job_id, items, "agent", c.run_id)
    _emit(runtime, "rubric_saved", version=row["version"], count=len(items))
    return f"Saved rubric v{row['version']} with {len(items)} criteria."


# ── screening ────────────────────────────────────────────────────────────────
@tool
async def apply_knockouts(runtime: Ctx) -> str:
    """Apply the job's hard requirements (knockout rules) to every candidate deterministically.
    Returns who passed, who failed and why. Run this before scoring."""
    c = runtime.context
    job = await repo.get_job(c.user_id, c.job_id)
    rules = job["knockouts"] or {}
    from .. import db
    cands = await repo.list_candidates(c.user_id, c.job_id)
    out = []
    for cand in cands:
        res = domain.apply_knockouts(rules, cand["facts"] or {})
        passed = res.passed if res.checks else None
        await db.execute(
            "update public.candidates set knockout_passed = %s, knockout_reasons = %s where id = %s and owner_id = %s",
            passed, db.jb(res.reasons), cand["id"], c.user_id)
        out.append({"id": cand["id"], "name": cand["display_name"], "passed": passed is not False,
                    "reasons": res.reasons, "unverified": [x["rule"] for x in res.checks if x["ok"] is None]})
    failed = [o for o in out if not o["passed"]]
    _emit(runtime, "knockouts", passed=len(out) - len(failed), failed=len(failed))
    return _j({"rules": rules or "none configured", "passed": [o for o in out if o["passed"]], "failed": failed})


class ScoreInput(BaseModel):
    candidate_ids: list[str] = Field(min_length=1, max_length=25, description="ids of candidates to score")


@tool(args_schema=ScoreInput)
async def score_candidates(candidate_ids: list[str], runtime: Ctx) -> str:
    """Blind-score candidates against the active rubric. The scorer sees only the redacted CV.
    Saves a scorecard (per-criterion 0-5 with verbatim evidence), red flags and a 0-100 overall score."""
    c = runtime.context
    rub = await repo.latest_rubric(c.user_id, c.job_id)
    if not rub:
        return "Error: no rubric yet. Delegate to rubric-builder first."
    prefs = [m["content"] for m in await repo.memories(c.user_id)]

    async def one(cid: str) -> dict:
        try:
            cand = await repo.get_candidate(c.user_id, cid)
            if str(cand["job_id"]) != c.job_id:
                return {"id": cid, "error": "different job"}
            label = f"C-{str(cid)[:4].upper()}"
            _emit(runtime, "scoring", candidate=label, status="started")
            res = await screening.screen_candidate(c.user_id, cand, rub, c.model, prefs, c.run_id)
            _emit(runtime, "scoring", candidate=label, status="done", score=res["overall"],
                  recommendation=res["recommendation"], quotes_dropped=res["quotes_dropped"])
            return {"id": cid, "blind_label": label, "overall": res["overall"], "recommendation": res["recommendation"],
                    "strengths": res["strengths"][:2], "gaps": res["gaps"][:2], "red_flags": len(res["flags"]),
                    "evidence_quotes_rejected": res["quotes_dropped"]}
        except Exception as e:  # noqa: BLE001 — one bad CV must not sink the batch
            return {"id": cid, "error": str(e)[:200]}

    results = await asyncio.gather(*(one(i) for i in dict.fromkeys(candidate_ids)))
    results.sort(key=lambda r: r.get("overall", -1), reverse=True)
    return _j({"rubric_version": rub["version"], "results": results})


class MoveInput(BaseModel):
    candidate_id: str
    stage: Literal["new", "shortlisted", "interview", "rejected"]
    reason: str = Field(description="one short sentence, recorded in the audit log")


@tool(args_schema=MoveInput)
async def move_candidate(candidate_id: str, stage: str, reason: str, runtime: Ctx) -> str:
    """Move a candidate to a pipeline stage (new, shortlisted, interview, rejected)."""
    c = runtime.context
    row = await repo.move_candidate(c.user_id, candidate_id, stage)
    await repo.audit(c.user_id, "candidate.moved_by_agent", "candidate", candidate_id,
                     {"stage": stage, "reason": reason, "run_id": c.run_id})
    _emit(runtime, "moved", candidate=row["display_name"], stage=stage)
    return f"Moved {row['display_name']} to {stage}."


@tool
async def compare_candidates(candidate_ids: list[str], runtime: Ctx) -> str:
    """Side-by-side comparison of 2-4 screened candidates on every rubric criterion."""
    c = runtime.context
    rub = await repo.latest_rubric(c.user_id, c.job_id)
    rows = []
    for cid in candidate_ids[:4]:
        cand = await repo.get_candidate(c.user_id, cid)
        sc = await repo.latest_scorecard(c.user_id, cid)
        rows.append({"name": cand["display_name"], "overall": sc and float(sc["overall"]),
                     "scores": {x["criterion_id"]: x["score"] for x in (sc["criteria"] if sc else [])}})
    return _j({"criteria": [{"id": x["id"], "name": x["name"], "weight": x["weight"]} for x in (rub["criteria"] if rub else [])],
               "candidates": rows})


# ── pool search ──────────────────────────────────────────────────────────────
@tool
async def search_candidate_pool(query: str, runtime: Ctx, k: int = 6) -> str:
    """Hybrid semantic + keyword search across all CVs for this job. Returns the best-matching
    candidates with an excerpt. Use focused queries in the role's own vocabulary, e.g.
    'ventilated patients ICU', 'month-end close consolidation', 'renewals churn reduction'."""
    c = runtime.context
    hits = await pool.search(c.user_id, c.job_id, query, k=max(1, min(k, 10)))
    _emit(runtime, "pool_search", query=query, hits=len(hits))
    return _j(hits) if hits else "No matching candidates."


# ── outreach (human-in-the-loop) ─────────────────────────────────────────────
class EmailInput(BaseModel):
    candidate_id: str
    kind: Literal["invite", "rejection", "follow_up"]
    subject: str = Field(max_length=140)
    body: str = Field(max_length=2500)


@tool(args_schema=EmailInput)
async def draft_email(candidate_id: str, kind: str, subject: str, body: str, runtime: Ctx) -> str:
    """Save an email draft for a candidate. The harness pauses for the recruiter to approve, edit or
    reject the draft before this tool runs — so when it runs, the content is recruiter-approved."""
    from .. import db
    c = runtime.context
    cand = await repo.get_candidate(c.user_id, candidate_id)
    row = await db.fetchrow(
        """insert into public.emails (candidate_id, job_id, owner_id, kind, subject, body, status, run_id, approved_at)
           values (%s,%s,%s,%s,%s,%s,'approved',%s, now()) returning id""",
        candidate_id, cand["job_id"], c.user_id, kind, subject, body, c.run_id)
    await repo.audit(c.user_id, "email.approved", "email", str(row["id"]), {"kind": kind, "candidate": candidate_id})
    _emit(runtime, "email_saved", candidate=cand["display_name"], kind=kind)
    return f"Approved {kind} email for {cand['display_name']} saved (id {row['id']})."


# ── interview kit ────────────────────────────────────────────────────────────
class KitInput(BaseModel):
    candidate_id: str
    questions: list[InterviewQuestion] = Field(min_length=3, max_length=8)


@tool(args_schema=KitInput)
async def save_interview_kit(candidate_id: str, questions: list[InterviewQuestion], runtime: Ctx) -> str:
    """Save a tailored interview kit for a candidate."""
    from .. import db
    c = runtime.context
    await repo.get_candidate(c.user_id, candidate_id)
    qs = [q.model_dump() if hasattr(q, "model_dump") else dict(q) for q in questions]
    await db.execute("insert into public.interview_kits (candidate_id, owner_id, questions, run_id) values (%s,%s,%s,%s)",
                     candidate_id, c.user_id, db.jb(qs), c.run_id)
    _emit(runtime, "kit_saved", questions=len(qs))
    return f"Saved interview kit with {len(qs)} questions."


# ── long-term memory ─────────────────────────────────────────────────────────
@tool
async def remember_preference(preference: str, runtime: Ctx) -> str:
    """Save a lasting hiring-manager preference (e.g. 'values mentoring experience'). It will be
    applied in all future screenings for this recruiter."""
    c = runtime.context
    await repo.add_memory(c.user_id, preference, "agent")
    _emit(runtime, "memory_saved", preference=preference)
    return "Preference saved to long-term memory."


ORCHESTRATOR_TOOLS = [get_job_context, apply_knockouts, score_candidates, move_candidate, compare_candidates,
                      remember_preference]
RUBRIC_TOOLS = [get_job_context, save_rubric]
OUTREACH_TOOLS = [get_job_context, get_candidate, draft_email]
KIT_TOOLS = [get_job_context, get_candidate, save_interview_kit]
POOL_TOOLS = [search_candidate_pool, get_candidate]
