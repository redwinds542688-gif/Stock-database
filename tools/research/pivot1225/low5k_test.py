# 回補:空單期間 低點候選(創新低、5 根沒破)→ 第 5 根收完時,後 5 根 主動買/賣 ≥ BR、後 5 根大單賣 ≤ 0、收在 Ka 上(+ 選 Ka 拐上)→ 回補;系統出場先到用系統
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
from low5k import feats
M=pd.read_pickle('kb_result.pkl'); B=M[M.combo=='V0_cont_t0']
P=[(1.5,True,True),(1.5,True,False),(1.2,True,True),(2.0,True,True),(1.5,False,True),(1.0,True,True)]
R=[]; TBd={}; TMd={}; CAND=[]
for r in B.itertuples():
    if r.day not in TBd:
        TBd={r.day:V.read_bars(r.day,{})}; f=f'tickmin/{r.day}.pkl'; TMd={r.day:pd.read_pickle(f) if os.path.exists(f) else None}
    if TMd[r.day] is None: continue
    T=[q[0] for q in TBd[r.day][r.code]]; i0=int(r.i); xi=T.index(r.xt) if r.xt in T else len(T)-1
    F=feats(r.day,r.code,i0,xi,TBd[r.day],TMd[r.day]); lowall=min([q[3] for q in TBd[r.day][r.code]][i0+1:xi+1]) if xi>i0 else None
    for f in F: f.update(day=r.day,code=r.code,真低=abs(f['低']-lowall)<1e-6); CAND.append(f)
    row=dict(day=r.day,code=r.code,sys=r.ret)
    for br,nobs,kaup in P:
        k=f'BR{br}{"無大賣" if nobs else ""}{"Ka上" if kaup else ""}'; hit=None
        for f in F:
            if f['後5買賣比']>=br and (not nobs or f['後5大賣']<=0) and f['收上Ka'] and (not kaup or f['Ka拐上']): hit=f; break
        row[k]=(r.e-hit['確認價'])/r.e*100-0.22 if hit else r.ret; row[k+'_t']=hit['確認'] if hit else None
    R.append(row)
R=pd.DataFrame(R); C=pd.DataFrame(CAND); R.to_pickle('low5k_res.pkl'); C.to_pickle('low5k_cand.pkl')
print('國巨:',{k:v for k,v in R[(R.code=='2327')&(R.day=='2026-12-23')].iloc[0].items() if k.endswith('_t') or k=='sys'})
print(f'候選低點 {len(C)} 個,其中真低點 {C.真低.mean():.0%}')
for br,nobs,kaup in P:
    m=(C.後5買賣比>=br)&((C.後5大賣<=0)|(not nobs))&C.收上Ka&(C.Ka拐上|(not kaup))
    k=f'BR{br}{"無大賣" if nobs else ""}{"Ka上" if kaup else ""}'
    s=f'{k}: 命中候選 {m.sum()} 個,是真低點 {C[m].真低.mean():.0%}'
    for nm,X in (('≤11/24',R[R.day<='2026-11-24']),('≥11/25',R[R.day>'2026-11-24'])): s+=f' | {nm} 系統 {X.sys.mean():+.2f}% → {X[k].mean():+.2f}%({(X[k]>0).mean():.0%},觸發 {X[k+"_t"].notna().mean():.0%})'
    print(s)
