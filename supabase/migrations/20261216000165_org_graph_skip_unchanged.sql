-- refresh_org_graph() and apply_federation_pcns() ran "on conflict ... do update set updated_at = now()" for every practice, PCN, ICB, group and link on every run: about 10,000 organisation
-- rows and 17,000 relationship rows rewritten each time (the tables show 1.5 million updates for 19,000 inserts), which slows the whole database while a job runs.
-- A row is now written only when something it holds has changed; nothing reads updated_at on these two tables.
create or replace function public.refresh_org_graph()
 returns jsonb
 language plpgsql
 security definer
 set search_path to ''
as $function$
declare n_org int; n_rel int;
begin
  insert into public.organisations (kind, source_key, name, ods_code)
  select 'practice', 'ods:' || ods_code, practice_name, ods_code from public.gp_practices where status = 'Active'
  on conflict (source_key) do update set name = excluded.name, updated_at = now() where public.organisations.name is distinct from excluded.name;

  insert into public.organisations (kind, source_key, name, ods_code)
  select 'pcn', 'ods:' || pcn_code, max(pcn_name), pcn_code from public.gp_practices
   where pcn_code is not null and status = 'Active' group by pcn_code
  on conflict (source_key) do update set name = excluded.name, updated_at = now() where public.organisations.name is distinct from excluded.name;

  insert into public.organisations (kind, source_key, name)
  select 'icb', 'icb:' || lower(icb_name), max(icb_name) from public.gp_practices
   where icb_name <> 'Unallocated ICB' and status = 'Active' group by lower(icb_name)
  on conflict (source_key) do update set name = excluded.name, updated_at = now() where public.organisations.name is distinct from excluded.name;

  insert into public.organisations (kind, source_key, name)
  select 'group', 'cqc:provider:' || cqc_provider_id, coalesce(max(group_name), 'Unnamed group') from public.gp_practices
   where group_size > 1 and cqc_provider_id is not null and status = 'Active' group by cqc_provider_id
  on conflict (source_key) do update set name = excluded.name, updated_at = now() where public.organisations.name is distinct from excluded.name;

  insert into public.organisations (kind, source_key, name)
  select 'federation', 'fed:' || lower(gp_federation), max(gp_federation) from public.gp_practices
   where gp_federation is not null and status = 'Active' group by lower(gp_federation)
  on conflict (source_key) do update set name = excluded.name, updated_at = now() where public.organisations.name is distinct from excluded.name;

  insert into public.org_relationships (from_org, to_org, rel_type, source, confidence, confirmed)
  select p.id, o.id, 'MEMBER_OF_PCN', 'ods', 1, true
    from public.gp_practices g
    join public.organisations p on p.source_key = 'ods:' || g.ods_code
    join public.organisations o on o.source_key = 'ods:' || g.pcn_code
   where g.pcn_code is not null and g.status = 'Active'
  on conflict (from_org, to_org, rel_type) do nothing;

  insert into public.org_relationships (from_org, to_org, rel_type, source, confidence, confirmed)
  select p.id, o.id, 'IN_ICB', case when g.pcn_code is not null then 'ods' else 'oscar' end,
         case when g.pcn_code is not null then 1 else 0.7 end, g.pcn_code is not null
    from public.gp_practices g
    join public.organisations p on p.source_key = 'ods:' || g.ods_code
    join public.organisations o on o.source_key = 'icb:' || lower(g.icb_name)
   where g.status = 'Active'
  on conflict (from_org, to_org, rel_type) do nothing;

  insert into public.org_relationships (from_org, to_org, rel_type, source, confidence, confirmed)
  select p.id, o.id, 'OPERATED_BY', 'cqc', 1, true
    from public.gp_practices g
    join public.organisations p on p.source_key = 'ods:' || g.ods_code
    join public.organisations o on o.source_key = 'cqc:provider:' || g.cqc_provider_id
   where g.group_size > 1 and g.status = 'Active'
  on conflict (from_org, to_org, rel_type) do nothing;

  insert into public.org_relationships (from_org, to_org, rel_type, source, confidence, confirmed)
  select p.id, o.id, 'MEMBER_OF_FEDERATION', 'oscar', 0.7, false
    from public.gp_practices g
    join public.organisations p on p.source_key = 'ods:' || g.ods_code
    join public.organisations o on o.source_key = 'fed:' || lower(g.gp_federation)
   where g.gp_federation is not null and g.status = 'Active'
  on conflict (from_org, to_org, rel_type) do nothing;

  perform public.prune_org_links();

  select count(*) into n_org from public.organisations;
  select count(*) into n_rel from public.org_relationships;
  return jsonb_build_object('organisations', n_org, 'relationships', n_rel);
end $function$;

create or replace function public.apply_federation_pcns()
 returns jsonb
 language plpgsql
 security definer
 set search_path to ''
as $function$
declare n_set int; n_released int; n_links int;
begin
  update public.gp_practices g set gp_federation = f.federation
    from public.federation_pcns f
   where g.pcn_code = f.pcn_code and g.status = 'Active' and g.gp_federation is distinct from f.federation;
  get diagnostics n_set = row_count;

  update public.gp_practices g set gp_federation = null
   where g.gp_federation in (select federation from public.federation_pcns)
     and not exists (select 1 from public.federation_pcns f where f.federation = g.gp_federation and f.pcn_code = g.pcn_code and g.status = 'Active');
  get diagnostics n_released = row_count;

  insert into public.organisations (kind, source_key, name, attrs)
  select 'federation', 'fed:' || lower(federation), federation, jsonb_build_object('defined_by', 'PCN membership', 'pcns', count(*))
    from public.federation_pcns group by federation
  on conflict (source_key) do update set name = excluded.name, attrs = public.organisations.attrs || excluded.attrs, updated_at = now()
   where public.organisations.name is distinct from excluded.name or public.organisations.attrs is distinct from (public.organisations.attrs || excluded.attrs);

  delete from public.org_relationships r using public.organisations pr, public.organisations o, public.gp_practices g
   where r.from_org = pr.id and r.to_org = o.id and r.rel_type = 'MEMBER_OF_FEDERATION' and r.source = 'pcn_rule'
     and pr.source_key = 'ods:' || g.ods_code and (g.gp_federation is null or o.source_key is distinct from 'fed:' || lower(g.gp_federation));
  insert into public.org_relationships (from_org, to_org, rel_type, source, confidence, confirmed)
  select p.id, o.id, 'MEMBER_OF_FEDERATION', 'pcn_rule', 1, true
    from public.gp_practices g
    join public.organisations p on p.source_key = 'ods:' || g.ods_code
    join public.organisations o on o.source_key = 'fed:' || lower(g.gp_federation)
   where g.status = 'Active' and g.gp_federation in (select federation from public.federation_pcns)
  on conflict (from_org, to_org, rel_type) do update set source = 'pcn_rule', confidence = 1, confirmed = true, updated_at = now()
   where public.org_relationships.source is distinct from 'pcn_rule' or public.org_relationships.confidence is distinct from 1 or public.org_relationships.confirmed is distinct from true;
  get diagnostics n_links = row_count;
  return jsonb_build_object('practices_set', n_set, 'practices_released', n_released, 'links', n_links);
end $function$;
