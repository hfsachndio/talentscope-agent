# TalentScope: Agent server

**A LangGraph Deep Agent that turns a stack of CVs, for any job, into a shortlist a recruiter can defend.**
Blind scoring against a weighted rubric, verbatim evidence for every score, deterministic knockout
rules, red flag detection, and outreach that pauses for human approval.

[![CI](https://github.com/hfsachndio/talentscope-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/hfsachndio/talentscope-agent/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue) ![deepagents 0.7](https://img.shields.io/badge/deepagents-0.7-teal) ![FastAPI](https://img.shields.io/badge/FastAPI-0.118-009688)

| | |
|---|---|
| **Live app** | https://talentscope-web.vercel.app, click **Try it with sample CVs**, then **Full demo workspace** (no signup) |
| **API + OpenAPI docs** | https://talentscope-agent.vercel.app/docs · health: [`/health`](https://talentscope-agent.vercel.app/health) |
| **Frontend repo** | https://github.com/hfsachndio/talentscope-web |
| **Written note** | [`NOTE.md`](NOTE.md), problem, harness design, time spent, what's next |

![TalentScope](docs/media/TalentScope-overview.jpg)

**Demo video (1 min 50 s):** [talentscope-web/docs/media/TalentScope-demo.mp4](https://github.com/hfsachndio/talentscope-web/blob/main/docs/media/TalentScope-demo.mp4) · **Screenshots:** [talentscope-web README](https://github.com/hfsachndio/talentscope-web#screenshots)

---

## Why this problem

A recruiter screening 100+ CVs for one role is doing a repetitive, high stakes, easy to bias
judgement. Generic "chat with your CVs" tools make it faster but not *defensible*: they hallucinate
experience, can't explain a ranking, and quietly absorb bias from names and photos.

TalentScope does **one workflow well**: *job description → rubric → screen → shortlist → outreach*, for **any role** (the samples span customer success, ICU nursing and accounting), and is designed so
every decision has a receipt.

## Architecture

```mermaid
flowchart LR
  subgraph Browser["Next.js app (talentscope-web)"]
    UI[3-pane workspace<br/>+ live agent console]
  end
  subgraph Agent["FastAPI on Vercel (this repo)"]
    API[REST + SSE API] --> H[Deep Agent harness]
    H --> T[Custom tools]
    T --> D[(Deterministic domain logic<br/>scoring · knockouts · evidence check)]
  end
  subgraph Supabase
    PG[(Postgres + RLS<br/>pgvector · checkpoints)]
    ST[(Storage: private CVs)]
    AU[Auth: guest + email]
  end
  G[Gemini<br/>flash-lite ⇄ flash]
  UI -- "JWT · CRUD under RLS" --> PG
  UI -- "JWT · runs (SSE)" --> API
  UI --> AU
  API -- "verify JWT (JWKS)" --> AU
  H --> G
  T --> PG
  API --> ST
```

* The **browser talks to Supabase directly** for reads and simple writes (jobs, stage moves,
  rubric edits, memory). Row level security is the tenancy boundary.
* Everything that involves the model goes through **this server**: agent runs (streamed over
  Server Sent Events), CV ingestion, the eval suite and admin APIs. It verifies the user's Supabase
  JWT and scopes **every query by `owner_id`** (`app/repo.py`).

## The harness

```
┌──────────────────── orchestrator (main model) ────────────────────┐
│ write_todos · virtual files · /skills/ (read-only) · /memories/   │
│ get_job_context · apply_knockouts · score_candidates              │
│ move_candidate · compare_candidates · remember_preference · task  │
└──────┬────────────────────────┬─────────────────────────┬─────────┘
       │ task                   │ task                    │ task
 rubric-builder           outreach-writer           pool-researcher
                    (draft_email ⏸ human approval)   (hybrid search)
```

| Piece | What it is | Where |
|---|---|---|
| **Orchestrator** | `deepagents.create_deep_agent` with a versioned system prompt that encodes the screening workflow (knockouts → blind scoring → summary; the recruiter shortlists in the swipe deck) | `app/agent/harness.py`, `prompts.py` |
| **Planning** | `TodoListMiddleware`, the plan streams to the UI and updates live | harness |
| **Subagents** | 3 specialists, each with its own prompt, tools and call budget, invoked via `task` | harness |
| **Custom tools** | 10 typed tools; each receives the run context (user, job, run, model config) through LangGraph's `ToolRuntime`, so a tool can't touch another tenant's data even if the model passes a foreign id | `app/agent/tools.py` |
| **Skills** | `scoring-guide`, `competency-frameworks` (cross industry: clinical, finance, customer facing, sales, ops, engineering, education, hospitality…), `fair-hiring`, `outreach-style`, `SKILL.md` files mounted read only at `/skills/` via a `CompositeBackend` (writes denied by a `FilesystemPermission`) | `app/agent/skills/` |
| **Long term memory** | The recruiter's preferences (Supabase `memories`) are mounted as `/memories/AGENTS.md` through `MemoryMiddleware`; the agent can add to them with `remember_preference` | harness, runner |
| **Human in the loop** | `interrupt_on={"draft_email": approve/edit/reject}`; the pause surfaces from inside the subagent to the API | harness |
| **Durable state** | `AsyncPostgresSaver` checkpoints in Supabase, a run pauses on one serverless invocation and **resumes on another** | `app/agent/runner.py` |
| **Resilience** | `ModelChainFallback`: on 503 / 429 / timeout / 404 walk a chain of Gemini versions (configured main + fallback, then `gemini-2.5-flash-lite`, `gemini-2.5-flash`, `gemini-2.0-flash`, `gemini-2.0-flash-lite`), with a 90 s circuit breaker per model and a clean "models busy" message if all fail; a run whose work finished but whose closing summary hit an overload still completes · model & tool **call limits** | harness, `app/llm.py` |
| **Observability** | Every run streams typed events to the UI *and* is persisted (`agent_runs`, `agent_events`) with tokens, latency and fallback flag, and admins can open any trace in the run explorer | runner |

### The LLM judges; code decides

The model is used where judgement is needed. Anything that must be consistent, explainable or fair
is plain, unit tested Python (`app/agent/domain.py`):

* **Knockout rules** (min years, required skills, notice period, work authorisation) are applied
  identically to everyone *before* any AI judgement. Unstated facts are "unverified", never an
  automatic rejection.
* **Blind scoring**: the scorer only sees a redacted CV (`app/services/redact.py` removes name,
  contact details, links, photo mentions, DOB/age, gender markers, marital status, nationality).
  The UI shows a per candidate *fairness receipt* of what was removed.
* **Evidence verification**: every quote the model cites is checked against the CV (exact, then
  fuzzy to survive PDF line breaks). Fabricated quotes are dropped and a criterion scored ≥ 3 with no
  surviving evidence is reduced to 2. The UI shows "N unverifiable quotes rejected" live.
* **Scoring arithmetic**: weighted 0 to 100, red flag penalties, and a "missing must have caps the
  recommendation at *maybe*" rule are computed in code, not by the model.
* **Timeline red flags**: overlapping full time roles, gaps > 9 months, job hopping, computed from
  extracted dates and merged with the model's flags (keyword stuffing, inflated titles…).
* **The agent never shortlists or rejects anyone**: it scores and summarises; the recruiter decides
  in the swipe deck (or asks the agent explicitly to move someone).

## Data model (Supabase)

`migrations/0001…0007`, versioned, applied once by `app/migrate.py` inside one transaction under a
transaction scoped advisory lock (on cold start and via `python -m app.migrate`). The app connects
through Supabase's **transaction pooler** with small, short lived pools, the session pooler caps
clients at 15, which warm serverless instances can exhaust.

`profiles` · `jobs` · `rubrics` (versioned) · `candidates` · `candidate_chunks` (pgvector 768 dimension + tsvector)
· `scorecards` (incl. `relevant_years`) · `red_flags` · `emails` · `memories` · `agent_runs` · `agent_events`
· `eval_runs` · `app_settings` · `audit_log` · Storage bucket `cvs` (private, per user folders).

All user tables have an `owner_all` RLS policy (`owner_id = auth.uid()`); global tables (settings,
evals, audit) have RLS on with no client policies, so only the server can read them.

## API

| Method | Path | |
|---|---|---|
| `POST` | `/v1/jobs/{id}/runs` | Start a run (`rubric` / `screen` / `chat`), **SSE stream** |
| `POST` | `/v1/runs/{id}/resume` | Approve / edit / reject paused tool calls, **SSE stream** |
| `GET` | `/v1/runs/{id}` · `/v1/jobs/{id}/runs` | Replay a run · list runs |
| `POST` | `/v1/jobs/{id}/candidates` | Upload a CV (PDF/DOCX/TXT) → parse, extract, redact, embed |
| `POST` | `/v1/jobs/{id}/knockouts/apply` | Reapply knockout rules |
| `GET` · `POST` | `/v1/samples` · `/v1/samples/load` | List / create a fictional sample role (`customer-success`, `icu-nurse`, `senior-accountant`), instant, no model calls except embeddings |
| `POST` | `/v1/samples/demo` | Full demo workspace: four roles, one at each step (job description only, rubric with unscreened CVs, screened and ready to swipe, shortlisted with an approved invite) built from stored eval scorecards, no model calls |
| `GET` | `/v1/usage` | Runs and tokens in the last 24 h vs the user's limit |
| `GET` | `/v1/admin/overview · runs · runs/{id} · evals · settings · users · audit` | Admin (read only for reviewers, identities masked; the UI has no users page, admins are set by `ADMIN_EMAILS`) |
| `POST/PUT` | `/v1/admin/evals · settings · guests/cleanup · users/{id}/role` | Admin writes (evals: anyone, 10 minute cooldown) |

SSE event types: `run · todos · agent_start · agent_end · tool_start · tool_end · progress · token · interrupt · done · error`.

## Evaluation

`app/services/evals.py` runs the blind scorer over **15 hand labelled fictional CVs across three
very different roles** (`app/samples.py`), Customer Success Manager, ICU Registered Nurse and Senior
Accountant, each against its own gold rubric. Every role includes a strong fit, a solid but different
profile, a padded/inflated CV or inconsistent dates, and at least one knockout failure. The suite
reports **band accuracy, score in range, knockout accuracy, top pick ranking per role, evidence
precision and latency**; it's triggerable from the admin UI and stored per model/prompt version so
regressions are visible. Labels were written before running the model and are not tuned to pass.

**Latest live run** (`gemini-flash-lite`, prompt v2, scoring at temperature 0, 15 cases): band accuracy
**93%**, score in range **93%**, knockout accuracy **100%**, top pick per role **100%** (3/3), evidence
precision **100%**, p50 5.5 s per case. An earlier run scored 80% / 73%: the scorer was conservative
on *adjacent experience* (a med surg nurse applying to ICU, a support lead applying for customer
success). Three changes fixed most of it without touching the labels: explicit 0 to 5 anchors that credit
transferable work, the maybe line at 40 (= related work on every criterion), and temperature 0 for
run to run consistency. The remaining misses are weak CVs landing a few points under their range.

## Model choice & reliability

Measured on the Gemini free tier: `gemini-flash-latest` frequently returned **503** or hung until
timeout, while `gemini-flash-lite-latest` answered agent steps in **~1 to 3 s** with good tool calling.
So Flash Lite is the default main model and Flash the fallback (`migrations/0002`), both switchable
in **Admin → Model & limits** without a redeploy, with older Gemini versions behind them in the chain. Thinking level is set to *low*; the circuit breaker
means one overload wastes one failed call, not one per step.

Per user **daily run limits** (guests 25, users 60, admin configurable) protect the shared quota.

## Local development

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest pytest-asyncio ruff
export DATABASE_URL=postgresql://…  SUPABASE_URL=…  SUPABASE_SECRET_KEY=…  GEMINI_API_KEY=…
.venv/bin/python -m app.migrate
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### Tests

```bash
# needs a Postgres 16 with pgvector; Supabase-managed schemas are stubbed in tests/supabase_stub.sql
TEST_DATABASE_URL=postgresql://postgres@localhost:5432/talentscope_test .venv/bin/pytest -q
```

48 tests: domain logic, redaction, parsing of real PDF/DOCX files, the model chain and circuit breaker, and
**end to end flows through the real harness, Postgres, checkpointer and SSE with a scripted LLM**
(`app/testing/fake_llm.py`), rubric via subagent, full screening, hallucinated quote rejection,
approval → edit → resume across requests, hybrid search, memory, tenant isolation, RLS, rate limits,
admin read only masking, role management guards and the eval suite. CI runs them on every push against `pgvector/pgvector:pg16`.

## Deployment

Vercel (Python runtime, `iad1` next to the database). Supabase is provisioned through the
**Vercel Marketplace** integration, which injects `POSTGRES_*` / `SUPABASE_*` env vars. The only
hand added secrets are `GEMINI_API_KEY` and `ADMIN_EMAILS`.

## Failure modes & tradeoffs

| Risk | Mitigation / tradeoff |
|---|---|
| Model overload / timeouts | Model chain across Gemini versions + circuit breaker → friendly busy message; finished work is never thrown away; every run records `fallback_used` |
| Hallucinated experience | Quote verification + score reduction; evidence precision tracked in evals |
| Bias from identity | Redaction before scoring; fairness receipt; skills + prompt forbid proxies; knockouts are explicit rules |
| Serverless limits (300 s) | Scoring fans out in one tool call (parallel, semaphore bounded); subagents have call budgets |
| Resume reruns sibling tools | LangGraph reexecutes the whole tool node on resume, tools are idempotent/read only except `draft_email`, which only runs after approval |
| Redaction is regex based | Fast and transparent, but can miss unusual formats; next step is an NER pass |
| Free tier quota | Per user daily limits, 10 minute eval cooldown, sample pack with prelabelled facts; if embeddings are rate limited, CVs are stored without vectors and search falls back to full text |
| No paid services | Everything runs on free tiers (Vercel Hobby, Supabase free, Gemini free key); the app tracks no prices and needs no billing |

## What I'd build next

See [`NOTE.md`](NOTE.md#what-id-build-next).

---
Built by **Hafsah Zulfiqar** for the Z360 AI Solutions Engineer take home assignment.
