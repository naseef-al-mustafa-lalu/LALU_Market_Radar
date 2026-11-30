"""Collect the contact seed pages (saved HubSpot results) into one snapshot. Keeps only the fields the dashboard uses; the email address is reduced to a has-email flag."""
import json, glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import settings as ST
T = ST.TOOL_RESULTS
FIELDS = ['lifecyclestage','createdate','lastmodifieddate','hs_v2_date_entered_lead','hs_v2_date_entered_2207373534','hs_v2_date_entered_marketingqualifiedlead','hs_v2_date_entered_salesqualifiedlead','hs_v2_date_entered_opportunity','hs_v2_date_entered_customer','hs_v2_date_entered_current_stage','source_category','job_role_standardised','hs_email_optout','hs_email_bounce','num_associated_deals','hs_analytics_source']
def pages(since):
    for p in sorted(glob.glob(T + '*query_crm_data*.json'), key=os.path.getmtime):
        if os.path.getmtime(p) < since: continue
        raw = json.load(open(p)); t = json.loads(raw[0]['text']) if isinstance(raw, list) else raw
        res = t.get('results', [])
        if not res: continue
        c = json.loads(res[0]['content']) if isinstance(res[0].get('content'), str) else res[0]
        if c.get('objectTypeId') != '0-1' or 'hs_v2_date_entered_current_stage' not in json.dumps(res[:50]): continue
        yield p, res
def build(since):
    snap = {}; n = 0
    for p, res in pages(since):
        n += 1
        for r in res:
            c = json.loads(r['content']) if isinstance(r.get('content'), str) else r; pr = c['properties']
            row = {k: pr.get(k) for k in FIELDS if pr.get(k) not in (None, '')}
            row['em'] = 1 if pr.get('email') else 0
            snap[pr['hs_object_id']] = row
    return snap, n
if __name__ == '__main__':
    since = float(sys.argv[1]); snap, n = build(since)
    json.dump(snap, open(ST.SNAP + 'contacts.json', 'w'), separators=(',', ':'))
    print('pages', n, '| distinct contacts', len(snap))
