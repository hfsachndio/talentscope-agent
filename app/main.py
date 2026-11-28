"""TalentScope agent server (FastAPI)."""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import db
from .config import get_settings
from .repo import NotFound
from .routes import admin, candidates, runs

log = logging.getLogger("talentscope")
# httpx logs full request URLs at INFO; keep provider traffic out of the logs
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
VERSION = "1.0.0"
_boot: dict = {"migrations": None, "error": None}


async def _ensure_schema() -> None:
    """Apply pending SQL migrations and LangGraph checkpoint tables once per cold start."""
    if _boot["migrations"] is not None or not get_settings().database_url:
        return
    try:
        from .agent.runner import get_checkpointer
        from .migrate import apply_pending
        applied = await apply_pending()
        try:
            await (await get_checkpointer()).setup()
        except psycopg.errors.UniqueViolation:
            pass  # another instance cold-started at the same moment and created the tables first
        _boot["migrations"] = applied
    except Exception as e:  # noqa: BLE001 — surfaced on /health instead of crashing every request
        _boot["error"] = f"{type(e).__name__}: {e}"[:500]
        log.exception("schema bootstrap failed")  # migrations stay None, so the next health check retries


@asynccontextmanager
async def lifespan(_: FastAPI):
    if get_settings().run_migrations_on_boot:
        await _ensure_schema()
    yield
    await db.close_pool()


app = FastAPI(title="TalentScope Agent API", version=VERSION, lifespan=lifespan,
              docs_url="/docs", redoc_url=None)
s = get_settings()
app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_origin_regex=s.cors_origin_regex,
                   allow_credentials=False, allow_methods=["*"], allow_headers=["*"], max_age=600)


@app.middleware("http")
async def timing(request: Request, call_next):
    if get_settings().run_migrations_on_boot and _boot["migrations"] is None:
        await _ensure_schema()  # Vercel may skip lifespan on some cold paths
    t0 = time.perf_counter()
    resp = await call_next(request)
    resp.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - t0) * 1000:.0f}"
    return resp


@app.exception_handler(NotFound)
async def not_found(_: Request, exc: NotFound):
    return JSONResponse({"detail": str(exc) or "Not found"}, status_code=404)


@app.get("/")
async def root():
    return {"service": "talentscope-agent", "version": VERSION, "docs": "/docs", "health": "/health"}


@app.get("/health")
async def health():
    st = get_settings()
    if _boot["error"] and st.run_migrations_on_boot:  # a transient failure at cold start: try again
        _boot["error"] = None
        await _ensure_schema()
    db_ok, latency = False, None
    try:
        t0 = time.perf_counter()
        await db.fetchrow("select 1 as ok")
        latency, db_ok = int((time.perf_counter() - t0) * 1000), True
    except Exception:  # noqa: BLE001
        pass
    return {"status": "ok" if db_ok and not _boot["error"] else "degraded", "version": VERSION,
            "ai_configured": st.ai_configured, "llm": "gemini", "database": db_ok, "db_latency_ms": latency,
            "migrations_applied_this_boot": _boot["migrations"], "boot_error": _boot["error"]}


app.include_router(runs.router)
app.include_router(candidates.router)
app.include_router(admin.router)
