# 2026-12-25 13:28「繼續」:把「過程參數」加進高 / 低點判定。側 L=最低點、H=最高點;候選 = 創當天新低(高)後第 K 根還沒破
# 過程參數(大環境 / 族群,從極值前 20 根 → 極值 → 第 K 根):大盤量逐步放大、極值那根大盤量跳升、寬度 / 加權 前段走多急、委買賣比水準與變化、族群前段 / 最後 5 根變化、極值後大盤彈多快
import pandas as pd, numpy as np, os, json, sys
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
side=sys.argv[1]; Ks=[int(x) for x in sys.argv[2:]] or [3,5]; sg=-1 if side=='L' else 1
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
ALL=sorted(D.day.unique()); FOLD=np.array_split(np.array(ALL),5)
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','族群檔數'}
F=[c for c in D.columns if c not in skip and D[c].dtype!=object]
TM={}
for d in ALL:
    f=f'tickmin/{d}.pkl'
    if os.path.exists(f):
        for (c,),g in pd.read_pickle(f).groupby(['code']): TM[(d,c)]=g.set_index('m')
rows=[]; i0s=[]; iks=[]
nz=lambda x:np.nan if x is None else x
for (d,c),G in D.groupby(['day','code'],sort=False):
    ix=G.index.values; l=G.l.values; h=G.h.values; o=G.o.values; cl=G.c.values; v=G.v.values.astype(float); y=float(G['昨收'].iloc[0]); n=len(G); t=G.t.values
    if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
    tm=TM.get((d,c))
    if tm is not None: A=tm.reindex(t).fillna(0); bv=A.bv.values; sv=A.sv.values
    else: bv=sv=np.full(n,np.nan)
    if side=='H': bv,sv=sv,bv          # 高點:「順勢方」= 主動買,「反向方」= 主動賣 → 對調後同一套公式
    mk=G['m_加權'].values; wd=G['m_寬度'].values; mv=G['m_大盤量倍1'].values; bs=G['m_大盤委買賣比15'].values; gp=G['族群近15'].values
    P=l if side=='L' else h
    run=np.minimum.accumulate(P) if side=='L' else np.maximum.accumulate(P)
    suf=np.minimum.accumulate(P[::-1])[::-1] if side=='L' else np.maximum.accumulate(P[::-1])[::-1]
    for j in range(20,n-2):
        if side=='L' and not (P[j]<=run[j] and P[j]<run[j-1]): continue
        if side=='H' and not (P[j]>=run[j] and P[j]>run[j-1]): continue
        for K in Ks:
            k=j+K
            if k>=n-1: continue
            if (side=='L' and P[j+1:k+1].min()<P[j]) or (side=='H' and P[j+1:k+1].max()>P[j]): continue
            true=(suf[k+1]>=P[j]) if side=='L' else (suf[k+1]<=P[j])
            rebreak=max(0,(P[j]/suf[k+1]-1)*100) if side=='L' else max(0,(suf[k+1]/P[j]-1)*100)
            mv20=np.nanmean(mv[j-20:j-10]); mv10=np.nanmean(mv[j-10:j])
            e=dict(day=d,code=c,K=K,真=int(true),再破=rebreak,離極值=(cl[k]/P[j]-1)*100*(-sg),
                過程_大盤量_極值根對前20到10=mv[j]/(mv20+1e-9),過程_大盤量_前10對前20到10=mv10/(mv20+1e-9),過程_大盤量_極值根對前10=mv[j]/(mv10+1e-9),
                過程_大盤量_後K對極值根=np.nanmean(mv[j+1:k+1])/(mv[j]+1e-9),
                過程_寬度_前20走=(wd[j]-wd[j-20])*(-sg),過程_寬度_前5走=(wd[j]-wd[j-5])*(-sg),過程_寬度_後K回=(wd[k]-wd[j])*(-sg)*-1,
                過程_加權_前20走=(mk[j]-mk[j-20])*(-sg),過程_加權_後K回=(mk[k]-mk[j])*sg*-1*-1,
                過程_委買賣比_極值=bs[j],過程_委買賣比_前20變化=bs[j]-bs[j-20],過程_委買賣比_後K變化=bs[k]-bs[j],
                過程_族群_前20走=(gp[j]-gp[j-20])*(-sg),過程_族群_最後5走=(gp[j]-gp[j-5])*(-sg),過程_族群_後K回=(gp[k]-gp[j])*sg,
                量_極值根對前20=v[j]/(v[j-20:j].mean()+1e-9),量_後K對極值根=v[j+1:k+1].mean()/(v[j]+1e-9),
                主動_極值根順勢方對前20=sv[j]/(np.nanmean(sv[j-20:j])+1e-9),主動_後K順勢方對極值根=np.nanmean(sv[j+1:k+1])/(sv[j]+1e-9),主動_後K反向方對前20=np.nanmean(bv[j+1:k+1])/(np.nanmean(bv[j-20:j])+1e-9))
            rows.append(e); i0s.append(ix[j]); iks.append(ix[k])
R=pd.DataFrame(rows).replace([np.inf,-np.inf],np.nan)
X0=D.loc[i0s,F].reset_index(drop=True).add_prefix('極值根·'); Xk=D.loc[iks,F].reset_index(drop=True).add_prefix('第K根·')
XD=pd.DataFrame(Xk.values-X0.values,columns=['變化·'+c for c in F]); R=pd.concat([R,X0,Xk,XD],axis=1)
PROC=[c for c in R.columns if c.startswith('過程_')]; STK=[c for c in R.columns if c.startswith(('量_','主動_'))]+['離極值']; ULT=[c for c in R.columns if c.startswith(('極值根·','第K根·','變化·'))]
print(f'===== {"最低點" if side=="L" else "最高點"}')
for K in Ks:
    S=R[R.K==K].reset_index(drop=True); y=S['真'].values
    print(f'等 {K} 根:候選 {len(S)} 基準 {y.mean():.0%}')
    if K==Ks[-1]:
        au=sorted(((abs(roc_auc_score(y[S[c].notna()],S.loc[S[c].notna(),c])-.5),c,S.loc[y==1,c].median(),S.loc[y==0,c].median()) for c in PROC),reverse=True)
        print('  過程參數單項(分辨力 / 真中位 / 假中位):'); [print(f'    {c[3:]:<22} {a+.5:.3f}  真 {m1:+.3f} 假 {m0:+.3f}') for a,c,m1,m0 in au[:12]]
    for nm,cols in (('究極檢討',ULT),('究極檢討+量能主動',ULT+STK),('究極檢討+量能主動+過程',ULT+STK+PROC)):
        Pp=np.zeros(len(y))
        for f in range(5):
            te=S.day.isin(list(FOLD[f])).values
            m=HistGradientBoostingClassifier(max_depth=4,max_iter=300,learning_rate=.04,min_samples_leaf=60,l2_regularization=1.0).fit(S.loc[~te,cols],y[~te]); Pp[te]=m.predict_proba(S.loc[te,cols])[:,1]
        o=np.argsort(-Pp); near=(S['再破'].values<=0.5)
        print(f'  {nm}: AUC {roc_auc_score(y,Pp):.3f} | 嚴格 '+' '.join(f'前{q*100:g}% {y[o[:int(len(y)*q)]].mean():.0%}' for q in (0.02,0.05,0.1))+' | 再破≤0.5% '+' '.join(f'前{q*100:g}% {near[o[:int(len(y)*q)]].mean():.0%}' for q in (0.02,0.05,0.1)),flush=True)
