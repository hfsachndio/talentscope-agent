"""Sample roles and the ready made demo workspace (no model calls: scorecards come from a stored eval)."""
from __future__ import annotations

from .. import db, repo, samples
from ..agent import domain
from ..config import get_settings
from . import embeddings, parsing
from .redact import redact


class DemoUnavailable(RuntimeError):
    pass


async def create_sample_job(owner_id: str, role_key: str, sample_key: str) -> tuple[str, dict[str, str]]:
    """Insert a sample role and its CVs; returns the job id and candidate ids by CV key."""
    role = samples.SAMPLE_ROLES[role_key]
    j = role["job"]
    job = await db.fetchrow(
        """insert into public.jobs (owner_id, title, department, location, description, knockouts, is_sample, sample_key)
           values (%s,%s,%s,%s,%s,%s,true,%s) returning id""",
        owner_id, j["title"], j["department"], j["location"], j["description"], db.jb(j["knockouts"]), sample_key)
    job_id = str(job["id"])
    cvs = role["cvs"]
    reds = [redact(cv["text"], names=[cv["facts"]["full_name"]]) for cv in cvs]
    chunk_lists = [parsing.chunk(r.text) for r in reds]
    flat = [c for cl in chunk_lists for c in cl]
    vectors = await embeddings.embed(flat) if get_settings().ai_configured else [None] * len(flat)
    ids: dict[str, str] = {}
    vi = 0
    async with db.conn() as c:
        async with c.transaction():
            for cv, red, chunks in zip(cvs, reds, chunk_lists, strict=True):
                facts = {**cv["facts"], "redaction": red.removed,
                         "timeline_flags": domain.timeline_flags(cv["facts"]["timeline"])}
                ko = domain.apply_knockouts(j["knockouts"], facts)
                facts["knockout_checks"] = ko.checks
                cur = await c.execute(
                    """insert into public.candidates (job_id, owner_id, display_name, email, file_name, raw_text,
                           redacted_text, facts, knockout_passed, knockout_reasons)
                       values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id""",
                    (job_id, owner_id, cv["facts"]["full_name"], cv["facts"]["email"], cv["file_name"], cv["text"],
                     red.text, db.jb(facts), ko.passed if ko.checks else None, db.jb(ko.reasons)))
                cid = str((await cur.fetchone())["id"])
                ids[cv["key"]] = cid
                for i, ch in enumerate(chunks):
                    vec = vectors[vi]
                    vi += 1
                    await c.execute(
                        """insert into public.candidate_chunks (candidate_id, job_id, owner_id, ord, content, embedding)
                           values (%s,%s,%s,%s,%s,%s::extensions.vector)""",
                        (cid, job_id, owner_id, i, ch, embeddings.to_pgvector(vec) if vec else None))
    return job_id, ids


TEACHER_JOB = {
    "title": "Primary School Teacher (Year 3)", "department": "Teaching", "location": "Leeds, UK",
    "knockouts": {"min_years": 2},
    "description": (
        "Oakridge Primary (fictional) is hiring a Year 3 class teacher. Plan and deliver engaging lessons across the "
        "national curriculum, teach systematic synthetic phonics, assess pupil progress and adapt teaching for pupils "
        "with special educational needs (SEND), keep children safe in line with safeguarding policy, and build strong "
        "relationships with parents. Requirements: qualified teacher status (QTS), 2+ years of primary classroom "
        "experience, strong behaviour management. Nice to have: leading a subject such as maths or reading."),
}

PREFERENCES = [
    "We value candidates who have mentored or trained others.",
    "Career changers are welcome if the core skills are evidenced.",
]

INVITE = {
    "subject": "Next steps for the ICU Registered Nurse role at St. Agnes General Hospital",
    "body": ("Hi Grace,\n\nThank you for applying for the Registered Nurse role in our Intensive Care Unit. Your four "
             "years in a 20 bed adult ICU, your work with ventilated and proned patients, and your experience "
             "precepting newly qualified nurses really stood out to us.\n\nWe would love to invite you to a 45 minute "
             "conversation with our ICU nurse manager and a senior charge nurse. Could you share a few times that work "
             "for you next week?\n\nBest wishes,\nThe St. Agnes recruitment team"),
}


async def scorecards() -> dict[tuple[str, str], dict]:
    """Stored scorecards for every sample CV, keyed by (role, cv). Snapshotted once from a complete eval run."""
    saved = await repo.get_setting("demo_scorecards")
    if not saved:
        rows = await db.fetch(
            "select results from public.eval_runs where status = 'completed' order by started_at desc limit 20")
        total = len(samples.all_cases())
        for r in rows:
            detailed = [x for x in (r["results"] or []) if x.get("detail") and "error" not in x]
            if len(detailed) == total:
                saved = [{"role": x["role"], "case": x["case"], **x["detail"]} for x in detailed]
                await db.execute(
                    """insert into public.app_settings (key, value) values ('demo_scorecards', %s)
                       on conflict (key) do update set value = excluded.value, updated_at = now()""", db.jb(saved))
                break
    if not saved:
        raise DemoUnavailable("Demo data is not ready yet: run the eval suite once in Admin, then try again.")
    return {(x["role"], x["case"]): x for x in saved}


