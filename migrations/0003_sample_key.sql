-- Multiple sample roles per user: remember which sample a job came from.
alter table public.jobs add column if not exists sample_key text;
update public.jobs set sample_key = 'legacy-ai' where is_sample and sample_key is null;
create unique index if not exists jobs_owner_sample_uidx on public.jobs (owner_id, sample_key) where sample_key is not null;
