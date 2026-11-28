"""Deterministic chat model for tests (TALENTSCOPE_FAKE_LLM=1). Never used in production.

Tests install a `policy(messages, tool_names) -> AIMessage` and a
`structured_policy(schema, messages) -> BaseModel` to script the agent end-to-end.
"""
from __future__ import annotations

import itertools
from collections.abc import Callable
from typing import Any, ClassVar

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

_ids = itertools.count(1)
Policy = Callable[[list[BaseMessage], list[str]], AIMessage]
StructuredPolicy = Callable[[type, list[BaseMessage]], Any]


def _default_policy(messages: list[BaseMessage], tool_names: list[str]) -> AIMessage:
    return AIMessage(content="ok")


class ScriptedChatModel(BaseChatModel):
    model_name: str = "fake"
    tool_names: list[str] = []

    # class-level hooks so tests can script models created deep inside the harness
    POLICY: ClassVar[Policy] = staticmethod(_default_policy)
    STRUCTURED: ClassVar[StructuredPolicy | None] = None

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: list, **kwargs: Any) -> ScriptedChatModel:
        names = []
        for t in tools:
            names.append(getattr(t, "name", None) or (t.get("name") if isinstance(t, dict) else None)
                         or (t.get("function", {}).get("name") if isinstance(t, dict) else str(t)))
        return self.model_copy(update={"tool_names": names})

    def with_structured_output(self, schema: Any, **kwargs: Any):
        def run(inp):
            msgs = inp if isinstance(inp, list) else [inp]
            fn = ScriptedChatModel.STRUCTURED
            if fn is None:
                raise RuntimeError("no structured policy installed")
            return fn(schema, msgs)
        return RunnableLambda(run)

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        msg = ScriptedChatModel.POLICY(messages, self.tool_names)
        if msg.tool_calls:
            msg.tool_calls = [{**tc, "id": tc.get("id") or f"call_{next(_ids)}"} for tc in msg.tool_calls]
        msg.usage_metadata = {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}
        msg.response_metadata = {"model_name": self.model_name}
        return ChatResult(generations=[ChatGeneration(message=msg)])


def tc(name: str, args: dict) -> dict:
    """Build a tool call with a unique id (AIMessage requires one)."""
    return {"name": name, "args": args, "id": f"call_{next(_ids)}", "type": "tool_call"}
