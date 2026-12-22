# 使用者 14:03「只要準確率八九十就很好了」:擋下的單裡 輸單 ≥ PREC(預設 85%)、擋下的合計損益 < 0(真的省錢)、≥3 天、≥5 筆;
# 門檻往放寬方向一格,準確率仍 ≥ 80%;依「省下的 − 誤擋贏單的錢」排序
import json, sys, itertools
TYP = sys.argv[1]; PREC = float(sys.argv[2]) if len(sys.argv) > 2 else 0.85; ROUNDS = int(sys.argv[3]) if len(sys.argv) > 3 else 3
ALL = json.load(open(f'時時監控版/合併_{TYP}.json', encoding='utf-8'))
L = ALL
for rnd in range(ROUNDS):
    F = []
    for r in L:
        f = {k: v for k, v in r['P'].items() if isinstance(v, (int, float))}; f.update(r['R']); F.append(f)
    K = sorted({k for f in F for k in f})
    def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]
    PS = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9)
    N = len(L); WIN = sum(1 << i for i, r in enumerate(L) if r['pnl'] > 0); PN = [r['pnl'] for r in L]
    C = []; M = []; IDX = {}
    for k in K:
        vs = [f[k] for f in F if k in f]
        if len(vs) < N * 0.8: continue
        ths = sorted(set(q(vs, p) for p in PS))
        for j, v in enumerate(ths):
            for o in '<>':
                m = 0
                for i, f in enumerate(F):
                    x = f.get(k)
                    if x is not None and (x > v if o == '>' else x < v): m |= 1 << i
                IDX[(k, o, v)] = len(C); C.append((k, o, v, ths, j)); M.append(m)
    def loose(ci):
        k, o, v, ths, j = C[ci]; j2 = j - 1 if o == '>' else j + 1
        return IDX.get((k, o, ths[j2])) if 0 <= j2 < len(ths) else None
    cnt = lambda m: bin(m).count('1')
    prec = lambda m: 1 - cnt(m & WIN) / cnt(m) if m else 0
    gain = lambda m: -sum(PN[i] for i in range(N) if m >> i & 1)
    days = lambda m: len({L[i]['d'] for i in range(N) if m >> i & 1})
    def ok(m): return cnt(m) >= 5 and prec(m) >= PREC
    res = []
    cand = [a for a in range(len(C)) if cnt(M[a] & ~WIN) >= 4]
    for a in cand:
        m = M[a]
        if ok(m) and days(m) >= 3:
            la = loose(a)
            if la is not None and prec(M[la]) >= 0.8: res.append((gain(m), (a,), m))
    for a, b in itertools.combinations(cand, 2):
        if C[a][0] == C[b][0]: continue
        m = M[a] & M[b]
        if not ok(m): continue
        la, lb = loose(a), loose(b)
        if la is None or lb is None or prec(M[la] & M[b]) < 0.8 or prec(M[a] & M[lb]) < 0.8: continue
        if days(m) < 3: continue
        res.append((gain(m), (a, b), m))
    res.sort(key=lambda r: -r[0])
    wn = cnt(WIN); print(f'第 {rnd + 1} 條', TYP, N, '筆 贏', wn, f'({wn/N:.0%}) 平均 {sum(PN)/N:+.2f}')
    seen = set(); n = 0
    for g, cs, m in res:
        if m in seen: continue
        seen.add(m); n += 1
        rest = [i for i in range(N) if not m >> i & 1]; rw = sum(1 for i in rest if PN[i] > 0)
        print(f"擋 {cnt(m)}(輸 {cnt(m & ~WIN)} 贏 {cnt(m & WIN)},準確 {prec(m):.0%},{days(m)}天)省 {g:+.1f}% → 剩 {len(rest)} 筆 贏 {rw/len(rest):.0%} 平均 {sum(PN[i] for i in rest)/len(rest):+.2f}  " + ' 且 '.join(f'{C[c][0]}{C[c][1]}{C[c][2]:.2f}' for c in cs) + '  誤擋:' + ' '.join(f"{L[i]['d'][5:]}{L[i]['nm']}{PN[i]:+.1f}" for i in range(N) if m >> i & 1 and PN[i] > 0))
        break
    if not res: print('  沒有了'); break
    m = res[0][2]; L = [L[i] for i in range(N) if not m >> i & 1]

json.dump([[r['d'],r['code'],r['t']] for r in L], open(f'剩_{TYP}.json','w',encoding='utf-8'), ensure_ascii=False)
