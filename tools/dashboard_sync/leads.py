"""Changed-only leads update: lead rows changed in HubSpot since the watermark are merged into the stored lead datasets."""
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
LON = ZoneInfo('Europe/London')
def uk(v):
    if not v: return ''
    return datetime.fromtimestamp(int(v) / 1000, timezone.utc).astimezone(LON).strftime('%Y-%m-%d')
def load(path):
    d = json.load(open(path)); t = d[0]['text'] if isinstance(d, list) else d
    obj = json.loads(t) if isinstance(t, str) else t
    return [json.loads(r['content'])['properties'] for r in obj['results']]
PIPE = {'lead-pipeline-id': 'M', '1654501563': 'R', '3996662008': 'S'}
DATES = {'a': 'hs_v2_date_entered_attempting_stage_id_745667965', 'c': 'hs_v2_date_entered_connected_stage_id_2058487257', 's': 'hs_v2_date_entered_2218634480',
         'd': 'hs_v2_date_entered_4992794873', 'q': 'hs_v2_date_entered_qualified_stage_id_233247981'}
def stage(r): return r.get('hs_pipeline_stage_formatted') or r.get('hs_pipeline_stage') or ''
def pum(r):
    v = r.get('patient_list_size')
    try: return int(float(v)) if v not in (None, '') else 0
    except Exception: return 0
def mql_fields(r):
    o = {'stage': stage(r), 'created': uk(r.get('hs_createdate')), 'pum': pum(r)}
    for k, p in DATES.items(): o[k] = uk(r.get(p))
    return o
def row_fields(r):
    return {'stage': stage(r), 'created': uk(r.get('hs_createdate')), 'since': uk(r.get('hs_v2_date_entered_current_stage')), 'pum': pum(r)}
