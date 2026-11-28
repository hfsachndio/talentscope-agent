"""Model layer: Gemini via LangChain, with fallback, retries, and per-run usage accounting.

* Main model (configurable from the admin panel; default gemini-flash-lite-latest, chosen after
  measuring free-tier latency and 503 rates) drives the agent and the blind scorer.
* Secondary model (default gemini-flash-latest) is the automatic fallback when the main model is
  overloaded (503/429/timeouts); a circuit breaker remembers overloads for a cool-down window.
* Every LLM call made during a run — by the orchestrator, a sub-agent, or a tool — is counted
  by `UsageTracker`, which is how the run explorer and cost meter get their numbers.
"""
from __future__ import annotations

import asyncio
import contextvars
import time
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import LLMResult
from pydantic import BaseModel

from .config import get_settings

# USD per 1M tokens at Google's paid-tier list price (free tier is $0; shown as an estimate)
PRICES = {
    "flash-lite": (0.10, 0.40),
    "flash": (0.30, 2.50),
    "pro": (1.25, 10.0),
}


def price_for(model: str) -> tuple[float, float]:
    m = model.lower()
    for key in ("flash-lite", "pro", "flash"):
        if key in m:
            return PRICES[key]
    return PRICES["flash"]


@dataclass
class ModelConfig:
    chat_model: str = "gemini-flash-lite-latest"
    fast_model: str = "gemini-flash-latest"
    temperature: float = 0.2
    prompt_version: str = "v2"


@dataclass
class RunUsage:
    llm_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    models: set[str] = field(default_factory=set)
    fallback_used: bool = False
    primary_model: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"llm_calls": self.llm_calls, "tokens_in": self.tokens_in, "tokens_out": self.tokens_out,
                "cost_usd": round(self.cost_usd, 6), "models": sorted(self.models), "fallback_used": self.fallback_used}


current_usage: contextvars.ContextVar[RunUsage | None] = contextvars.ContextVar("current_usage", default=None)
_llm_gate = asyncio.Semaphore(4)  # keep well under free-tier RPM when tools fan out

# ── overload circuit breaker ────────────────────────────────────────────────
# Free-tier Gemini returns 503/429 in bursts. After one overload signal we route straight to the
# fast model for a cool-down window instead of paying a failed round-trip on every step.
BREAKER_SECONDS = 120
_overloaded_until: dict[str, float] = {}


def is_overload(e: BaseException) -> bool:
    text = f"{type(e).__name__} {e}".lower()
    return any(k in text for k in ("503", "unavailable", "overloaded", "429", "resource_exhausted", "resource exhausted",
                                   "timeout", "timed out", "deadline"))


def breaker_open(model: str) -> bool:
    return _overloaded_until.get(model, 0) > time.monotonic()


def trip_breaker(model: str) -> None:
    _overloaded_until[model] = time.monotonic() + BREAKER_SECONDS
    if u := current_usage.get():
        u.fallback_used = True


class UsageTracker(AsyncCallbackHandler):
    """Counts tokens/calls for every chat-model call in the run."""

    def __init__(self, usage: RunUsage):
        self.usage = usage

    async def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        for gens in response.generations:
            for g in gens:
                msg: BaseMessage | None = getattr(g, "message", None)
                if msg is None:
                    continue
                um = getattr(msg, "usage_metadata", None) or {}
                model = (msg.response_metadata or {}).get("model_name") or ""
                tin, tout = int(um.get("input_tokens", 0)), int(um.get("output_tokens", 0))
                self.usage.llm_calls += 1
                self.usage.tokens_in += tin
                self.usage.tokens_out += tout
                if model:
                    self.usage.models.add(model)
                    primary = self.usage.primary_model
                    if primary and ("lite" in model) != ("lite" in primary):  # served by the other tier
                        self.usage.fallback_used = True
                pin, pout = price_for(model or self.usage.primary_model)
                self.usage.cost_usd += tin / 1e6 * pin + tout / 1e6 * pout


def make_model(name: str, temperature: float = 0.2, timeout: float = 20.0) -> BaseChatModel:
    s = get_settings()
    if s.fake_llm:
        from .testing.fake_llm import ScriptedChatModel
        return ScriptedChatModel(model_name=name)
    from langchain_google_genai import ChatGoogleGenerativeAI
    kwargs: dict = {}
    if "2.5" in name:          # Gemini 2.5 uses a token budget; 0 disables thinking on lite
        kwargs["thinking_budget"] = 0 if "lite" in name else 512
    else:                      # Gemini 3+ "latest" aliases use thinking levels
        kwargs["thinking_level"] = "low"
    return ChatGoogleGenerativeAI(
        model=name, google_api_key=s.gemini_api_key, temperature=temperature,
        timeout=timeout, max_retries=0, **kwargs,
    )


async def structured[T: BaseModel](schema: type[T], system: str, user: str, cfg: ModelConfig, *, fast: bool = True) -> T:
    """One structured-output call with retry + fallback; used inside tools."""
    pair = [cfg.chat_model, cfg.fast_model]
    if fast:  # extraction-style work: prefer whichever configured model is the lite tier
        pair.sort(key=lambda m: "lite" not in m)
    order = pair
    if breaker_open(order[0]):
        order = order[::-1]
    last: Exception | None = None
    for attempt, name in enumerate(order * 2):  # primary, fallback, primary, fallback
        if breaker_open(name) and attempt < 2 and not all(breaker_open(m) for m in order):
            continue
        try:
            async with _llm_gate:
                model = make_model(name, cfg.temperature).with_structured_output(schema)
                out = await model.ainvoke([("system", system), ("human", user)])
            if out is None:
                raise ValueError("empty structured response")
            if name != order[0] and (u := current_usage.get()):
                u.fallback_used = True
            return out  # type: ignore[return-value]
        except Exception as e:  # noqa: BLE001 — provider errors are heterogeneous
            last = e
            if is_overload(e):
                trip_breaker(name)
                continue  # switch models immediately
            await asyncio.sleep(min(1.5 * (attempt + 1), 5))
    raise RuntimeError(f"model unavailable after retries: {last}") from last
