"""CV ingestion: file → text → structured facts → blind (redacted) copy → searchable chunks."""
from __future__ import annotations

from .. import db
from ..agent import domain, prompts
from ..agent.schemas import CandidateFacts
from ..llm import ModelConfig, structured
from . import embeddings, parsing
from .redact import redact


async def ingest_text(owner_id: str, job_id: str, text: str, *, file_name: str | None, file_path: str | None,
                      cfg: ModelConfig) -> dict:
    if len(text) < 80:
        raise parsing.UnsupportedFile(f"{file_name or 'CV'} contains almost no text (is it a scanned image?).")
    facts: CandidateFacts = await structured(CandidateFacts, prompts.EXTRACTOR, text[:14000], cfg, fast=True)
    name = facts.full_name.strip() or (file_name or "Candidate").rsplit(".", 1)[0].replace("_", " ").title()
    email = facts.email or parsing.first_email(text)
    red = redact(text, names=[name])
    facts_d = facts.model_dump()
    facts_d["redaction"] = red.removed
    facts_d["timeline_flags"] = domain.timeline_flags(facts_d.get("timeline", []))

    # Knockouts are applied immediately if the job already defines them
    job = await db.fetchrow("select knockouts from public.jobs where id = %s and owner_id = %s", job_id, owner_id)
    ko = domain.apply_knockouts((job or {}).get("knockouts") or {}, facts_d)
    facts_d["knockout_checks"] = ko.checks  # per-rule pass / fail / unverified, shown on the swipe card

    chunks = parsing.chunk(red.text)  # pool search runs over the blind text, too
    vectors = await embeddings.embed(chunks)
    async with db.conn() as c:
        async with c.transaction():
            cur = await c.execute(
                """insert into public.candidates (job_id, owner_id, display_name, email, file_path, file_name,
                       raw_text, redacted_text, facts, knockout_passed, knockout_reasons)
                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id, display_name, stage, knockout_passed""",
                (job_id, owner_id, name[:120], email, file_path, file_name, text, red.text, db.jb(facts_d),
                 ko.passed if ko.checks else None, db.jb(ko.reasons)))
            cand = await cur.fetchone()
            for i, (chunk, vec) in enumerate(zip(chunks, vectors, strict=True)):
                await c.execute(
                    """insert into public.candidate_chunks (candidate_id, job_id, owner_id, ord, content, embedding)
                       values (%s,%s,%s,%s,%s,%s::extensions.vector)""",
                    (cand["id"], job_id, owner_id, i, chunk, embeddings.to_pgvector(vec)))
    return {**cand, "redactions": red.total, "chunks": len(chunks)}
