# 加「打底」:低點前 10 根,最低價離這個低點 ≤ 0.5% 的根數(橫盤打底 vs V 型急殺);組合條件看真低比例(兩段)
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
C=pd.read_pickle('lowdiff.pkl'); TBd={}; base=[]
for r in C.itertuples():
    if r.day not in TBd: TBd={r.day:V.read_bars(r.day,{})}
    tb=TBd[r.day][r.code]; T=[q[0] for q in tb]; i=T.index(r.低點); l=np.array([q[3] for q in tb])
    base.append(int(((l[max(0,i-10):i]/r.低-1)*100<=0.5).sum()))
C['打底根數']=base; C.to_pickle('lowdiff2.pkl')
print('打底根數 中位 真/假:',C.groupby('真低').打底根數.median().to_dict())
print(C.groupby(pd.cut(C.打底根數,[-1,0,1,2,4,10]),observed=True).真低.agg(['mean','size']).round(2).to_string())
def show(nm,m):
    s=f'{nm}: {m.sum()} 個 真低 {C[m].真低.mean():.0%}'
    for p,X in (('≤11/24',C[m&(C.day<='2026-11-24')]),('≥11/25',C[m&(C.day>'2026-11-24')])): s+=f' | {p} {len(X)} 個 {X.真低.mean():.0%}'
    print(s)
base4=(C.後5買賣比>=1.5)&(C.後5大賣<=0)&C.收上Ka&C.Ka拐上
show('原四條',base4)
for b in (2,3,4): show(f'原四條+打底≥{b}',base4&(C.打底根數>=b))
for b in (2,3): show(f'買賣比≥1.2+站上Ka+打底≥{b}',(C.後5買賣比>=1.2)&C.收上Ka&(C.打底根數>=b))
show('原四條+離Kb≥-1.2',base4&(C.離Kb低>=-1.2))
show('原四條+打底≥2+離Kb≥-1.2',base4&(C.打底根數>=2)&(C.離Kb低>=-1.2))
print(C[((C.code=='2481')|(C.code=='2327'))&(C.day=='2026-12-23')][['code','低點','真低','打底根數']].to_string(index=False))
