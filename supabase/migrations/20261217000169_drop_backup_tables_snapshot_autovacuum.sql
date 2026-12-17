-- Storage clean-up (17 Dec 2026): two private backup tables nothing reads are dropped, and the sync snapshot table is vacuumed earlier.
--  * private.dashboard_datasets_backup: old page and dataset versions saved before page patches (30 Nov - 14 Dec); page backups are kv_state rows now.
--  * private.contact_candidates_backup: the one-off copy docs/contacts-cleanup.sql made before the contact clean-up.
-- Both were emptied on 17 Dec; no function, view or constraint refers to them.
drop table if exists private.dashboard_datasets_backup;
drop table if exists private.contact_candidates_backup;

-- autovacuum on dashboard_sync_snapshot starts at about 5% dead rows instead of 20%, so the table file stays close to its live size
alter table public.dashboard_sync_snapshot set (autovacuum_vacuum_scale_factor = 0.05);
