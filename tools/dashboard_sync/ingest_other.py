"""Snapshots for leads, deals and companies from saved HubSpot results (identified by object type and a field only that pull carries)."""
import json, glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import settings as ST
T = ST.TOOL_RESULTS
def load(p):
    raw = json.load(open(p)); t = json.loads(raw[0]['text']) if isinstance(raw, list) else raw
    return [json.loads(r['content']) if isinstance(r.get('content'), str) else r for r in t.get('results', [])]
def collect(since, otype, marker):
    out = {}
    for p in sorted(glob.glob(T + '*query_crm_data*.json'), key=os.path.getmtime):
        if os.path.getmtime(p) < since: continue
        rows = load(p)
        if not rows or rows[0].get('objectTypeId') != otype: continue
        if not any(marker in r['properties'] for r in rows[:50]): continue
        for r in rows: out[r['properties']['hs_object_id']] = r['properties']
    return out
if __name__ == '__main__':
    since = float(sys.argv[1])
    for name, otype, marker in (('leads', '0-136', 'hs_lead_outreach_activity_count'), ('deals', '0-3', 'notes_last_contacted'), ('companies', '0-2', 'current_subscription')):
        d = collect(since, otype, marker); json.dump(d, open('snap/%s.json' % name, 'w'), separators=(',', ':')); print(name, len(d))

def contact_detail(since):
    out = {}
    for p in sorted(glob.glob(T + '*query_crm_data*.json'), key=os.path.getmtime):
        if os.path.getmtime(p) < since: continue
        rows = load(p)
        if not rows or rows[0].get('objectTypeId') != '0-1': continue
        if not any('recent_um_campaign' in r['properties'] or 'um_lt_source_category' in r['properties'] or 'is_marketing_influenced' in r['properties'] for r in rows[:100]): continue
        for r in rows:
            pr = dict(r['properties']); pr.pop('email', None); pr.pop('hs_full_name_or_email', None)
            out[pr['hs_object_id']] = pr
    return out
