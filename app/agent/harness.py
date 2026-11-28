"""The TalentScope Deep Agent harness.

    ┌────────────── orchestrator (main model) ───────────────┐
    │ write_todos · virtual files · skills · memory · task   │
    │ get_job_context · apply_knockouts · score_candidates   │
    │ move_candidate · compare_candidates · remember_pref.   │
    └──┬──────────────┬──────────────────┬───────────────┬───┘
       │ task         │ task             │ task          │ task
  rubric-builder  outreach-writer   interview-kit   pool-researcher
                  (draft_email ⏸ human approval)

Middleware: retry → fallback (fast model) → call limits; skills are read-only files mounted at
/skills/; the recruiter's long-term preferences are mounted at /memories/AGENTS.md.
Checkpoints live in Supabase Postgres, which is what lets a run pause for approval on one
serverless invocation and resume on another.
"""
from __future__ import annotations

from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from deepagents.middleware.filesystem import FilesystemPermission
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    TodoListMiddleware,
    ToolCallLimitMiddleware,
)

from ..llm import ModelConfig, breaker_open, is_overload, make_model, trip_breaker
from . import prompts, tools
from .context import RunContext

SKILLS_DIR = Path(__file__).resolve().parent / "skills"
MEMORY_PATH = "/memories/AGENTS.md"


class OverloadFallback(AgentMiddleware):
    """Model fallback with a circuit breaker: on 503/429/timeout switch to the fast model, and keep
    using it for a cool-down window so later steps don't pay a failed round-trip first."""

    def __init__(self, primary: str, fast: str, temperature: float):
        super().__init__()
        self.primary = primary
        self.fast_model = make_model(fast, temperature)

    async def awrap_model_call(self, request, handler):
        if self.primary != getattr(self.fast_model, "model", None) and breaker_open(self.primary):
            return await handler(request.override(model=self.fast_model))
        try:
            return await handler(request)
        except Exception as e:
            if not is_overload(e):
                raise
            trip_breaker(self.primary)
            return await handler(request.override(model=self.fast_model))


def _resilience(cfg: ModelConfig, call_limit: int) -> list:
    return [
        ModelRetryMiddleware(max_retries=2, initial_delay=1.5, max_delay=8.0),
        OverloadFallback(cfg.chat_model, cfg.fast_model, cfg.temperature),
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
            "name": "interview-kit-writer",
            "description": "Writes a tailored interview kit (questions probing gaps and verifying strengths) for one candidate.",
            "system_prompt": prompts.INTERVIEW_KIT_WRITER,
            "tools": tools.KIT_TOOLS,
            "middleware": _resilience(cfg, 6),
        },
        {
            "name": "pool-researcher",
            "description": "Answers questions across the whole candidate pool (e.g. 'who has shipped LangGraph agents?') "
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
