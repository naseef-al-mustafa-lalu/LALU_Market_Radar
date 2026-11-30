-- ROLLBACK of Atlas v2.0.0 in Supabase: restores the commercial policies and functions saved by 20261130000127, then removes everything migrations 20261127000123-20261130000127 created, leaving the
-- database as it was at 20261127000122. Run in the Supabase SQL editor only when rolling back. It deletes the v2.0.0 data:
-- dashboard datasets, people/roles/access, the switch, and the dashboard sync snapshot and history (take a backup first).
begin;
-- 127: put back the policies and functions as they were before v2.0.0 (saved by migration 20261130000127)
do $$
declare p record; f record;
begin
  if to_regclass('private.policy_backup_v2') is not null then
    for p in select * from private.policy_backup_v2 loop
      execute format('alter policy %I on public.%I', p.policyname, p.tablename)
        || case when p.qual is not null then format(' using (%s)', p.qual) else '' end
        || case when p.with_check is not null then format(' with check (%s)', p.with_check) else '' end;
    end loop;
  end if;
  if to_regclass('private.function_backup_v2') is not null then
    for f in select * from private.function_backup_v2 loop execute f.definition; end loop;
  end if;
end $$;
drop function if exists public.am_i_commercial();
drop table if exists private.policy_backup_v2, private.function_backup_v2;
drop function if exists public.dashboard_sync_recent(text, integer), public.dashboard_sync_prune(text, bigint), public.dashboard_sync_mode(text, timestamptz);
drop table if exists public.dashboard_sync_runs, public.dashboard_sync_snapshot, public.dashboard_sync_state;
drop function if exists public.set_job_runner(text), public.job_runner_info(), public.job_runner();
drop table if exists public.job_runner;
drop function if exists public.admin_invite(text, text, text, jsonb), public.admin_set_role(text, text), public.admin_set_access(text, text, text, text),
  public.admin_list_access(), public.am_i_super_admin(), public.my_access();
drop function if exists public.dashboard_status();
drop table if exists public.dashboard_datasets;
drop function if exists private.can_read_dashboard(text), private.has_team(text, text), private.is_super_admin(), private.is_admin(), private.my_role(), private.me();
drop table if exists public.dashboards, public.user_access, public.app_people, public.teams, public.businesses;
commit;
