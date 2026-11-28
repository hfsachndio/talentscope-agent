"""Postgres access (Supabase). One small async pool per warm serverless instance."""
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from .config import get_settings

_pool: AsyncConnectionPool | None = None


def _conn_kwargs() -> dict[str, Any]:
    # prepare_threshold=None keeps us compatible with Supabase's transaction pooler
    return {"autocommit": True, "prepare_threshold": None, "row_factory": dict_row}


async def get_pool() -> AsyncConnectionPool:
    global _pool
    if _pool is None:
        _pool = AsyncConnectionPool(
            get_settings().database_url, min_size=0, max_size=4, kwargs=_conn_kwargs(),
            open=False, timeout=15, max_idle=20, max_lifetime=300,
        )
        await _pool.open()
    return _pool


@asynccontextmanager
async def conn() -> AsyncIterator[AsyncConnection]:
    pool = await get_pool()
    async with pool.connection() as c:
        yield c


async def fetch(sql: str, *args: Any) -> list[dict]:
    async with conn() as c:
        cur = await c.execute(sql, args or None)
        return await cur.fetchall() if cur.description else []


async def fetch_named(sql: str, params: dict[str, Any]) -> list[dict]:
    async with conn() as c:
        cur = await c.execute(sql, params)
        return await cur.fetchall() if cur.description else []


async def fetchrow(sql: str, *args: Any) -> dict | None:
    rows = await fetch(sql, *args)
    return rows[0] if rows else None


async def execute(sql: str, *args: Any) -> None:
    async with conn() as c:
        await c.execute(sql, args or None)


def jb(value: Any) -> Jsonb:
    """Wrap a Python value for a jsonb parameter."""
    return Jsonb(value, dumps=lambda v: json.dumps(v, default=str))


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
