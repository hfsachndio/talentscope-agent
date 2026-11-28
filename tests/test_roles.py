import dataclasses

import psycopg
import pytest

from app import auth, db
from app.config import get_settings
from app.routes import admin as admin_routes

from .conftest import ADMIN, ALICE, BOB, CAROL, GUEST, as_user


def _admins(monkeypatch, emails):
    s = dataclasses.replace(get_settings(), admin_emails=emails)
    monkeypatch.setattr(auth, "get_settings", lambda: s)
    monkeypatch.setattr(admin_routes, "get_settings", lambda: s)


async def test_only_admins_change_roles(client):
    body = {"role": "admin"}
    assert (await client.put(f"/v1/admin/users/{BOB}/role", json=body, headers=as_user(ALICE))).status_code == 403
    assert (await client.put(f"/v1/admin/users/{BOB}/role", json=body, headers=as_user(GUEST))).status_code == 403
    assert (await client.put(f"/v1/admin/users/{GUEST}/role", json=body, headers=as_user(ADMIN))).status_code == 404
    assert (await client.put(f"/v1/admin/users/{ADMIN}/role", json={"role": "recruiter"},
                             headers=as_user(ADMIN))).status_code == 409
    r = await client.put(f"/v1/admin/users/{CAROL}/role", json=body, headers=as_user(ADMIN))
    assert r.status_code == 200 and r.json()["changed"] is True
    r = await client.put(f"/v1/admin/users/{CAROL}/role", json={"role": "recruiter"}, headers=as_user(ADMIN))
    assert r.json()["changed"] is True
    audit = (await client.get("/v1/admin/audit", headers=as_user(ADMIN))).json()["entries"]
    assert any(e["action"] == "user.role_changed" for e in audit)


async def test_env_admin_cannot_be_demoted_by_api(client, monkeypatch):
    _admins(monkeypatch, ["bob@example.com"])
    r = await client.put(f"/v1/admin/users/{BOB}/role", json={"role": "recruiter"}, headers=as_user(ADMIN))
    assert r.status_code == 409


async def _resolve(monkeypatch, claims):
    async def fake_decode(_):
        return claims
    monkeypatch.setattr(auth, "decode_token", fake_decode)
    return await auth.current_user("Bearer x")


async def test_guests_are_never_admin(monkeypatch):
    _admins(monkeypatch, ["admin@talentscope.test"])
    u = await _resolve(monkeypatch, {"sub": ADMIN, "email": "admin@talentscope.test", "is_anonymous": False})
    assert u.is_admin and not u.is_guest
    u = await _resolve(monkeypatch, {"sub": GUEST, "email": "admin@talentscope.test", "is_anonymous": True})
    assert not u.is_admin and u.is_guest
    await db.execute("update public.profiles set role='admin' where id=%s", ALICE)
    try:
        assert (await _resolve(monkeypatch, {"sub": ALICE, "email": "alice@example.com"})).is_admin
    finally:
        await db.execute("update public.profiles set role='recruiter' where id=%s", ALICE)
    assert not (await _resolve(monkeypatch, {"sub": ALICE, "email": "alice@example.com"})).is_admin


def _as_rls_user(uid):
    import os
    c = psycopg.connect(os.environ["DATABASE_URL"])
    c.execute("set role authenticated")
    c.execute("select set_config('request.jwt.claim.sub', %s, false)", (uid,))
    return c


def test_users_cannot_promote_themselves_through_supabase():
    with _as_rls_user(ALICE) as c:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("update public.profiles set role='admin' where id=%s", (ALICE,))
    with _as_rls_user(GUEST) as c:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("update public.profiles set is_guest=false where id=%s", (GUEST,))
    with _as_rls_user(ALICE) as c:
        c.execute("update public.profiles set display_name='Alice A' where id=%s", (ALICE,))
        assert c.execute("update public.profiles set role='admin' where id=%s returning id", (BOB,)).fetchall() == []
