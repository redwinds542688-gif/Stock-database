# 進場檢查:只用究極檢討參數(進場那根的值 + 進場前的變化),找「輸單有、贏單沒有」的 1~3 參數組合;再看門檻往兩邊動還穩不穩
import sys, json, glob, itertools
TYP = sys.argv[1]
KEEP = {tuple(x) for x in json.load(open(f'u/剩_{TYP}.json', encoding='utf-8'))}
K = ['盤加權', '盤加權近5', '盤加權近15', '盤台指', '盤台指近5', '盤台指近15', '盤台指減加權', '盤台指減加權斜5', '盤台指減加權斜15', '盤寬度', '盤寬度近5', '盤寬度近15',
     '量倍5', '量倍1', '離Kb', 'Ka斜', 'OBV減Oc', '比加權15', '比加權今', '比加權30', '離今高', '離今低']
T = []
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')):
    T += [t for t in json.load(open(f, encoding='utf-8')) if t['typ'] == TYP and (t['d'], t['code'], t['t']) in KEEP]
W = [t for t in T if t['原始損益'] >= 0]; L = [t for t in T if t['原始損益'] < 0]
print(f'== {TYP} 進場 {len(T)} 筆 贏(含平) {len(W)} 輸 {len(L)}:', ' '.join(f"{t['d'][5:]}{t['nm']}{t['原始損益']:+.2f}" for t in L))
v = lambda t, k: t['進場參數'].get(k)
C = []
for k in K:
    for l in L:
        x = v(l, k)
        if not isinstance(x, (int, float)): continue
        for op in ('<=', '>='):
            C.append((k, op, x))
def hits(ts, conds): return [t for t in ts if all(isinstance(v(t, k), (int, float)) and (v(t, k) <= th if op == '<=' else v(t, k) >= th) for k, op, th in conds)]
C = [c for c in set(C) if len(hits(W, [c])) <= len(W) * 0.25]
res = []
for r in (1, 2):
    for combo in itertools.combinations(C, r):
        if len({c[0] for c in combo}) < r: continue
        if hits(W, combo): continue
        lh = hits(L, combo)
        if not lh: continue
        # 鄰近:每個門檻往贏單那邊放寬 20%(以贏單分布 IQR)看會不會碰到贏單
        stab = 0; tot = 0
        for i, (k, op, th) in enumerate(combo):
            vs = sorted(v(t, k) for t in W if isinstance(v(t, k), (int, float))); iqr = (vs[3 * len(vs) // 4] - vs[len(vs) // 4]) or 0.1
            for f in (0.1, 0.2):
                c2 = list(combo); c2[i] = (k, op, th + (f * iqr if op == '<=' else -f * iqr)); tot += 1; stab += not hits(W, c2)
        res.append((-len(lh), -stab / tot, combo, [t['nm'] + t['d'][5:] for t in lh], stab, tot))
res.sort(key=lambda z: (z[0], z[1]))
seen = set(); n = 0
for a, b, combo, lh, s, tt in res:
    key = (tuple(sorted(c[0] for c in combo)), tuple(lh))
    if key in seen: continue
    seen.add(key); n += 1
    print(f"  擋 {len(lh)} 輸 0 贏 | 放寬穩 {s}/{tt} | " + ' + '.join(f'{k}{op}{th:+.3f}' for k, op, th in combo), '|', ' '.join(lh))
    if n >= 12: break
