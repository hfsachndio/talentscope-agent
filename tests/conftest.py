"""Test harness: real Postgres (Supabase schemas stubbed), scripted LLM, stubbed auth + storage."""
from __future__ import annotations

import os
import uuid
from pathlib import Path

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL",
                                            "postgresql://postgres@localhost:5434/talentscope_test")
os.environ["TALENTSCOPE_FAKE_LLM"] = "1"
os.environ["RUN_MIGRATIONS_ON_BOOT"] = "0"
os.environ["SUPABASE_URL"] = "http://supabase.test"
os.environ["ADMIN_EMAILS"] = "admin@talentscope.test"

import httpx  # noqa: E402
import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi import Request  # noqa: E402

from app import db  # noqa: E402
from app.auth import User, current_user  # noqa: E402
from app.main import app  # noqa: E402
from app.services import storage  # noqa: E402
from app.testing.fake_llm import ScriptedChatModel, _default_policy  # noqa: E402

ROOT = Path(__file__).resolve().parent
ADMIN = "00000000-0000-0000-0000-00000000000a"
ALICE = "00000000-0000-0000-0000-0000000000a1"
BOB = "00000000-0000-0000-0000-0000000000b0"
GUEST = "00000000-0000-0000-0000-0000000000c0"
CAROL = "00000000-0000-0000-0000-0000000000d0"
USERS = {ADMIN: ("admin@talentscope.test", False), ALICE: ("alice@example.com", False),
         BOB: ("bob@example.com", False), GUEST: (None, True),
         CAROL: ("carol@example.com", False)}


def _admin_url() -> str:
    return os.environ["DATABASE_URL"].rsplit("/", 1)[0] + "/postgres"


@pytest.fixture(scope="session", autouse=True)
async def database():
    name = os.environ["DATABASE_URL"].rsplit("/", 1)[1]
    with psycopg.connect(_admin_url(), autocommit=True) as c:
        c.execute(f"drop database if exists {name} with (force)")
        c.execute(f"create database {name}")
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as c:
        c.execute((ROOT / "supabase_stub.sql").read_text())
    from app.agent.runner import get_checkpointer
    from app.migrate import apply_pending
    assert await apply_pending() == ["0001_core", "0002_default_models", "0003_sample_key", "0004_relevant_experience", "0005_drop_cost"]
    assert await apply_pending() == []  # idempotent
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as c:  # after migrations: profile trigger fires
        for uid, (email, anon) in USERS.items():
            c.execute("insert into auth.users (id, email, is_anonymous) values (%s,%s,%s)", (uid, email, anon))
    await (await get_checkpointer()).setup()
    yield
    await db.close_pool()


async def _test_user(request: Request) -> User:
    uid = request.headers.get("x-test-user", ALICE)
    email, anon = USERS[uid]
    return User(id=uid, email=email, is_guest=anon, is_admin=uid == ADMIN)


@pytest.fixture(autouse=True)
def stubs(monkeypatch):
    app.dependency_overrides[current_user] = _test_user
    uploaded: dict[str, bytes] = {}

    async def fake_upload(path, data, content_type):
        uploaded[path] = data

    async def fake_remove(paths):
        for p in paths:
            uploaded.pop(p, None)

    monkeypatch.setattr(storage, "upload", fake_upload)
    monkeypatch.setattr(storage, "remove", fake_remove)
    yield uploaded
    ScriptedChatModel.POLICY = staticmethod(_default_policy)
    ScriptedChatModel.STRUCTURED = None
    app.dependency_overrides.clear()


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=60) as c:
        yield c


def as_user(uid: str) -> dict:
    return {"x-test-user": uid, "authorization": "Bearer test"}


def parse_sse(text: str) -> list[dict]:
    import json
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


def new_id() -> str:
    return str(uuid.uuid4())
