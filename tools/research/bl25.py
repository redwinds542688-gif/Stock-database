# 保利 完整版(使用者 12/24 12:39~12:41「有利方向繼續持倉 不利方向確認 立即平倉保利」「幾個重要環境參數加上個股參數都出現不利方向 才平倉」;19:18「測」)
# 用 featdb4 新欄位:有浮贏(最多賺 ≥ G%)之後,每根數 環境組不利個數 nE、個股組不利個數 nS(有幅度門檻),nE ≥ A 且 nS ≥ B 連 N 根 → 整個部位(含加碼)在那根收盤出
# 用法: python3 bl25.py imp <前綴 如 q24_c24_free>   |   python3 bl25.py ssm <資料夾 如 ssm_test/ssm_fb1>
import json, glob, sys, itertools, featdb_load4 as F
MODE, SRC = sys.argv[1], sys.argv[2]
def cost(e, x, l): return (e + x) * 1000 * l * 0.001425 * 0.25 + x * 1000 * l * 0.0015
def pnl(sd, e, x, l): return (x - e) * sd * 1000 * l - cost(e, x, l)
def lots_of(px):  # 時時監控版 主導$ 20 萬分級(只拿來給金額權重)
    return max(1, int(200000 // (px * 1000))) if px * 1000 < 200000 else 1
POS = []   # 每個部位:d code sd t e xt xp legs=[(t,e,l)] orig
if MODE == 'imp':
    for f in sorted(glob.glob(f'{SRC}_2026-*.json')):
        d = f[-15:-5]; sel = json.load(open(f))['sel']; G = {}
        for s in sel: G.setdefault((s['code'], s['sd'], s['xt']), []).append(s)
        for (code, sd, xt), L in G.items():
            L.sort(key=lambda s: s['t']); b = L[0]
            POS.append(dict(d=d, code=code, sd=sd, t=b['t'], e=b['e'], xt=xt, xp=b['xp'], legs=[(s['t'], s['e'], s['lots']) for s in L]))
else:
    for f in sorted(glob.glob(f'{SRC}/ssm_full_2026-*.json')):
        d = f[-15:-5]
        for r in json.load(open(f)):
            xt, xp = (r['exit'][0], r['exit'][1]) if r.get('exit') else (r['last'][0], r['last'][1])
            l = lots_of(r['e']); legs = [(r['t'], r['e'], l)]
            if r.get('add') and r['add'][0] < xt: legs.append((r['add'][0], r['add'][1], l))
            POS.append(dict(d=d, code=r['code'], sd=r['sd'], t=r['t'], e=r['e'], xt=xt, xp=xp, legs=legs))
for p in POS: p['orig'] = sum(pnl(p['sd'], e, p['xp'], l) for t, e, l in p['legs'])
LV = {  # 幅度三級:環境(加權/台指 近15 %、寬度近15 點、加權連線斜率)、個股(帶量倍、K 實體 %)
    1: dict(ix=0.2, w=5, sl=0.03, vol=1.5, kb=0.3),
    2: dict(ix=0.3, w=10, sl=0.06, vol=2.0, kb=0.4),
    3: dict(ix=0.5, w=15, sl=0.10, vol=3.0, kb=0.6)}
def g(r, k):
    v = r.get(k) if r else None; return v if isinstance(v, (int, float)) else None
def bad(v, sd, th=0.0):  # 對這個方向不利且幅度 ≥ th
    return v is not None and v * sd <= -th and v * sd < 0
def flags(m, s, sd, z):
    E = [bad(g(m, '加權近15'), sd, z['ix']), bad(g(m, '台指近15'), sd, z['ix']), bad(g(m, '寬度近15'), sd, z['w']),
         bad(g(m, '加權連線斜率'), sd, z['sl']), (g(m, '加權同向數') or 0) * sd <= -3, bad(g(m, '加權Ka斜'), sd),
         bad(g(m, '台指減加權'), sd) and bad(g(m, '台指減加權斜5'), sd), (g(m, '加權近30創新低' if sd > 0 else '加權近30創新高') or 0) >= 1]
    hv = g(s, '帶量漲跌'); kb = g(s, 'K實體'); kl = g(s, 'K長度倍')
    S = [bad(g(s, '離Ka'), sd), bad(g(s, '離VWAP'), sd), bad(g(s, 'Ka斜'), sd), bad(g(s, 'OBV減Oc'), sd), bad(hv, sd, z['vol']),
         bad(g(s, '比加權15'), sd), (g(s, '同向數') or 0) * sd <= -2, bad(kb, sd, z['kb']) and (kl or 0) >= 1.5]
    return sum(E), sum(S)
cache = {}
for p in POS:
    if p['d'] not in cache: cache.clear(); cache[p['d']] = F.load(p['d'])
    S, M = cache[p['d']]; sd = p['sd']; e = p['e']; mfe = -99; p['path'] = []
    for k in sorted(k for k in S if k[0] == p['code'] and p['t'] < k[1] < p['xt']):
        s = S[k]; c = s.get('c')
        if not c: continue
        mfe = max(mfe, (c / e - 1) * 100 * sd)
        p['path'].append((k[1], c, mfe, {lv: flags(M.get(k[1]), s, sd, z) for lv, z in LV.items()}))
T0 = sum(p['orig'] for p in POS)
print(MODE, '部位', len(POS), '原合計', round(T0), flush=True)
res = []
for lv, G, A, B, N in itertools.product((1, 2, 3), (0.5, 1.0, 2.0), (3, 4, 5), (3, 4, 5), (1, 2)):
    tot = 0; chg = []
    for p in POS:
        run = 0; out = None
        for t, c, mfe, fl in p['path']:
            nE, nS = fl[lv]
            run = run + 1 if mfe >= G and nE >= A and nS >= B else 0
            if run >= N: out = (t, c); break
        v = sum(pnl(p['sd'], e, out[1], l) for tt, e, l in p['legs'] if tt < out[0]) if out else p['orig']
        tot += v
        if out: chg.append((p['d'][5:], p['code'], p['sd'], round(p['orig']), round(v), out[0]))
    bad_ = [c for c in chg if c[4] < c[3]]
    res.append(dict(d=round(tot - T0), lv=lv, G=G, A=A, B=B, N=N, n=len(chg), bad=len(bad_), chg=chg, badl=bad_))
json.dump(res, open(f'bl25_{MODE}.json', 'w'), ensure_ascii=False)
z = [r for r in res if r['bad'] == 0 and r['n'] > 0]
print('組數', len(res), '0 誤砍且有動作', len(z))
for r in sorted(z, key=lambda r: -r['d'])[:8]: print(' 0誤砍', r['d'], '幅度', r['lv'], '浮贏≥', r['G'], '環境≥', r['A'], '個股≥', r['B'], '連', r['N'], '動', r['n'], r['chg'])
for r in sorted(res, key=lambda r: -r['d'])[:5]: print(' 差最多', r['d'], '幅度', r['lv'], r['G'], r['A'], r['B'], r['N'], '動', r['n'], '誤砍', r['bad'], r['badl'][:4])
for r in sorted(res, key=lambda r: (r['bad'], -r['d']))[:5]: print(' 誤砍最少', r['d'], r['lv'], r['G'], r['A'], r['B'], r['N'], '動', r['n'], '誤砍', r['bad'])
