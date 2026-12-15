"""One pass from the saved pulls to every dataset the sync can build, without touching the published copy (the chat flow built, applied, post-built and verified in four steps that
each rewrote it, which is how a day once got added twice). build_all(today) returns {dataset name: payload} and the controls; publishing is done by tools/publish_dashboard.py after the gate.

Covered here, all validated against the published datasets (tests/test_dashboard_sync_regression.py): the 38 datasets of sync.run_build, the older funnel months and the stage totals in the
daily file (was post_build), mkt_stage_x, pum_models, and recon (the HubSpot totals from the control pulls). The remaining datasets are listed in DATASETS.md with what each still needs."""
import json
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_stage_x as BX  # noqa: E402
import settings as ST  # noqa: E402
import sync as S  # noqa: E402


def published(name):
    return json.load(open(ST.ASSETS + name + '.json'))


def funnel_older_months(fnl, P):
    """The Engaged reset adds Engaged contacts to old New months, so the funnel series are re-read from April 2025 on every run."""
    fnl = json.loads(json.dumps(fnl))
    for key, name, km in (('es', 'f_es_w', S.src_label), ('er', 'f_er_w', S.role_label), ('er2', 'f_er2_w', S.role_label), ('nr', 'f_nr_w', S.role_label)):
        fnl[key] = S.swap_periods(fnl[key], S.grouped_months(P + name + '.tsv', km), '2025-04-01')
    return fnl


def daily_with_now(daily, P):
    """Stage totals now (New, Engaged, MQL contacts) go in the daily file."""
    n = {S.code(r[0]): int(r[1]) for r in S.read_tsv(P + 'c_stage_totals.tsv')}
    daily = json.loads(json.dumps(daily))
    daily['now'] = {'new': n['lead'], 'engaged': n['2207373534'], 'mql': n['marketingqualifiedlead']}
    return daily


MONTH_OF_CHECK = {"leads_new_m": 0, "leads_new_r": 0, "leads_new_s": 0, "lead_qual_nov": 0, "coh_new_nov": 0, "opp_target_oct": -1, "deal_target_oct": -1}   # months back from the data's date; the other coh_* checks by their suffix
SUFFIX_MONTH = {"_nov": 0, "_oct": -1, "_sep": -2}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def month_back(today, k):
    t = today.year * 12 + today.month - 1 + k
    return t // 12, t % 12


def relabel(label, key, today):
    """The month named in a check's label follows the data's date (the dashboard page works the months out the same way): this month, last month or the month before, by the check."""
    k = MONTH_OF_CHECK.get(key, next((v for suf, v in SUFFIX_MONTH.items() if key.endswith(suf)), None))
    if k is None:
        return label
    y, m = month_back(today, k)
    return re.sub(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*( 20\d\d)?", lambda mm: MONTHS[m] + (" %d" % y if mm.group(2) else ""), label, count=1)


EVENT_LABELS = {"event_contacts": "Contacts whose first or latest touch category is Event, all events",
                "event_deals": "Sales and Conversion deals linked to an Event contact, or with an Event first or latest touch of their own"}   # what HubSpot is now asked for, said as it is counted


def recon_from_controls(template, controls, today):
    """The HubSpot totals for every check that has a control pull; checks that are fixed settings or come from elsewhere keep their value. Month names in the labels follow the data's date."""
    r = json.loads(json.dumps(template))
    for c in r['checks']:
        if c[0] in controls:
            c[3] = controls[c[0]]
        c[1] = relabel(EVENT_LABELS.get(c[0], c[1]), c[0], today)
    r['asof'] = today.isoformat()
    return r


def build_all(today, base=None, pum_models=None, extra_controls=None):
    """-> (datasets, controls, notes). base = the datasets as last published (the stored shards and rows a changed-only pull updates); default: the published folder."""
    P = S.pdir(today) + os.sep
    base = base or S.load_base()
    out, notes = S.run_build(today, base)
    out = dict(out)
    out['mkt_fnl'] = funnel_older_months(out.get('mkt_fnl') or base['mkt_fnl'], P)
    out['mkt_daily'] = daily_with_now(out.get('mkt_daily') or base['mkt_daily'], P)
    out['mkt_stage_x'] = BX.build(P, None)
    out['pum_models'] = (pum_models or S.build_pum_models)(P + 's_pum_models.tsv', base.get('pum_models') or published('pum_models'))
    controls = S.controls_from_pulls(P)
    controls.update(extra_controls or {})   # controls asked of HubSpot directly for checks the pull files do not cover
    out['recon'] = recon_from_controls(base.get('recon') or published('recon'), controls, today)
    return out, controls, notes
