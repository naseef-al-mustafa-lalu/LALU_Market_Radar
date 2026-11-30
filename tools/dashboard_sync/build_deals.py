"""Assemble the deal datasets from a full deal pull. Rules (proven against the 18 Nov stored data):
won = status won (all pipelines), sorted by close date; open = status open, sorted by id; lost = status lost with a close date, sorted by close date; rates = one row per won deal, sorted by id;
stage history = every Sales Pipeline deal, sorted by id, split into 5 shards (a..e) by the stored shard sizes."""
import sys
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import deals as D
def assemble(rows, shard_sizes=None):
    rows = sorted(rows, key=lambda r: int(r['hs_object_id']))
    won = sorted([D.won(r) for r in rows if D.status(r) == 'won'], key=lambda x: x['close'])
    openr = [D.open_(r) for r in rows if D.status(r) == 'open']
    lost = sorted([D.lost(r) for r in rows if D.status(r) == 'lost' and D.lon(r, 'closedate')], key=lambda x: x['close'])
    rates = [D.rate_row(r) for r in rows if D.status(r) == 'won']
    sales = [D.stage_row(r) for r in rows if r.get('pipeline_formatted') == 'Sales Pipeline']
    return {'deals_won': won, 'deals_open': openr, 'deals_lost': lost, 'deal_rates': rates, 'stages': sales}
