# 改進版進場(主導 20 萬分級選法不變)+ 時時監控版出場(停損 3% / 最終 ±8.5% / 13:24 / 各類型條件出場,沒有固定停利)
import sys, os, json, time
D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, D)
import v1zk_now20 as Z
import ssm_live_t3 as L
L.Z = Z
fo = os.path.join(D, 'ssm_on_imp.json'); out = json.load(open(fo)) if os.path.exists(fo) else {}
CACHE = {}
def ctx(day):
    if day not in CACHE:
        inp = L._load_inputs(day, '13:31', {}); TB, PB, ix, tx, BR, codes = inp
        S, M = L.build(TB, PB, ix, tx, BR); CACHE.clear(); CACHE[day] = (TB, PB, S, M, L.Univ(S))
    return CACHE[day]
def ssm_exit(day, TB_, x):
    TB, PB, S, M, U = ctx(day); code = x['code']; sd = x['sd']; t0 = x['t']; e = float(x['e'])
    typ = ('速' if x.get('fast') else '新' if x.get('nw') else '原') + ('多' if sd > 0 else '空')
    x0 = S.get((code, t0)); tb = TB.get(code) or []; pb = PB.get(code) or []
    if not x0 or not tb or not pb: return None
    F0 = L.feat(x0, M.get(t0) or {}, sd)
    path = []; rr = []
    for b in tb:
        t = b[0]
        if t <= t0 or t > '13:24': continue
        xb = S.get((code, t))
        if not xb: continue
        hi = (xb['h'] / e - 1) * 100 if sd > 0 else (1 - xb['l'] / e) * 100; lo = (xb['l'] / e - 1) * 100 if sd > 0 else -(xb['h'] / e - 1) * 100
        path.append(dict(t=t, c=xb['c'], 帳面=round((xb['c'] / e - 1) * 100 * sd, 3), 最有利=round(hi, 3), 最不利=round(lo, 3), F={k: (round(v, 4) if isinstance(v, float) else v) for k, v in L.feat(xb, M.get(t) or {}, sd).items()}))
        rr.append(L.bar_rank(U, code, t, sd))
    if not path: return None
    F0['對昨收'] = (e / pb[-1][4] - 1) * 100 * sd   # 最終停損照這筆的價算
    c = dict(typ=typ, sd=sd, e=e, P=F0, path=path, rr=rr)
    ex, _ = L.walk(c)
    if ex: return ex[0], round(ex[1], 2), '時時監控:' + ex[2]
    return path[-1]['t'], path[-1]['c'], '13:24'
t0 = time.time()
for day in sys.argv[1:]:
    if day in out: continue
    if time.time() - t0 > 140: break
    r0 = Z.imp_bt_day(day, {})
    sv = (Z._imp_exit, Z.IMP_FA_WK, Z.IMP_PBA_WK)
    Z._imp_exit = ssm_exit; Z.IMP_FA_WK = None; Z.IMP_PBA_WK = None
    try: r1 = Z.imp_bt_day(day, {})
    finally: Z._imp_exit, Z.IMP_FA_WK, Z.IMP_PBA_WK = sv
    w = lambda r: sum(1 for b in r['bt'] if b.get('vnet', 0) > 0); n = lambda r: sum(1 for b in r['bt'] if 'vnet' in b)
    out[day] = dict(改進版=r0['total'], 搭時時監控出場=r1['total'], 筆=(n(r0), n(r1)), 贏=(w(r0), w(r1)))
    json.dump(out, open(fo, 'w'), ensure_ascii=False); print(day, out[day], f'{time.time() - t0:.0f}s', flush=True)
