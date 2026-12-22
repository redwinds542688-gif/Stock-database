# 南亞科 12/02 原多:找「提早平倉」規則 — 南亞科要觸發,贏家不誤砍
import sys, json, itertools, functools
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]
exec(src)
ti = next(i for i, tr in enumerate(TR) if tr['nm'].startswith('南亞科') and tr['d'] == '2026-12-02')
ny = TR[ti]; print('南亞科 原始', ny['raw'], 'cut', ny['cut'])
# 候選:南亞科在第 6~14 根的值,同方向門檻(往壞的方向)
cand = []
for k in KEYS:
    vs = [ny['X'][i].get(k) for i in range(6, min(15, ny['cut']))]
    vs = [v for v in vs if isinstance(v, (int, float))]
    if len(vs) < 3: continue
    for op in ('<=', '>='):
        # 贏家同段落(第1~20根)分布
        W = [x.get(k) for tr in TR if tr['raw'] > 0 for x in tr['X'][:20] if isinstance(x.get(k), (int, float))]
        if not W: continue
        th = (max(vs) if op == '<=' else min(vs))  # 要讓南亞科連續成立
        frac = sum((w <= th) if op == '<=' else (w >= th) for w in W) / len(W)
        if frac < 0.25: cand.append((frac, k, op, round(th, 3)))
cand.sort(); cand = cand[:45]
M = {c[1:]: mk(*c[1:]) for c in cand}
res = []
for r in (2, 3):
    for combo in itertools.combinations(M, r):
        if len({c[0] for c in combo}) < r: continue
        ms = [functools.reduce(lambda a, b: a & b, z) for z in zip(*[M[c] for c in combo])]
        if first(ms[ti]) is None: continue
        rr = ev_exit(ms)
        res.append((rr[2], -rr[0], combo, rr, first(ms[ti])))
res.sort(key=lambda z: (z[0], z[1]))
for b, _, combo, rr, i in res[:25]:
    print(' + '.join(f'{k}{op}{t}' for k, op, t in combo), f'→ 南亞第{i}根 帳面{ny["X"][i]["帳面"]:+.2f} | {rr[1]}筆 總差{rr[0]:+.2f}% 誤{rr[2]} 天{rr[3]}/{rr[4]}', ' '.join(rr[5][:4]))
