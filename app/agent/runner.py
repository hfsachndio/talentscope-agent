"""Run engine: executes the Deep Agent, translates LangGraph's stream into UI events (SSE),
persists every event for replay in the run explorer, and records usage/latency/cost.

Event types sent to the browser:
  run · todos · agent_start · agent_end · tool_start · tool_end · progress · token · interrupt · done · error
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from deepagents.backends.utils import create_file_data
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from langgraph.types import Command

from .. import db, repo
from ..llm import BUSY_MESSAGE, ModelConfig, ModelsBusy, RunUsage, UsageTracker, current_usage, is_overload
from .context import RunContext
from .harness import MEMORY_PATH, build_agent, memory_file

ROOT = "talentscope"
_checkpointer = None


async def get_checkpointer():
    global _checkpointer
    if _checkpointer is None:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        _checkpointer = AsyncPostgresSaver(await db.get_pool())
    return _checkpointer


async def load_model_config() -> ModelConfig:
    m = await repo.get_setting("model", {}) or {}
    pv = await repo.get_setting("prompt_version", "v2") or "v2"
    return ModelConfig(chat_model=m.get("chat_model", "gemini-flash-lite-latest"),
                       fast_model=m.get("fast_model", "gemini-flash-latest"),
                       temperature=float(m.get("temperature", 0.2)), prompt_version=str(pv))


def _trim(v: Any, n: int = 1200) -> Any:
    s = v if isinstance(v, str) else json.dumps(v, default=str, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "…"


@dataclass
class RunRequest:
    user_id: str
    job_id: str
    kind: str
    message: str | None = None
    thread_id: str | None = None
    resume: dict | None = None      # {"decisions": [...]} to continue an interrupted run
    parent_run_id: str | None = None


def instruction_for(kind: str, message: str | None, has_rubric: bool) -> str:
    if kind == "rubric":
        verb = "Revise" if has_rubric else "Create"
        extra = f" Recruiter notes: {message}" if message else ""
        return f"{verb} the scoring rubric for this job by delegating to the rubric-builder sub-agent.{extra}"
    if kind == "screen":
        return ("Screen every candidate for this job who has not been screened yet, following your screening "
                "workflow (knockouts → blind scoring → summary). Do not move anyone." + (f" Notes: {message}" if message else ""))
    return message or "Summarise the current state of this job's pipeline."


class Recorder:
    """Buffers events and writes them to agent_events in small batches."""

    def __init__(self, run_id: str, owner_id: str):
        self.run_id, self.owner_id, self.seq, self.buf = run_id, owner_id, 0, []

    def add(self, ev: dict) -> dict:
        self.seq += 1
        ev = {"seq": self.seq, "t": round(time.time(), 3), **ev}
        if ev["type"] != "token":  # tokens are re-derivable from the final answer
            self.buf.append(ev)
        return ev

    async def flush(self) -> None:
        if not self.buf:
            return
        rows, self.buf = self.buf, []
        async with db.conn() as c:
            async with c.cursor() as cur:
                await cur.executemany(
                    "insert into public.agent_events (run_id, owner_id, seq, type, name, payload) values (%s,%s,%s,%s,%s,%s)",
                    [(self.run_id, self.owner_id, e["seq"], e["type"], e.get("name"), db.jb(e)) for e in rows])


async def run_agent(req: RunRequest) -> AsyncIterator[dict]:
    started = time.perf_counter()
    cfg = await load_model_config()
    usage = RunUsage(primary_model=cfg.chat_model)
    token = current_usage.set(usage)

    if req.resume:
        prev = await db.fetchrow("select * from public.agent_runs where id = %s and owner_id = %s",
                                 req.parent_run_id, req.user_id)
        if not prev or prev["status"] != "interrupted":
            yield {"type": "error", "message": "Nothing to resume for this run."}
            return
        thread_id, kind, job_id = prev["thread_id"], prev["kind"], str(prev["job_id"])
    else:
        thread_id = req.thread_id or f"{req.kind}:{req.job_id}:{uuid.uuid4().hex[:12]}"
        kind, job_id = req.kind, req.job_id

    run = await db.fetchrow(
        """insert into public.agent_runs (owner_id, job_id, thread_id, kind, input, model, prompt_version)
           values (%s,%s,%s,%s,%s,%s,%s) returning id""",
        req.user_id, job_id, thread_id, kind,
        db.jb({"message": req.message, "resume": req.resume, "parent_run_id": req.parent_run_id}),
        cfg.chat_model, cfg.prompt_version)
    run_id = str(run["id"])
    rec = Recorder(run_id, req.user_id)
    ctx = RunContext(user_id=req.user_id, job_id=job_id, run_id=run_id, model=cfg)

    status, final_text, error, interrupt_payload = "completed", "", None, None
    tools_ok = 0
    yield rec.add({"type": "run", "run_id": run_id, "thread_id": thread_id, "kind": kind,
                   "model": cfg.chat_model, "prompt_version": cfg.prompt_version})
    try:
        agent = build_agent(cfg, checkpointer=await get_checkpointer())
        prefs = [m["content"] for m in await repo.memories(req.user_id)]
        if req.resume:
            inp: Any = Command(resume=req.resume)
        else:
            has_rubric = await repo.latest_rubric(req.user_id, job_id) is not None
            inp = {"messages": [("user", instruction_for(kind, req.message, has_rubric))],
                   "files": {MEMORY_PATH: create_file_data(memory_file(prefs))}}
        config = {"configurable": {"thread_id": thread_id}, "callbacks": [UsageTracker(usage)],
                  "recursion_limit": 80, "run_name": f"talentscope:{kind}"}

        ns_agent: dict[tuple, str] = {(): ROOT}
        open_tools: dict[str, dict] = {}
        async for ns, mode, chunk in agent.astream(inp, config, context=ctx,
                                                   stream_mode=["updates", "messages", "custom"], subgraphs=True):
            ns = tuple(ns)
            if mode == "messages":
                msg, meta = chunk
                if (ns == () and isinstance(msg, AIMessageChunk) and not msg.tool_call_chunks
                        and meta.get("langgraph_node") == "model"):
                    text = msg.text if isinstance(msg.text, str) else ""
                    if text:
                        yield rec.add({"type": "token", "text": text})
                continue
            if mode == "custom":
                yield rec.add({"type": "progress", "agent": ns_agent.get(ns, "sub-agent"), **chunk})
                continue
            for node, update in (chunk or {}).items():
                if node == "__interrupt__":
                    if ns == ():  # surface once, from the root graph
                        intr = update[0].value if update else {}
                        interrupt_payload = intr
                        status = "interrupted"
                        yield rec.add({"type": "interrupt", "run_id": run_id, **intr})
                    continue
                if not isinstance(update, dict):
                    continue
                if "todos" in update and update["todos"] is not None:
                    yield rec.add({"type": "todos", "agent": ns_agent.get(ns, ROOT), "todos": update["todos"]})
                for m in update.get("messages", []) or []:
                    if isinstance(m, AIMessage):
                        agent_name = m.name or ns_agent.get(ns, ROOT)
                        ns_agent[ns] = agent_name
                        for tcall in m.tool_calls:
                            open_tools[tcall["id"]] = {"name": tcall["name"], "agent": agent_name}
                            if tcall["name"] == "task":
                                yield rec.add({"type": "agent_start", "name": tcall["args"].get("subagent_type"),
                                               "task": _trim(tcall["args"].get("description", ""), 400),
                                               "tool_call_id": tcall["id"]})
                            elif tcall["name"] != "write_todos":
                                yield rec.add({"type": "tool_start", "name": tcall["name"], "agent": agent_name,
                                               "tool_call_id": tcall["id"], "args": _trim(tcall["args"], 600)})
                        if ns == () and m.content and not m.tool_calls:
                            final_text = m.text if isinstance(m.text, str) else str(m.content)
                    elif isinstance(m, ToolMessage):
                        meta = open_tools.pop(m.tool_call_id, {"name": m.name, "agent": ns_agent.get(ns, ROOT)})
                        ok = getattr(m, "status", "success") != "error" and not str(m.content).startswith("Error")
                        if ok and meta["name"] not in ("write_todos", "get_job_context", "read_file", "ls"):
                            tools_ok += 1
                        if meta["name"] == "task":
                            yield rec.add({"type": "agent_end", "tool_call_id": m.tool_call_id, "ok": ok,
                                           "result": _trim(m.content, 800)})
                        elif meta["name"] != "write_todos":
                            yield rec.add({"type": "tool_end", "name": meta["name"], "agent": meta["agent"],
                                           "tool_call_id": m.tool_call_id, "ok": ok, "result": _trim(m.content, 900)})
            if len(rec.buf) >= 12:
                await rec.flush()
    except (GeneratorExit, asyncio.CancelledError):
        # client went away (closed tab): record the run honestly, no more yields allowed
        current_usage.reset(token)
        await _persist(rec, run_id, req, "failed", final_text, interrupt_payload, usage, started,
                       "client disconnected before the run finished")
        raise
    except Exception as e:  # noqa: BLE001 — every failure becomes a visible, recorded run state
        busy = isinstance(e, ModelsBusy) or is_overload(e)
        if busy and status != "interrupted" and tools_ok > 0:
            # the work itself (rubric saved, CVs scored…) is done and stored; only the closing summary
            # could not be written because every model was overloaded — finish honestly, not as a failure
            final_text = ("Done — results are saved and shown in the workspace. (The written summary was "
                          "skipped because Google's models are busy right now.)")
            yield rec.add({"type": "token", "text": final_text})
        else:
            status = "failed"
            error = BUSY_MESSAGE if busy else f"{type(e).__name__}: {e}"[:800]
            yield rec.add({"type": "error", "message": error})
    current_usage.reset(token)
    latency = int((time.perf_counter() - started) * 1000)
    yield rec.add({"type": "done", "final": final_text, "status": status, "latency_ms": latency, **usage.as_dict()})
    await _persist(rec, run_id, req, status, final_text, interrupt_payload, usage, started, error)


async def _persist(rec: Recorder, run_id: str, req: RunRequest, status: str, final_text: str,
                   interrupt_payload: Any, usage: RunUsage, started: float, error: str | None) -> None:
    latency = int((time.perf_counter() - started) * 1000)
    try:
        await rec.flush()
        await db.execute(
            """update public.agent_runs set status=%s, output=%s, fallback_used=%s, llm_calls=%s, tokens_in=%s,
                   tokens_out=%s, cost_usd=%s, latency_ms=%s, error=%s, finished_at=now() where id=%s""",
            status, db.jb({"final": final_text, "interrupt": interrupt_payload}), usage.fallback_used,
            usage.llm_calls, usage.tokens_in, usage.tokens_out, usage.cost_usd, latency, error, run_id)
        if req.resume:
            await db.execute("update public.agent_runs set status='completed' where id=%s and status='interrupted'",
                             req.parent_run_id)
    except Exception:  # noqa: BLE001 — persistence must never mask the stream result
        pass
