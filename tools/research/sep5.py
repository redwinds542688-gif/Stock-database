# sep5.py <ent.json> <組> [輸出.json]:sep4 的新版 —— 單參數全部;雙參數至少一個是 12/24 晚上新加的欄位(時間過程 / 加速度 / 型態 / 大盤量 / 族群)
import json, sys, itertools, params4
R = json.load(open(sys.argv[1])); g = sys.argv[2]
L = [r for r in R if r['lab'] == g]; W = [r for r in L if r['net'] > 0]; Ls = [r for r in L if r['net'] <= 0]
P = params4.params(L)
NEWK = ('對開盤', '對60前', '對30前', '對10前', '連線斜率', '同向數', '方向性', '高後', '低後', '族群', '比族群', '創新高', '創新低', '擺幅30', '大盤量', '累量', '委買賣')
NP = [k for k in P if any(w in k for w in NEWK)]
print(g, '贏', len(W), '輸', len(Ls), '參數', len(P), '新參數', len(NP), flush=True)
v = lambda r, k: r.get(k) if isinstance(r.get(k), (int, float)) else None
single = []
for k in P:
    wv = [v(r, k) for r in W if v(r, k) is not None]
    if not wv: continue
    for s in (1, -1):
        ext = max(wv) if s > 0 else min(wv); c = [r for r in Ls if v(r, k) is not None and (v(r, k) - ext) * s > 0]
        if c:
            gap = min((v(r, k) - ext) * s for r in c)
            single.append(dict(n=len(c), net=sum(r['net'] for r in c), k=k, op='>' if s > 0 else '<', th=round(ext, 4), gap=round(gap, 4), new=k in NP, who=[(r['d'][5:], r['code'], r['net']) for r in c]))
single.sort(key=lambda x: (-x['n'], x['net']))
best = []
for k1 in NP:
    for k2 in P:
        if k2 == k1: continue
        for s1, s2 in itertools.product((1, -1), (1, -1)):
            for a in sorted({v(r, k1) for r in Ls if v(r, k1) is not None}):
                ca = [r for r in L if v(r, k1) is not None and (v(r, k1) - a) * s1 >= 0]
                c0 = [r for r in ca if r['net'] <= 0]
                if len(c0) < 2: continue
                wv = [v(r, k2) for r in ca if r['net'] > 0 and v(r, k2) is not None]
                if not wv: continue
                ext = max(wv) if s2 > 0 else min(wv)
                c = [r for r in c0 if v(r, k2) is not None and (v(r, k2) - ext) * s2 > 0]
                if len(c) >= 2:
                    gap = min((v(r, k2) - ext) * s2 for r in c)
                    # k1 邊上:差一點點就把贏單納進來?記 k1 方向離最近贏單的距離
                    wk1 = [v(r, k1) for r in W if v(r, k1) is not None and v(r, k2) is not None and (v(r, k2) - ext) * s2 > 0]
                    gap1 = min(((a - x) * s1 for x in wk1 if (a - x) * s1 > 0), default=None)
                    best.append(dict(n=len(c), net=sum(r['net'] for r in c), k1=k1, op1='>=' if s1 > 0 else '<=', a=round(a, 4), k2=k2, op2='>' if s2 > 0 else '<', th=round(ext, 4),
                                     gap=round(gap, 4), gap1=None if gap1 is None else round(gap1, 4), days=sorted({r['d'][5:] for r in c}), who=[(r['d'][5:], r['code'], r['net']) for r in c]))
best.sort(key=lambda x: (-x['n'], -len(x['days']), x['net']))
seen = set(); top = []
for x in best:
    if (x['k1'], x['k2']) in seen: continue
    seen.add((x['k1'], x['k2'])); top.append(x)
    if len(top) >= 40: break
out = sys.argv[3] if len(sys.argv) > 3 else None
if out: json.dump(dict(g=g, W=len(W), L=len(Ls), single=single[:30], pair=top), open(out, 'w'), ensure_ascii=False)
for x in single[:8]: print('單', x['n'], x['net'], x['k'], x['op'], x['th'], '空隙', x['gap'], x['who'][:6])
for x in top[:12]: print('雙', x['n'], x['net'], x['k1'], x['op1'], x['a'], '&', x['k2'], x['op2'], x['th'], '空隙', x['gap'], x['gap1'], x['days'])
