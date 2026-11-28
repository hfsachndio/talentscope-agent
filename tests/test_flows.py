"""End-to-end flows through the real harness, Postgres, checkpointer and SSE — with a scripted LLM."""
from __future__ import annotations

import json
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app import db
from app.agent.schemas import CandidateFacts, CriterionScore, ScreenResult
from app.samples import CSM, SAMPLE_ROLES
from app.testing.fake_llm import ScriptedChatModel, tc

from .conftest import ADMIN, ALICE, BOB, CAROL, GUEST, as_user, parse_sse

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
GOLD_RUBRIC = CSM["rubric"]
STRONG = {  # marker in the strongest CV of each sample role → a verbatim line to quote
    "net revenue retention of 118%": "Own a book of 45 mid-market accounts worth $3.2M ARR",
    "Senior Staff Nurse, Intensive Care": "Titrate noradrenaline, vasopressin and sedation infusions to protocol",
    "Group Financial Reporting Lead": "Own the month-end close for 5 entities in Pakistan and the UAE",
}



# ── scripted model behaviour ─────────────────────────────────────────────────
BUSY = {"summary": False}  # flip to make the closing summary hit a provider overload

def _tool_msgs(msgs):
    return [m for m in msgs if isinstance(m, ToolMessage)]


def _instruction(msgs) -> str:
    return next((m.content for m in msgs if isinstance(m, HumanMessage)), "")


def policy(msgs, tools):
    done = _tool_msgs(msgs)
    last_names = [m.name for m in done]
    if "task" in tools:  # orchestrator
        ins = _instruction(msgs)
        if "rubric" in ins.lower():
            if not done:
                return AIMessage("", tool_calls=[tc("write_todos", {"todos": [{"content": "Build rubric", "status": "in_progress"}]}),
                                                 tc("task", {"description": "Create rubric", "subagent_type": "rubric-builder"})])
            return AIMessage("Rubric ready.")
        if ins.startswith("Screen"):
            if "apply_knockouts" not in last_names:
                return AIMessage("", tool_calls=[tc("write_todos", {"todos": [{"content": "Knockouts", "status": "in_progress"}]}),
                                                 tc("apply_knockouts", {})])
            if "score_candidates" not in last_names:
                return AIMessage("", tool_calls=[tc("score_candidates", {})])
            if BUSY["summary"]:
                raise RuntimeError("503 UNAVAILABLE: This model is currently experiencing high demand")
            return AIMessage("Top candidate: Sara Mendes.")
        if "email" in ins.lower():
            if not done:
                return AIMessage("", tool_calls=[tc("task", {"description": ins, "subagent_type": "outreach-writer"})])
            return AIMessage("Invitation drafted.")
        if "who" in ins.lower():
            if not done:
                return AIMessage("", tool_calls=[tc("task", {"description": ins, "subagent_type": "pool-researcher"})])
            return AIMessage("Found matches: " + done[-1].content[:200])
        if "remember" in ins.lower():
            if not done:
                return AIMessage("", tool_calls=[tc("remember_preference", {"preference": "We value open-source work"})])
            return AIMessage("Noted.")
        return AIMessage("Hello from TalentScope.")
    if "save_rubric" in tools:
        if not done:
            return AIMessage("", tool_calls=[tc("get_job_context", {})])
        if "save_rubric" not in last_names:
            return AIMessage("", tool_calls=[tc("save_rubric", {"criteria": GOLD_RUBRIC})])
        return AIMessage("Saved a 7-criterion rubric.")
    if "draft_email" in tools:
        cid = _instruction(msgs).split("candidate ")[-1].strip(" .")
        if not done:
            return AIMessage("", tool_calls=[tc("get_candidate", {"candidate_id": cid})])
        if "draft_email" not in last_names:
            return AIMessage("", tool_calls=[tc("draft_email", {"candidate_id": cid, "kind": "invite",
                                                                "subject": "Next steps", "body": "Hi Sara, ..."})])
        return AIMessage("Drafted 1 invite.")
    if "search_candidate_pool" in tools:
        if not done:
            return AIMessage("", tool_calls=[tc("search_candidate_pool", {"query": "net revenue retention churn renewals"})])
        return AIMessage(done[-1].content[:300])
    return AIMessage("?")


