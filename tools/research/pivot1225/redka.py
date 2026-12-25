# 空單期間:收 > Ka、紅 K、實體長(≥ X% 或 ≥ M 倍前 20 根平均實體)→ 該根收盤平倉;系統出場先到用系統。選:只在浮賺時才套
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
M=pd.read_pickle('kd_result.pkl'); B=M[M.combo=='KD0.5'].copy()
P=[('pct',0.8),('pct',1.0),('pct',1.5),('mul',2),('mul',3),('mul',4)]
R=[]; TBd={}
for r in B.itertuples():
    if r.day not in TBd: TBd={r.day:V.read_bars(r.day,{})}
    tb=TBd[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code)
    o=np.array([q[1] for q in tb]); c=np.array([q[4] for q in tb]); l=np.array([q[3] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float)
    body=np.abs(c-o); i0=int(r.i); xi=T.index(r.xt) if r.xt in T else len(T)-1
    row=dict(day=r.day,code=r.code,t=r.t,e=r.e,sys=r.ret,sys_xt=r.xt)
    for kind,th in P:
        for prof in (False,True):
            k=f'{kind}{th}{"賺才" if prof else ""}'; hit=None
            for i in range(i0+1,xi+1):
                big=(body[i]/o[i]*100>=th) if kind=='pct' else (body[i]>=th*max(body[max(0,i-20):i].mean(),1e-9))
                if c[i]>ka[i] and c[i]>o[i] and big and (not prof or l[i0+1:i+1].min()<r.e*0.99):
                    hit=i; break
            if hit is not None and hit<xi: row[k]=(r.e-c[hit])/r.e*100-0.22; row[k+'_t']=T[hit]
            else: row[k]=r.ret; row[k+'_t']=None
    R.append(row)
R=pd.DataFrame(R); R.to_pickle('redka_res.pkl')
print('合勤控/國巨/強茂/禾伸堂:'); print(R[(R.day=='2026-12-23')&R.code.isin(['3704','2327','2481','3026'])][['code','sys']+[c for c in R.columns if c.endswith('_t')]].to_string(index=False))
for kind,th in P:
    for prof in (False,True):
        k=f'{kind}{th}{"賺才" if prof else ""}'; s=f'{k:10s}'
        for p,X in (('≤11/24',R[R.day<='2026-11-24']),('≥11/25',R[R.day>'2026-11-24'])): s+=f' | {p} 系統 {X.sys.mean():+.2f}% → {X[k].mean():+.2f}%(賺 {(X[k]>0).mean():.0%},觸發 {X[k+"_t"].notna().mean():.0%})'
        print(s)
