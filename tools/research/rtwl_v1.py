# 時時監控版:同一天、同進場方式,贏單 vs 輸單 → 進場後各數值怎麼變(進場、之後第 1/3/5/10/20/40 根、到最有利那根、出場那根)
# 只是描述走勢用,不是規則;中位數先每天算,再取各天中位數;n = 有贏也有輸的天數
import json, glob, sys, statistics, collections
TYP = sys.argv[1]
T = []
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')): T += [t for t in json.load(open(f, encoding='utf-8')) if t['typ'] == TYP]
K = ['帳面', '對昨收', '離Kb', '離Ka', 'Ka離Kb', 'Ka斜', 'Kb斜', '離VWAP', 'OBV減Ob', 'OBV減Oc', 'Ob減Oc', 'Oa斜', 'Ob斜', '量倍5', '比加權今', '比加權15', '契合度15', '跟動15',
     '盤加權', '盤加權近15', '盤加權離Kb', '盤加權Ka斜', '盤台指', '盤台指減加權', '盤台指減加權斜5', '盤寬度', '盤寬度近15']
PT = [0, 1, 3, 5, 10, 20, 40, '最有利', '出場']
def at(t, p):
    P = t['軌跡']; cut = next((i for i, b in enumerate(P) if b['t'] == t['原始出場']), len(P) - 1)
    if p == '出場': i = cut
    elif p == '最有利': i = max(range(cut + 1), key=lambda j: P[j]['帳面'])
    elif p == 0: return dict(t['進場參數'], 帳面=0.0)
    else:
        i = p - 1
        if i > cut: return None
    return dict(P[i]['F'], 帳面=P[i]['帳面'])
D = collections.defaultdict(lambda: {'贏': [], '輸': []})
for t in T: D[t['d']]['贏' if t['原始損益'] > 0 else '輸'].append(t)
days = [d for d, g in D.items() if g['贏'] and g['輸']]
out = [f'== {TYP}:贏 {sum(len(g["贏"]) for g in D.values())} 筆 / 輸 {sum(len(g["輸"]) for g in D.values())} 筆;同日可比 {len(days)} 天(數值已轉成「對這個方向有利為正」)']
for k in K:
    line = f'{k:<12}'
    for p in PT:
        w = []; l = []
        for d in days:
            a = [x[k] for x in (at(t, p) for t in D[d]['贏']) if x and isinstance(x.get(k), (int, float))]
            b = [x[k] for x in (at(t, p) for t in D[d]['輸']) if x and isinstance(x.get(k), (int, float))]
            if a: w.append(statistics.median(a))
            if b: l.append(statistics.median(b))
        line += f' | {str(p):>3} 贏{statistics.median(w):+7.2f} 輸{statistics.median(l):+7.2f}' if w and l else f' | {str(p):>3}     --'
    out.append(line)
# 輸單逐筆:進場後怎麼走
out.append('\n-- 輸單逐筆(進場 → 第5根 → 第10根 → 出場:帳面 / 離Kb / Ka斜 / 比加權15 / 盤加權)')
for t in sorted(T, key=lambda t: t['原始損益']):
    if t['原始損益'] > 0: continue
    s = []
    for p in (0, 5, 10, '出場'):
        x = at(t, p)
        if x: s.append(f"{x.get('帳面', 0):+.1f}/{x.get('離Kb') or 0:+.1f}/{x.get('Ka斜') or 0:+.2f}/{x.get('比加權15') or 0:+.1f}/{x.get('盤加權') or 0:+.1f}")
    out.append(f"  {t['d'][5:]} {t['nm']:<6}{t['t']} 結果{t['原始損益']:+.2f}%  " + ' → '.join(s))
open(f'時時監控版/贏輸走勢_{TYP}.txt', 'w', encoding='utf-8').write('\n'.join(out)); print('\n'.join(out))