def structured(schema, msgs):
    text = msgs[-1][1] if isinstance(msgs[-1], tuple) else msgs[-1].content
    if schema is CandidateFacts:
        return CandidateFacts(full_name="Sara Mendes", email="sara.mendes@example.com", years_experience=6,
                              skills=["customer success", "gainsight"], notice_period_weeks=4, languages=["English"])
    if schema is ScreenResult:
        rubric = json.loads(text.split("RUBRIC (JSON):\n", 1)[1].split("\n\nHIRING", 1)[0])
        quote = next((q for marker, q in STRONG.items() if marker in text), None)
        strong = quote is not None
        first_must = next(c["id"] for c in rubric if c["kind"] == "must")
        scores = [CriterionScore(criterion_id=c["id"], score=(5 if strong else 2) if c["kind"] != "red_flag" else 0,
                                 evidence=[quote] if strong and c["id"] == first_must else [], rationale="scripted")
                  for c in rubric]
        second_must = [c["id"] for c in rubric if c["kind"] == "must"][1]
        scores.append(CriterionScore(criterion_id=second_must, score=4,
                                     evidence=["Led a team of 400 engineers at NASA"], rationale="hallucinated"))
        return ScreenResult(scores=scores, strengths=["retention"], gaps=["none"], summary="The candidate ...",
                            recommendation="yes", relevant_years=5.5 if strong else 2,
                            relevant_experience="Customer success roles at SaaS companies")
    raise AssertionError(schema)


def install():
    ScriptedChatModel.POLICY = staticmethod(policy)
    ScriptedChatModel.STRUCTURED = staticmethod(structured)


async def run(client, job_id, kind, message=None, user=ALICE, thread_id=None):
    r = await client.post(f"/v1/jobs/{job_id}/runs", json={"kind": kind, "message": message, "thread_id": thread_id},
                          headers=as_user(user))
    assert r.status_code == 200, r.text
    return parse_sse(r.text)


# ── tests ────────────────────────────────────────────────────────────────────
async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200 and r.json()["database"] is True and r.json()["ai_configured"] is True


async def test_full_screening_workflow(client):
    install()
    r = await client.post("/v1/samples/load", headers=as_user(ALICE))
    assert r.status_code == 200 and r.json()["created"]
    job_id = r.json()["job_id"]
    again = await client.post("/v1/samples/load", headers=as_user(ALICE))
    assert again.json() == {"job_id": job_id, "created": False}

    # 1) rubric via sub-agent
    events = await run(client, job_id, "rubric")
    types = [e["type"] for e in events]
    assert types[0] == "run" and types[-1] == "done" and events[-1]["status"] == "completed"
    assert "todos" in types and any(e["type"] == "agent_start" and e["name"] == "rubric-builder" for e in events)
    assert any(e["type"] == "tool_end" and e["name"] == "save_rubric" and e["agent"] == "rubric-builder" for e in events)
    rub = await db.fetchrow("select version, criteria from public.rubrics where job_id=%s", job_id)
    assert rub["version"] == 1 and len(rub["criteria"]) == len(GOLD_RUBRIC)

    # 2) screening: knockouts → blind scoring → shortlist
    events = await run(client, job_id, "screen")
    assert events[-1]["status"] == "completed", events[-1]
    names = [e.get("name") for e in events if e["type"] == "tool_end"]
    assert names[:2] == ["apply_knockouts", "score_candidates"] and "move_candidate" not in names
    assert any(e["type"] == "progress" and e.get("event") == "scoring" for e in events)
    cands = await db.fetch("select display_name, score, stage, knockout_passed from public.candidates where job_id=%s "
                           "order by score desc nulls last", job_id)
    assert len(cands) == 5
    top = cands[0]
    assert top["display_name"] == "Sara Mendes" and top["stage"] == "new"  # the recruiter decides (swipe deck)
    assert {c["display_name"] for c in cands if c["knockout_passed"] is False} == {"Tom Becker"}  # 12-week notice
    assert all(c["score"] is None for c in cands if c["knockout_passed"] is False)  # failed knockouts not scored

    # evidence verification: the hallucinated NASA quote was dropped and its score reduced
    sc = await db.fetchrow("""select s.criteria from public.scorecards s join public.candidates c on c.id=s.candidate_id
                               where c.display_name='Sara Mendes'""")
    exec_comm = next(x for x in sc["criteria"] if x["criterion_id"] == "saas_cs_experience")
    assert exec_comm["evidence"] == [] and exec_comm["score"] == 2
    ret = next(x for x in sc["criteria"] if x["criterion_id"] == "retention_track_record")
    assert ret["evidence"] and ret["score"] == 5
    card = await db.fetchrow("""select s.relevant_years, s.relevant_summary from public.scorecards s
                                 join public.candidates c on c.id=s.candidate_id where c.display_name='Sara Mendes'""")
    assert float(card["relevant_years"]) == 5.5 and card["relevant_summary"]

    # usage was metered and the run is replayable
    run_row = await db.fetchrow("select * from public.agent_runs where id=%s", events[0]["run_id"])
    assert run_row["status"] == "completed" and run_row["llm_calls"] >= 3 and run_row["tokens_in"] > 0
    replay = await client.get(f"/v1/runs/{events[0]['run_id']}", headers=as_user(ALICE))
    assert replay.status_code == 200 and len(replay.json()["events"]) >= 6

    # 3) outreach with human-in-the-loop approval (edit), resumed in a separate request
    sara = await db.fetchrow("select id from public.candidates where job_id=%s and display_name='Sara Mendes'", job_id)
    events = await run(client, job_id, "chat", f"Draft an invitation email for candidate {sara['id']}")
    intr = [e for e in events if e["type"] == "interrupt"]
    assert len(intr) == 1 and events[-1]["status"] == "interrupted"
    action = intr[0]["action_requests"][0]
    assert action["name"] == "draft_email"
    assert await db.fetchrow("select count(*)::int n from public.emails") == {"n": 0}  # nothing saved before approval
    edited = {**action["args"], "body": "Hi Sara — edited by the recruiter."}
    r = await client.post(f"/v1/runs/{events[0]['run_id']}/resume", headers=as_user(ALICE),
                          json={"decisions": [{"type": "edit", "edited_action": {"name": "draft_email", "args": edited}}]})
    resumed = parse_sse(r.text)
    assert resumed[-1]["status"] == "completed", resumed
    email = await db.fetchrow("select status, body from public.emails")
    assert email["status"] == "approved" and "edited by the recruiter" in email["body"]
    r = await client.post(f"/v1/runs/{events[0]['run_id']}/resume", headers=as_user(ALICE),
                          json={"decisions": [{"type": "approve"}]})
    assert r.status_code == 409  # cannot resume twice

    # 4) ask the pool (hybrid search through a sub-agent)
    events = await run(client, job_id, "chat", "Who has the strongest retention results?")
    assert any(e["type"] == "tool_end" and e["name"] == "search_candidate_pool" for e in events), events
    hits = next(e for e in events if e["type"] == "tool_end" and e["name"] == "search_candidate_pool")["result"]
    assert "retention" in hits.lower() and "excerpt" in hits  # hybrid search returned evidence
    assert events[-1]["final"].startswith("Found matches")

    # 5) long-term memory
    await run(client, job_id, "chat", "Please remember that we value open source")
    mem = await db.fetch("select content, source from public.memories where owner_id=%s", ALICE)
    assert mem and mem[0]["source"] == "agent"


