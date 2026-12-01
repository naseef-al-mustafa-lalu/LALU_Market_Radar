"""SQL drop-off states. The rules live here and nowhere else.
A drop-off is complete when the lead is Disqualified AND the contact is back at Engaged.
Wait before the reset: 56 days after the latest disqualification, or the re-engagement date for a
Bad timing lead that has one. Overdue = past that date by at least one day and still not Engaged."""
import json, sys
from datetime import date, timedelta
WAIT = 56
DQ_PIPES = {'M'}                              # only a disqualified MQL-pipeline lead counts; Prospecting sits upstream
ACQ = {'N', 'P', 'M', 'S'}                    # New, Prospecting, MQL, SQL lifecycle stages
LC = {'E': 'Engaged', 'S': 'SQL', 'P': 'Prospecting', 'N': 'New', 'M': 'MQL'}
def d(s): return date.fromisoformat(s) if s else None
def load(path):
    rows = []
    for ln in open(path, encoding='utf-8'):
        f = ln.rstrip('\n').split('|')
        if len(f) != 12: raise SystemExit('bad row: ' + ln)
        cid, name, co, lc, lid, pipe, stage, reason, cur, sql, reeng, dqm = f
        rows.append(dict(cid=cid, name=name, co=co, lc=lc, lid=lid, pipe=pipe, stage=stage, reason=reason, cur=cur, sql=sql, reeng=reeng, dqm=dqm))
    return rows
def lead_dq_date(r): return d(r['dqm']) or d(r['cur'])   # MQL pipeline has its own date; Prospecting uses date entered current stage
def classify(rows, today, pipes=None):
    P = set(pipes) if pipes else DQ_PIPES            # which pipelines count as a disqualification; default is the MQL pipeline
    by = {}
    for r in rows: by.setdefault(r['cid'], []).append(r)
    out = []
    for cid, rs in by.items():
        r0 = rs[0]
        leads = [x for x in rs if x['lid']]
        dqs = [x for x in leads if x['stage'] == 'D' and x['pipe'] in P]
        open_ = [x for x in leads if x['stage'] not in ('D', 'Q')]   # an open lead in any pipeline still protects the contact
        base = dict(id=cid, name=r0['name'], co=r0['co'], lc=LC.get(r0['lc'], r0['lc']), sql=r0['sql'])
        if not dqs:
            out.append(dict(base, state='none')); continue
        last = max(dqs, key=lambda x: lead_dq_date(x))
        dq = lead_dq_date(last); reason = last['reason'] or 'No reason'
        bt = reason.lower().startswith('bad timing')
        due = d(last['reeng']) if (bt and last['reeng']) else dq + timedelta(days=WAIT)
        fut = [t for t in (d(x['reeng']) for x in dqs if x['reeng']) if t and t > today]   # a requested re-engagement date still ahead
        if open_: st = 'active'
        elif r0['lc'] == 'E': st = 'dropped'
        elif r0['lc'] in ACQ:
            if fut: st, due = 'held', max(fut)      # held until the requested date: never overdue
            else: st = 'waiting' if today < due else ('due' if today == due else 'overdue')
        else: st = 'protected'
        out.append(dict(base, state=st, dq=dq.isoformat(), reason=reason, due=due.isoformat(), dated=bool(fut or (bt and last['reeng'])), late=(today - due).days if st in ('overdue', 'due') else 0, leads=len(dqs)))
    return out
if __name__ == '__main__':
    path, today = sys.argv[1], d(sys.argv[2])
    res = classify(load(path), today)
    from collections import Counter
    c = Counter(x['state'] for x in res)
    print('contacts:', len(res), dict(c))
    json.dump(res, open('out/dq_states.json', 'w'), ensure_ascii=False, indent=0)
    for s in ('overdue', 'due', 'waiting', 'active'):
        print('--', s)
        for x in sorted([y for y in res if y['state'] == s], key=lambda y: y.get('due', '')): print('  ', x['name'].ljust(24), x['lc'].ljust(11), x.get('dq', ''), x.get('reason', ''), '| due', x.get('due', ''), '| late', x.get('late', ''))
