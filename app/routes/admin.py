"""Admin API. Every authenticated user may READ (reviewers get a read-only admin view with other
users' identities masked); only admins may WRITE. Evals can be triggered by anyone at most once per
10 minutes to protect the shared model quota."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import db, repo
from ..agent import prompts
from ..agent.runner import load_model_config
from ..auth import User, admin_user, current_user
from ..config import get_settings
from ..migrate import status as migration_status
from ..services.evals import run_suite

router = APIRouter(prefix="/v1/admin", tags=["admin"])

MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-2.5-flash-lite"]


def _mask(user: User, owner_id: Any, email: str | None = None) -> dict:
    mine = str(owner_id) == user.id
    if user.is_admin or mine:
        return {"owner_id": str(owner_id), "owner": email or str(owner_id)[:8], "mine": mine}
    return {"owner_id": None, "owner": f"user-{str(owner_id)[:4]}", "mine": False}


@router.get("/overview")
async def overview(days: int = Query(14, ge=1, le=90), user: User = Depends(current_user)):
    daily = await db.fetch(
        """select date_trunc('day', started_at)::date as day,
                  count(*)::int runs,
                  count(*) filter (where status='failed')::int failed,
                  count(*) filter (where fallback_used)::int fallbacks,
                  coalesce(sum(tokens_in + tokens_out),0)::int tokens,
                  coalesce(percentile_cont(0.5) within group (order by latency_ms),0)::int p50,
                  coalesce(percentile_cont(0.95) within group (order by latency_ms),0)::int p95
             from public.agent_runs
            where started_at > now() - make_interval(days => %s) and kind <> 'eval'
            group by 1 order by 1""", days)
    totals = await db.fetchrow(
        """select count(*)::int runs,
                  count(*) filter (where status='failed')::int failed,
                  count(*) filter (where status='interrupted')::int awaiting_approval,
                  count(*) filter (where fallback_used)::int fallbacks,
                  coalesce(sum(tokens_in + tokens_out),0)::int tokens,
                  coalesce(percentile_cont(0.5) within group (order by latency_ms),0)::int p50,
                  coalesce(percentile_cont(0.95) within group (order by latency_ms),0)::int p95,
                  coalesce(avg(llm_calls),0)::float avg_llm_calls
             from public.agent_runs where started_at > now() - make_interval(days => %s) and kind <> 'eval'""", days)
    by_kind = await db.fetch(
        """select kind, count(*)::int runs, coalesce(avg(latency_ms),0)::int avg_latency,
                  count(*) filter (where status='failed')::int failed
             from public.agent_runs where started_at > now() - make_interval(days => %s) group by kind order by runs desc""",
        days)
    tools = await db.fetch(
        """select e.name, count(*)::int calls,
                  count(*) filter (where (e.payload->>'ok')::boolean is false)::int errors
             from public.agent_events e
            where e.type = 'tool_end' and e.created_at > now() - make_interval(days => %s)
            group by e.name order by calls desc limit 12""", days)
    people = await db.fetchrow(
        """select count(*)::int users, count(*) filter (where is_guest)::int guests,
                  count(*) filter (where created_at > now() - interval '24 hours')::int new_24h from public.profiles""")
    async with db.conn() as c:
        mig = await migration_status(c)
    last_eval = await db.fetchrow("select metrics, finished_at from public.eval_runs where status='completed' order by started_at desc limit 1")
    return {"daily": daily, "totals": totals, "by_kind": by_kind, "tools": tools, "people": people,
            "migrations": mig, "last_eval": last_eval, "read_only": not user.is_admin}


@router.get("/runs")
async def runs(status: str | None = None, kind: str | None = None, limit: int = Query(50, le=200),
               user: User = Depends(current_user)):
    rows = await db.fetch(
        """select r.id, r.owner_id, u.email, r.kind, r.status, r.model, r.prompt_version, r.llm_calls, r.tokens_in,
                  r.tokens_out, r.latency_ms, r.fallback_used, r.error, r.started_at, j.title as job_title
             from public.agent_runs r
             left join auth.users u on u.id = r.owner_id
             left join public.jobs j on j.id = r.job_id
            where (%s::text is null or r.status = %s) and (%s::text is null or r.kind = %s)
            order by r.started_at desc limit %s""", status, status, kind, kind, limit)
    out = []
    for r in rows:
        m = _mask(user, r.pop("owner_id"), r.pop("email"))
        if not (user.is_admin or m["mine"]):
            r["job_title"] = "(hidden)"
        out.append({**r, **m})
    return {"runs": out, "read_only": not user.is_admin}


@router.get("/runs/{run_id}")
async def run_detail(run_id: str, user: User = Depends(current_user)):
    run = await db.fetchrow("select * from public.agent_runs where id=%s", run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    mine = str(run["owner_id"]) == user.id
    events = await db.fetch("select payload from public.agent_events where run_id=%s order by seq", run_id)
    payloads = [e["payload"] for e in events]
    if not (user.is_admin or mine):
        payloads = [{k: v for k, v in p.items() if k not in ("args", "result", "task", "final", "text")} for p in payloads]
        run = {**run, "input": {}, "output": {}}
    return {"run": {**run, **_mask(user, run["owner_id"])}, "events": payloads}


@router.get("/evals")
async def evals(user: User = Depends(current_user)):
    rows = await db.fetch(
        "select id, status, model, prompt_version, metrics, results, started_at, finished_at from public.eval_runs "
        "order by started_at desc limit 30")
    return {"evals": rows, "can_run": True, "read_only": not user.is_admin}


@router.post("/evals")
async def trigger_eval(user: User = Depends(current_user)):
    if not user.is_admin:
        recent = await db.fetchrow(
            "select count(*)::int n from public.eval_runs where started_at > now() - interval '10 minutes'")
        if recent["n"] > 0:
            raise HTTPException(429, "An eval ran in the last 10 minutes; results are below. Admins can run any time.")
    running = await db.fetchrow(
        "select id from public.eval_runs where status='running' and started_at > now() - interval '5 minutes'")
    if running:
        raise HTTPException(409, "An eval is already running.")
    cfg = await load_model_config()
    res = await run_suite(cfg, user.id)
    await repo.audit(user.id, "eval.run", "eval_run", res["id"], {"metrics": res["metrics"]})
    return res


class SettingsIn(BaseModel):
    chat_model: str
    fast_model: str
    temperature: float = Field(ge=0, le=1)
    prompt_version: Literal["v1", "v2"]
    guest_daily_runs: int = Field(ge=0, le=500)
    user_daily_runs: int = Field(ge=0, le=1000)


@router.get("/settings")
async def get_settings_(user: User = Depends(current_user)):
    cfg = await load_model_config()
    limits = await repo.get_setting("limits", {}) or {}
    return {"chat_model": cfg.chat_model, "fast_model": cfg.fast_model, "temperature": cfg.temperature,
            "prompt_version": cfg.prompt_version, "guest_daily_runs": limits.get("guest_daily_runs", 25),
            "user_daily_runs": limits.get("user_daily_runs", 60), "models": MODELS,
            "prompt_versions": {k: v[:400] for k, v in prompts.ORCHESTRATOR.items()}, "read_only": not user.is_admin}


@router.put("/settings")
async def put_settings(body: SettingsIn, user: User = Depends(admin_user)):
    if body.chat_model not in MODELS or body.fast_model not in MODELS:
        raise HTTPException(400, "Unknown model")
    before = await get_settings_(user)
    async with db.conn() as c:
        async with c.transaction():
            for key, val in (("model", {"chat_model": body.chat_model, "fast_model": body.fast_model,
                                        "temperature": body.temperature}),
                             ("prompt_version", body.prompt_version),
                             ("limits", {"guest_daily_runs": body.guest_daily_runs, "user_daily_runs": body.user_daily_runs})):
                await c.execute("""insert into public.app_settings (key, value, updated_by, updated_at) values (%s,%s,%s,now())
                                   on conflict (key) do update set value=excluded.value, updated_by=excluded.updated_by,
                                   updated_at=now()""", (key, db.jb(val), user.id))
    changed = {k: [before[k], v] for k, v in body.model_dump().items() if before.get(k) != v}
    await repo.audit(user.id, "settings.updated", "app_settings", None, {"changed": changed})
    return {"ok": True, "changed": changed}


@router.get("/users")
async def users(user: User = Depends(current_user)):
    rows = await db.fetch(
        """select p.id, u.email, p.role, p.is_guest, p.created_at, u.last_sign_in_at,
                  (select count(*) from public.jobs j where j.owner_id=p.id)::int jobs,
                  (select count(*) from public.candidates c where c.owner_id=p.id)::int candidates,
                  (select count(*) from public.agent_runs r where r.owner_id=p.id)::int runs,
                  (select count(*) from public.agent_runs r where r.owner_id=p.id and r.started_at > now()-interval '24 hours')::int runs_24h
             from public.profiles p join auth.users u on u.id = p.id
            order by p.created_at desc limit 200""")
    out = []
    for r in rows:
        m = _mask(user, r["id"], r["email"] or ("guest" if r["is_guest"] else None))
        out.append({**{k: v for k, v in r.items() if k not in ("id", "email")}, **m})
    return {"users": out, "read_only": not user.is_admin}


class CleanupIn(BaseModel):
    older_than_days: int = Field(ge=1, le=365)


@router.post("/guests/cleanup")
async def cleanup_guests(body: CleanupIn, user: User = Depends(admin_user)):
    rows = await db.fetch(
        """delete from auth.users u using public.profiles p
            where p.id = u.id and coalesce(u.is_anonymous, false) and u.created_at < now() - make_interval(days => %s)
              and coalesce(u.last_sign_in_at, u.created_at) < now() - make_interval(days => %s)
          returning u.id""", body.older_than_days, body.older_than_days)
    await repo.audit(user.id, "guests.cleanup", "auth.users", None, {"deleted": len(rows), "older_than_days": body.older_than_days})
    return {"deleted": len(rows)}


class RoleIn(BaseModel):
    role: Literal["recruiter", "admin"]


@router.put("/users/{user_id}/role")
async def set_role(user_id: str, body: RoleIn, user: User = Depends(admin_user)):
    if user_id == user.id:
        raise HTTPException(409, "You cannot change your own role. Ask another admin.")
    target = await db.fetchrow(
        """select p.role, u.email, coalesce(u.is_anonymous, false) anon
             from public.profiles p join auth.users u on u.id = p.id where p.id = %s""", user_id)
    if not target or target["anon"]:
        raise HTTPException(404, "User not found (guests cannot be admins)")
    if body.role == "recruiter" and (target["email"] or "").lower() in get_settings().admin_emails:
        raise HTTPException(409, "This admin is set by ADMIN_EMAILS on the server; remove the email there instead.")
    if target["role"] == body.role:
        return {"ok": True, "changed": False}
    await db.execute("update public.profiles set role=%s where id=%s", body.role, user_id)
    await repo.audit(user.id, "user.role_changed", "profile", user_id, {"from": target["role"], "to": body.role})
    return {"ok": True, "changed": True}


@router.get("/audit")
async def audit(limit: int = Query(100, le=500), user: User = Depends(current_user)):
    rows = await db.fetch(
        """select a.id, a.actor_id, u.email, a.action, a.target_type, a.target_id, a.details, a.created_at
             from public.audit_log a left join auth.users u on u.id = a.actor_id
            order by a.created_at desc limit %s""", limit)
    out = []
    for r in rows:
        m = _mask(user, r.pop("actor_id"), r.pop("email"))
        if not (user.is_admin or m["mine"]):
            r["details"], r["target_id"] = {}, None
        out.append({**r, **m})
    return {"entries": out, "read_only": not user.is_admin}
