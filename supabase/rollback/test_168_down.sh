#!/usr/bin/env bash
# Tests 168_down.sql on a throwaway database (never on live): builds a minimal kv_state, applies migration 168, protects two rows, runs the rollback, checks the result.
# Usage (scratch Postgres 15+, never live):  createdb rb168 && PGDATABASE=rb168 supabase/rollback/test_168_down.sh   (PGHOST, PGPORT and PGUSER as usual)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; MIG="$HERE/../migrations/20261216000168_kv_state_protected_backups.sql"
q() { psql -v ON_ERROR_STOP=1 -Atq "$@"; }
q <<'SQL'
do $$ begin
  if not exists (select 1 from pg_roles where rolname='service_role') then create role service_role; end if;
  if not exists (select 1 from pg_roles where rolname='anon') then create role anon; end if;
  if not exists (select 1 from pg_roles where rolname='authenticated') then create role authenticated; end if;
end $$;
drop schema if exists private cascade; drop table if exists public.kv_protect_log, public.kv_state cascade; drop function if exists public.protect_kv(text,text,text), public.unprotect_kv(text,text);
create schema private;
create function private.is_super_admin() returns boolean language sql as $$ select true $$;   -- stand-ins for the real access functions
create function private.me() returns text language sql as $$ select 'test@example.com' $$;
create table public.kv_state (key text primary key, value jsonb not null, updated_at timestamptz not null default now());
insert into public.kv_state(key, value) values ('page_backup_a', '{"a":1}'), ('page_backup_b', '{"b":2}'), ('page_backup_c', '{"c":3}');
SQL
q -f "$MIG"
q <<'SQL'
select public.protect_kv('page_backup_a', 'keep a', 'test'); select public.protect_kv('page_backup_b', 'keep b', 'test');
do $$ begin begin delete from public.kv_state where key='page_backup_a'; raise exception 'protected row was deleted'; exception when insufficient_privilege then null; end; end $$;
SQL
q -f "$HERE/168_down.sql"
q <<'SQL'
do $$ declare n int; v jsonb; begin
  select count(*) into n from information_schema.columns where table_name='kv_state' and column_name in ('protected','protected_reason','protected_by','protected_at'); if n <> 0 then raise exception 'columns still there: %', n; end if;
  select count(*) into n from pg_trigger where tgname='kv_state_guard'; if n <> 0 then raise exception 'trigger still there'; end if;
  select count(*) into n from pg_proc where proname in ('protect_kv','unprotect_kv','kv_state_guard'); if n <> 0 then raise exception 'functions still there'; end if;
  if to_regclass('public.kv_protect_log') is not null then raise exception 'log table still there'; end if;
  select count(*) into n from public.kv_state where key like 'page_backup_%'; if n <> 3 then raise exception 'backup rows changed: %', n; end if;
  select value into v from public.kv_state where key='protected_backups_before_168_rollback'; if jsonb_array_length(v) <> 2 then raise exception 'saved marks wrong: %', v; end if;
  delete from public.kv_state where key='page_backup_a';   -- a former protected row can be deleted again
end $$;
SQL
echo "168_down OK"
