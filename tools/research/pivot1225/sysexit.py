# 做空規則訊號 套改進版真正的出場(v1zk_live.imp_sim):A 訊號那根收盤進(藍點)B 下一根開盤進 C 反彈站回 VWAP 後再跌破才進(第二次空點)
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
S=pd.read_pickle('short_sigs.pkl'); R=[]
for day,G0 in S.groupby('day'):
    TB=V.read_bars(day,{})
    for s in G0.itertuples():
        code=str(s.code); tb=TB.get(code) or []; T=[r[0] for r in tb]
        if s.t not in T: continue
        k=T.index(s.t); y=V._prev_close(day,code); pb=V._pbar(day,code)
        def run(i,e,ns):
            try: xt,x,why=V.imp_sim(tb,i,-1,e,day,y,ns=ns,pbr=pb if ns else None,osr=(not ns and bool(V.IMP_OS_REV)))
            except Exception as ex: return None
            if not ns and V.IMP_OS_REV: pass
            return dict(xt=xt,x=x,why=why,ret=(e-x)/e*100-0.22)
        out=dict(day=day,code=code,t=s.t,e=s.px)
        for tag,ns in (('新空',True),('原空',False)):
            a=run(k,s.px,ns); b=run(k+1,tb[k+1][1],ns) if k+1<len(tb) else None
            if a: out.update({f'{tag}A_ret':a['ret'],f'{tag}A_why':a['why'],f'{tag}A_xt':a['xt']})
            if b: out.update({f'{tag}B_ret':b['ret']})
        # 第二次空點
        c=np.array([r[4] for r in tb]); h=np.array([r[2] for r in tb]); l=np.array([r[3] for r in tb]); v=np.array([r[5] for r in tb])
        vw=np.cumsum((h+l+c)/3*v)/np.maximum(np.cumsum(v),1)
        up=np.where(c[k+1:k+31]>vw[k+1:k+31])[0]
        if len(up):
            j=k+1+up[0]; dn=np.where(c[j+1:k+46]<vw[j+1:k+46])[0]
            if len(dn):
                j2=j+1+dn[0]; out['C_t']=T[j2]
                for tag,ns in (('新空',True),('原空',False)):
                    r2=run(j2,c[j2],ns)
                    if r2: out.update({f'{tag}C_ret':r2['ret'],f'{tag}C_why':r2['why']})
        R.append(out)
R=pd.DataFrame(R); R.to_pickle('short_sysexit.pkl')
print('IMP_OS_REV=',V.IMP_OS_REV,' 筆數',len(R))
g=R[(R.code=='2327')&(R.day=='2026-12-23')]; print('國巨 12/23:'); print(g.T.to_string())
for tag in ('新空','原空'):
    print(f'\n== 套{tag}出場 ==')
    for nm,X in (('11/24 以前',R[R.day<='2026-11-24']),('11/25 以後',R[R.day>'2026-11-24'])):
        A=X[f'{tag}A_ret']; B=X[f'{tag}B_ret']; C=X[f'{tag}C_ret'].dropna()
        print(f'{nm}: 藍點進 {A.mean():+.2f}%(賺 {(A>0).mean():.0%},{len(A)} 筆)| 下一根開盤進 {B.mean():+.2f}% | 第二次空點 {C.mean():+.2f}%(賺 {(C>0).mean():.0%},{len(C)} 筆)')
    print('藍點進 出場原因:'); print(R.groupby(f'{tag}A_why')[f'{tag}A_ret'].agg(['count','mean']).round(2).sort_values('count',ascending=False).to_string())
