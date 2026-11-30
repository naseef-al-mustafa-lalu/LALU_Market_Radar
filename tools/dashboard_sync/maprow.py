import html
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
LON=ZoneInfo('Europe/London')
def lon(r,k):
    v=r.get(k)
    if not v: return ''
    return datetime.fromtimestamp(int(v)/1000,timezone.utc).astimezone(LON).strftime('%Y-%m-%d')

PROD={'ReportSure - MS - All Reports':'AR','ReportSure - Self Service':'SS','ReportSure - MS - SAR Only':'SO'}
def num(x):
    try: return float(x)
    except: return None
def iso(r,k):
    v=r.get(k+'_iso') or ''
    return v[:10]
def dtype(r):
    return r.get('dealtype_formatted') or r.get('dealtype') or 'Unassigned'
def won_row(r):
    amt=num(r.get('amount')) or 0
    pum=num(r.get('contracted_patient_list_size'))
    o={'id':r['hs_object_id'],'deal':html.unescape(r['dealname']),'pipeline':r['pipeline_formatted'],'stage':r['dealstage_formatted'],'dtype':dtype(r),'owner':r.get('hubspot_owner_id_formatted') or 'Unassigned',
       'pum':int(pum) if pum is not None else 0,'amount':amt,'acv':num(r.get('actual_annual_contract_value__acv_')) or 0,'close':lon(r,'closedate'),'created':lon(r,'createdate'),'signed':iso(r,'contract_signed_date'),'start':iso(r,'contract_start_date'),'end':iso(r,'contract_end_date')}
    for k,src in (('smrr','standard_mrr'),('amrr','actual_mrr_agreed_new'),('aacv','hs_acv')):
        v=num(r.get(src)); 
        if v is not None: o[k]=v
    v=num(r.get('actual_value_per_patient_calculated'))
    if v: o['vpp']=round(v,2)
    o['prod']=PROD.get(r.get('commercial_model_formatted'),'')
    return o
