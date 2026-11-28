"""Agent runs (streamed over Server-Sent Events) and replay."""
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import db, repo
from ..agent.runner import RunRequest, run_agent
from ..auth import User, current_user
from ..config import get_settings

router = APIRouter(prefix="/v1", tags=["runs"])


class StartRun(BaseModel):
    kind: Literal["rubric", "screen", "chat"]
    message: str | None = Field(default=None, max_length=4000)
    thread_id: str | None = Field(default=None, max_length=200)


class Decision(BaseModel):
    type: Literal["approve", "edit", "reject"]
    edited_action: dict[str, Any] | None = None   # {"name": "draft_email", "args": {...}}
    message: str | None = None


class Resume(BaseModel):
    decisions: list[Decision] = Field(min_length=1)


async def _sse(gen: AsyncIterator[dict]) -> AsyncIterator[bytes]:
    yield b": stream-open\n\n"
    async for ev in gen:
        yield f"data: {json.dumps(ev, default=str, ensure_ascii=False)}\n\n".encode()


def _stream(gen: AsyncIterator[dict]) -> StreamingResponse:
    return StreamingResponse(_sse(gen), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


async def enforce_limits(user: User) -> None:
    if user.is_admin:
        return
    limits = await repo.get_setting("limits", {}) or {}
    cap = int(limits.get("guest_daily_runs" if user.is_guest else "user_daily_runs", 25))
    used = await repo.runs_today(user.id)
    if used >= cap:
        raise HTTPException(429, f"Daily limit reached ({used}/{cap} agent runs in 24h). "
                                 "This protects the shared free-tier model quota — try again tomorrow.")


@router.post("/jobs/{job_id}/runs")
async def start_run(job_id: str, body: StartRun, user: User = Depends(current_user)):
    if not get_settings().ai_configured:
        raise HTTPException(503, "AI is not configured on the server (GEMINI_API_KEY missing).")
    await repo.get_job(user.id, job_id)  # 404 if not yours
    await enforce_limits(user)
    thread_id = body.thread_id if body.kind == "chat" else None
    if thread_id and not thread_id.startswith(f"chat:{job_id}:"):
        raise HTTPException(400, "Invalid thread id")
    return _stream(run_agent(RunRequest(user_id=user.id, job_id=job_id, kind=body.kind,
                                        message=body.message, thread_id=thread_id)))


@router.post("/runs/{run_id}/resume")
async def resume_run(run_id: str, body: Resume, user: User = Depends(current_user)):
    prev = await db.fetchrow("select job_id, status from public.agent_runs where id=%s and owner_id=%s", run_id, user.id)
    if not prev:
        raise HTTPException(404, "Run not found")
    if prev["status"] != "interrupted":
        raise HTTPException(409, "This run is not waiting for approval")
    decisions = [d.model_dump(exclude_none=True) for d in body.decisions]
    await repo.audit(user.id, "run.resumed", "agent_run", run_id, {"decisions": [d["type"] for d in decisions]})
    return _stream(run_agent(RunRequest(user_id=user.id, job_id=str(prev["job_id"]), kind="resume",
                                        resume={"decisions": decisions}, parent_run_id=run_id)))


@router.get("/runs/{run_id}")
async def get_run(run_id: str, user: User = Depends(current_user)):
    run = await db.fetchrow("select * from public.agent_runs where id=%s", run_id)
    if not run or (str(run["owner_id"]) != user.id and not user.is_admin):
        raise HTTPException(404, "Run not found")
    events = await db.fetch("select payload from public.agent_events where run_id=%s order by seq", run_id)
    return {"run": run, "events": [e["payload"] for e in events]}


@router.get("/jobs/{job_id}/runs")
async def list_job_runs(job_id: str, user: User = Depends(current_user)):
    rows = await db.fetch(
        """select id, kind, status, latency_ms, llm_calls, tokens_in, tokens_out, cost_usd, fallback_used,
                  started_at, output->>'final' as final, input->>'message' as message, thread_id
             from public.agent_runs where owner_id=%s and job_id=%s order by started_at desc limit 50""",
        user.id, job_id)
    return {"runs": rows}


@router.get("/usage")
async def usage(user: User = Depends(current_user)):
    limits = await repo.get_setting("limits", {}) or {}
    cap = None if user.is_admin else int(limits.get("guest_daily_runs" if user.is_guest else "user_daily_runs", 25))
    totals = await db.fetchrow(
        """select count(*)::int runs, coalesce(sum(tokens_in+tokens_out),0)::int tokens,
                  coalesce(sum(cost_usd),0)::float cost, coalesce(avg(latency_ms),0)::int avg_latency
             from public.agent_runs where owner_id=%s and started_at > now() - interval '24 hours' and kind <> 'eval'""",
        user.id)
    return {"used": totals["runs"], "limit": cap, "tokens_24h": totals["tokens"], "cost_24h": totals["cost"],
            "avg_latency_ms": totals["avg_latency"], "is_admin": user.is_admin, "is_guest": user.is_guest}
