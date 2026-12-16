-- Protected page backups: a protected kv_state row can never be deleted, and only a super admin can un-protect it (logged).
alter table public.kv_state
  add column if not exists protected boolean not null default false,
  add column if not exists protected_reason text,
  add column if not exists protected_by text,
  add column if not exists protected_at timestamptz;

create table if not exists public.kv_protect_log (
  id bigserial primary key, at timestamptz not null default now(), key text not null, action text not null, by_email text, reason text);
alter table public.kv_protect_log enable row level security;   -- service role only
revoke all on public.kv_protect_log from anon, authenticated;
grant all on public.kv_protect_log to service_role;
grant usage, select on sequence public.kv_protect_log_id_seq to service_role;

create or replace function private.kv_state_guard() returns trigger language plpgsql set search_path = '' as $$
begin
  if tg_op = 'DELETE' then
    if old.protected then raise exception 'kv_state row % is protected and cannot be deleted', old.key using errcode = '42501'; end if;
    return old;
  end if;
  if old.protected and not new.protected and coalesce(current_setting('app.unprotect_key', true), '') <> old.key then
    raise exception 'kv_state row % is protected; only a super admin can un-protect it (public.unprotect_kv)', old.key using errcode = '42501';
  end if;
  return new;
end $$;
drop trigger if exists kv_state_guard on public.kv_state;
create trigger kv_state_guard before update or delete on public.kv_state for each row execute function private.kv_state_guard();

-- protect a row (service role: the release tools); logged
create or replace function public.protect_kv(p_key text, p_reason text, p_by text) returns boolean language plpgsql security definer set search_path = '' as $$
begin
  update public.kv_state set protected = true, protected_reason = p_reason, protected_by = p_by, protected_at = now() where key = p_key;
  if not found then return false; end if;
  insert into public.kv_protect_log (key, action, by_email, reason) values (p_key, 'protect', p_by, p_reason);
  return true;
end $$;
revoke all on function public.protect_kv(text, text, text) from public, anon, authenticated;
grant execute on function public.protect_kv(text, text, text) to service_role;

-- un-protect a row: super admins only (private.is_super_admin() reads the signed-in person), logged with who and why
create or replace function public.unprotect_kv(p_key text, p_reason text) returns boolean language plpgsql security definer set search_path = '' as $$
begin
  if not private.is_super_admin() then raise exception 'only a super admin can un-protect a backup' using errcode = '42501'; end if;
  if coalesce(btrim(p_reason), '') = '' then raise exception 'a reason is required' using errcode = '22023'; end if;
  perform set_config('app.unprotect_key', p_key, true);
  update public.kv_state set protected = false, protected_reason = null, protected_by = null, protected_at = null where key = p_key and protected;
  if not found then return false; end if;
  insert into public.kv_protect_log (key, action, by_email, reason) values (p_key, 'unprotect', private.me(), p_reason);
  return true;
end $$;
revoke all on function public.unprotect_kv(text, text) from public, anon;
grant execute on function public.unprotect_kv(text, text) to authenticated;