async def _apply_scores(owner_id: str, job_id: str, role_key: str, ids: dict[str, str], cards: dict) -> None:
    role = samples.SAMPLE_ROLES[role_key]
    criteria = role["rubric"]
    async with db.conn() as c:
        async with c.transaction():
            for cv in role["cvs"]:
                if cv["expected"]["knockout"] is False:
                    continue  # knocked out candidates are never scored
                card = cards[(role_key, cv["key"])]
                overall, band, _ = domain.overall_score(criteria, {s["criterion_id"]: s["score"] for s in card["criteria"]})
                cid = ids[cv["key"]]
                await c.execute(
                    """insert into public.scorecards (candidate_id, job_id, owner_id, rubric_version, overall,
                           recommendation, criteria, strengths, gaps, relevant_years, relevant_summary)
                       values (%s,%s,%s,1,%s,%s,%s,%s,%s,%s,%s)""",
                    (cid, job_id, owner_id, overall, band, db.jb(card["criteria"]), db.jb(card["strengths"]),
                     db.jb(card["gaps"]), card.get("relevant_years"), card.get("relevant_experience") or None))
                flags = (card.get("llm_flags") or []) + domain.timeline_flags(cv["facts"]["timeline"])
                for f in flags:
                    await c.execute(
                        """insert into public.red_flags (candidate_id, owner_id, kind, severity, detail, evidence)
                           values (%s,%s,%s,%s,%s,%s)""",
                        (cid, owner_id, f["kind"], f["severity"], f["detail"][:600], (f.get("evidence") or "")[:600]))
                await c.execute(
                    """update public.candidates set score=%s, recommendation=%s, summary=%s, screened_at=now()
                        where id=%s and owner_id=%s""", (overall, band, card.get("summary"), cid, owner_id))


async def seed(owner_id: str) -> dict:
    """Create (once per user) a role at every step of the workflow and return their ids."""
    cards = await scorecards()
    existing = {r["sample_key"]: str(r["id"]) for r in await db.fetch(
        "select id, sample_key from public.jobs where owner_id=%s and sample_key like 'demo-%%'", owner_id)}
    jobs = dict(existing)

    if "demo-teacher" not in jobs:
        t = TEACHER_JOB
        row = await db.fetchrow(
            """insert into public.jobs (owner_id, title, department, location, description, knockouts, is_sample, sample_key)
               values (%s,%s,%s,%s,%s,%s,true,'demo-teacher') returning id""",
            owner_id, t["title"], t["department"], t["location"], t["description"], db.jb(t["knockouts"]))
        jobs["demo-teacher"] = str(row["id"])

    async def staged(sample_key: str, role_key: str, *, score: bool) -> tuple[str, dict[str, str]]:
        job_id, ids = await create_sample_job(owner_id, role_key, sample_key)
        await repo.save_rubric(owner_id, job_id, samples.SAMPLE_ROLES[role_key]["rubric"], "agent", None)
        if score:
            await _apply_scores(owner_id, job_id, role_key, ids, cards)
        return job_id, ids

    if "demo-accountant" not in jobs:
        jobs["demo-accountant"], _ = await staged("demo-accountant", "senior-accountant", score=False)
    if "demo-csm" not in jobs:
        jobs["demo-csm"], _ = await staged("demo-csm", "customer-success", score=True)
    if "demo-icu" not in jobs:
        job_id, ids = await staged("demo-icu", "icu-nurse", score=True)
        jobs["demo-icu"] = job_id
        for key, stage in (("grace", "shortlisted"), ("ahmed", "rejected"), ("chloe", "rejected")):
            await repo.move_candidate(owner_id, ids[key], stage)
        await db.execute(
            """insert into public.emails (candidate_id, job_id, owner_id, kind, subject, body, status, approved_at)
               values (%s,%s,%s,'invite',%s,%s,'approved',now())""",
            ids["grace"], job_id, owner_id, INVITE["subject"], INVITE["body"])

    have = await db.fetchrow("select count(*)::int n from public.memories where owner_id=%s", owner_id)
    if not have["n"]:
        for p in PREFERENCES:
            await repo.add_memory(owner_id, p, "user")

    return {"jobs": jobs, "open": jobs["demo-csm"], "created": len(jobs) - len(existing)}
