"""Versioned SQL migrations.

Files in /migrations are applied in lexical order exactly once and recorded in
public.schema_migrations. A Postgres advisory lock makes concurrent cold starts safe.
Run manually with `python -m app.migrate`; the API also applies pending migrations on boot.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
from pathlib import Path

from psycopg import AsyncConnection
from psycopg.rows import tuple_row

from .config import get_settings

log = logging.getLogger("talentscope.migrate")
MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
LOCK_KEY = 7_360_360  # arbitrary, stable


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("*.sql"))


async def status(c: AsyncConnection) -> dict:
    await c.execute("""create table if not exists public.schema_migrations (
        version text primary key, checksum text not null, applied_at timestamptz not null default now())""")
    cur = c.cursor(row_factory=tuple_row)
    await cur.execute("select version, applied_at from public.schema_migrations order by version")
    applied = {r[0]: r[1] for r in await cur.fetchall()}
    files = [p.stem for p in migration_files()]
    return {"applied": sorted(applied), "pending": [f for f in files if f not in applied],
            "latest": max(applied) if applied else None}


async def apply_pending(database_url: str | None = None) -> list[str]:
    url = database_url or get_settings().database_url
    applied_now: list[str] = []
    # One transaction with a transaction-scoped advisory lock: safe for concurrent cold starts and it
    # works through Supabase's transaction pooler (session-level locks would not).
    async with await AsyncConnection.connect(url, autocommit=True, prepare_threshold=None, connect_timeout=10) as c:
        async with c.transaction():
            await c.execute("select pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            st = await status(c)
            for path in migration_files():
                if path.stem not in st["pending"]:
                    continue
                sql = path.read_text()
                await c.execute(sql)
                await c.execute(
                    "insert into public.schema_migrations (version, checksum) values (%s, %s)",
                    (path.stem, hashlib.sha256(sql.encode()).hexdigest()[:16]))
                applied_now.append(path.stem)
                log.info("applied migration %s", path.stem)
    return applied_now


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO)
    print("applied:", asyncio.run(apply_pending()))
