-- People, roles and access by business and team (Lalu Care / Lalu Hub × Commercial / Customer Success).
-- Sign-in is unchanged (Supabase account + allowed_users). On top of it:
--   role (per person):    super_admin  everything, and the only role that sets roles and permissions or invites people
--                         admin        every business, team and Admin page; the Users page is read-only
--                         user         only the business-and-team entries they are given
--   access (per business and team, for users): member, or lead (leads see their team's Data and Settings read-only)
-- Every existing allowed user starts as a user with Lalu Care · Commercial member, so nothing changes for the commercial team.

create table if not exists public.businesses (id text primary key, name text not null, sort int not null default 0);
create table if not exists public.teams      (id text primary key, name text not null, sort int not null default 0);
insert into public.businesses values ('care', 'Lalu Care', 1), ('hub', 'Lalu Hub', 2) on conflict (id) do nothing;
insert into public.teams values ('commercial', 'Commercial', 1), ('cs', 'Customer Success', 2) on conflict (id) do nothing;

create table if not exists public.app_people (
  email      text primary key check (email = lower(email)),
  name       text,
  role       text not null default 'user' check (role in ('super_admin', 'admin', 'user')),
  invited_at timestamptz,
  invited_by text
);
create table if not exists public.user_access (
  email    text not null check (email = lower(email)),
  business text not null references public.businesses (id),
  team     text not null references public.teams (id),
  role     text not null default 'member' check (role in ('member', 'lead')),
  primary key (email, business, team)
);
create table if not exists public.dashboards (
  id text primary key, business text not null references public.businesses (id), team text not null references public.teams (id), title text not null
);
insert into public.dashboards values ('sales', 'care', 'commercial', 'Sales performance'), ('cs', 'care', 'cs', 'Customer Success') on conflict (id) do nothing;

insert into public.app_people (email) select email from public.allowed_users on conflict do nothing;
insert into public.user_access (email, business, team) select email, 'care', 'commercial' from public.allowed_users on conflict do nothing;
insert into public.app_people (email, name, role) values ('naseef.al-mustafa@lalu.co.uk', 'Naseef Al-Mustafa', 'super_admin')
  on conflict (email) do update set role = 'super_admin', name = coalesce(public.app_people.name, excluded.name);

alter table public.businesses enable row level security; alter table public.teams enable row level security;
alter table public.app_people enable row level security; alter table public.user_access enable row level security;
alter table public.dashboards enable row level security;
drop policy if exists read_businesses on public.businesses;
create policy read_businesses on public.businesses for select to authenticated using ((select private.is_allowed()));
drop policy if exists read_teams on public.teams;
create policy read_teams on public.teams for select to authenticated using ((select private.is_allowed()));
drop policy if exists read_dashboards on public.dashboards;
create policy read_dashboards on public.dashboards for select to authenticated using ((select private.is_allowed()));
-- app_people and user_access: no policies; read and written only through the functions below

create or replace function private.me() returns text language sql stable as $$ select lower(coalesce(auth.jwt() ->> 'email', '')) $$;
create or replace function private.my_role() returns text language sql stable security definer set search_path = '' as $$
  select case when private.is_allowed() then coalesce((select role from public.app_people where email = private.me()), 'user') end $$;
create or replace function private.is_admin() returns boolean language sql stable security definer set search_path = '' as $$
  select coalesce(private.my_role() in ('super_admin', 'admin'), false) $$;
create or replace function private.is_super_admin() returns boolean language sql stable security definer set search_path = '' as $$
  select coalesce(private.my_role() = 'super_admin', false) $$;
create or replace function private.has_team(p_business text, p_team text) returns boolean language sql stable security definer set search_path = '' as $$
  select private.is_allowed() and (private.is_admin() or exists (select 1 from public.user_access where email = private.me() and business = p_business and team = p_team)) $$;
create or replace function private.can_read_dashboard(p_dashboard text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.dashboards d where d.id = p_dashboard and private.has_team(d.business, d.team)) $$;
revoke all on function private.me(), private.my_role(), private.is_admin(), private.is_super_admin(), private.has_team(text, text), private.can_read_dashboard(text) from public, anon;
grant execute on function private.me(), private.my_role(), private.is_admin(), private.is_super_admin(), private.has_team(text, text), private.can_read_dashboard(text) to authenticated;

-- dashboard data now follows the dashboard's business and team (was: any allowed user)
alter policy read_dashboard_datasets on public.dashboard_datasets using ((select private.can_read_dashboard(dashboard)));

-- what the signed-in person can open: drives the business selector, the team switcher, the menus and the Admin gear
create or replace function public.my_access() returns jsonb language sql stable security definer set search_path = '' as $$
  select jsonb_build_object(
    'email', private.me(), 'role', private.my_role(), 'admin', private.is_admin(), 'super', private.is_super_admin(),
    'access', coalesce((select jsonb_agg(jsonb_build_object('business', b.id, 'business_name', b.name, 'team', t.id, 'team_name', t.name,
                         'role', case when private.is_admin() then 'admin' else ua.role end) order by b.sort, t.sort)
                        from public.businesses b cross join public.teams t
                        left join public.user_access ua on ua.email = private.me() and ua.business = b.id and ua.team = t.id
                        where private.is_allowed() and (private.is_admin() or ua.email is not null)), '[]'::jsonb))
$$;
grant execute on function public.my_access() to authenticated;
-- server functions (invite-user) ask this with the caller's own sign-in
create or replace function public.am_i_super_admin() returns boolean language sql stable security definer set search_path = '' as $$ select private.is_super_admin() $$;
grant execute on function public.am_i_super_admin() to authenticated;

-- Admin › Users and teams (admins read; only super admins change anything)
create or replace function public.admin_list_access() returns jsonb language plpgsql stable security definer set search_path = '' as $$
begin
  if not private.is_admin() then raise exception 'admins only'; end if;
  return jsonb_build_object(
    'can_edit', private.is_super_admin(),
    'users', coalesce((select jsonb_agg(jsonb_build_object('email', a.email, 'name', p.name, 'role', coalesce(p.role, 'user'), 'invited_at', p.invited_at,
              'signed_in', (select u.last_sign_in_at from auth.users u where lower(u.email) = a.email),
              'access', coalesce((select jsonb_object_agg(x.business || ':' || x.team, x.role) from public.user_access x where x.email = a.email), '{}'::jsonb))
              order by case coalesce(p.role, 'user') when 'super_admin' then 0 when 'admin' then 1 else 2 end, coalesce(p.name, a.email))
              from public.allowed_users a left join public.app_people p on p.email = a.email), '[]'::jsonb),
    'scopes', (select jsonb_agg(jsonb_build_object('key', b.id || ':' || t.id, 'business', b.name, 'team', t.name) order by b.sort, t.sort) from public.businesses b cross join public.teams t));
end $$;
create or replace function public.admin_set_access(p_email text, p_business text, p_team text, p_role text) returns void language plpgsql security definer set search_path = '' as $$
begin
  if not private.is_super_admin() then raise exception 'super admins only'; end if;
  if p_role is null or p_role = '' then delete from public.user_access where email = lower(p_email) and business = p_business and team = p_team;
  else insert into public.user_access (email, business, team, role) values (lower(p_email), p_business, p_team, p_role) on conflict (email, business, team) do update set role = excluded.role;
  end if;
end $$;
create or replace function public.admin_set_role(p_email text, p_role text) returns void language plpgsql security definer set search_path = '' as $$
begin
  if not private.is_super_admin() then raise exception 'super admins only'; end if;
  if p_role not in ('super_admin', 'admin', 'user') then raise exception 'unknown role'; end if;
  if p_role <> 'super_admin' and (select role from public.app_people where email = lower(p_email)) = 'super_admin'
     and (select count(*) from public.app_people where role = 'super_admin') <= 1 then raise exception 'Atlas needs at least one super admin'; end if;
  insert into public.app_people (email, role) values (lower(p_email), p_role) on conflict (email) do update set role = excluded.role;
end $$;
-- invite: allow the address, set name, role and access in one go; the invite-user server function then sends the sign-in email
create or replace function public.admin_invite(p_email text, p_name text, p_role text, p_access jsonb) returns void language plpgsql security definer set search_path = '' as $$
declare k text; v text;
begin
  if not private.is_super_admin() then raise exception 'super admins only'; end if;
  if p_email !~ '^[^@\s]+@[^@\s]+\.[a-z]{2,}$' then raise exception 'not an email address'; end if;
  if p_role not in ('super_admin', 'admin', 'user') then raise exception 'unknown role'; end if;
  insert into public.allowed_users (email) values (lower(p_email)) on conflict do nothing;
  insert into public.app_people (email, name, role, invited_at, invited_by) values (lower(p_email), nullif(trim(p_name), ''), p_role, now(), private.me())
    on conflict (email) do update set name = coalesce(excluded.name, public.app_people.name), role = excluded.role, invited_at = now(), invited_by = excluded.invited_by;
  for k, v in select * from jsonb_each_text(coalesce(p_access, '{}'::jsonb)) loop
    if v in ('member', 'lead') then
      insert into public.user_access (email, business, team, role) values (lower(p_email), split_part(k, ':', 1), split_part(k, ':', 2), v)
        on conflict (email, business, team) do update set role = excluded.role;
    end if;
  end loop;
end $$;
revoke all on function public.admin_list_access(), public.admin_set_access(text, text, text, text), public.admin_set_role(text, text), public.admin_invite(text, text, text, jsonb) from public, anon;
grant execute on function public.admin_list_access(), public.admin_set_access(text, text, text, text), public.admin_set_role(text, text), public.admin_invite(text, text, text, jsonb) to authenticated;
