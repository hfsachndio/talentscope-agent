-- Swipe-deck cards show how much of a candidate's experience is relevant to the role.
alter table public.scorecards add column if not exists relevant_years numeric(4, 1);
alter table public.scorecards add column if not exists relevant_summary text;
