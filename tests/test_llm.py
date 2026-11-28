import pytest

from app import llm
from app.llm import ModelConfig, breaker_open, is_overload, price_for, structured, trip_breaker
from app.testing.fake_llm import ScriptedChatModel


def test_overload_detection():
    assert is_overload(Exception("503 Service Unavailable"))
    assert is_overload(Exception("429 RESOURCE_EXHAUSTED: quota"))
    assert is_overload(TimeoutError("Request timed out"))
    assert not is_overload(ValueError("invalid schema for function save_rubric"))


def test_breaker_opens_and_expires(monkeypatch):
    llm._overloaded_until.clear()
    assert not breaker_open("m")
    trip_breaker("m")
    assert breaker_open("m")
    monkeypatch.setattr(llm, "_overloaded_until", {"m": 0})
    assert not breaker_open("m")


def test_price_table():
    assert price_for("gemini-flash-lite-latest") == llm.PRICES["flash-lite"]
    assert price_for("gemini-2.5-pro") == llm.PRICES["pro"]
    assert price_for("unknown") == llm.PRICES["flash"]


async def test_structured_switches_model_on_overload():
    """First structured call is 'overloaded' → breaker trips and the other model answers."""
    from pydantic import BaseModel

    class Out(BaseModel):
        ok: bool

    llm._overloaded_until.clear()
    calls = {"n": 0}

    def policy(schema, msgs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("503 UNAVAILABLE: model overloaded")
        return Out(ok=True)

    ScriptedChatModel.STRUCTURED = staticmethod(policy)
    cfg = ModelConfig(chat_model="main", fast_model="fast")
    out = await structured(Out, "sys", "user", cfg, fast=False)
    assert out.ok and calls["n"] == 2
    assert breaker_open("main") and not breaker_open("fast")
    llm._overloaded_until.clear()


async def test_structured_gives_up_cleanly():
    from pydantic import BaseModel

    class Out(BaseModel):
        ok: bool

    def always_bad(schema, msgs):
        raise ValueError("schema rejected")

    ScriptedChatModel.STRUCTURED = staticmethod(always_bad)
    llm._overloaded_until.clear()
    with pytest.raises(RuntimeError, match="model unavailable"):
        await structured(Out, "s", "u", ModelConfig(chat_model="a", fast_model="b"))
