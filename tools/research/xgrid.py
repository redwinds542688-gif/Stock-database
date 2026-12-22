# 用進場後變化欄位做門檻網格;印每組 筆數/總差/誤砍 與觸發明細
import sys, json, itertools, functools
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
BASE = ['帳面', '盤加權', '盤台指', '盤寬度', '量倍5', '量倍1', '離Kb', 'Ka斜', 'OBV減Oc', '比加權15', '比加權今', '離今高', '離今低', '盤台指減加權', '盤台指近15', '盤加權近15', '盤寬度近15']
for tr in TR:
    x0 = tr['X'][0]
    for x in tr['X']:
        for k in BASE:
            if isinstance(x.get(k), (int, float)) and isinstance(x0.get(k), (int, float)): x['進場後變' + k] = x[k] - x0[k]
CH = json.loads(sys.argv[3]); SHOW = '--show' in sys.argv
for combo in itertools.product(*[[(k, op, t) for t in ths] for k, op, ths in CH]):
    ms = [functools.reduce(lambda a, b: a & b, z) for z in zip(*[mk(*c) for c in combo])]
    r = ev_exit(ms)
    hits = [f"{TR[j]['d'][5:]}{TR[j]['nm']}({TR[j]['X'][first(m)]['帳面']:+.2f}←{TR[j]['raw']:+.2f})" for j, m in enumerate(ms) if first(m) is not None and first(m) <= TR[j]['cut'] and not (first(m) == TR[j]['cut'] and TR[j]['stop'])]
    print(' + '.join(f'{k}{op}{t}' for k, op, t in combo), f'→ {r[1]}筆 總差{r[0]:+.2f}% 誤{r[2]}', ' '.join(hits) if SHOW or r[2] else '')
