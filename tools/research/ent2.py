# 已選進場內再找:進場那刻 一兩個參數 擋輸單、0 誤擋贏單(贏 = 原始損益 > 0)
import json, glob, sys, itertools, collections
TYP = sys.argv[1]
T = []
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')): T += [t for t in json.load(open(f, encoding='utf-8')) if t['typ'] == TYP]
K = sorted({k for t in T for k, v in t['進場參數'].items() if isinstance(v, (int, float))})
def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]
C = []
for k in K:
    vs = [t['進場參數'][k] for t in T if isinstance(t['進場參數'].get(k), (int, float))]
    for p in (0.1, 0.2, 0.3, 0.5, 0.7, 0.8, 0.9): th = q(vs, p); C += [(k, '>', th), (k, '<', th)]
def blk(t, c):
    v = t['進場參數'].get(c[0]); return isinstance(v, (int, float)) and (v > c[2] if c[1] == '>' else v < c[2])
R = []
for n in (1, 2):
    for cs in itertools.combinations(C, n):
        if n == 2 and cs[0][0] == cs[1][0]: continue
        b = [t for t in T if all(blk(t, c) for c in cs)]
        if not b: continue
        bad = [t for t in b if t['原始損益'] > 0]; good = [t for t in b if t['原始損益'] <= 0]
        if len(good) >= 3: R.append((len(bad), -sum(t['原始損益'] for t in b), len(good), len({t['d'] for t in good}), cs, b))
R.sort(key=lambda r: (r[0], -r[1]))
print(TYP, len(T), '筆 贏', sum(t['原始損益'] > 0 for t in T))
for r in R[:25]:
    print(f"誤擋 {r[0]} 擋輸 {r[2]}({r[3]}天) 省 {r[1]:+.1f}%  " + ' 且 '.join(f'{k}{o}{v:.2f}' for k, o, v in r[4]) + '  ' + ' '.join(f"{t['d'][5:]}{t['nm']}{t['原始損益']:+.1f}" for t in r[5][:8]))
