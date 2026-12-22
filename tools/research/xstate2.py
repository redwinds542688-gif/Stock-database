# 不看第幾根 / 時間:找「輸單曾經出現、贏單從頭到尾(到出場)都沒出現過」的狀態組合(連 N 根成立)
import sys, itertools, functools
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
LI = [i for i, t in enumerate(TR) if t['raw'] < 0]; WI = [i for i, t in enumerate(TR) if t['raw'] >= 0]
BASE = ['帳面', '盤加權', '盤加權近5', '盤加權近15', '盤台指', '盤台指近5', '盤台指近15', '盤台指減加權', '盤寬度', '盤寬度近5', '盤寬度近15', '量倍5', '量倍1', '離Kb', 'Ka斜', 'OBV減Oc', '比加權15', '比加權今', '離今高', '離今低']
for tr in TR:   # 比進場:跟進場那根比變了多少
    x0 = tr['X'][0]
    for x in tr['X']:
        for k in BASE:
            if isinstance(x.get(k), (int, float)) and isinstance(x0.get(k), (int, float)): x['進場後變' + k] = x[k] - x0[k]
SK = [k for k in BASE + ['變' + k for k in BASE] + ['進場後變' + k for k in BASE] if any(isinstance(x.get(k), (int, float)) for tr in TR[:5] for x in tr['X'])]
print('參數', len(SK), SK)
def hit(m, tr):
    i = first(m); return i is not None and i <= tr['cut']
cand = []
for k in SK:
    for li in LI:
        vs = sorted({round(x[k], 3) for x in TR[li]['X'][:TR[li]['cut'] + 1] if isinstance(x.get(k), (int, float))})
        if len(vs) < 5: continue
        for th in (vs[len(vs) // 20], vs[len(vs) // 10], vs[-1 - len(vs) // 10], vs[-1 - len(vs) // 20]):
            for op in ('<=', '>='):
                m = mk(k, op, th); wh = sum(hit(m[w], TR[w]) for w in WI)
                if hit(m[li], TR[li]) and wh <= len(WI) * 0.3: cand.append((wh, k, op, th))
cand = sorted(set(cand))[:120]
M = {c[1:]: mk(*c[1:]) for c in cand}
res = []
for r in (1, 2, 3):
    for combo in itertools.combinations(M, r):
        if len({c[0] for c in combo}) < r: continue
        ms = [functools.reduce(lambda a, b: a & b, z) for z in zip(*[M[c] for c in combo])]
        wh = [TR[w]['d'][5:] + TR[w]['nm'] for w in WI if hit(ms[w], TR[w])]
        lh = [TR[l]['nm'] for l in LI if hit(ms[l], TR[l])]
        if lh and not wh:
            g = sum(TR[l]['X'][first(ms[l])]['帳面'] - TR[l]['raw'] for l in LI if hit(ms[l], TR[l]))
            res.append((-len(lh), -g, combo, lh, g))
res.sort(key=lambda z: (z[0], z[1]))
print(TYP, '輸單', [TR[l]['d'][5:] + TR[l]['nm'] for l in LI], '贏單', len(WI), '| 贏單從沒出現過的組合', len(res))
for _, _, combo, lh, g in res[:25]: print(' ', ' + '.join(f'{k}{op}{t}' for k, op, t in combo), '→ 輸單', lh, f'提早出合計 {g:+.2f}%')
