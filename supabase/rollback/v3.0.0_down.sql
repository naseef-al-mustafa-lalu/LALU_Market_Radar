-- ROLLBACK of Atlas v3.0.0 in Supabase (migration 20261203000138): removes the Customer Success sync's database parts and puts the
-- snapshot kinds back as they were. Run in the Supabase SQL editor only when rolling back, AFTER the site is reverted and the
-- v2.0.0 CS bundle has been republished (python tools/publish_dashboard.py cs <v2.0.0 package>/data/cs). The Sales dashboard is not touched.
begin;
delete from public.dashboard_sync_snapshot where kind in ('report_deal', 'ops_company', 'meta', 'cs_task', 'conv_deal') or dashboard in ('cs', 'cs_shadow');
alter table public.dashboard_sync_snapshot drop constraint if exists dashboard_sync_snapshot_kind_check;
alter table public.dashboard_sync_snapshot add constraint dashboard_sync_snapshot_kind_check check (kind in ('contact', 'lead', 'deal', 'company', 'service'));
delete from public.dashboard_datasets where dashboard = 'cs_shadow';
delete from public.dashboard_datasets where dashboard = 'cs' and (name like 'p\_%' or name in ('meta', 'overview', 'practices', 'conversion', 'settings'));
delete from public.dashboard_sync_runs where dashboard in ('cs', 'cs_shadow');
delete from public.dashboard_sync_state where dashboard in ('cs', 'cs_shadow');
delete from public.dashboards where id = 'cs_shadow';
drop function if exists public.cs_save_settings(jsonb);
commit;
