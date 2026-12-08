-- Practice-to-practice links CQC records between locations (predecessor / successor, with a reason such as a merger), read by src/cqc_audit.py.
-- A practice Atlas still holds as active whose CQC location has a successor under a different ODS code is suggested as merged into it.
create table if not exists public.cqc_links (
  old_location_id text not null,
  new_location_id text not null,
  old_ods text not null,
  new_ods text not null,
  reason text,
  checked_at timestamptz not null default now(),
  primary key (old_location_id, new_location_id)
);
alter table public.cqc_links enable row level security;
create policy read_cqc_links on public.cqc_links for select to authenticated using (private.is_allowed());
grant select on public.cqc_links to authenticated;

create or replace view public.practice_merge_suggestions as
with same_pc as (
  select z.ods_code, c.ods_code as into_code, c.practice_name as into_name, c.total_patients as into_patients, c.n_candidates,
         case when z.ods_code like 'Y%' then 'low' when c.n_candidates = 1 then 'high' else 'medium' end as confidence
  from public.gp_practices z
  cross join lateral (
    select a.ods_code, a.practice_name, a.total_patients, count(*) over () as n_candidates
    from public.gp_practices a
    where a.country = z.country and a.status = 'Active' and a.total_patients > 0 and a.merged_into is null and a.closure_confirmed_at is null
      and upper(replace(a.postcode, ' ', '')) = upper(replace(z.postcode, ' ', ''))
    order by a.total_patients desc, a.ods_code limit 1) c
  where z.status = 'Active' and z.total_patients = 0 and z.merged_into is null and z.closure_confirmed_at is null and not z.merge_dismissed and z.country = 'England' and z.postcode is not null
), via_branch as (
  select distinct on (z.ods_code) z.ods_code, a.ods_code as into_code, a.practice_name as into_name, a.total_patients as into_patients, 1::bigint as n_candidates, 'high'::text as confidence
  from public.gp_practices z
  join public.practice_branches b on upper(replace(b.postcode, ' ', '')) = upper(replace(z.postcode, ' ', '')) and b.status = 'Active' and b.practice_code is not null and b.practice_code <> z.ods_code and b.branch_code <> z.ods_code
  join public.gp_practices a on a.ods_code = b.practice_code and a.status = 'Active' and a.total_patients > 0 and a.merged_into is null and a.closure_confirmed_at is null
  where z.status = 'Active' and z.total_patients = 0 and z.merged_into is null and z.closure_confirmed_at is null and not z.merge_dismissed and z.country = 'England' and z.postcode is not null
  order by z.ods_code, a.total_patients desc
), first_two as (
  select ods_code, into_code, into_name, into_patients, n_candidates, confidence from via_branch
  union all
  select s.ods_code, s.into_code, s.into_name, s.into_patients, s.n_candidates, s.confidence from same_pc s where not exists (select 1 from via_branch v where v.ods_code = s.ods_code)
), via_links as (
  select distinct on (z.ods_code) z.ods_code, a.ods_code as into_code, a.practice_name as into_name, a.total_patients as into_patients, 1::bigint as n_candidates, 'cqcl'::text as confidence,
         'CQC records ' || a.practice_name || ' as its successor' || coalesce(' (' || l.reason || ')', '') as reason
  from public.cqc_links l
  join public.gp_practices z on z.ods_code = l.old_ods and z.status = 'Active' and z.merged_into is null and z.closure_confirmed_at is null and not z.merge_dismissed and z.country = 'England'
  join public.gp_practices a on a.ods_code = l.new_ods and a.status = 'Active' and a.merged_into is null and a.closure_confirmed_at is null
  order by z.ods_code, l.checked_at desc
), via_cqc as (
  select z.ods_code, a.ods_code as into_code, a.practice_name as into_name, a.total_patients as into_patients, 1::bigint as n_candidates, 'cqc'::text as confidence,
         null::text as reason
  from public.cqc_audit q
  join public.gp_practices z on z.ods_code = q.ods_code
  join public.gp_practices a on a.ods_code = q.other_ods and a.status = 'Active' and a.merged_into is null and a.closure_confirmed_at is null
  where q.category = 'same_site_other_registration' and (q.dereg_date is null or q.dereg_date >= date '2025-01-01')
    and z.status = 'Active' and z.merged_into is null and z.closure_confirmed_at is null and not z.merge_dismissed and z.country = 'England'
), allsrc as (
  select ods_code, into_code, into_name, into_patients, n_candidates, confidence, null::text as reason from first_two
  union all select * from via_links
  union all select * from via_cqc
)
select distinct on (ods_code) ods_code, into_code, into_name, into_patients, n_candidates, confidence, reason
  from allsrc order by ods_code, case confidence when 'cqcl' then 0 when 'high' then 1 when 'cqc' then 2 else 3 end;
grant select on public.practice_merge_suggestions to authenticated;
