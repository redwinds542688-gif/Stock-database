# 找「輸單都有、贏單都沒有」:同一根(第 b 根),單一參數 / 兩參數組合,輸單全部在門檻外、贏單 0 筆
import sys, itertools
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
W = [t for t in TR if t['raw'] > 0]; L = [t for t in TR if t['raw'] <= 0]
B = int(sys.argv[3]) if len(sys.argv) > 3 else 40
SK = [k for k in KEYS if k not in ('帳面', '最有利至今', '回吐')]
one = []; two = []
for b in range(0, B + 1):
    if any(len(t['X']) <= b for t in L): break
    V = {}
    for k in SK:
        lv = [t['X'][b].get(k) for t in L]
        if not all(isinstance(v, (int, float)) for v in lv): continue
        wv = [t['X'][b].get(k) for t in W if len(t['X']) > b]
        wv = [v for v in wv if isinstance(v, (int, float))]
        if len(wv) < 20: continue
        lo, hi = max(lv), min(lv)
        nl = sum(v <= lo for v in wv); nh = sum(v >= hi for v in wv)   # 贏單一樣極端的筆數
        V[k] = (lo, hi, {i for i, t in enumerate(W) if len(t['X']) > b and isinstance(t['X'][b].get(k), (int, float)) and t['X'][b][k] <= lo},
                {i for i, t in enumerate(W) if len(t['X']) > b and isinstance(t['X'][b].get(k), (int, float)) and t['X'][b][k] >= hi})
        if nl == 0: one.append((b, k, '<=', lo))
        if nh == 0: one.append((b, k, '>=', hi))
    keys = list(V)
    for a, c in itertools.combinations(keys, 2):
        for sa, sc in (('<=', '<='), ('<=', '>='), ('>=', '<='), ('>=', '>=')):
            A = V[a][2] if sa == '<=' else V[a][3]; C = V[c][2] if sc == '<=' else V[c][3]
            if len(A) <= 4 and len(C) <= 4 and not (A & C):
                two.append((b, a, sa, V[a][0] if sa == '<=' else V[a][1], c, sc, V[c][0] if sc == '<=' else V[c][1], len(A), len(C)))
print('單一參數完全分開(贏單 0 筆):', len(one))
for b, k, op, th in one[:40]: print(f'  第{b}根 {k}{op}{th:+.3f}')
print('兩參數(各自贏單 ≤4 筆、合起來 0 筆):', len(two))
two.sort(key=lambda z: (z[7] + z[8], z[0]))
for z in two[:40]: print(f'  第{z[0]}根 {z[1]}{z[2]}{z[3]:+.3f}(贏{z[7]}) + {z[4]}{z[5]}{z[6]:+.3f}(贏{z[8]})')
