# 回補 v2:進場後 出現「殺盤」(離 Kb ≤ −S%,且那根主動賣 ≥ X 倍 前 20 根平均主動賣)→ 之後第一根:收 > Ka、Ka 不再往下、近 3 根沒有大單賣 → 回補;系統出場先到就用系統
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
M=pd.read_pickle('kb_result.pkl'); B=M[M.combo=='V0_cont_t0'].copy()
P=[(1.5,2),(1.5,3),(1.0,3),(2.0,3),(1.5,4)]
res=[]; TBd={}; TMd={}
for r in B.itertuples():
    if r.day not in TBd:
        TBd={r.day:V.read_bars(r.day,{})}; f=f'tickmin/{r.day}.pkl'; TMd={r.day:pd.read_pickle(f) if os.path.exists(f) else None}
    tm=TMd[r.day]
    if tm is None: continue
    tb=TBd[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code)
    g=tm[tm.code.astype(str)==r.code].set_index('m').reindex(T).fillna(0); sv=g.sv.values; bsv=g.bsv.values
    c=np.array([q[4] for q in tb]); pc=[q[4] for q in pb][-40:]; n=len(pc)
    ka=V._ma(pc+list(c),10)[n:]; kb=V._ma(pc+list(c),28)[n:]; i0=int(r.i); xi=T.index(r.xt) if r.xt in T else len(tb)-1
    row=dict(day=r.day,code=r.code,sys=r.ret)
    for S,X in P:
        arm=False; ci=None
        for i in range(i0+1,xi+1):
            av=sv[max(0,i-20):i].mean()
            if (c[i]/kb[i]-1)*100<=-S and av>0 and sv[i]>=X*av: arm=True; continue
            if arm and c[i]>ka[i] and ka[i]>=ka[i-1] and bsv[i-2:i+1].sum()==0: ci=i; break
        k=f'S{S}X{X}'
        if ci is not None and ci<xi: row[k]=(r.e-c[ci])/r.e*100-0.22; row[k+'_t']=T[ci]
        else: row[k]=r.ret; row[k+'_t']=None
    res.append(row)
R=pd.DataFrame(res); R.to_pickle('cover2_res.pkl')
print('國巨:',{k:v for k,v in R[(R.code=='2327')&(R.day=='2026-12-23')].iloc[0].items() if k!='day'})
for nm,Xd in (('≤11/24',R[R.day<='2026-11-24']),('≥11/25',R[R.day>'2026-11-24'])):
    s=f'{nm} {len(Xd)} 筆 系統 {Xd.sys.mean():+.2f}%({(Xd.sys>0).mean():.0%})'
    for S,X in P: k=f'S{S}X{X}'; s+=f' | {k} {Xd[k].mean():+.2f}%({(Xd[k]>0).mean():.0%},觸發 {Xd[k+"_t"].notna().mean():.0%})'
    print(s)
