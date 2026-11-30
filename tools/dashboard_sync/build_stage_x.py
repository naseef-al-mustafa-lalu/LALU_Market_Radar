"""mkt_stage_x (Contacts by stage filters) from the six x_* pulls: rows {k, st, g, n, nd, d}. k = role | src | nir. role and src keep every group; nir keeps groups with contacts."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import sync as S
NAMES = {'lead': 'New', '2207373534': 'Engaged', 'marketingqualifiedlead': 'MQL', 'salesqualifiedlead': 'SQL', 'opportunity': 'Opportunity'}
def build(P, old):
    out = []
    for k, n_f, nd_f, lab in (('role', 'x_role_n', 'x_role_nd', S.role_label), ('src', 'x_src_n', 'x_src_nd', S.src_label), ('nir', 'x_nir_n', 'x_nir_nd', S.role_label)):
        nd = {(S.code(r[0]), lab(r[1])): int(r[2]) for r in S.read_tsv(P + nd_f + '.tsv')}
        for r in S.read_tsv(P + n_f + '.tsv'):
            st = NAMES[S.code(r[0])]; g = lab(r[1]); n = int(r[2])
            if k == 'nir' and not n: continue
            out.append({'k': k, 'st': st, 'g': g, 'n': n, 'nd': nd.get((S.code(r[0]), g), 0), 'd': S.ms_to_days(r[3])})
    return out
if __name__ == '__main__':
    P = sys.argv[1]; old = json.load(open(sys.argv[2])); new = build(P, old)
    json.dump(new, open(sys.argv[3], 'w'), ensure_ascii=False, separators=(',', ':')); print('rows', len(new))
