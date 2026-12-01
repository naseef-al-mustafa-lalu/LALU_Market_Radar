"""Rebuild the deal datasets from a full HubSpot deal pull (288 deals: a full refresh is two calls, so no changed-only logic is needed for deals)."""
import html
from maprow import won_row, lon, iso, num, dtype
PIPE_W = {'Closed Won': 1, 'Contract Signed (Won)': 1, 'Renewal Secured (Won)': 1}
LOST = {('Sales Pipeline', 'Closed Lost'), ('Conversion (CS) Pipeline', 'Closed Lost')}
def status(r):
    p, s = r.get('pipeline_formatted'), r.get('dealstage_formatted')
    if s in PIPE_W: return 'won'
    if (p, s) in LOST: return 'lost'
    if s in ('Churned (Lost)', 'Closed - Chose eMR'): return 'lost'
    return 'open'
def base(r):
    amt = num(r.get('amount')) or 0
    pum = num(r.get('contracted_patient_list_size'))
    if pum is None: pum = num(r.get('patient_list_size'))
    return {'id': r['hs_object_id'], 'deal': html.unescape(r['dealname']), 'pipeline': r['pipeline_formatted'], 'stage': r['dealstage_formatted'], 'dtype': dtype(r),
            'owner': r.get('hubspot_owner_id_formatted') or 'Unassigned', 'pum': int(pum) if pum is not None else 0, 'amount': amt,
            'acv': num(r.get('actual_annual_contract_value__acv_')) or 0, 'close': lon(r, 'closedate'), 'created': lon(r, 'createdate'), 'signed': iso(r, 'contract_signed_date')}

PROD = {'ReportSure - MS - All Reports': 'AR', 'ReportSure - Self Service': 'SS', 'ReportSure - MS - SAR Only': 'SO'}
def f(r, k):
    v = num(r.get(k)); return v
def fsrcs(o, r):
    s = r.get('ft_source_category'); d = r.get('ft_source_detail_1')
    s = html.unescape(s) if s else s; d = html.unescape(d) if d else d
    if s and s != 'Unassigned': o['fsrc'] = s
    if d and d != 'Unassigned': o['fsd'] = d
    return o
def srcs(o, r):
    s = r.get('lt_source_category'); d = r.get('lt_source_detail_1')
    s = html.unescape(s) if s else s; d = html.unescape(d) if d else d
    if s and s != 'Unassigned': o['src'] = s
    if d and d != 'Unassigned': o['sd'] = d
    return o
def won(r):
    o = won_row(r)
    for k in ('amrr', 'smrr', 'aacv'):
        if k in o: o[k] = round(o[k], 2)
    return srcs(o, r)
def lost(r):
    return srcs(base(r), r)
def open_(r):
    o = base(r); o['since'] = lon(r, 'hs_v2_date_entered_current_stage')
    o['prob'] = f(r, 'hs_deal_stage_probability') or 0; o['fprob'] = f(r, 'hs_forecast_probability') or 0
    o['fc'] = r.get('hs_manual_forecast_category_formatted') or r.get('hs_manual_forecast_category') or ''
    srcs(o, r); fsrcs(o, r)
    for k, src in (('amrr', 'actual_mrr_agreed_new'), ('aacv', 'hs_acv')):
        v = f(r, src)
        if v is not None: o[k] = round(v, 2)
    v = f(r, 'actual_value_per_patient_calculated')
    if v: o['vpp'] = round(v, 4)
    v = f(r, 'standard_mrr')
    if v is not None: o['smrr'] = round(v, 2)
    o['prod'] = PROD.get(r.get('commercial_model_formatted'), '')
    return o

STAGE_PROPS = ['hs_v2_date_entered_appointmentscheduled', 'hs_v2_date_entered_2158769374', 'hs_v2_date_entered_2218635455', 'hs_v2_date_entered_2218635456', 'hs_v2_date_entered_4099842278', 'hs_v2_date_entered_contractsent', 'hs_v2_date_entered_closedwon']
def ms(r, k):
    v = r.get(k)
    try: return int(v) if v else 0
    except Exception: return 0
def stage_row(r):
    pum = num(r.get('contracted_patient_list_size')); pl = num(r.get('patient_list_size'))
    o = {'id': r['hs_object_id'], 'deal': html.unescape(r['dealname']), 'pipeline': r['pipeline_formatted'], 'stage': r['dealstage_formatted'], 'dtype': dtype(r), 'owner': r.get('hubspot_owner_id_formatted') or 'Unassigned',
         'pum': int(pum) if pum else 0, 'pumL': int(pl) if pl else 0, 'amount': num(r.get('amount')) or 0, 'created': ms(r, 'createdate')}
    for i, k in enumerate(STAGE_PROPS): o['d%d' % i] = ms(r, k)
    # lost only while the deal is currently lost: a deal that was lost and reopened is not lost
    o['lost'] = ms(r, 'hs_v2_date_entered_closedlost') if r.get('dealstage_formatted') == 'Closed Lost' else 0
    return o
def rate_row(r):
    pum = num(r.get('contracted_patient_list_size')); mrr = num(r.get('actual_mrr_agreed_new'))
    return [r['hs_object_id'], (mrr / pum) if (mrr is not None and pum) else None, mrr or 0]
