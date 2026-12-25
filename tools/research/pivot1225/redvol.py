# 空單浮賺 ≥2% 後「紅K收在Ka上」:量能特徵;真翻底(之後 30 根不再破這段的最低點)vs 假(之後破底)
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
E=pd.read_pickle('kd_E.pkl'); E=E[E.combo=='KD0.5']; rows=[]; TBd={}; TMd={}
for r in E.itertuples():
    if r.day not in TBd:
        TBd={r.day:V.read_bars(r.day,{})}; f=f'tickmin/{r.day}.pkl'; TMd={r.day:pd.read_pickle(f) if os.path.exists(f) else None}
    if TMd[r.day] is None: continue
    tb=TBd[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code)
    o=np.array([q[1] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb]); v=np.array([q[5] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float)
    g=TMd[r.day]; g=g[g.code.astype(str)==r.code].set_index('m').reindex(T).fillna(0); bv,sv,bbv=g.bv.values,g.sv.values,g.bbv.values
    i0=int(r.i); end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1)
    for i in range(i0+1,end-1):
        if not (c[i]>ka[i] and c[i]>o[i] and (r.e-l[i0:i+1].min())/r.e*100>=2): continue
        lo=l[i0:i+1].min(); fut=l[i+1:min(end,i+31)+1]
        rows.append(dict(day=r.day,code=r.code,t=T[i],真翻底=bool(len(fut) and fut.min()>=lo),
            量比5=v[i]/max(v[i-5:i].mean(),1),量比20=v[i]/max(v[i-20:i].mean(),1),買賣比=bv[i]/max(sv[i],1),大買=bbv[i],
            買比5=bv[i]/max(bv[i-5:i].mean(),1),實體=(c[i]-o[i])/o[i]*100,離低=(c[i]/lo-1)*100,第幾根紅=None))
        break   # 每筆只看第一根
R=pd.DataFrame(rows); R.to_pickle('redvol.pkl')
print('第一根「浮賺≥2%後紅K站上Ka」',len(R),'個,真翻底',f'{R.真翻底.mean():.0%}')
cols=['量比5','量比20','買賣比','大買','買比5','實體','離低']
print(R.groupby('真翻底')[cols].median().T.round(2).to_string())
for k in ['量比5','量比20','買賣比','買比5']:
    print(k,R.groupby(pd.qcut(R[k],4,duplicates='drop'),observed=True).真翻底.agg(['mean','size']).round(2).values.tolist())
print(R[(R.code=='3704')&(R.day=='2026-12-23')].round(2).to_string(index=False))
