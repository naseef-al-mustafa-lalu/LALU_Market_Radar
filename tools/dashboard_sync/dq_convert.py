"""HubSpot drop-off pull (raw TSV) -> the pipe format dq.py reads (12 fields). Names that HubSpot has as Unassigned take the name already stored for that contact; stored spelling and company are kept when only case or blankness differs."""
import re, sys
U = 'Unassigned'
LC = {'2207373534': 'E', 'salesqualifiedlead': 'S', 'marketingqualifiedlead': 'M', 'lead': 'N', 'opportunity': 'O'}
PIPE = {'lead-pipeline-id': 'M', '1654501563': 'R', '3996662008': 'S'}
def code(s):
    m = re.search(r'\(([^()]*)\)\s*$', s or ''); return m.group(1) if m else ''
def text(s):
    s = (s or '').strip(); return re.sub(r'\s*\([^()]*\)\s*$', '', s) if s != U else ''
def convert(raw_path, prev_path, out_path):
    prev = {}; prevco = {}
    for ln in open(prev_path, encoding='utf-8'):
        f = ln.rstrip('\n').split('|')
        if len(f) == 12: prev.setdefault(f[0], f[1]); prevco.setdefault(f[0], f[2])
    out = []
    for ln in open(raw_path, encoding='utf-8').read().split('\n')[1:]:
        if not ln.strip() or ln.startswith('Showing'): continue
        c = ln.split('\t')
        if len(c) != 13: raise SystemExit('bad raw row: ' + ln[:120])
        co, last, first, cid, lc, pipe, lid, stage, reason, cur, sql, reeng, dqm = c
        nm = ' '.join(x for x in (first.strip() if first != U else '', last.strip() if last != U else '') if x)
        if not nm or (cid in prev and prev[cid].strip().lower() == nm.strip().lower()): nm = prev.get(cid, nm)
        cot = '' if co == U else co.strip()
        if not cot: cot = prevco.get(cid, '')
        lcc = LC.get(code(lc))
        if lcc is None: raise SystemExit('unknown lifecycle: ' + lc)
        pc = PIPE.get(code(pipe), '') if pipe != U else ''
        st = 'D' if stage.startswith('Disqualified') else 'Q' if stage.startswith('Qualified') else text(stage)
        d = lambda x: '' if x == U else x
        out.append('|'.join([cid, nm, cot, lcc, '' if lid == U else lid, pc, st, text(reason), d(cur), d(sql), d(reeng), d(dqm)]))
    open(out_path, 'w', encoding='utf-8').write('\n'.join(out) + '\n'); return out
if __name__ == '__main__':
    o = convert(sys.argv[1], sys.argv[2], sys.argv[3]); print('converted', len(o), 'rows')
