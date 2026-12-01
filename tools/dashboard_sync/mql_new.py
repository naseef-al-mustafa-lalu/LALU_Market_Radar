"""Rows for contacts that reached MQL since the last sync (the MQL contact pulls carry dates only, so names, source, campaign and form come from the contact detail snapshot)."""
import json, html, datetime, collections
from zoneinfo import ZoneInfo
import settings as ST
SNAP = ST.SNAP
def uk(v): return datetime.datetime.fromtimestamp(int(v) / 1000, ZoneInfo('Europe/London')).strftime('%Y-%m-%d') if v else ''
cl = lambda s: html.unescape(s or '').strip()
SRCLAB = {'ORGANIC_SEARCH': 'Organic Search', 'DIRECT_TRAFFIC': 'Direct Traffic', 'OFFLINE': 'Offline Sources', 'EMAIL_MARKETING': 'Email Marketing', 'REFERRALS': 'Referrals', 'PAID_SEARCH': 'Paid Search', 'SOCIAL_MEDIA': 'Social Media', 'OTHER_CAMPAIGNS': 'Other Campaigns'}
def bucket(title):
    t = (title or '').lower()
    if not t: return 'Not recorded'
    if 'practice' in t and 'manager' in t or 'business manager' in t: return 'Practice / business manager'
    if 'admin' in t or 'secretary' in t or 'reception' in t: return 'Administrator'
    if 'nurse' in t: return 'Nurse / clinical'
    if 'gp' in t or 'partner' in t or 'doctor' in t: return 'GP / partner'
    return 'Other'
def build(new_ids, life, src_label):
    C = json.load(open(SNAP + 'contacts.json')); D = json.load(open(SNAP + 'contact_detail.json')); L = json.load(open(SNAP + 'leads.json'))
    byc = collections.defaultdict(list)
    for lid, l in L.items():
        if l.get('hs_primary_contact_id'): byc[l['hs_primary_contact_id']].append((int(lid), l))
    mk, rows = [], []
    for cid in new_ids:
        c, d = C[cid], D[cid]; ls = sorted(byc.get(cid, []), key=lambda x: x[0]); lab = next((l.get('hs_lead_label') for _, l in ls if l.get('hs_lead_label')), '')
        st = life.get(c['lifecyclestage'], c['lifecyclestage']); mql = uk(c.get('hs_v2_date_entered_marketingqualifiedlead') or d.get('hs_v2_date_entered_marketingqualifiedlead'))
        role = c.get('job_role_standardised'); role = '' if role in (None, 'Unassigned', '') else role
        mk.append({'id': cid, 'n': (cl(d.get('firstname')) + ' ' + cl(d.get('lastname'))).strip(), 'co': cl(d.get('company')), 'mql': mql, 'eng': uk(c.get('hs_v2_date_entered_2207373534')) or None, 'new': uk(c.get('hs_v2_date_entered_lead')), 'st': st, 'src': src_label(c.get('source_category') or 'Other'), 'sd': d.get('um_source_detail_1') or '', 'ms': str(d.get('is_marketing_sourced')).lower() == 'true', 'mi': str(d.get('is_marketing_influenced')).lower() == 'true', 'camp': d.get('recent_um_campaign') or '', 'form': d.get('recent_conversion_event_name') or '', 'role': role, 'll': lab or ''})
        rows.append({'id': cid, 'name': 'Contact \u2026' + cid[-4:], 'company': cl(d.get('company')), 'source': SRCLAB.get(d.get('hs_analytics_source'), d.get('hs_analytics_source') or ''), 'camp': d.get('recent_um_campaign') or 'No campaign recorded', 'fc': c.get('source_category') or '', 'fd': d.get('um_source_detail_1') or '', 'lc': d.get('um_lt_source_category') or '', 'ld': d.get('um_lt_source_detail_1') or '', 'jr': bucket(d.get('jobtitle')), 'stage': st, 'mql': mql, 'sqlD': uk(c.get('hs_v2_date_entered_salesqualifiedlead')), 'oppD': uk(c.get('hs_v2_date_entered_opportunity')), 'custD': uk(c.get('hs_v2_date_entered_customer'))})
    return mk, rows
