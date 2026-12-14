-- The sync's snapshot rows carry a hash of their stored properties, so a sync can skip writing a row that has not changed (disk IO).
alter table public.dashboard_sync_snapshot add column if not exists props_md5 text;
