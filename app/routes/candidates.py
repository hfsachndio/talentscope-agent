"""CV upload/ingestion, knockout re-application and the sample pack."""
from __future__ import annotations

import asyncio
import re
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from .. import db, repo, samples
from ..agent import domain
from ..agent.runner import load_model_config
from ..auth import User, current_user
from ..config import get_settings
from ..services import embeddings, parsing, storage
from ..services.ingest import ingest_text
from ..services.redact import redact

router = APIRouter(prefix="/v1", tags=["candidates"])
MAX_BYTES = 4 * 1024 * 1024


def _safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:100] or "cv"


@router.post("/jobs/{job_id}/candidates")
async def upload_candidate(job_id: str, file: UploadFile = File(...), user: User = Depends(current_user)):
    """Upload one CV (PDF/DOCX/TXT ≤ 4 MB). Stored privately, parsed, redacted and indexed."""
    if not get_settings().ai_configured:
        raise HTTPException(503, "AI is not configured on the server.")
    await repo.get_job(user.id, job_id)
    count = await db.fetchrow("select count(*)::int n from public.candidates where job_id=%s", job_id)
    if count["n"] >= 60:
        raise HTTPException(400, "This demo caps a role at 60 candidates.")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "CV is larger than 4 MB.")
    try:
        kind = parsing.detect_kind(file.filename or "cv", file.content_type)
        text = parsing.extract_text(data, kind)
    except parsing.UnsupportedFile as e:
        raise HTTPException(415, str(e)) from e
    except Exception as e:  # noqa: BLE001 — corrupt files
        raise HTTPException(422, f"Could not read {file.filename}: the file looks corrupt or encrypted.") from e
    path = f"{user.id}/{job_id}/{uuid.uuid4().hex[:8]}-{_safe_name(file.filename or 'cv')}"
    cfg = await load_model_config()
    try:
        await storage.upload(path, data, file.content_type or "application/octet-stream")
        cand = await ingest_text(user.id, job_id, text, file_name=file.filename, file_path=path, cfg=cfg)
    except parsing.UnsupportedFile as e:
        raise HTTPException(422, str(e)) from e
    await repo.audit(user.id, "candidate.uploaded", "candidate", str(cand["id"]), {"file": file.filename})
    return {"candidate": cand}


@router.post("/jobs/{job_id}/knockouts/apply")
async def reapply_knockouts(job_id: str, user: User = Depends(current_user)):
    job = await repo.get_job(user.id, job_id)
    cands = await repo.list_candidates(user.id, job_id)
    out = []
    for c in cands:
        res = domain.apply_knockouts(job["knockouts"] or {}, c["facts"] or {})
        passed = res.passed if res.checks else None
        await db.execute("update public.candidates set knockout_passed=%s, knockout_reasons=%s where id=%s and owner_id=%s",
                         passed, db.jb(res.reasons), c["id"], user.id)
        out.append({"id": c["id"], "passed": passed, "checks": res.checks})
    return {"results": out}


@router.post("/samples/load")
async def load_sample(user: User = Depends(current_user)):
    """Create the sample role with six fictional CVs (facts pre-labelled, so this is instant)."""
    existing = await db.fetchrow("select id from public.jobs where owner_id=%s and is_sample", user.id)
    if existing:
        return {"job_id": existing["id"], "created": False}
    j = samples.SAMPLE_JOB
    job = await db.fetchrow(
        """insert into public.jobs (owner_id, title, department, location, description, knockouts, is_sample)
           values (%s,%s,%s,%s,%s,%s,true) returning id""",
        user.id, j["title"], j["department"], j["location"], j["description"], db.jb(j["knockouts"]))
    job_id = str(job["id"])
    texts = [cv["text"] for cv in samples.SAMPLE_CVS]
    reds = [redact(t, names=[cv["facts"]["full_name"]]) for t, cv in zip(texts, samples.SAMPLE_CVS, strict=True)]
    chunk_lists = [parsing.chunk(r.text) for r in reds]
    flat = [c for cl in chunk_lists for c in cl]
    vectors = await embeddings.embed(flat) if get_settings().ai_configured else [None] * len(flat)
    vi = 0
    async with db.conn() as c:
        async with c.transaction():
            for cv, red, chunks in zip(samples.SAMPLE_CVS, reds, chunk_lists, strict=True):
                facts = {**cv["facts"], "redaction": red.removed,
                         "timeline_flags": domain.timeline_flags(cv["facts"]["timeline"])}
                ko = domain.apply_knockouts(j["knockouts"], facts)
                cur = await c.execute(
                    """insert into public.candidates (job_id, owner_id, display_name, email, file_name, raw_text,
                           redacted_text, facts, knockout_passed, knockout_reasons)
                       values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id""",
                    (job_id, user.id, cv["facts"]["full_name"], cv["facts"]["email"], cv["file_name"], cv["text"],
                     red.text, db.jb(facts), ko.passed, db.jb(ko.reasons)))
                cid = (await cur.fetchone())["id"]
                for i, ch in enumerate(chunks):
                    vec = vectors[vi]
                    vi += 1
                    await c.execute(
                        """insert into public.candidate_chunks (candidate_id, job_id, owner_id, ord, content, embedding)
                           values (%s,%s,%s,%s,%s,%s::extensions.vector)""",
                        (cid, job_id, user.id, i, ch, embeddings.to_pgvector(vec) if vec else None))
    await repo.audit(user.id, "sample.loaded", "job", job_id)
    return {"job_id": job_id, "created": True}


@router.delete("/jobs/{job_id}")
async def delete_job(job_id: str, user: User = Depends(current_user)):
    await repo.get_job(user.id, job_id)
    files = await db.fetch("select file_path from public.candidates where job_id=%s and owner_id=%s and file_path is not null",
                           job_id, user.id)
    await asyncio.gather(storage.remove([f["file_path"] for f in files]), return_exceptions=True)
    await db.execute("delete from public.jobs where id=%s and owner_id=%s", job_id, user.id)
    await repo.audit(user.id, "job.deleted", "job", job_id)
    return {"ok": True}
