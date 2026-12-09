-- Who counts for the Apollo "No PM contact" filter and the coverage figure: the Practice Manager in any of its forms (Practice Manager, Practice/Business Manager, Practice Business Manager,
-- Practice & Business Manager), the Business Manager, the General Manager and the Senior or Managing Partner. The old test missed "Practice Business Manager" (no slash), so practices that had one were listed as having no Practice Manager.
-- Operations and Office Managers do not count. The same pattern is BUYER_TITLE in src/apollo.py.
create or replace function public.apollo_buyer_title(t text)
 returns boolean
 language sql
 immutable
 set search_path to ''
as $function$
  select coalesce(t, '') ~* 'practice\s*(/|&|and)?\s*(business\s*)?manager|\m(business|general)\s+manager\M|\m(senior|managing|management)\s+partner\M';
$function$;

create or replace function public.apollo_practices_with_pm()
 returns text[]
 language sql
 stable
 set search_path to ''
as $function$
  select coalesce(array_agg(distinct ods_code), '{}'::text[])
  from public.contacts_full
  where email is not null and role_tier in ('A', 'B') and ods_code is not null and public.apollo_buyer_title(job_title);
$function$;