async def test_every_sample_role_loads_with_correct_knockouts(client):
    listing = (await client.get("/v1/samples")).json()["roles"]
    assert {r["key"] for r in listing} == set(SAMPLE_ROLES)
    for key, role in SAMPLE_ROLES.items():
        r = await client.post("/v1/samples/load", json={"role": key}, headers=as_user(BOB))
        assert r.status_code == 200, r.text
        rows = await db.fetch("select display_name, knockout_passed, facts from public.candidates where job_id=%s", r.json()["job_id"])
        assert len(rows) == len(role["cvs"])
        expected = {cv["facts"]["full_name"]: cv["expected"]["knockout"] for cv in role["cvs"]}
        assert {x["display_name"]: x["knockout_passed"] for x in rows} == expected
    checks = await db.fetch("select facts->'knockout_checks' k from public.candidates where owner_id=%s", BOB)
    assert all(isinstance(r["k"], list) for r in checks) and any(r["k"] for r in checks)
    hannah = await db.fetchrow("select facts from public.candidates where display_name='Hannah Schmidt' and owner_id=%s", BOB)
    assert any(f["kind"] == "inconsistent_dates" for f in hannah["facts"]["timeline_flags"])  # overlapping posts
    bad = await client.post("/v1/samples/load", json={"role": "astronaut"}, headers=as_user(BOB))
    assert bad.status_code == 404


async def test_upload_cv_parses_and_redacts(client, stubs):
    install()
    job = await db.fetchrow("insert into public.jobs (owner_id, title, knockouts) values (%s,'Upload test','{}') returning id", BOB)
    pdf = (SAMPLES / "customer-success" / "Sara_Mendes_CV.pdf").read_bytes()
    r = await client.post(f"/v1/jobs/{job['id']}/candidates", headers=as_user(BOB),
                          files={"file": ("Sara_Mendes_CV.pdf", pdf, "application/pdf")})
    assert r.status_code == 200, r.text
    row = await db.fetchrow("select redacted_text, file_path, facts from public.candidates where id=%s", r.json()["candidate"]["id"])
    assert "Sara" not in row["redacted_text"] and "sara.mendes@example.com" not in row["redacted_text"]
    assert "Gainsight" in row["redacted_text"] and row["file_path"] in stubs
    assert row["facts"]["redaction"]["name"] >= 1
    bad = await client.post(f"/v1/jobs/{job['id']}/candidates", headers=as_user(BOB),
                            files={"file": ("photo.png", b"\x89PNG....", "image/png")})
    assert bad.status_code == 415


