# TalentScope: written note

**Live:** https://talentscope-web.vercel.app (click *Try it with sample CVs*, then *Full demo workspace*, no signup)
**Repos:** [talentscope-web](https://github.com/hfsachndio/talentscope-web) (Next.js + Tailwind + shadcn) ·
[talentscope-agent](https://github.com/hfsachndio/talentscope-agent) (LangGraph Deep Agent + FastAPI) ·
Supabase for database, auth, storage and agent checkpoints.

## The problem

Screening CVs is the slowest, most repetitive and most bias prone step in hiring. A recruiter with
150 applications for one role reads each for a couple of minutes, applies an unwritten rubric
inconsistently, and can rarely explain afterwards why candidate #37 was rejected.

AI makes this faster, but a generic chatbot makes it *worse* in the ways that matter: it invents
experience, can't justify a ranking, and absorbs bias from names and photos. So I scoped TalentScope to
one workflow, **job description → rubric → screen → shortlist → outreach**: for one user, the
recruiter, and designed it so every decision comes with a receipt. It is deliberately **job agnostic**:
the same harness screens nurses, accountants and customer success managers (the three sample roles),
because the domain knowledge lives in skills and the rubric is generated from each JD.

## How the harness is designed

A `deepagents` orchestrator owns the workflow and delegates specialised work:

* **Planning & state**: the orchestrator writes a todo plan (streamed live), uses virtual files, and
  reads domain **skills** (scoring guide, competency frameworks, fair hiring rules, outreach style)
  mounted read only at `/skills/`.
* **Three subagents**: `rubric-builder`, `outreach-writer`, `pool-researcher`, each with its own
  prompt, tools and call budget.
* **Ten custom tools** that are thin wrappers over **deterministic domain code**. The principle is
  *the LLM judges, code decides*: knockout rules, weighted scoring, red flag penalties, timeline
  checks and **verification that every quoted piece of evidence actually appears in the CV** are
  plain, unit tested Python. Scoring is **blind**: the scorer only sees a redacted CV.
* **Long term memory**: recruiter preferences ("we value open source") live in Supabase and are
  mounted as `/memories/AGENTS.md`; the agent can add to them.
* **Human in the loop**: `draft_email` is gated by an interrupt. The run pauses (state checkpointed in
  Supabase Postgres), the recruiter approves/edits/rejects in the UI, and the run resumes on a
  *different* serverless invocation.
* **Reliability & observability**: a fallback chain across Gemini versions with a circuit breaker,
  call limits, per user daily quotas, finished work kept even when the closing summary hits an overload; every run's events, tokens, latency and fallbacks are persisted, and admins can open any trace.

## What it does

1. **Rubric**: generates a weighted rubric (must haves, nice to haves, red flags) from the JD;
   the recruiter can edit every line (versioned).
2. **Upload**: PDF/DOCX CVs are stored privately, parsed, facts extracted, identity redacted, and
   indexed for hybrid (pgvector + full text) search.
3. **Screen**: knockouts → blind scoring of all candidates in parallel → evidence check → red flags →
   summary, all visible step by step in a live agent console (typically under 10 s for five CVs).
4. **Decide**: a swipe deck: one card per candidate with match score, total and relevant experience,
   notice period, non negotiables, strengths, gaps and flags; swipe right to shortlist, left to reject.
   Plus a ranked table, "ask the agent" chat, approval gated outreach and a printable/CSV report.
   A first run guide walks new users through the workspace.
5. **Admin**: health dashboard (latency p50/p95, failure and fallback rates, tool reliability), run
   explorer with full traces, an **eval suite** on 15 labelled CVs across three professions, model/prompt switching without a
   redeploy, usage limits and an audit log. Reviewers get a read only view.

## How long it took

About **25 hours from receiving the brief to finishing**, across two days (28 to 29 Nov 2026), using AI pair programming as the brief encourages:

* **28 Nov 2026, 11:17 PKT**: brief received; first commit at 11:56.
* **By 29 Nov, 01:43**: the product was built, tested and deployed on both Vercel projects, including role management hardening, the README, this note, the SRS and the demo media (81 commits across the two repos). Roughly a third of the build went on the harness and domain logic, a third on the frontend, and the rest on the Supabase schema and RLS, tests, deployment and live tuning.
* **29 Nov, morning to midday**: repository settings, portfolio media and the demo recording script.

That is elapsed time, not continuous coding. Live testing changed real decisions: measuring that `gemini-flash-latest`
was returning 503s on the free tier led to the model fallback chain and to Flash Lite as the default model, which cut
agent steps from ~15 s to ~1 to 3 s, and a production outage from Supabase's 15 client session pool led to the
transaction pooler with small pools.

## Tradeoffs I'd discuss

* **Two services instead of one**: a separate agent server mirrors how teams split product and AI
  backends and keeps Python's agent ecosystem, in exchange for an extra deploy and CORS.
* **Browser → Supabase directly under RLS** for simple CRUD (fast, less code), server only for anything
  that touches the model or crosses tenants.
* **Regex redaction** is transparent and fast but not perfect; **free tier models** mean quotas and
  occasional overloads, which is why limits and fallbacks are built in from the start.

## What I'd build next

1. **ATS integrations** (Greenhouse/Lever/Workable) so candidates flow in and decisions flow back.
2. **Calibration loop**: the eval suite took band accuracy from 80% to 93% by anchoring the scale
   and crediting transferable work; next, learn from swipe decisions and interview outcomes, and show
   where the AI and the recruiter disagree.
3. **Stronger fairness tooling**: NER based redaction, adverse impact reporting on knockouts, and
   counterfactual tests in the eval suite (same CV, different name → same score).
4. **Background jobs** for 500+ CV batches (queue + progress) instead of request scoped runs.
5. **Bigger eval set** with multiple roles and inter rater agreement against human screeners,
   wired into CI as a quality gate on prompt/model changes.
6. **Sending email** through Gmail/Outlook after approval, plus interview scheduling.
