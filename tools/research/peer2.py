# 使用者 13:44:前面的單 9 點錯、10 點盤變了可能就對 → 只看「最近」:(a) 只算 W 分鐘內進場的同類型單;(b) 同類型持倉近 10 根的帳面變化(現在還在往壞走才算)
import json, glob, sys, collections
TYP = sys.argv[1]
T = []
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')): T += [t for t in json.load(open(f, encoding='utf-8')) if t['typ'] == TYP]
mn = lambda s: int(s[:2]) * 60 + int(s[3:5])
by = collections.defaultdict(list)
for t in T: by[t['d']].append(t)
def at(u, tm):
    v = None
    for b in u['軌跡']:
        if b['t'] > tm or b['t'] > u['原始出場']: break
        v = b['帳面']
    return v
def hm(m): return f'{m // 60:02d}:{m % 60:02d}'
def rev(t):
    for b in t['軌跡']:
        if -b['最有利'] <= -3: return -3.0
    return -t['軌跡'][-1]['帳面'] if t['軌跡'] else 0
def show(lab, L):
    if not L: print(f'  {lab}: 0'); return
    w = sum(t['原始損益'] > 0 for t in L)
    print(f'  {lab}: {len(L)} 筆 贏 {w}({w/len(L):.0%}) 平均 {sum(t["原始損益"] for t in L)/len(L):+.2f}%  反向 {sum(rev(t) for t in L)/len(L):+.2f}%  ' + ' '.join(f"{t['d'][5:]}{t['nm']}{t['原始損益']:+.1f}" for t in L if t['原始損益'] <= 0)[:240])
print(TYP)
for W in (15, 30, 60, 999):
    A = []; B = []
    for d, L in by.items():
        for t in L:
            ps = [at(u, t['t']) for u in L if u['t'] < t['t'] and mn(t['t']) - mn(u['t']) <= W and u['原始出場'] >= t['t']]
            ps = [p for p in ps if p is not None]
            if len(ps) >= 2 and sum(ps) / len(ps) <= -1.0: A.append(t)
            if len(ps) >= 2 and sum(ps) / len(ps) > 0: B.append(t)
    show(f'{W} 分內進場、還抱著的 ≥2 筆 平均 ≤ −1%', A); show(f'{W} 分內 ≥2 筆 平均 > 0', B)
for D in (-0.5, -1.0):
    A = []
    for d, L in by.items():
        for t in L:
            m = mn(t['t']); ch = []
            for u in L:
                if u['t'] < t['t'] and u['原始出場'] >= t['t']:
                    a, b = at(u, hm(m - 10)), at(u, t['t'])
                    if a is not None and b is not None: ch.append(b - a)
            if len(ch) >= 2 and sum(ch) / len(ch) <= D: A.append(t)
    show(f'還抱著的同類型 ≥2 筆、近 10 根帳面平均又掉 ≤ {D}%', A)
