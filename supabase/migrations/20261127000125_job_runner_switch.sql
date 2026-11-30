-- Where the scheduled Atlas jobs run: GitHub Actions (default) or a self-hosted n8n (ops/n8n). One switch, set in Atlas › Admin › Connections.
-- GitHub's and n8n's scheduled runs both read it and stand down when it points at the other; Atlas's buttons start the job where it
-- points. Anything that cannot read it treats it as 'github', so a job is never run by both.
create table if not exists public.job_runner (
  id         boolean primary key default true check (id),
  runner     text not null default 'github' check (runner in ('github', 'n8n')),
  updated_at timestamptz not null default now(),
  updated_by text
);
insert into public.job_runner (id) values (true) on conflict do nothing;
alter table public.job_runner enable row level security;   -- read and changed only through the functions below

create or replace function public.job_runner() returns text language sql stable security definer set search_path = '' as $$
  select coalesce((select runner from public.job_runner where id), 'github') $$;
create or replace function public.job_runner_info() returns jsonb language sql stable security definer set search_path = '' as $$
  select jsonb_build_object('runner', runner, 'updated_at', updated_at, 'updated_by', updated_by, 'can_change', private.is_admin())
  from public.job_runner where id and private.is_allowed() $$;
create or replace function public.set_job_runner(p_runner text) returns void language plpgsql security definer set search_path = '' as $$
begin
  if not private.is_admin() then raise exception 'admins only'; end if;
  if p_runner not in ('github', 'n8n') then raise exception 'unknown runner'; end if;
  update public.job_runner set runner = p_runner, updated_at = now(), updated_by = private.me() where id;
end $$;
revoke all on function public.job_runner(), public.job_runner_info(), public.set_job_runner(text) from public, anon;
grant execute on function public.job_runner(), public.job_runner_info(), public.set_job_runner(text) to authenticated;
grant execute on function public.job_runner() to service_role;
