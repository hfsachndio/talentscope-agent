"""Supabase Storage (private `cvs` bucket) via the REST API with the server secret key."""
from __future__ import annotations

from urllib.parse import quote

import httpx

from ..config import get_settings

BUCKET = "cvs"


def _headers(extra: dict | None = None) -> dict:
    s = get_settings()
    h = {"apikey": s.supabase_secret_key, "Authorization": f"Bearer {s.supabase_secret_key}"}
    return {**h, **(extra or {})}


async def download(path: str) -> bytes:
    s = get_settings()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{s.supabase_url}/storage/v1/object/{BUCKET}/{quote(path)}", headers=_headers())
    if r.status_code == 404:
        raise FileNotFoundError(path)
    r.raise_for_status()
    return r.content


async def upload(path: str, data: bytes, content_type: str) -> None:
    s = get_settings()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{s.supabase_url}/storage/v1/object/{BUCKET}/{quote(path)}", content=data,
                         headers=_headers({"Content-Type": content_type, "x-upsert": "true"}))
    r.raise_for_status()


async def remove(paths: list[str]) -> None:
    if not paths:
        return
    s = get_settings()
    async with httpx.AsyncClient(timeout=30) as c:
        await c.request("DELETE", f"{s.supabase_url}/storage/v1/object/{BUCKET}", json={"prefixes": paths},
                        headers=_headers({"Content-Type": "application/json"}))
