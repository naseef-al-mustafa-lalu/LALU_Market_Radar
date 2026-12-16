# Customer Success stage 1 release (3.4.0): steps, backup, restore and rollback

No business data in this file: only commands. Replace `<design folder>` and `<timestamp>` yourself.

**Backups, plainly.** The project is on the free plan: Supabase keeps **no daily backup**. Without `pg_dump` there is no off-site copy of the database. That is accepted for this
release because it changes nothing outside the `cs` datasets (no migration, table, function, policy or grant; the Sales sync code is untouched). The copies below live **inside** the
same database, so they protect against a bad release, not against losing the database.

## The release list
0. Pre-flight: `git fetch && git checkout cs-fb-1-practices && git pull`, then `python3 scripts/release/preflight_cs_release.py <design folder>` until it says READY (it prints the exact Mac fix for anything missing).
1. Screenshots: `python3 scripts/release/shadow_screenshots.py <design folder> ~/Desktop/cs_shadow_shots`; send the PNGs to Claude; review them before anything else.
2. Pause the automatic sync (Atlas > Admin > Dashboards and syncs, or the SQL below). Confirm in GitHub > Actions that no Dashboard sync is queued or running.
3. Dataset backup (SQL below), then the check query. It must say `ok = true`.
4. Full backup: `scripts/release/backup_live.sh 3.4.0` (it switches to `main`; tags and branches `backup/pre-v3.4.0` last). Skip it only if you have decided to rely on the kv_state backup alone.
5. Say "go": Claude squash-merges.
6. `git checkout main && git pull`, run the pre-flight again; check the repository variable `CS_SYNC_PUBLISH` is `1`.
7. GitHub > Actions > Dashboard sync on `main` with `only=cs`; wait for status ok (about 40 minutes).
8. `python3 scripts/release/publish_cs_bundle.py <design folder>`; type `publish`; it must end with "matches the build" (it backs up the live `_dc` row first).
9. Check in Atlas: the "Net" headers on All practices, the "Merged/Closed (historic)" label, B81048 at 37,346 for 2026 on both pages. Optionally rerun the screenshots with `--dashboard cs`.
10. Resume the sync (SQL below or Atlas). A missed slot in the last 5 hours starts one catch-up sync: expected.
11. Close the terminal window so the keys are gone.
12. Tell Claude you have signed off: it deletes the private rows (`cs_stage_compare`, `cs_task_routes`, `cs_probe_company`, `cs_probe_merged_closed`, `cs_probe_tasks`) and clears `cs_shadow`.
13. A week later: the delete query below.

## Pause and resume the sync (Supabase SQL editor)
```sql
-- pause
update public.app_flags set value = jsonb_set(value,'{enabled}','false'::jsonb) where key='dashboard_sync_schedule';
select value->>'enabled' from public.app_flags where key='dashboard_sync_schedule';   -- false
-- resume (after step 9)
update public.app_flags set value = jsonb_set(value,'{enabled}','true'::jsonb) where key='dashboard_sync_schedule';
select value->>'enabled' from public.app_flags where key='dashboard_sync_schedule';   -- true
```
The schedule before the release: `{"enabled": true, "days": [1,2,3,4,5], "hours": [8,13,17]}` (UK time). Pausing stops the Sales sync too.

