# 時時監控版:套用 6 種進場組合 → 每筆進場後逐根軌跡(個股 + 盤勢,全部從 featdb3 取)→ 時時監控版/軌跡_<日>.json
import json, glob, sys, os
import featdb_load3 as FL
SL = 3.0
MINT = sys.argv[1] if len(sys.argv) > 1 else '00:00'
DIR = ['對昨收', 'Ka斜', 'Kb斜', 'Ka離Kb', '離Ka', '離Kb', 'OBV減Ob', 'OBV減Oc', 'Ob減Oc', 'Oa斜', 'Ob斜', 'Oc斜', '離VWAP', '前5', '前10', '前30', '比加權今', '比加權15', '比加權30']
MDIR = ['加權', '加權近5', '加權近15', '加權離Ka', '加權離Kb', '加權Ka離Kb', '加權Ka斜', '加權Kb斜', '台指', '台指近5', '台指近15', '台指離Ka', '台指Ka離Kb', '台指Ka斜', '台指減加權', '台指減加權斜5', '台指減加權斜15', '台指Ka斜減加權Ka斜']
MBR = ['寬度', '寬度近5', '寬度近15', '寬度離Ka', '寬度Ka離Kb', '寬度Ka斜']
NEU = ['量倍5', '量倍1', '契合度15', '跟動15', '契合度30', '跟動30']
def feat(x, m, sd):
    F = {k: (None if x.get(k) is None else x[k] * sd) for k in DIR}; F.update({k: x.get(k) for k in NEU})
    F['區間位置'] = x['區間位置'] if sd > 0 else (None if x['區間位置'] is None else 1 - x['區間位置'])
    F['離今高'], F['離今低'] = (x['離今高'], x['離今低']) if sd > 0 else (x['離今低'], x['離今高'])
    F['Ka在上'] = None if x.get('Ka在上') is None else x['Ka在上'] * sd; F['Ob在上'] = None if x.get('Ob在上') is None else x['Ob在上'] * sd
    for k in MDIR: F['盤' + k] = None if m.get(k) is None else m[k] * sd
    for k in MBR: F['盤' + k] = None if m.get(k) is None else (m[k] if sd > 0 else (100 - m[k] if k == '寬度' else -m[k]))
    F['盤台指在上'] = None if m.get('台指在上') is None else m['台指在上'] * sd
    return F
ENTRY = {'原多': [('比加權15', '>=', 0.60), ('契合度30', '>=', 0.41), ('OBV減Oc', '>=', 2.27)],
         '原空': [('Ka斜', '>=', 0.14), ('離Kb', '<=', 0.84), ('比加權15', '>=', 0.25)],
         '新多': [('前5', '<=', 0.27), ('量倍5', '<=', 0.55), ('契合度15', '>=', 0.29)],
         '新空': [('前30', '<=', -0.13), ('量倍5', '>=', 0.44), ('Kb斜', '<=', -0.05)],
         '速多': [('前5', '>=', 0.47), ('開盤跳空', '>=', -1.92), ('比加權今', '>=', -1.66)],
         '速空': [('開盤跳空', '<=', -0.16), ('Kb斜', '>=', 0.16), ('前30', '>=', 0.58)]}
ok = lambda F, cs: all(F.get(k) is not None and (F[k] >= v if op == '>=' else F[k] <= v) for k, op, v in cs)
os.makedirs('時時監控版', exist_ok=True); tot = {}
for f in sorted(glob.glob('rt_2026-1*.json')):
    r = json.load(open(f, encoding='utf-8')); day = r['d']; S, M = FL.load(day); seen = set(); out = []
    for s in sorted(r['sigs'], key=lambda s: s['t']):
        if s['t'] < MINT: continue
        if (s['typ'], s['code'], s['sd']) in seen or s['typ'] not in ENTRY: continue
        seen.add((s['typ'], s['code'], s['sd'])); sd = s['sd']; x = S.get((s['code'], s['t']))
        if not x: continue
        F0 = feat(x, M.get(s['t']) or {}, sd); F0['開盤跳空'] = s['E']['開盤跳空'] * sd
        if not ok(F0, ENTRY[s['typ']]): continue
        e = s['e']; path = []; pnl = None; xt = None
        for t in sorted(k[1] for k in S if k[0] == s['code'] and k[1] > s['t'] and k[1] <= '13:24'):
            b = S[(s['code'], t)]; F = feat(b, M.get(t) or {}, sd)
            hi = (b['h'] / e - 1) * 100 if sd > 0 else (1 - b['l'] / e) * 100; lo = (b['l'] / e - 1) * 100 if sd > 0 else -(b['h'] / e - 1) * 100
            path.append(dict(t=t, c=b['c'], 帳面=round((b['c'] / e - 1) * 100 * sd, 3), 最有利=round(hi, 3), 最不利=round(lo, 3), F={k: (round(v, 4) if isinstance(v, float) else v) for k, v in F.items()}))
            if xt is None and lo <= -SL: xt = t; pnl = -SL
        if not path: continue
        if pnl is None: pnl = path[-1]['帳面']; xt = path[-1]['t']
        out.append(dict(d=day, code=s['code'], nm=s['nm'], typ=s['typ'], sd=sd, t=s['t'], e=e, 原始出場=xt, 原始損益=round(pnl, 3), 進場參數=F0, 軌跡=path))
        tot.setdefault(s['typ'], []).append(pnl)
    if MINT != '00:00': json.dump(out, open(f'時時監控版/軌跡930_{day}.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('最早進場', MINT)
for k, v in tot.items(): print(k, len(v), '筆 贏', sum(p > 0 for p in v), f'({sum(p > 0 for p in v) / len(v):.0%})', '平均 %+.2f%%' % (sum(v) / len(v)))
