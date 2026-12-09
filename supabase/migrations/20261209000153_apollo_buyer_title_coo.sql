-- Groups and federations have a Chief Operating Officer or Director of Operations where a practice would have a Practice Manager: they count for the Apollo "No PM contact" filter and the coverage figure.
-- Chief Executive and Managing Director do not (often a clinician or an owner). The same pattern is BUYER_TITLE in src/apollo.py.
create or replace function public.apollo_buyer_title(t text)
 returns boolean
 language sql
 immutable
 set search_path to ''
as $function$
  select coalesce(t, '') ~* 'practice\s*(/|&|and)?\s*(business\s*)?manager|\m(business|general)\s+manager\M|\m(senior|managing|management)\s+partner\M|\mcoo\M|\mchief\s+operating\s+officer|\mdirector\s+of\s+operations';
$function$;
