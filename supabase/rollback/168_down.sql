-- Rolls back 20261216000168_kv_state_protected_backups.sql: the guard trigger and its functions, the protect log table and the four protected columns on kv_state.
-- Run it in the SQL editor (or psql) as one script. Nothing is dropped from kv_state's rows: only the columns, so every backup row stays, but the "protected" marks are gone afterwards.
-- The marks are saved first, as one kv_state row 'protected_backups_before_168_rollback' (key, reason, who, when), so they can be put back by hand if 168 is applied again.
begin;
insert into public.kv_state (key, value)
  select 'protected_backups_before_168_rollback',
         coalesce(jsonb_agg(jsonb_build_object('key', key, 'reason', protected_reason, 'by', protected_by, 'at', protected_at) order by key), '[]'::jsonb)
  from public.kv_state where protected
  on conflict (key) do update set value = excluded.value, updated_at = now();
drop trigger if exists kv_state_guard on public.kv_state;
drop function if exists private.kv_state_guard();
drop function if exists public.unprotect_kv(text, text);
drop function if exists public.protect_kv(text, text, text);
drop table if exists public.kv_protect_log;
alter table public.kv_state
  drop column if exists protected_at,
  drop column if exists protected_by,
  drop column if exists protected_reason,
  drop column if exists protected;
commit;
-- After it: page_attribution.py calls protect_kv / reads kv_state.protected, so roll the code back to before PR 148 too (or the next live release stops at the protect step).
