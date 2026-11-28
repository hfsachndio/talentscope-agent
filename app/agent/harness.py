"""The TalentScope Deep Agent harness.

    ┌────────────── orchestrator (main model) ───────────────┐
    │ write_todos · virtual files · skills · memory · task   │
    │ get_job_context · apply_knockouts · score_candidates   │
    │ move_candidate · compare_candidates · remember_pref.   │
    └──────┬──────────────────┬──────────────────────┬───────┘
           │ task             │ task                 │ task
     rubric-builder     outreach-writer         pool-researcher
                     (draft_email ⏸ human approval)

Middleware: model-chain fallback with a circuit breaker → call limits; skills are read-only files
mounted at /skills/; the recruiter's long-term preferences are mounted at /memories/AGENTS.md.
Checkpoints live in Supabase Postgres, which is what lets a run pause for approval on one
serverless invocation and resume on another.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from deepagents.middleware.filesystem import FilesystemPermission
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    TodoListMiddleware,
    ToolCallLimitMiddleware,
)

from ..llm import BUSY_MESSAGE, ModelConfig, ModelsBusy, make_model, model_chain, skip_model
from . import prompts, tools
from .context import RunContext

SKILLS_DIR = Path(__file__).resolve().parent / "skills"
MEMORY_PATH = "/memories/AGENTS.md"


class ModelChainFallback(AgentMiddleware):
    """Walks a chain of Gemini versions on 503/429/timeout/404, with a circuit breaker so later steps
    skip a model that just failed. Two passes with a short pause, then a clean ModelsBusy error."""

    def __init__(self, cfg: ModelConfig):
        super().__init__()
        self.cfg = cfg
        self._models: dict[str, object] = {}

    def _model(self, name: str):
        if name not in self._models:
            self._models[name] = make_model(name, self.cfg.temperature)
        return self._models[name]

    async def awrap_model_call(self, request, handler):
        last: Exception | None = None
        tried_missing: set[str] = set()
        for attempt in range(2):
            for name in model_chain(self.cfg):
                if name in tried_missing:
                    continue
                try:
                    return await handler(request.override(model=self._model(name)))
                except Exception as e:  # noqa: BLE001 — provider errors are heterogeneous
                    last = e
                    if not skip_model(name, e):
                        raise
                    if "404" in str(e) or "not found" in str(e).lower():
                        tried_missing.add(name)
            if attempt == 0:
                await asyncio.sleep(2.0)
        raise ModelsBusy(BUSY_MESSAGE) from last


def _resilience(cfg: ModelConfig, call_limit: int) -> list:
    return [
        ModelChainFallback(cfg),
        ModelCallLimitMiddleware(run_limit=call_limit, exit_behavior="end"),
    ]


def build_agent(cfg: ModelConfig, checkpointer=None):
    main = make_model(cfg.chat_model, cfg.temperature)

    # per-thread scratch files live in graph state; skills are a read-only mount from the repo
    backend = CompositeBackend(
        default=StateBackend(),
        routes={"/skills/": FilesystemBackend(root_dir=SKILLS_DIR, virtual_mode=True)},
    )

    subagents = [
        {
            "name": "rubric-builder",
            "description": "Designs or revises the weighted scoring rubric for the current job from its description.",
            "system_prompt": prompts.RUBRIC_BUILDER,
            "tools": tools.RUBRIC_TOOLS,
            "middleware": _resilience(cfg, 8),
        },
        {
            "name": "outreach-writer",
            "description": "Drafts interview invitations or rejection emails for specific candidates; each draft "
                           "pauses for recruiter approval. Pass candidate ids and the email kind.",
            "system_prompt": prompts.OUTREACH_WRITER,
            "tools": tools.OUTREACH_TOOLS,
            "interrupt_on": {"draft_email": {"allowed_decisions": ["approve", "edit", "reject"]}},
            "middleware": _resilience(cfg, 10),
        },
        {
            "name": "pool-researcher",
            "description": "Answers questions across the whole candidate pool (e.g. 'who has charge-nurse experience?') "
                           "with evidence quotes.",
            "system_prompt": prompts.POOL_RESEARCHER,
            "tools": tools.POOL_TOOLS,
            "middleware": _resilience(cfg, 6),
        },
    ]

    return create_deep_agent(
        model=main,
        tools=tools.ORCHESTRATOR_TOOLS,
        system_prompt=prompts.ORCHESTRATOR.get(cfg.prompt_version, prompts.ORCHESTRATOR["v2"]),
        subagents=subagents,
        skills=["/skills/"],
        memory=[MEMORY_PATH],
        backend=backend,
        permissions=[FilesystemPermission(operations=["write"], paths=["/skills/**"], mode="deny")],
        middleware=[
            TodoListMiddleware(),
            *_resilience(cfg, 16),
            ToolCallLimitMiddleware(run_limit=30, exit_behavior="end"),
        ],
        interrupt_on={"draft_email": {"allowed_decisions": ["approve", "edit", "reject"]}},
        context_schema=RunContext,
        checkpointer=checkpointer,
        name="talentscope",
    )


def memory_file(preferences: list[str]) -> str:
    body = "\n".join(f"- {p}" for p in preferences) if preferences else "- (no saved preferences yet)"
    return ("# Hiring-manager preferences (long-term memory)\n"
            "Apply these in every screening and summary unless they conflict with fair-hiring rules.\n\n" + body + "\n")