async def test_tenant_isolation(client):
    job = await db.fetchrow("select id from public.jobs where owner_id=%s limit 1", ALICE)
    assert (await client.post(f"/v1/jobs/{job['id']}/runs", json={"kind": "chat", "message": "hi"},
                              headers=as_user(BOB))).status_code == 404
    assert (await client.post(f"/v1/jobs/{job['id']}/candidates", headers=as_user(BOB),
                              files={"file": ("a.txt", b"x" * 200, "text/plain")})).status_code == 404
    run = await db.fetchrow("select id from public.agent_runs where owner_id=%s limit 1", ALICE)
    assert (await client.get(f"/v1/runs/{run['id']}", headers=as_user(BOB))).status_code == 404


async def test_row_level_security_in_postgres():
    """The browser talks to Supabase directly, so RLS is the real boundary — verify it."""
    async with db.conn() as c:
        async with c.transaction():
            await c.execute("set local role authenticated")
            await c.execute("select set_config('request.jwt.claim.sub', %s, true)", (BOB,))
            cur = await c.execute("select count(*) as n from public.candidates where owner_id <> %s", (BOB,))
            assert (await cur.fetchone())["n"] == 0
            cur = await c.execute("select count(*) as n from public.jobs")
            assert (await cur.fetchone())["n"] >= 1  # sees own job only
            cur = await c.execute("select count(*) as n from public.app_settings")
            assert (await cur.fetchone())["n"] == 0  # global tables are server-only


async def test_daily_limit_for_guests(client):
    install()
    job = await db.fetchrow("insert into public.jobs (owner_id, title) values (%s,'g') returning id", GUEST)
    await db.execute("update public.app_settings set value = '{\"guest_daily_runs\": 1, \"user_daily_runs\": 60}' where key='limits'")
    try:
        await run(client, job["id"], "chat", "hello", user=GUEST)
        r = await client.post(f"/v1/jobs/{job['id']}/runs", json={"kind": "chat", "message": "again"}, headers=as_user(GUEST))
        assert r.status_code == 429 and "Daily limit" in r.json()["detail"]
    finally:
        await db.execute("update public.app_settings set value = '{\"guest_daily_runs\": 25, \"user_daily_runs\": 60}' where key='limits'")


async def test_admin_read_only_vs_write(client):
    install()
    r = await client.get("/v1/admin/overview", headers=as_user(BOB))
    assert r.status_code == 200 and r.json()["read_only"] is True and r.json()["totals"]["runs"] >= 1
    runs = (await client.get("/v1/admin/runs", headers=as_user(BOB))).json()["runs"]
    others = [x for x in runs if not x["mine"]]
    assert others and all(x["owner"].startswith("user-") and x["job_title"] == "(hidden)" for x in others)
    r = await client.get(f"/v1/admin/runs/{others[0]['id']}", headers=as_user(BOB))
    assert r.status_code == 200, r.text
    detail = r.json()
    assert all("result" not in e and "args" not in e for e in detail["events"])
    body = {"chat_model": "gemini-flash-lite-latest", "fast_model": "gemini-flash-latest", "temperature": 0.1,
            "prompt_version": "v2", "guest_daily_runs": 30, "user_daily_runs": 60}
    assert (await client.put("/v1/admin/settings", json=body, headers=as_user(BOB))).status_code == 403
    r = await client.put("/v1/admin/settings", json=body, headers=as_user(ADMIN))
    assert r.status_code == 200 and "temperature" in r.json()["changed"]
    audit = (await client.get("/v1/admin/audit", headers=as_user(ADMIN))).json()["entries"]
    assert any(a["action"] == "settings.updated" for a in audit)
    users = (await client.get("/v1/admin/users", headers=as_user(BOB))).json()["users"]
    assert any(u["owner"] == "bob@example.com" for u in users)
    assert not any(u["owner"] == "alice@example.com" for u in users)  # masked for non-admins


