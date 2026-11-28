-- TalentScope core schema.
-- Every user-owned row carries owner_id and is protected by row-level security,
-- so the Next.js app can read/write with the user's own JWT and the agent server
-- (which connects as the service role) must scope every query explicitly.

create extension if not exists vector with schema extensions;
create extension if not exists pgcrypto with schema extensions;

-- ── profiles ──────────────────────────────────────────────────────────────
create table if not exists public.profiles (
  id           uuid primary key references auth.users (id) on delete cascade,
  display_name text,
  role         text not null default 'recruiter' check (role in ('recruiter', 'admin')),
  is_guest     boolean not null default false,
  created_at   timestamptz not null default now()
);

create or replace function public.handle_new_user()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, display_name, is_guest)
  values (
    new.id,
    coalesce(new.raw_user_meta_data ->> 'display_name', split_part(coalesce(new.email, ''), '@', 1)),
    coalesce(new.is_anonymous, false)
  )
  on conflict (id) do nothing;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- keep is_guest in sync when an anonymous user upgrades to email
create or replace function public.handle_user_updated()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  update public.profiles
     set is_guest = coalesce(new.is_anonymous, false),
         display_name = coalesce(profiles.display_name, split_part(coalesce(new.email, ''), '@', 1))
   where id = new.id;
  return new;
end $$;

drop trigger if exists on_auth_user_updated on auth.users;
create trigger on_auth_user_updated
  after update of is_anonymous, email on auth.users
  for each row execute function public.handle_user_updated();

-- ── jobs (a role being hired for) ─────────────────────────────────────────
create table if not exists public.jobs (
  id              uuid primary key default gen_random_uuid(),
  owner_id        uuid not null references auth.users (id) on delete cascade,
  title           text not null,
  department      text,
  location        text,
  description     text not null default '',
  status          text not null default 'active' check (status in ('draft', 'active', 'closed')),
  knockouts       jsonb not null default '{}'::jsonb,
  is_sample       boolean not null default false,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);
create index if not exists jobs_owner_idx on public.jobs (owner_id, created_at desc);

-- ── rubrics (versioned; latest version is the active one) ─────────────────
create table if not exists public.rubrics (
  id          uuid primary key default gen_random_uuid(),
  job_id      uuid not null references public.jobs (id) on delete cascade,
  owner_id    uuid not null references auth.users (id) on delete cascade,
  version     int  not null,
  criteria    jsonb not null,
  created_by  text not null default 'agent' check (created_by in ('agent', 'user')),
  run_id      uuid,
  created_at  timestamptz not null default now(),
  unique (job_id, version)
);

-- ── candidates ────────────────────────────────────────────────────────────
create table if not exists public.candidates (
  id                uuid primary key default gen_random_uuid(),
  job_id            uuid not null references public.jobs (id) on delete cascade,
  owner_id          uuid not null references auth.users (id) on delete cascade,
  display_name      text not null,
  email             text,
  file_path         text,
  file_name         text,
  raw_text          text not null default '',
  redacted_text     text not null default '',
  facts             jsonb not null default '{}'::jsonb,
  stage             text not null default 'new' check (stage in ('new', 'shortlisted', 'interview', 'rejected')),
  score             numeric(5, 2),
  recommendation    text,
  knockout_passed   boolean,
  knockout_reasons  jsonb not null default '[]'::jsonb,
  summary           text,
  screened_at       timestamptz,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);
create index if not exists candidates_job_idx on public.candidates (job_id, score desc nulls last);

create table if not exists public.candidate_chunks (
  id            bigserial primary key,
  candidate_id  uuid not null references public.candidates (id) on delete cascade,
  job_id        uuid not null references public.jobs (id) on delete cascade,
  owner_id      uuid not null references auth.users (id) on delete cascade,
  ord           int not null,
  content       text not null,
  embedding     extensions.vector(768),
  tsv           tsvector generated always as (to_tsvector('english', content)) stored
);
create index if not exists candidate_chunks_job_idx on public.candidate_chunks (job_id);
create index if not exists candidate_chunks_tsv_idx on public.candidate_chunks using gin (tsv);
create index if not exists candidate_chunks_vec_idx on public.candidate_chunks
  using hnsw (embedding extensions.vector_cosine_ops);

-- ── scorecards (one per screening of a candidate) ─────────────────────────
create table if not exists public.scorecards (
  id              uuid primary key default gen_random_uuid(),
  candidate_id    uuid not null references public.candidates (id) on delete cascade,
  job_id          uuid not null references public.jobs (id) on delete cascade,
  owner_id        uuid not null references auth.users (id) on delete cascade,
  rubric_version  int not null,
  overall         numeric(5, 2) not null,
  recommendation  text not null,
  criteria        jsonb not null,
  strengths       jsonb not null default '[]'::jsonb,
  gaps            jsonb not null default '[]'::jsonb,
  run_id          uuid,
  created_at      timestamptz not null default now()
);
create index if not exists scorecards_candidate_idx on public.scorecards (candidate_id, created_at desc);

create table if not exists public.red_flags (
  id            uuid primary key default gen_random_uuid(),
  candidate_id  uuid not null references public.candidates (id) on delete cascade,
  owner_id      uuid not null references auth.users (id) on delete cascade,
  kind          text not null,
  severity      text not null check (severity in ('low', 'medium', 'high')),
  detail        text not null,
  evidence      text,
  run_id        uuid,
  created_at    timestamptz not null default now()
);

