# 補「極點後五根的變化」:所有參數 Δ(判斷點 − 極點)+ 第 1~5 根逐根漲跌 / 量比 / 主動買賣比;並算正解(整天最高/最低,沒破 ±7%)
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
FUT={'piv15','piv10','short_ok','long_ok','mfe_s','mfe_l'}
os.makedirs('lh5',exist_ok=True)
for day in sys.argv[1:]:
    f=f'lh5/{day}.pkl'
    if os.path.exists(f): continue
    R=pd.read_pickle(f'lh2/{day}.pkl')
    D=pd.read_pickle(f'build_cache/{day}.pkl'); D['code']=D.code.astype(str)
    num=[c for c in D.columns if c not in FUT and c not in ('code','t','day') and pd.api.types.is_numeric_dtype(D[c])]
    DI=D.set_index(['code','t'])[num].astype('float32')
    a=DI.reindex(list(zip(R.code,R.t))).values; b=DI.reindex(list(zip(R.code,R.t_ext))).values
    dlt=pd.DataFrame((a-b),columns=[c+'_Δ5' for c in num]).astype('float32')
    TB=V.read_bars(day,{}); tmf=f'tickmin/{day}.pkl'; TM=pd.read_pickle(tmf) if os.path.exists(tmf) else None
    if TM is not None: TM['code']=TM.code.astype(str)
    ext=[]; dH=[]; dL=[]; cache={}
    for r in R.itertuples():
        if r.code not in cache:
            tb=TB.get(r.code); y=V._prev_close(day,r.code); T=[q[0] for q in tb]
            g=TM[TM.code==r.code].set_index('m').reindex(T).fillna(0) if TM is not None else None
            cache[r.code]=(T,np.array([q[4] for q in tb]),np.array([q[5] for q in tb]),g.bv.values if g is not None else np.zeros(len(T)),g.sv.values if g is not None else np.zeros(len(T)),y,(max(q[2] for q in tb)/y-1)*100,(min(q[3] for q in tb)/y-1)*100)
        T,c,v,bv,sv,y,hh,ll=cache[r.code]; i=T.index(r.t_ext); s=r.side; av=max(v[max(0,i-20):i].mean(),1)
        row={}
        for k in range(1,6):
            row[f'第{k}根漲跌']=s*(c[i+k]/c[i+k-1]-1)*100; row[f'第{k}根量比']=v[i+k]/av
            row[f'第{k}根主動比']=(bv[i+k]/max(sv[i+k],1)) if s==1 else (sv[i+k]/max(bv[i+k],1))
        row['五根收盤連續順向']=int(all(s*(c[i+k]-c[i+k-1])>=0 for k in range(1,6)))
        row['五根量遞增']=int(all(v[i+k]>=v[i+k-1] for k in range(2,6)))
        ext.append(row); dH.append(hh); dL.append(ll)
    E=pd.DataFrame(ext)
    R=pd.concat([R.reset_index(drop=True),dlt,E],axis=1); R['dH']=dH; R['dL']=dL
    R['正解']=np.where(R.side==-1,(abs(R.極點對昨收-R.dH)<0.02)&(R.dH<7),(abs(R.極點對昨收-R.dL)<0.02)&(R.dL>-7)).astype('int8')
    for col in R.columns:
        if R[col].dtype=='float64': R[col]=R[col].astype('float32')
    R.to_pickle(f); print(day,len(R),R.shape[1],flush=True)
