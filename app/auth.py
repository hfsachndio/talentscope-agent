"""Verify Supabase access tokens.

Supabase signs session JWTs with an asymmetric key published at
/auth/v1/.well-known/jwks.json. We verify locally against that JWKS (cached) and fall
back to asking Supabase Auth directly if the project still uses a legacy shared secret.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import httpx
import jwt
from fastapi import Depends, Header, HTTPException

from . import db
from .config import get_settings


@dataclass(frozen=True)
class User:
    id: str
    email: str | None
    is_guest: bool
    is_admin: bool

    @property
    def can_admin_write(self) -> bool:
        return self.is_admin


_jwks: jwt.PyJWKClient | None = None
_user_cache: dict[str, tuple[float, dict]] = {}


def _jwks_client() -> jwt.PyJWKClient:
    global _jwks
    if _jwks is None:
        s = get_settings()
        _jwks = jwt.PyJWKClient(f"{s.supabase_url}/auth/v1/.well-known/jwks.json", cache_keys=True, lifespan=3600)
    return _jwks


async def _claims_via_auth_api(token: str) -> dict:
    hit = _user_cache.get(token)
    if hit and hit[0] > time.time():
        return hit[1]
    s = get_settings()
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{s.supabase_url}/auth/v1/user",
                        headers={"Authorization": f"Bearer {token}", "apikey": s.supabase_publishable_key or s.supabase_secret_key})
    if r.status_code != 200:
        raise HTTPException(401, "Invalid or expired session")
    u = r.json()
    claims = {"sub": u["id"], "email": u.get("email"), "is_anonymous": u.get("is_anonymous", False)}
    _user_cache[token] = (time.time() + 60, claims)
    return claims


async def decode_token(token: str) -> dict:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as e:
        raise HTTPException(401, "Malformed token") from e
    if header.get("alg", "").startswith(("ES", "RS")):
        try:
            key = _jwks_client().get_signing_key_from_jwt(token)
            return jwt.decode(token, key.key, algorithms=[header["alg"]], audience="authenticated")
        except jwt.ExpiredSignatureError as e:
            raise HTTPException(401, "Session expired") from e
        except jwt.PyJWTError:
            pass  # fall through to the Auth API (key rotation, unexpected audience…)
    return await _claims_via_auth_api(token)


async def current_user(authorization: str = Header(default="")) -> User:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    claims = await decode_token(authorization.split(" ", 1)[1].strip())
    uid, email = claims["sub"], (claims.get("email") or None)
    is_guest = bool(claims.get("is_anonymous"))
    s = get_settings()
    is_admin = bool(email and email.lower() in s.admin_emails and not is_guest)
    if not is_admin:
        row = await db.fetchrow("select role from public.profiles where id = %s", uid)
        is_admin = bool(row and row["role"] == "admin" and not is_guest)
    return User(id=uid, email=email, is_guest=is_guest, is_admin=is_admin)


async def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Admin only — reviewers get a read-only view")
    return user
