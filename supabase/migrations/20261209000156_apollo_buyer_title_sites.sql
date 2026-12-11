-- Whoever runs a site or hub of a multi-site provider (Hub Manager or Lead, Site, Centre, Surgery, Branch, Group or Area Manager or Lead) counts as the practice's contact for the Apollo "No PM contact" filter and
-- the coverage figure, when the practice has nobody more senior. The same pattern is BUYER_TITLE in src/apollo.py.
create or replace function public.apollo_buyer_title(t text)
 returns boolean
 language sql
 immutable
 set search_path to ''
as $function$
  select coalesce(t, '') ~* 'practice\s*(/|&|and)?\s*(business\s*)?manager|\m(business|general)\s+manager\M|\m(senior|managing|management)\s+(business\s+)?partner\M|\mcoo\M|\mchief\s+operating\s+officer|\mdirector\s+of\s+operations|\mhead\s+of\s+operations|\moperations?\s+manager\M|\moperational\s+manager\M|\moperations?\s+partner\M|\mpractice\s*/?\s*operations?\M[^,;]*manager\M|\mpractice\s+director\M|\mexecutive\s+manager\M|\mchief\s+executive|\mceo\M|\mmanaging\s+director\M|\madministrat\w*\s+manager\M|\m(hub|site|centre|center|surgery|branch|group|area)\s+(manager|lead)\M';
$function$;
