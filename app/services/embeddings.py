"""Gemini embeddings (768-d, normalized) for candidate-pool search."""
from __future__ import annotations

import asyncio
import hashlib
import math

import httpx

from ..config import get_settings

BASE = "https://generativelanguage.googleapis.com/v1beta"


def _normalize(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def _fake_vector(text: str, dim: int) -> list[float]:
    """Deterministic bag-of-words hash embedding used only in tests."""
    v = [0.0] * dim
    for tok in text.lower().split():
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        v[h % dim] += 1.0
    return _normalize(v)


async def embed(texts: list[str], task: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    s = get_settings()
    if not texts:
        return []
    if s.fake_llm:
        return [_fake_vector(t, s.embed_dim) for t in texts]
    out: list[list[float]] = []
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=10)) as c:
        for i in range(0, len(texts), 64):
            batch = texts[i:i + 64]
            body = {"requests": [{"model": f"models/{s.embed_model}", "content": {"parts": [{"text": t[:8000]}]},
                                  "taskType": task, "outputDimensionality": s.embed_dim} for t in batch]}
            for attempt in range(4):
                r = await c.post(f"{BASE}/models/{s.embed_model}:batchEmbedContents",
                                 headers={"x-goog-api-key": s.gemini_api_key}, json=body)
                if r.status_code in (429, 500, 503) and attempt < 3:
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                r.raise_for_status()
                break
            out += [_normalize(e["values"]) for e in r.json()["embeddings"]]
    return out


async def embed_or_none(texts: list[str], task: str = "RETRIEVAL_DOCUMENT") -> list[list[float] | None]:
    """Embed when possible; on rate limits or outages store text only (keyword search still works)."""
    if not get_settings().ai_configured:
        return [None] * len(texts)
    try:
        return await embed(texts, task)
    except (httpx.HTTPError, KeyError, ValueError):
        return [None] * len(texts)


def to_pgvector(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"
