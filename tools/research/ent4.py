# 進場再篩(位元遮罩版):絕對值 P + 相對比較 / 相對變化 / 自比 R;1~2 參數;0 誤擋 + 往放寬方向一格也 0 誤擋 + ≥3 天
import json, sys, itertools
TYP = sys.argv[1]
L = json.load(open(f'時時監控版/前走勢_{TYP}.json', encoding='utf-8'))
RG = {'原多': (-7.5, 5), '速多': (-7.5, 6), '新多': (-7.5, 7), '原空': (-7, 6.5), '新空': (-7, 6.5), '速空': (-7, 6.5)}[TYP]
L = [r for r in L if RG[0] <= r['P']['對昨收'] * r['sd'] <= RG[1]]
F = []
for r in L:
    f = {k: v for k, v in r['P'].items() if isinstance(v, (int, float))}; f.update(r['R']); F.append(f)
K = sorted({k for f in F for k in f})
def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]
PS = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9)
WIN = sum(1 << i for i, r in enumerate(L) if r['pnl'] > 0)
C = []; M = []; IDX = {}
for k in K:
    vs = [f[k] for f in F if k in f]
    if len(vs) < len(L) * 0.8: continue
    ths = sorted(set(q(vs, p) for p in PS))
    for j, v in enumerate(ths):
        for o in '<>':
            m = 0
            for i, f in enumerate(F):
                x = f.get(k)
                if x is not None and (x > v if o == '>' else x < v): m |= 1 << i
            IDX[(k, o, v)] = len(C); C.append((k, o, v, ths, j)); M.append(m)
def loose(ci):
    k, o, v, ths, j = C[ci]
    j2 = j - 1 if o == '>' else j + 1
    return IDX.get((k, o, ths[j2])) if 0 <= j2 < len(ths) else None
days = lambda m: len({L[i]['d'] for i in range(len(L)) if m >> i & 1})
pnl = lambda m: -sum(L[i]['pnl'] for i in range(len(L)) if m >> i & 1)
res = []
for a in range(len(C)):
    if M[a] & WIN == 0 and bin(M[a]).count('1') >= 4 and C[a][0].startswith('前走勢'):
        la = loose(a)
        if la is not None and M[la] & WIN == 0 and days(M[a]) >= 3: res.append((pnl(M[a]), (a,), M[a]))
good = [a for a in range(len(C)) if bin(M[a] & ~WIN).count('1') >= 4]
for a, b in itertools.combinations(good, 2):
    if C[a][0] == C[b][0]: continue
    if not (C[a][0].startswith('前走勢') or C[b][0].startswith('前走勢')): continue
    m = M[a] & M[b]
    if m & WIN or bin(m).count('1') < 4: continue
    la, lb = loose(a), loose(b)
    if la is None or lb is None or (M[la] & M[b]) & WIN or (M[a] & M[lb]) & WIN: continue
    if days(m) < 3: continue
    res.append((pnl(m), (a, b), m))
res.sort(key=lambda r: -r[0])
wn = bin(WIN).count('1'); print(TYP, len(L), '筆 贏', wn, f'({wn/len(L):.0%})  條件', len(C))
seen = set(); n = 0
for s, cs, m in res:
    if m in seen: continue
    seen.add(m); n += 1
    print(f"擋輸 {bin(m).count('1')}({days(m)}天) 省 {s:+.1f}%  " + ' 且 '.join(f'{C[c][0]}{C[c][1]}{C[c][2]:.2f}' for c in cs) + '  ' + ' '.join(f"{L[i]['d'][5:]}{L[i]['nm']}" for i in range(len(L)) if m >> i & 1)[:200])
    if n >= int(sys.argv[2]) if len(sys.argv) > 2 else n >= 15: break
