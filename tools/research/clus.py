# 成串進場:同一天同類型,這筆之前(含)W 分鐘內已有幾筆同類型進場 → 勝率;反向(做空)會怎樣
import json, glob, sys, collections
TYP = sys.argv[1]
T = []
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')): T += [t for t in json.load(open(f, encoding='utf-8')) if t['typ'] == TYP]
mn = lambda s: int(s[:2]) * 60 + int(s[3:5])
by = collections.defaultdict(list)
for t in T: by[t['d']].append(t)
def rev(t):  # 反向:同一進場價做相反方向,3% 停損 或 13:24
    for b in t['軌跡']:
        if -b['最有利'] <= -3: return -3.0
    return -t['軌跡'][-1]['帳面'] if t['軌跡'] else 0
for W in (5, 10, 15):
    st = collections.defaultdict(list)
    for d, L in by.items():
        for t in L:
            n = sum(1 for u in L if 0 <= mn(t['t']) - mn(u['t']) <= W)
            st[min(n, 4)].append(t)
    print(f'-- {TYP} 前 {W} 分內(含自己)同類型進場數')
    for n in sorted(st):
        L = st[n]; w = sum(t['原始損益'] > 0 for t in L)
        print(f'  {n}{"+" if n == 4 else ""} 筆:{len(L)} 筆 贏 {w}({w / len(L):.0%})平均 {sum(t["原始損益"] for t in L) / len(L):+.2f}%  反向平均 {sum(rev(t) for t in L) / len(L):+.2f}%')
