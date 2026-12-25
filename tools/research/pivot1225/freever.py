# 隨意多空版(獨立,不套改進版出場):空 = 藍點 → 碰 Kb 收在下且離 Kb ≤0.5%;出場 = 停損(過藍點時當天高)/ 站上 Ka 長紅 / 低點後五根 / 13:24
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
from low5k import feats
E=pd.read_pickle('kd_E.pkl'); E=E[E.combo=='KD0.5']; S=pd.read_pickle('short_sigs.pkl')
RED=[None,('pct',0.8),('pct',1.0),('pct',1.2),('pct',1.5),('mul',4),('mul',5)]
R=[]; TBd={}; TMd={}; MAE=[]
for r in E.itertuples():
    if r.day not in TBd:
        TBd={r.day:V.read_bars(r.day,{})}; f=f'tickmin/{r.day}.pkl'; TMd={r.day:pd.read_pickle(f) if os.path.exists(f) else None}
    tb=TBd[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code)
    o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); c=np.array([q[4] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float)
    k=T.index(r.sig); dh=h[:k+1].max(); i0=int(r.i); end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1)
    body=np.abs(c-o)
    F=feats(r.day,r.code,i0,end,TBd[r.day],TMd[r.day]) if TMd[r.day] is not None else []
    low=next((T.index(f['確認']) for f in F if f['後5買賣比']>=1.5 and f['後5大賣']<=0 and f['收上Ka'] and f['Ka拐上'] and f['離Kb低']>=-1.2),None)
    row=dict(day=r.day,code=r.code,t=r.t,e=r.e); MAE.append((h[i0+1:end+1].max()/r.e-1)*100)
    for red in RED:
        for uselow in (False,True):
            x=None; why=''
            for i in range(i0+1,end+1):
                if uselow and low is not None and i==low: x=c[i]; why='低點'; break
                if red:
                    big=(body[i]/o[i]*100>=red[1]) if red[0]=='pct' else (body[i]>=red[1]*max(body[max(0,i-20):i].mean(),1e-9))
                    if c[i]>ka[i] and c[i]>o[i] and big: x=c[i]; why='長紅'; break
            if x is None: x=c[end]; why='收盤'
            key=f'{"無長紅" if not red else red[0]+str(red[1])}{"+低點" if uselow else ""}'
            row[key]=(r.e-x)/r.e*100-0.22; row[key+'_why']=why
    R.append(row)
R=pd.DataFrame(R); R['mae']=MAE; R.to_pickle('freever_nostop.pkl')
keys=[c for c in R.columns if not c.endswith('_why') and c not in ('day','code','t','e')]
for k in keys:
    s=f'{k:14s}'
    for p,X in (('≤11/24',R[R.day<='2026-11-24']),('≥11/25',R[R.day>'2026-11-24'])): s+=f' | {p} {len(X)} 筆 {X[k].mean():+.2f}% 賺 {(X[k]>0).mean():.0%}'
    s+=' | '+' '.join(f'{a}{b}' for a,b in R[k+'_why'].value_counts().items()); print(s)
print(R[(R.day=='2026-12-23')&R.code.isin(['3704','2327','2481','3026'])][['code']+[k for k in keys if k in ('無長紅+低點','pct0.8+低點','pct1.0+低點','mul4+低點')]].round(2).to_string(index=False))

for k in ('無長紅','pct1.0','pct1.2'):
    print(k,'最差 5 筆',R[k].nsmallest(5).round(2).tolist(),' 進場後最大逆向 中位/最大',round(R.mae.median(),2),round(R.mae.max(),2))
