-- Customer Success sync (v3.0.0): the CS pages carry no data; the CS sync builds every dataset from HubSpot after the Sales sync, in the same
-- run framework (dashboard_sync_state / snapshot / runs). Re-runnable.

-- 1. Snapshot kinds for the CS sync: report deals and their companies (ops portal), CS tasks and Conversion (CS) pipeline deals (sales portal),
--    labels and HubSpot's own counts ('meta')
alter table public.dashboard_sync_snapshot drop constraint if exists dashboard_sync_snapshot_kind_check;
alter table public.dashboard_sync_snapshot add constraint dashboard_sync_snapshot_kind_check
  check (kind in ('contact', 'lead', 'deal', 'company', 'service', 'report_deal', 'ops_company', 'meta', 'cs_task', 'conv_deal'));

-- 2. Sync state for the live CS dashboard and its shadow copy (the job writes 'cs_shadow' until CS_SYNC_PUBLISH=1)
insert into public.dashboards (id, business, team, title)
  values ('cs_shadow', 'care', 'cs', 'Customer Success (shadow)') on conflict (id) do nothing;
insert into public.dashboard_sync_state (dashboard) values ('cs'), ('cs_shadow') on conflict do nothing;

-- 3. The team's settings (rates, thresholds, time-saved minutes, reasons on/off): one dataset, 'settings', of dashboard 'cs'.
--    Admins save them from Atlas › Admin › Settings › Customer Success; everyone in the CS team reads them with the dashboard; the next sync uses them.
create or replace function public.cs_save_settings(p_value jsonb) returns void language plpgsql security definer set search_path = '' as $$
declare k text;
begin
  if not private.is_admin() then raise exception 'admins only'; end if;
  if jsonb_typeof(p_value) <> 'object' then raise exception 'settings must be an object'; end if;
  foreach k in array array['on', 'a', 'b', 'cn', 'mins', 'workday', 'minShare', 'review', 'rates', 'minMonths'] loop
    if not (p_value ? k) then raise exception 'settings are missing %', k; end if;
  end loop;
  insert into public.dashboard_datasets (dashboard, name, version, payload, updated_at)
    values ('cs', 'settings', 1, p_value || jsonb_build_object('updated_by', private.me(), 'updated_at', now()), now())
    on conflict (dashboard, name) do update set payload = excluded.payload, version = public.dashboard_datasets.version + 1, updated_at = now();
end $$;
revoke all on function public.cs_save_settings(jsonb) from public, anon;
grant execute on function public.cs_save_settings(jsonb) to authenticated;
