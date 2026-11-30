-- Commercial data is for the Lalu Care · Commercial team (and admins): every RLS policy and SECURITY DEFINER function in `public` that
-- let ANY allowed user in (private.is_allowed()) now requires private.has_team('care','commercial') instead, which admins also pass.
-- Built from what the database ACTUALLY has when this runs (pg_policies, pg_proc), not from the repo's history, because production holds
-- objects created outside the migrations. Each original definition is saved first (private.policy_backup_v2, private.function_backup_v2);
-- supabase/rollback/v2.0.0_down.sql puts them back.
-- Shared objects keep "any allowed user": sign-in and access checks, dashboard data (already by team), the switch, the Admin functions.
-- Existing users keep their access: migration 124 gave every allowed user Lalu Care · Commercial. Add new people on Admin › Users and teams.
create table if not exists private.policy_backup_v2 (tablename text, policyname text, cmd text, qual text, with_check text,
  saved_at timestamptz not null default now(), primary key (tablename, policyname));
create table if not exists private.function_backup_v2 (signature text primary key, definition text not null, saved_at timestamptz not null default now());

create or replace function public.am_i_commercial() returns boolean language sql stable security definer set search_path = '' as $$
  select private.has_team('care', 'commercial') $$;
revoke all on function public.am_i_commercial() from public, anon;
grant execute on function public.am_i_commercial() to authenticated;

do $$
declare
  shared_tables text[] := array['businesses', 'teams', 'dashboards', 'dashboard_datasets', 'app_people', 'user_access', 'job_runner',
    'dashboard_sync_state', 'dashboard_sync_snapshot', 'dashboard_sync_runs', 'allowed_users', 'app_flags'];
  shared_functions text[] := array['am_i_allowed', 'am_i_commercial', 'am_i_super_admin', 'my_access', 'dashboard_status', 'dashboard_sync_recent',
    'dashboard_sync_mode', 'dashboard_sync_prune', 'job_runner', 'job_runner_info', 'set_job_runner', 'admin_list_access', 'admin_set_access',
    'admin_set_role', 'admin_invite'];
  team constant text := 'private.has_team(''care''::text, ''commercial''::text)';
  p record; f record; q text; c text; d text; n_pol int := 0; n_fn int := 0;
begin
  for p in select * from pg_policies
           where schemaname = 'public' and not (tablename = any(shared_tables))
             and (coalesce(qual, '') like '%private.is_allowed()%' or coalesce(with_check, '') like '%private.is_allowed()%') loop
    insert into private.policy_backup_v2 (tablename, policyname, cmd, qual, with_check)
      values (p.tablename, p.policyname, p.cmd, p.qual, p.with_check) on conflict do nothing;
    q := replace(p.qual, 'private.is_allowed()', team); c := replace(p.with_check, 'private.is_allowed()', team);
    execute format('alter policy %I on public.%I', p.policyname, p.tablename)
      || case when q is not null then format(' using (%s)', q) else '' end
      || case when c is not null then format(' with check (%s)', c) else '' end;
    n_pol := n_pol + 1;
  end loop;
  for f in select fn.oid, fn.proname, pg_get_function_identity_arguments(fn.oid) as args from pg_proc fn join pg_namespace ns on ns.oid = fn.pronamespace
           where ns.nspname = 'public' and fn.prokind = 'f' and fn.prosecdef and fn.prosrc like '%private.is_allowed()%'
             and not (fn.proname = any(shared_functions)) loop
    d := pg_get_functiondef(f.oid);
    insert into private.function_backup_v2 (signature, definition) values (f.proname || '(' || f.args || ')', d) on conflict do nothing;
    execute replace(d, 'private.is_allowed()', team);
    n_fn := n_fn + 1;
  end loop;
  raise notice 'commercial data by team: % policies and % functions now require Lalu Care · Commercial', n_pol, n_fn;
end $$;
