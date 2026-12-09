-- Adds Chief Executive, Managing Director and Administration Manager to the practice's contact for the Apollo "No PM contact" filter and the coverage figure now also counts the people who run a practice's operations when it has no Practice Manager title: Head of Operations,
-- Operations Manager (and Operational Manager, Operations Partner), Practice Operations and Strategic Manager, Practice Director, Executive Manager, Managing Business Partner, Chief Executive, Managing Director and Administration Manager.
-- Where a practice has a Practice Manager it makes no difference; where it has only an Operations Manager, that is who runs the practice. The same pattern is BUYER_TITLE in src/apollo.py.
create or replace function public.apollo_buyer_title(t text)
 returns boolean
 language sql
 immutable
 set search_path to ''
as $function$
  select coalesce(t, '') ~* 'practice\s*(/|&|and)?\s*(business\s*)?manager|\m(business|general)\s+manager\M|\m(senior|managing|management)\s+(business\s+)?partner\M|\mcoo\M|\mchief\s+operating\s+officer|\mdirector\s+of\s+operations|\mhead\s+of\s+operations|\moperations?\s+manager\M|\moperational\s+manager\M|\moperations?\s+partner\M|\mpractice\s*/?\s*operations?\M[^,;]*manager\M|\mpractice\s+director\M|\mexecutive\s+manager\M';
$function$;
