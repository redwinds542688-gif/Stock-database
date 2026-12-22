# 同一天比 × 多參數組合:同種進場(例 原多),每檔每天第一次訊號;進場那根從 featdb 取全部參數(方向換成對這筆有利為正);
# 找 2~3 個參數同時成立的組合:組合內的單 vs 同一天組合外的單,贏的比例是不是天天比較高
import json, glob, sys, itertools, statistics as st
from collections import defaultdict
import featdb_load3 as FL
typ = sys.argv[1]; SL = 3.0
DIR = ['對昨收', 'Ka斜', 'Kb斜', 'Ka離Kb', '離Ka', '離Kb', 'OBV減Ob', 'OBV減Oc', 'Ob減Oc', 'Oa斜', 'Ob斜', 'Oc斜', '離VWAP', '前5', '前10', '前30', '比加權今', '比加權15', '比加權30']
MDIR = ['加權', '加權近15', '加權離Ka', '加權離Kb', '加權Ka離Kb', '加權Ka斜', '加權Kb斜', '台指離Ka', '台指Ka離Kb', '台指Ka斜', '寬度', '寬度近15', '寬度離Ka', '寬度Ka離Kb', '寬度Ka斜', '台指減加權', '台指減加權斜5', '台指減加權斜15', '台指Ka斜減加權Ka斜']
NEU = ['量倍5', '量倍1', '契合度15', '跟動15', '契合度30']
rows = []
for f in sorted(glob.glob('rt_2026-1*.json')):
    r = json.load(open(f, encoding='utf-8')); C = r['cols']; ih, il, ic = C.index('h'), C.index('l'), C.index('c'); seen = set(); day = r['d']
    S, M = FL.load(day)
    for s in sorted(r['sigs'], key=lambda s: s['t']):
        if s['typ'] != typ or (s['code'], s['sd']) in seen: continue
        seen.add((s['code'], s['sd'])); e, sd = s['e'], s['sd']; pnl = None
        for row in s['rows'][1:]:
            if (sd > 0 and row[il] <= e * (1 - SL / 100)) or (sd < 0 and row[ih] >= e * (1 + SL / 100)): pnl = -SL; break
            pnl = (row[ic] / e - 1) * 100 * sd
        x = S.get((s['code'], s['t']))
        if pnl is None or not x: continue
        F = {k: (x[k] * sd if x[k] is not None else None) for k in DIR}
        F.update({k: x[k] for k in NEU})
        m = M.get(s['t']) or {}
        for k in MDIR: F['盤' + k] = None if m.get(k) is None else (m[k] if k[:2] != '寬度' or sd > 0 else -m[k]) * (sd if k[:2] != '寬度' else 1)
        F['區間位置'] = x['區間位置'] if sd > 0 else (None if x['區間位置'] is None else 1 - x['區間位置'])
        F['離今高'], F['離今低'] = (x['離今高'], x['離今低']) if sd > 0 else (x['離今低'], x['離今高'])
        F['開盤跳空'] = s['E']['開盤跳空'] * sd
        rows.append(dict(d=day[5:], c=s['code'], nm=s['nm'], t=s['t'], w=pnl > 0, pnl=pnl, F=F))
keys = [k for k in rows[0]['F'] if sum(p['F'].get(k) is not None for p in rows) >= 0.85 * len(rows)]
N = len(rows); W0 = sum(p['w'] for p in rows)
print(f'{typ}:{N} 筆 贏 {W0}({W0 / N:.0%}),參數 {len(keys)} 個')
cond = []
for k in keys:
    v = sorted(p['F'][k] for p in rows if p['F'].get(k) is not None); n_ = len(v)
    for q in (.3, .5, .7): cond.append((k, v[int((n_ - 1) * q)], 1, f'{k}≥{v[int((n_ - 1) * q)]:.2f}')); cond.append((k, v[int((n_ - 1) * q)], -1, f'{k}≤{v[int((n_ - 1) * q)]:.2f}'))
M_ = {c[3]: frozenset(i for i, p in enumerate(rows) if p['F'].get(c[0]) is not None and (p['F'][c[0]] - c[1]) * c[2] >= 0) for c in cond}
byday = defaultdict(list)
for i, p in enumerate(rows): byday[p['d']].append(i)
def score(ins):
    if len(ins) < 25: return None
    up = dn = 0
    for d, ids in byday.items():
        a = [i for i in ids if i in ins]; b = [i for i in ids if i not in ins]
        if len(a) < 2 or len(b) < 2: continue
        ra = sum(rows[i]['w'] for i in a) / len(a); rb = sum(rows[i]['w'] for i in b) / len(b)
        up += ra > rb; dn += ra < rb
    wr = sum(rows[i]['w'] for i in ins) / len(ins)
    return (up, dn, wr, len(ins))
res = []
names = list(M_)
for a, b in itertools.combinations(names, 2):
    if a.split('≥')[0].split('≤')[0] == b.split('≥')[0].split('≤')[0]: continue
    s = score(M_[a] & M_[b])
    if s and s[0] + s[1] >= 8 and s[2] > W0 / N + 0.1: res.append((s[0] - s[1], s[2], s[3], a, b, s))
res.sort(reverse=True)
print('== 兩參數組合(逐日:組合內贏的比例 > 同一天組合外 的天數多;且整體贏的比例比原始高 10 點以上)')
for z in res[:12]: print(f'  {z[3]} + {z[4]}:{z[2]} 筆 贏 {z[1]:.0%};逐日 較好 {z[5][0]} 天 較差 {z[5][1]} 天')
res3 = []
for z in res[:40]:
    for c in names:
        base = {z[3].split('≥')[0].split('≤')[0], z[4].split('≥')[0].split('≤')[0]}
        if c.split('≥')[0].split('≤')[0] in base: continue
        s = score(M_[z[3]] & M_[z[4]] & M_[c])
        if s and s[0] + s[1] >= 8 and s[2] > W0 / N + 0.15: res3.append((s[0] - s[1], s[2], s[3], z[3], z[4], c, s))
res3 = sorted(set(res3), reverse=True)
print('== 三參數組合')
for z in res3[:12]: print(f'  {z[3]} + {z[4]} + {z[5]}:{z[2]} 筆 贏 {z[1]:.0%};逐日 較好 {z[6][0]} 天 較差 {z[6][1]} 天')