## Step 3: dataset backup (all `cs` datasets except the bundle `_dc`, plus the cs row of dashboard_sync_state)
```sql
insert into public.kv_state(key, value)
select 'cs_backup_'||to_char(now() at time zone 'utc','YYYYMMDD"T"HH24MISS"Z"')||'_datasets',
  jsonb_build_object('dashboard','cs',
    'datasets', (select jsonb_object_agg(name, jsonb_build_object('version', version, 'payload', payload)) from public.dashboard_datasets where dashboard='cs' and name<>'_dc'),
    'sync_state', (select to_jsonb(s) from public.dashboard_sync_state s where s.dashboard='cs'))
returning key, pg_size_pretty(length(value::text)::bigint) as size;
```
Check straight after (the sync is paused, so nothing changes between the two statements; `ok` must be `true`):
```sql
select k.key,
 (select count(*) from jsonb_object_keys(k.value->'datasets')) as backup_rows,
 (select count(*) from public.dashboard_datasets where dashboard = 'cs' and name <> '_dc') as live_rows,
 (select md5(string_agg(e.key||':'||md5((e.value->'payload')::text), ',' order by e.key)) from jsonb_each(k.value->'datasets') e) as backup_checksum,
 (select md5(string_agg(d.name||':'||md5(d.payload::text), ',' order by d.name)) from public.dashboard_datasets d where d.dashboard = 'cs' and d.name <> '_dc') as live_checksum,
 (select (nullif(k.value->'sync_state'->>'last_cut','')::timestamptz is not distinct from s.last_cut) and (nullif(k.value->'sync_state'->>'last_full_at','')::timestamptz is not distinct from s.last_full_at)
    from public.dashboard_sync_state s where s.dashboard = 'cs') as sync_state_same,
 k.value->>'dashboard' = 'cs' and (select count(*) from jsonb_object_keys(k.value->'datasets')) = (select count(*) from public.dashboard_datasets where dashboard = 'cs' and name <> '_dc') as counts_equal
from public.kv_state k where k.key like 'cs\_backup\_%\_datasets' order by k.key desc limit 1;
```
`ok` = `backup_rows = live_rows` and `backup_checksum = live_checksum` and `sync_state_same`. The backup rows are deliberately **not** protected (Atlas's backup pruning only touches `page_backup_*` rows).

## Restore the datasets (writes back every backed-up dataset, deletes `cs` datasets not in the backup such as p_P22 and p_P48, brings back deleted p_* rows, restores last_cut and last_full_at)
Replace `<key>` with the backup's key (from the backup statement's output). It is one transaction: if anything fails, nothing changes. Restored rows get their current version + 1, so open dashboards refresh.
The bundle `_dc` is not touched here (see the rollback). To test it, change both `'cs'` values to `'cs_shadow'` and use a backup taken from `cs_shadow` (this was done on 17 Dec 2026: 3 deleted rows restored, 1 added row removed, 1 changed row restored, checksum equal).
```sql
do $$
declare d text := 'cs'; k text := '<key>'; b jsonb;
begin
  select value into b from public.kv_state where key = k;
  if b is null then raise exception 'no backup row %', k; end if;
  if b->>'dashboard' <> d then raise exception 'this backup is for %, not %', b->>'dashboard', d; end if;
  insert into public.dashboard_datasets(dashboard, name, version, payload, updated_at)
  select d, e.key, coalesce((select x.version from public.dashboard_datasets x where x.dashboard = d and x.name = e.key), (e.value->>'version')::int) + 1, e.value->'payload', now()
  from jsonb_each(b->'datasets') e
  on conflict (dashboard, name) do update set payload = excluded.payload, version = excluded.version, updated_at = excluded.updated_at;
  delete from public.dashboard_datasets x where x.dashboard = d and x.name <> '_dc' and not (b->'datasets' ? x.name);
  update public.dashboard_sync_state s set last_cut = nullif(b->'sync_state'->>'last_cut','')::timestamptz, last_full_at = nullif(b->'sync_state'->>'last_full_at','')::timestamptz, updated_at = now() where s.dashboard = d;
end $$;
```
Then run the check query again with the key of that backup (`k.key = '<key>'` instead of the `like ... limit 1`): `backup_rows = live_rows` and the checksums must be equal.

## One-page rollback (in this order; keep the sync paused throughout)
1. **Pause the sync** (SQL above). Nothing may rebuild the datasets while you roll back.
2. **Code.** `main` before the release is the branch `backup/pre-v3.4.0` (and the tag `pre-v3.4.0-<stamp>`). Ask Claude to open a revert PR of the squash-merge (never push to `main` directly), and merge it.
3. **Bundle.** Put the old `_dc` back from the script's backup row (`cs_backup_<stamp>_dc`):
   ```sql
   update public.dashboard_datasets
   set payload = (select value->'payload' from public.kv_state where key = 'cs_backup_<stamp>_dc'), version = version + 1, updated_at = now()
   where dashboard = 'cs' and name = '_dc';
   ```
4. **Datasets.** Run the restore query above with the key from step 3 of the release list, then its check.
5. Open Atlas > Customer Success and look at it. Only when the code revert is merged, resume the sync (a sync on the reverted code rebuilds the datasets the old way from the snapshot; the extra snapshot fields from 3.4.0 are ignored).
The `cs` snapshot (`dashboard_sync_snapshot`) is not backed up: 3.4.0 only adds fields and Merged/Closed companies to it, and a full sync rebuilds it from HubSpot.

## A week after sign-off: delete the backup rows
The dataset backups (not protected):
```sql
delete from public.kv_state where key like 'cs\_backup\_%\_datasets' and not protected returning key;
```
The bundle backup `cs_backup_<stamp>_dc` is protected by the publish script, so it cannot be deleted by accident (it is about 0.5 MB and can stay). To remove it, a super admin signed in to Atlas calls `public.unprotect_kv('cs_backup_<stamp>_dc', 'release 3.4.0 signed off')` and then:
```sql
delete from public.kv_state where key = 'cs_backup_<stamp>_dc' and not protected returning key;
```
