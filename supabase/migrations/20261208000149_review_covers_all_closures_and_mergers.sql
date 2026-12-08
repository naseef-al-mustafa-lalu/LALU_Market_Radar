-- The Mergers review page missed practices. Closure candidates needed England, no list size AND a CQC "Deregistered", so practices that vanished from the NHS list but that CQC does not show as
-- deregistered (and every Welsh and Scottish practice) never appeared; practices still on the NHS list whose CQC registration has gone were never looked at. Now:
--  * zero-list practices in England, Wales and Scotland are candidates whatever CQC says (not Y-code services; Northern Ireland has no list sizes);
--  * a practice still on the NHS list is a closure candidate when CQC (cqc_audit) finds nothing Registered at its address and it was deregistered since 2025 (older deregistrations are an old
--    registration under a different ODS code, a relink job, not a closure);
--  * it is a merger suggestion into another practice's code when CQC shows that code Registered at the same address (same recent-deregistration rule).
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
  where z.status = 'Active' and z.total_patients = 0 and z.merged_into is null and z.closure_confirmed_at is null and not z.merge_dismissed and z.country in ('England', 'Wales', 'Scotland') and z.postcode is not null
), via_branch as (
  select distinct on (z.ods_code) z.ods_code, a.ods_code as into_code, a.practice_name as into_name, a.total_patients as into_patients, 1::bigint as n_candidates, 'high'::text as confidence
  from public.gp_practices z
  join public.practice_branches b on upper(replace(b.postcode, ' ', '')) = upper(replace(z.postcode, ' ', '')) and b.status = 'Active' and b.practice_code is not null and b.practice_code <> z.ods_code and b.branch_code <> z.ods_code
  join public.gp_practices a on a.ods_code = b.practice_code and a.status = 'Active' and a.total_patients > 0 and a.merged_into is null and a.closure_confirmed_at is null
  where z.status = 'Active' and z.total_patients = 0 and z.merged_into is null and z.closure_confirmed_at is null and not z.merge_dismissed and z.country in ('England', 'Wales', 'Scotland') and z.postcode is not null
  order by z.ods_code, a.total_patients desc
), first_two as (
  select ods_code, into_code, into_name, into_patients, n_candidates, confidence from via_branch
  union all
  select s.ods_code, s.into_code, s.into_name, s.into_patients, s.n_candidates, s.confidence from same_pc s where not exists (select 1 from via_branch v where v.ods_code = s.ods_code)
), via_cqc as (
  select z.ods_code, a.ods_code as into_code, a.practice_name as into_name, a.total_patients as into_patients, 1::bigint as n_candidates, 'cqc'::text as confidence
  from public.cqc_audit q
  join public.gp_practices z on z.ods_code = q.ods_code
  join public.gp_practices a on a.ods_code = q.other_ods and a.status = 'Active' and a.merged_into is null and a.closure_confirmed_at is null
  where q.category = 'same_site_other_registration' and (q.dereg_date is null or q.dereg_date >= date '2025-01-01')
    and z.status = 'Active' and z.merged_into is null and z.closure_confirmed_at is null and not z.merge_dismissed and z.country in ('England', 'Wales', 'Scotland')
)
select * from first_two
union all
select * from via_cqc c where not exists (select 1 from first_two f where f.ods_code = c.ods_code);
grant select on public.practice_merge_suggestions to authenticated;

create or replace view public.practice_closure_candidates with (security_invoker = true) as
select g.ods_code, g.cqc_last_inspection,
       case when coalesce(g.total_patients, 0) = 0 then 'No list size in the latest NHS patient file'
            else 'Still on the NHS list, but CQC shows nothing registered at this address since ' || coalesce(to_char(a.dereg_date, 'Mon YYYY'), 'a recent date') end as reason
  from public.gp_practices g
  left join public.cqc_audit a on a.ods_code = g.ods_code and a.category = 'none_registered' and (a.dereg_date is null or a.dereg_date >= date '2025-01-01')
 where g.status = 'Active' and g.country in ('England', 'Wales', 'Scotland')
   and g.merged_into is null and g.closure_confirmed_at is null and not g.merge_dismissed
   and ((coalesce(g.total_patients, 0) = 0 and g.ods_code not like 'Y%') or a.ods_code is not null)
   and not exists (select 1 from public.practice_merge_suggestions s where s.ods_code = g.ods_code);
grant select on public.practice_closure_candidates to authenticated;
