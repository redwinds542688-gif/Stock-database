# 隨意多:所有「當天新低」低點候選 → 照隨意多規則模擬(下一根開盤買、破低平、浮賺≥3%後整根K在Ka下的黑K平、13:24)→ 標記賺/賠
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
os.makedirs('lh33',exist_ok=True)
for day in sys.argv[1:]:
    out=f'lh33/{day}.pkl'
    if os.path.exists(out): continue
    R=pd.read_pickle(f'lh5/{day}.pkl'); R=R[(R.side==1)&(R.是當天極值>=1)].reset_index(drop=True)
    TB=V.read_bars(day,{}); res=[]; cache={}
    for r in R.itertuples():
        if r.code not in cache:
            tb=TB[r.code]; T=[q[0] for q in tb]; pb=V._pbar(day,r.code)
            o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb])
            pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float)
            cache[r.code]=(T,o,h,l,c,ka,next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1))
        T,o,h,l,c,ka,end=cache[r.code]; i0=T.index(r.t); ie=T.index(r.t_ext); lo=l[ie]; ei=i0+1
        if ei>end or T[ei]>'13:10': res.append(np.nan); continue
        e=o[ei]; x=None
        for q in range(ei,end+1):
            if l[q]<lo: x=lo; break
            if (h[ei:q+1].max()-e)/e*100>=3 and h[q]<ka[q] and c[q]<o[q]: x=c[q]; break
        if x is None: x=c[end]
        res.append((x-e)/e*100-0.22)
    R['r']=res; R=R[R.r.notna()]; R['贏']=(R.r>0).astype('int8'); R.to_pickle(out); print(day,len(R),f'{R.贏.mean():.0%}',flush=True)
