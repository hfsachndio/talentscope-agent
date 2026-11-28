-- Browser sessions may edit their own profile but never its role or guest flag. The old policy
-- compared against a subquery on profiles itself, which Postgres rejects as recursive.
drop policy if exists profile_self_update on public.profiles;
create policy profile_self_update on public.profiles for update to authenticated
  using (id = (select auth.uid())) with check (id = (select auth.uid()));

create or replace function public.protect_profile_columns() returns trigger language plpgsql as $$
begin
  if current_user in ('authenticated', 'anon')
     and (new.role is distinct from old.role or new.is_guest is distinct from old.is_guest) then
    raise exception 'role and guest status can only be changed by an admin' using errcode = '42501';
  end if;
  return new;
end $$;

drop trigger if exists protect_profile_columns on public.profiles;
create trigger protect_profile_columns before update on public.profiles
  for each row execute function public.protect_profile_columns();
