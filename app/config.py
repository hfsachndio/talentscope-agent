"""Runtime configuration, read once from the environment.

The Supabase <-> Vercel Marketplace integration injects POSTGRES_* and SUPABASE_* variables;
GEMINI_API_KEY is the only secret added by hand.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# libpq rejects unknown query params such as Supabase's `supa=base-pooler.x`
_LIBPQ_PARAMS = {"sslmode", "sslrootcert", "connect_timeout", "application_name", "options", "target_session_attrs"}


def clean_pg_url(url: str) -> str:
    if not url:
        return url
    parts = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(parts.query) if k in _LIBPQ_PARAMS]
    if not any(k == "sslmode" for k, _ in q) and "localhost" not in parts.netloc and "127.0.0.1" not in parts.netloc:
        q.append(("sslmode", "require"))
    return urlunsplit((parts.scheme.replace("postgresql+psycopg", "postgresql"), parts.netloc, parts.path, urlencode(q), ""))


def _csv(name: str) -> list[str]:
    return [x.strip().lower() for x in os.getenv(name, "").split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    # Supabase's transaction pooler (POSTGRES_URL, port 6543) serves many short-lived serverless
    # clients; the session pooler (NON_POOLING) caps clients at the pool size and runs out when several
    # warm instances each hold connections.
    database_url: str = field(default_factory=lambda: clean_pg_url(
        os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or os.getenv("POSTGRES_URL_NON_POOLING", "")))
    supabase_url: str = field(default_factory=lambda: (os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL", "")).rstrip("/"))
    supabase_secret_key: str = field(default_factory=lambda: os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY", ""))
    supabase_publishable_key: str = field(default_factory=lambda: os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", ""))
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", ""))
    embed_model: str = field(default_factory=lambda: os.getenv("EMBED_MODEL", "gemini-embedding-001"))
    embed_dim: int = 768
    admin_emails: list[str] = field(default_factory=lambda: _csv("ADMIN_EMAILS"))
    cors_origins: list[str] = field(default_factory=lambda: [o for o in _csv("CORS_ORIGINS")] or [
        "http://localhost:3000", "https://talentscope-web.vercel.app"])
    cors_origin_regex: str = field(default_factory=lambda: os.getenv(
        "CORS_ORIGIN_REGEX", r"https://talentscope-web(-[a-z0-9-]+)?\.vercel\.app"))
    run_migrations_on_boot: bool = field(default_factory=lambda: os.getenv("RUN_MIGRATIONS_ON_BOOT", "1") == "1")
    # tests swap in a scripted model; never set in production
    fake_llm: bool = field(default_factory=lambda: os.getenv("TALENTSCOPE_FAKE_LLM") == "1")

    @property
    def ai_configured(self) -> bool:
        return bool(self.gemini_api_key) or self.fake_llm


@lru_cache
def get_settings() -> Settings:
    return Settings()
