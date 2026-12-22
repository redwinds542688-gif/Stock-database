# 某一種進場:進場那刻參數,單一 / 兩參數 0 誤砍(不擋到方向對的)能擋多少方向錯的;列鄰近門檻
import json, sys, itertools
B = sys.argv[1]; typ = sys.argv[2]
P = [p for p in json.load(open(f'rtent_{B}.json', encoding='utf-8')) if p['typ'] == typ and p['lab'] != 0]
G = [p for p in P if p['lab'] == 1]; Bd = [p for p in P if p['lab'] == -1]
keys = [k for k in P[0]['F'] if all(p['F'].get(k) is not None for p in P)]
print(typ, '對', len(G), '錯', len(Bd), '參數', len(keys))
res = []
for k in keys:
    gv = sorted(p['F'][k] for p in G)
    for dr, ed in ((1, gv[-1]), (-1, gv[0])):
        cap = [p for p in Bd if (p['F'][k] - ed) * dr > 0]
        if len(cap) >= 3: res.append((-len(cap), f"{k}{'>' if dr > 0 else '<'}{ed:.2f}", len({p['d'] for p in cap}), round(min(abs(p['F'][k] - ed) for p in cap), 2)))
print('== 單一參數 0 誤砍'); [print(' ', z) for z in sorted(res)[:10]]
cond = []
for k in keys:
    gv = sorted(p['F'][k] for p in G)
    for q in (.8, .9, .95): cond.append((k, gv[int((len(gv) - 1) * q)], 1)); cond.append((k, gv[int((len(gv) - 1) * (1 - q))], -1))
res2 = []
for (k1, t1, d1), (k2, t2, d2) in itertools.combinations(cond, 2):
    if k1 == k2: continue
    hit = lambda p: (p['F'][k1] - t1) * d1 > 0 and (p['F'][k2] - t2) * d2 > 0
    if any(hit(p) for p in G): continue
    l = [p for p in Bd if hit(p)]
    if len(l) >= 5: res2.append((-len(l), -len({p['d'] for p in l}), f"{k1}{'>' if d1 > 0 else '<'}{t1:.2f}", f"{k2}{'>' if d2 > 0 else '<'}{t2:.2f}"))
print('== 兩參數 0 誤砍(擋 ≥5)', len(res2)); [print(' ', z) for z in sorted(res2)[:15]]
