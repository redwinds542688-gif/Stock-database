# 做空規則:進場後的反彈(逆向最大幅度 MAE)、有沒有站回 VWAP、等反彈失敗再空會不會比較好
import pandas as pd, numpy as np, os
S=pd.read_pickle('short_sigs.pkl'); R=[]
for day,G0 in S.groupby('day'):
    D=pd.read_pickle(f'build_cache/{day}.pkl')[['code','t','h','l','c','離VWAP']]
    for s in G0.itertuples():
        G=D[D.code==s.code].sort_values('t').reset_index(drop=True); k=G.index[G.t==s.t][0]
        h=G.h.values; c=G.c.values; vw=G['離VWAP'].values; n=len(G)
        a=h[k+1:]; mae=(a.max()/s.px-1)*100 if len(a) else 0
        w=min(n,k+31); up=np.where(vw[k+1:w]>0)[0]      # 30 根內收盤站回 VWAP
        stop=np.where(h[k+1:]>=s.hi)[0]                 # 碰到前高
        # 等反彈:30 根內站回 VWAP 後,再收回 VWAP 下 → 第二次空點
        e2=np.nan
        if len(up):
            j=k+1+up[0]; dn=np.where(vw[j+1:w+15]<0)[0]
            if len(dn): e2=(c[j+1+dn[0]]-c[-1])/c[j+1+dn[0]]*100-0.22
        R.append(dict(day=day,code=s.code,ret=s.ret,mae=mae,mae15=(h[k+1:k+16].max()/s.px-1)*100,回VWAP=len(up)>0,碰前高=len(stop)>0,ret2=e2))
R=pd.DataFrame(R); R.to_pickle('short_mae.pkl')
print('國巨 12/23:',R[(R.code.astype(str)=='2327')&(R.day=='2026-12-23')].round(2).to_string(index=False))
print(f'\n全部 {len(R)} 筆:進場後 15 根內最大反彈 中位數 {R.mae15.median():.2f}%,平均 {R.mae15.mean():.2f}%;整天最大反彈 中位數 {R.mae.median():.2f}%')
for nm,X in (('30 根內站回 VWAP',R[R.回VWAP]),('沒站回',R[~R.回VWAP])): print(f'{nm}: {len(X)} 筆({len(X)/len(R):.0%}) 每筆 {X.ret.mean():+.2f}% 賺 {(X.ret>0).mean():.0%}')
X=R[R.回VWAP&R.ret2.notna()]; print(f'站回後再跌破 VWAP 第二次空:{len(X)} 筆 原進場每筆 {X.ret.mean():+.2f}% vs 第二次進場 {X.ret2.mean():+.2f}%(賺 {(X.ret2>0).mean():.0%})')
print(f'進場後碰到前高(停損在前高會被掃):{R.碰前高.mean():.0%},這些原本每筆 {R[R.碰前高].ret.mean():+.2f}%')
for lim in (0.5,1.0,1.5,2.0):
    r=np.where(R.mae>=lim,-lim-0.22,R.ret); print(f'  停損 {lim}%:每筆 {r.mean():+.2f}% 賺 {(r>0).mean():.0%}(被停 {(R.mae>=lim).mean():.0%})')
for nm,X in (('11/24 以前',R[R.day<='2026-11-24']),('11/25 以後',R[R.day>'2026-11-24'])): print(nm,f'回 VWAP 比例 {X.回VWAP.mean():.0%} 每筆 {X.ret.mean():+.2f}%')