create table if not exists public.emails (
  id            uuid primary key default gen_random_uuid(),
  candidate_id  uuid not null references public.candidates (id) on delete cascade,
  job_id        uuid not null references public.jobs (id) on delete cascade,
  owner_id      uuid not null references auth.users (id) on delete cascade,
  kind          text not null check (kind in ('invite', 'rejection', 'follow_up')),
  subject       text not null,
  body          text not null,
  status        text not null default 'pending_approval'
                check (status in ('pending_approval', 'approved', 'discarded')),
  run_id        uuid,
  approved_at   timestamptz,
  created_at    timestamptz not null default now()
);

create table if not exists public.interview_kits (
  id            uuid primary key default gen_random_uuid(),
  candidate_id  uuid not null references public.candidates (id) on delete cascade,
  owner_id      uuid not null references auth.users (id) on delete cascade,
  questions     jsonb not null,
  run_id        uuid,
  created_at    timestamptz not null default now()
);

-- ── hiring-manager long-term memory ───────────────────────────────────────
create table if not exists public.memories (
  id          uuid primary key default gen_random_uuid(),
  owner_id    uuid not null references auth.users (id) on delete cascade,
  content     text not null,
  source      text not null default 'user' check (source in ('user', 'agent')),
  created_at  timestamptz not null default now()
);

-- ── agent observability ───────────────────────────────────────────────────
create table if not exists public.agent_runs (
  id              uuid primary key default gen_random_uuid(),
  owner_id        uuid not null references auth.users (id) on delete cascade,
  job_id          uuid references public.jobs (id) on delete set null,
  thread_id       text not null,
  kind            text not null,
  status          text not null default 'running'
                  check (status in ('running', 'interrupted', 'completed', 'failed')),
  input           jsonb not null default '{}'::jsonb,
  output          jsonb,
  model           text,
  fallback_used   boolean not null default false,
  prompt_version  text,
  llm_calls       int not null default 0,
  tokens_in       int not null default 0,
  tokens_out      int not null default 0,
  cost_usd        numeric(10, 6) not null default 0,
  latency_ms      int,
  error           text,
  started_at      timestamptz not null default now(),
  finished_at     timestamptz
);
create index if not exists agent_runs_owner_idx on public.agent_runs (owner_id, started_at desc);
create index if not exists agent_runs_started_idx on public.agent_runs (started_at desc);

create table if not exists public.agent_events (
  id          bigserial primary key,
  run_id      uuid not null references public.agent_runs (id) on delete cascade,
  owner_id    uuid not null references auth.users (id) on delete cascade,
  seq         int not null,
  type        text not null,
  name        text,
  payload     jsonb not null default '{}'::jsonb,
  created_at  timestamptz not null default now()
);
create index if not exists agent_events_run_idx on public.agent_events (run_id, seq);

-- ── evals, settings, audit (global; read through the agent server) ────────
create table if not exists public.eval_runs (
  id              uuid primary key default gen_random_uuid(),
  triggered_by    uuid references auth.users (id) on delete set null,
  status          text not null default 'running' check (status in ('running', 'completed', 'failed')),
  model           text,
  prompt_version  text,
  metrics         jsonb not null default '{}'::jsonb,
  results         jsonb not null default '[]'::jsonb,
  started_at      timestamptz not null default now(),
  finished_at     timestamptz
);

create table if not exists public.app_settings (
  key         text primary key,
  value       jsonb not null,
  updated_by  uuid references auth.users (id) on delete set null,
  updated_at  timestamptz not null default now()
);

create table if not exists public.audit_log (
  id           bigserial primary key,
  actor_id     uuid references auth.users (id) on delete set null,
  action       text not null,
  target_type  text,
  target_id    text,
  details      jsonb not null default '{}'::jsonb,
  created_at   timestamptz not null default now()
);
create index if not exists audit_log_created_idx on public.audit_log (created_at desc);

insert into public.app_settings (key, value) values
  ('model', '{"chat_model": "gemini-flash-latest", "fast_model": "gemini-flash-lite-latest", "temperature": 0.2}'),
  ('prompt_version', '"v2"'),
  ('limits', '{"guest_daily_runs": 25, "user_daily_runs": 60}')
on conflict (key) do nothing;

-- ── row-level security ────────────────────────────────────────────────────
do $$
declare t text;
begin
  foreach t in array array['jobs','rubrics','candidates','candidate_chunks','scorecards',
                           'red_flags','emails','interview_kits','memories','agent_runs','agent_events']
  loop
    execute format('alter table public.%I enable row level security', t);
    execute format('drop policy if exists owner_all on public.%I', t);
    execute format(
      'create policy owner_all on public.%I for all to authenticated
         using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()))', t);
  end loop;
end $$;

alter table public.profiles enable row level security;
drop policy if exists profile_self_read on public.profiles;
create policy profile_self_read on public.profiles for select to authenticated using (id = (select auth.uid()));
drop policy if exists profile_self_update on public.profiles;
create policy profile_self_update on public.profiles for update to authenticated
  using (id = (select auth.uid())) with check (id = (select auth.uid()) and role = (select p.role from public.profiles p where p.id = (select auth.uid())));

-- global tables: no direct client access; the agent server mediates
alter table public.eval_runs   enable row level security;
alter table public.app_settings enable row level security;
alter table public.audit_log    enable row level security;

-- ── storage: private CV bucket, files under <uid>/... ─────────────────────
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('cvs', 'cvs', false, 5242880,
        array['application/pdf',
              'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
              'text/plain'])
on conflict (id) do nothing;

drop policy if exists cvs_owner_rw on storage.objects;
create policy cvs_owner_rw on storage.objects for all to authenticated
  using (bucket_id = 'cvs' and (storage.foldername(name))[1] = (select auth.uid())::text)
  with check (bucket_id = 'cvs' and (storage.foldername(name))[1] = (select auth.uid())::text);
