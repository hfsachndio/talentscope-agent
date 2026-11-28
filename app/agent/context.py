from __future__ import annotations

from dataclasses import dataclass, field

from ..llm import ModelConfig


@dataclass
class RunContext:
    """Per-run context injected into every tool (LangGraph runtime context)."""
    user_id: str
    job_id: str
    run_id: str
    model: ModelConfig = field(default_factory=ModelConfig)
