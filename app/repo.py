"""Data access. The agent server connects with a privileged role, so EVERY query here is
scoped by owner_id explicitly — this module is the tenancy boundary on the server side."""
from __future__ import annotations

from typing import Any

from . import db


class NotFound(LookupError):
    pass


async def get_job(owner_id: str, job_id: str) -> dict:
    row = await db.fetchrow("select * from public.jobs where id = %s and owner_id = %s", job_id, owner_id)
    if not row:
        raise NotFound("job not found")
    return row


async def latest_rubric(owner_id: str, job_id: str) -> dict | None:
    return await db.fetchrow(
        "select * from public.rubrics where job_id = %s and owner_id = %s order by version desc limit 1",
        job_id, owner_id)


async def save_rubric(owner_id: str, job_id: str, criteria: list[dict], created_by: str, run_id: str | None) -> dict:
    return await db.fetchrow(
        """insert into public.rubrics (job_id, owner_id, version, criteria, created_by, run_id)
           values (%s, %s, coalesce((select max(version) from public.rubrics where job_id = %s), 0) + 1, %s, %s, %s)
           returning *""",
        job_id, owner_id, job_id, db.jb(criteria), created_by, run_id)


async def list_candidates(owner_id: str, job_id: str) -> list[dict]:
    return await db.fetch(
        """select id, display_name, email, stage, score, recommendation, knockout_passed, knockout_reasons,
                  summary, screened_at, file_name, facts, created_at
             from public.candidates where job_id = %s and owner_id = %s
            order by score desc nulls last, created_at""", job_id, owner_id)


async def get_candidate(owner_id: str, candidate_id: str) -> dict:
    row = await db.fetchrow("select * from public.candidates where id = %s and owner_id = %s", candidate_id, owner_id)
    if not row:
        raise NotFound("candidate not found")
    return row


async def latest_scorecard(owner_id: str, candidate_id: str) -> dict | None:
    return await db.fetchrow(
        "select * from public.scorecards where candidate_id = %s and owner_id = %s order by created_at desc limit 1",
        candidate_id, owner_id)


async def memories(owner_id: str) -> list[dict]:
    return await db.fetch(
        "select id, content, source, created_at from public.memories where owner_id = %s order by created_at",
        owner_id)


async def add_memory(owner_id: str, content: str, source: str) -> dict:
    return await db.fetchrow(
        "insert into public.memories (owner_id, content, source) values (%s, %s, %s) returning *",
        owner_id, content.strip()[:500], source)


async def move_candidate(owner_id: str, candidate_id: str, stage: str) -> dict:
    row = await db.fetchrow(
        """update public.candidates set stage = %s, updated_at = now()
            where id = %s and owner_id = %s returning id, display_name, stage""", stage, candidate_id, owner_id)
    if not row:
        raise NotFound("candidate not found")
    return row


async def audit(actor_id: str | None, action: str, target_type: str | None = None,
                target_id: str | None = None, details: dict[str, Any] | None = None) -> None:
    await db.execute(
        "insert into public.audit_log (actor_id, action, target_type, target_id, details) values (%s,%s,%s,%s,%s)",
        actor_id, action, target_type, target_id, db.jb(details or {}))


async def get_setting(key: str, default: Any = None) -> Any:
    row = await db.fetchrow("select value from public.app_settings where key = %s", key)
    return row["value"] if row else default


async def runs_today(owner_id: str) -> int:
    row = await db.fetchrow(
        """select count(*)::int as n from public.agent_runs
            where owner_id = %s and started_at > now() - interval '24 hours' and kind <> 'eval'""", owner_id)
    return row["n"] if row else 0
