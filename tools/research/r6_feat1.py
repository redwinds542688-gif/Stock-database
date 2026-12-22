import sys, os, json
sys.path.insert(0, os.path.expanduser('~/mnt/bridge'))
import ssm_live as L
Z = L.Z
T = [('2026-11-27','09:19','2413',1),('2026-11-30','10:28','2327',1),('2026-12-01','09:16','4958',1),('2026-12-02','09:26','6213',1),('2026-12-04','12:37','6112',1),
     ('2026-12-10','10:39','2464',1),('2026-12-14','10:28','6140',0),('2026-12-15','09:17','2464',0),('2026-12-17','09:47','4958',1)]
out = []
for d, t, cd, win in T:
    TB, PB, ix, tx, BR, codes = L._load_inputs(d, '13:31', {})
    S, M = L.build(TB, PB, ix, tx, BR); U = L.Univ(S)
    x = S[(cd, t)]; tb = TB[cd]; pb = PB[cd]
    F0 = L.feat(x, M.get(t) or {}, 1); F0['開盤跳空'] = (tb[0][1] / pb[-1][4] - 1) * 100
    R = {**L.pre_feats(S, M, cd, t, 1), **L.rel_feats(S, U, cd, t, 1)}
    filt = [i + 1 for i, f in enumerate(L.FILT['原多']) if f(dict(P=F0, R=R))]
    out.append(dict(d=d, t=t, code=cd, win=win, filt=filt, P={k: v for k, v in F0.items() if isinstance(v, (int, float))}, R={k: v for k, v in R.items() if isinstance(v, (int, float))}))
    print(d, cd, win, 'filt', filt, flush=True)
json.dump(out, open('r6_feat1.json', 'w', encoding='utf-8'), ensure_ascii=False)
