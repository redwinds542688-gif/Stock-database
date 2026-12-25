# 空單回補(找低點):進場後 價格曾離 Kb ≤ −S%(拉開)→ 之後第一根 收 > Ka 且 Ka 不再往下 → 回補;和系統出場(imp_sim)誰先到用誰
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
M=pd.read_pickle('kb_result.pkl'); B=M[M.combo=='V0_cont_t0'].copy()
res=[]; TBd={}
for r in B.itertuples():
    if r.day not in TBd: TBd={r.day:V.read_bars(r.day,{})}
    tb=TBd[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code)
    c=np.array([q[4] for q in tb]); l=np.array([q[3] for q in tb]); pc=[q[4] for q in pb][-40:]; n=len(pc)
    ka=V._ma(pc+list(c),10)[n:]; kb=V._ma(pc+list(c),28)[n:]; i0=int(r.i); xi=T.index(r.xt) if r.xt in T else len(tb)-1
    row=dict(day=r.day,code=r.code,t=r.t,e=r.e,sys=r.ret,sys_why=r.why,sys_xt=r.xt,low=(r.e-l[i0+1:xi+1].min())/r.e*100-0.22 if xi>i0 else np.nan)
    for S in (1.0,1.5,2.0):
        arm=False; ci=None
        for i in range(i0+1,xi+1):
            if (c[i]/kb[i]-1)*100<=-S: arm=True
            if arm and c[i]>ka[i] and ka[i]>=ka[i-1]: ci=i; break
        if ci is not None and ci<xi: row[f'S{S}']=(r.e-c[ci])/r.e*100-0.22; row[f'S{S}_t']=T[ci]
        else: row[f'S{S}']=r.ret; row[f'S{S}_t']=None
    res.append(row)
R=pd.DataFrame(res); R.to_pickle('cover_res.pkl')
print('國巨:',R[(R.code=='2327')&(R.day=='2026-12-23')].round(2).to_dict('records'))
for nm,X in (('≤11/24',R[R.day<='2026-11-24']),('≥11/25',R[R.day>'2026-11-24'])):
    s=f'{nm} {len(X)} 筆 系統出場 {X.sys.mean():+.2f}%(賺 {(X.sys>0).mean():.0%})| 理論最低點 {X.low.mean():+.2f}% '
    for S in (1.0,1.5,2.0): s+=f'| 回補S{S} {X[f"S{S}"].mean():+.2f}%({(X[f"S{S}"]>0).mean():.0%},觸發 {X[f"S{S}_t"].notna().mean():.0%})'
    print(s)
