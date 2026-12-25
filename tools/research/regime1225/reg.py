import lib,sys
from collections import defaultdict
def e_at(MX,te,W=60,step=1):
    ts=[t for t in sorted(MX) if t<=te][-W-1:][::step]
    xs=[MX[t] for t in ts]; return lib.eff(xs) if len(xs)>=10 else None
for f in ('bt_fill.json','bt_fill_a.json'):
    T=lib.trades('/home/claude/stock-database/app/'+f); rows=[]
    for t in T:
        MX=lib.ix(t['day']); e=e_at(MX,t['te'],60,5)
        rows.append((e,t['vnet'],t['te']))
    rows=[r for r in rows if r[0] is not None]; rows.sort()
    n=len(rows); q=[rows[int(n*k/4)][0] for k in (1,2,3)]
    print(f, n,'筆 四分位界', [round(x,2) for x in q])
    for k in range(4):
        part=rows[int(n*k/4):int(n*(k+1)/4)]
        print(f'  效率 {part[0][0]:.2f}~{part[-1][0]:.2f}: {len(part)} 筆 每筆 {sum(r[1] for r in part)/len(part):+,.0f} 賺比例 {100*sum(r[1]>0 for r in part)/len(part):.0f}%')
