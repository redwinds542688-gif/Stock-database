# 進場後三條路:有利 / 不利 / 平盤(第 k 根帳面 > +x / < −x / 之間)→ 最後輸贏
import sys, collections
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
x = 0.5
for k in (5, 10, 20, 30):
    B = collections.defaultdict(list)
    for tr in TR:
        if k >= len(tr['X']) or k > tr['cut']: B['已出場'].append(tr['raw']); continue
        p = tr['X'][k]['帳面']; B['有利' if p > x else '不利' if p < -x else '平盤'].append(tr['raw'])
    print(f'第{k:2d}根', '  '.join(f"{n}:{len(v)}筆 輸{sum(r<=0 for r in v)} 均{sum(v)/len(v):+.2f}%" for n, v in sorted(B.items()) if v))
