# 同類型「前面已進場的單」在這筆進場那刻的帳面 → 這筆勝率(前面的單已經在虧 = 盤不支持這種進場)
import json, glob, sys, collections
TYP = sys.argv[1]
T = []
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')): T += [t for t in json.load(open(f, encoding='utf-8')) if t['typ'] == TYP]
by = collections.defaultdict(list)
for t in T: by[t['d']].append(t)
def pnl_at(u, tm):
    v = None
    for b in u['軌跡']:
        if b['t'] > tm: break
        v = b['帳面']
        if b['t'] >= u['原始出場']: break
    return v
rows = []
for d, L in by.items():
    for t in L:
        prev = [pnl_at(u, t['t']) for u in L if u['t'] < t['t']]
        prev = [p for p in prev if p is not None]
        rows.append((t, prev))
def rev(t):
    for b in t['軌跡']:
        if -b['最有利'] <= -3: return -3.0
    return -t['軌跡'][-1]['帳面'] if t['軌跡'] else 0
def show(lab, L):
    if not L: print(f'  {lab}: 0'); return
    w = sum(t['原始損益'] > 0 for t, _ in L)
    print(f'  {lab}: {len(L)} 筆 贏 {w}({w/len(L):.0%}) 平均 {sum(t["原始損益"] for t,_ in L)/len(L):+.2f}%  反向 {sum(rev(t) for t,_ in L)/len(L):+.2f}%  ' + ' '.join(f"{t['d'][5:]}{t['nm']}{t['原始損益']:+.1f}" for t, _ in L if t['原始損益'] <= 0)[:300])
print(TYP)
show('今天第一筆(前面沒有)', [r for r in rows if not r[1]])
for k in (1, 2, 3):
    for th in (-0.5, -1.0, -1.5):
        show(f'前面 ≥{k} 筆、平均帳面 ≤ {th}', [r for r in rows if len(r[1]) >= k and sum(r[1]) / len(r[1]) <= th])
    show(f'前面 ≥{k} 筆、平均帳面 > 0', [r for r in rows if len(r[1]) >= k and sum(r[1]) / len(r[1]) > 0])