async def test_eval_suite_and_cooldown(client):
    install()
    r = await client.post("/v1/admin/evals", headers=as_user(BOB))
    assert r.status_code == 200, r.text
    m = r.json()["metrics"]
    assert m["cases"] == 15 and m["roles"] == 3 and m["knockout_accuracy"] == 1.0
    assert m["ranking_ok"] is True and m["ranking_accuracy"] == 1.0
    assert 0 < m["evidence_precision"] < 1  # the scripted hallucination was caught
    assert (await client.post("/v1/admin/evals", headers=as_user(BOB))).status_code == 429
    assert (await client.post("/v1/admin/evals", headers=as_user(ADMIN))).status_code == 200  # admins bypass


async def test_delete_job_cascades(client):
    job = await db.fetchrow("select id from public.jobs where owner_id=%s and title='Upload test'", BOB)
    assert (await client.delete(f"/v1/jobs/{job['id']}", headers=as_user(BOB))).status_code == 200
    assert await db.fetchrow("select count(*)::int n from public.candidates where job_id=%s", job["id"]) == {"n": 0}


async def test_screen_finishes_when_models_are_busy_after_scoring(client, monkeypatch):
    """Google overloaded for the closing summary: scores are saved, run ends 'completed' with a note."""
    install()
    monkeypatch.setattr("asyncio.sleep", _no_sleep)
    job_id = (await client.post("/v1/samples/load", json={"role": "senior-accountant"}, headers=as_user(CAROL))).json()["job_id"]
    await run(client, job_id, "rubric", user=CAROL)
    BUSY["summary"] = True
    try:
        events = await run(client, job_id, "screen", user=CAROL)
    finally:
        BUSY["summary"] = False
    assert events[-1]["type"] == "done" and events[-1]["status"] == "completed", events[-1]
    assert not any(e["type"] == "error" for e in events)
    row = await db.fetchrow("select count(*) n from public.candidates where job_id=%s and score is not null", job_id)
    assert row["n"] > 0


async def _no_sleep(*_a, **_k):
    return None


async def test_demo_workspace_has_a_role_at_every_step(client):
    from app.samples import SAMPLE_ROLES, all_cases
    await db.execute("delete from public.app_settings where key='demo_scorecards'")
    await db.execute("delete from public.eval_runs")
    r = await client.post("/v1/samples/demo", headers=as_user(CAROL))
    assert r.status_code == 409 and "eval" in r.json()["detail"]

    results = []
    for role, cv in all_cases():
        crit = [{"criterion_id": c["id"], "score": 4 if cv.get("strongest") else 2, "evidence": [], "rationale": "x"}
                for c in role["rubric"]]
        results.append({"role": role["key"], "case": cv["key"], "detail": {
            "criteria": crit, "strengths": ["s"], "gaps": ["g"], "summary": "The candidate ...", "llm_flags": [],
            "relevant_years": 3, "relevant_experience": "x"}})
    await db.execute("insert into public.eval_runs (status, results) values ('completed', %s)", db.jb(results))

    first = (await client.post("/v1/samples/demo", headers=as_user(CAROL))).json()
    assert set(first["jobs"]) == {"demo-teacher", "demo-accountant", "demo-csm", "demo-icu"} and first["created"] == 4
    again = (await client.post("/v1/samples/demo", headers=as_user(CAROL))).json()
    assert again["jobs"] == first["jobs"] and again["created"] == 0

    jobs = first["jobs"]
    teacher = await db.fetchrow("select count(*)::int n from public.candidates where job_id=%s", jobs["demo-teacher"])
    assert teacher["n"] == 0
    acc = await db.fetch("select score from public.candidates where job_id=%s", jobs["demo-accountant"])
    assert len(acc) == len(SAMPLE_ROLES["senior-accountant"]["cvs"]) and all(x["score"] is None for x in acc)
    csm = await db.fetch("select display_name, score, stage, knockout_passed from public.candidates where job_id=%s", jobs["demo-csm"])
    assert all((x["score"] is not None) == (x["knockout_passed"] is not False) for x in csm)
    assert all(x["stage"] == "new" for x in csm)
    icu = {x["display_name"]: x["stage"] for x in await db.fetch(
        "select display_name, stage from public.candidates where job_id=%s", jobs["demo-icu"])}
    assert icu["Grace Okonkwo"] == "shortlisted" and icu["Ahmed Raza"] == icu["Chloe Martin"] == "rejected"
    mail = await db.fetchrow("select status from public.emails where job_id=%s", jobs["demo-icu"])
    assert mail["status"] == "approved"
    rub = await db.fetchrow("select version from public.rubrics where job_id=%s", jobs["demo-csm"])
    assert rub["version"] == 1
