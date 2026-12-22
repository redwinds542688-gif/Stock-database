# 找「輸單提早出」:指定輸單在某段要觸發,其他贏單不誤砍
import sys, json, itertools, functools
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
L = [tuple(x.split(':')) for x in sys.argv[3].split(',')]   # 日:名
idx = [i for i, tr in enumerate(TR) for d, nm in L if tr['d'] == d and tr['nm'].startswith(nm)]
for i in idx: print(TR[i]['d'], TR[i]['nm'], '原', TR[i]['raw'], '根數', TR[i]['cut'])
cand = []
W = {k: [x.get(k) for tr in TR if tr['raw'] > 0 for x in tr['X'][:60] if isinstance(x.get(k), (int, float))] for k in KEYS}
for k in KEYS:
    if not W[k]: continue
    for op in ('<=', '>='):
        for i in idx:
            ny = TR[i]; vs = [ny['X'][j].get(k) for j in range(3, min(40, ny['cut']))]; vs = [v for v in vs if isinstance(v, (int, float))]
            if len(vs) < 3: continue
            for th in sorted(set([round(v, 3) for v in vs]))[::max(1, len(vs) // 6)]:
                frac = sum((w <= th) if op == '<=' else (w >= th) for w in W[k]) / len(W[k])
                if frac < 0.2: cand.append((frac, k, op, th))
cand = sorted(set(cand))[:70]
M = {c[1:]: mk(*c[1:]) for c in cand}
res = []
for r in (2, 3):
    for combo in itertools.combinations(M, r):
        if len({c[0] for c in combo}) < r: continue
        ms = [functools.reduce(lambda a, b: a & b, z) for z in zip(*[M[c] for c in combo])]
        hit = [i for i in idx if first(ms[i]) is not None]
        if not hit: continue
        rr = ev_exit(ms)
        if rr[2] == 0 and rr[0] > 0: res.append((-len(hit), -rr[0], combo, rr))
res.sort(key=lambda z: (z[0], z[1]))
for h, _, combo, rr in res[:20]:
    print(-h, '筆輸單中 |', ' + '.join(f'{k}{op}{t}' for k, op, t in combo), f'→ {rr[1]}筆 總差{rr[0]:+.2f}% 誤{rr[2]} 天{rr[3]}/{rr[4]}')
