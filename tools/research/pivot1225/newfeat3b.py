# 2026-12-25 13:49 使用者「如果需要 可以再加上合理參數 再找」:新增 逐筆承接 / 恐慌細項(極值價成交量佔比、筆數爆增、每筆張數、最大單、尾 20 秒主動賣買、價差)+ 價位參考(離昨低 / 昨收 / 開盤、今天第幾次創新低、距上次創新低幾根、離今高跌了多少)。
# 原:把「過程參數」加進高 / 低點判定。側 L=最低點、H=最高點;候選 = 創當天新低(高)後第 K 根還沒破
# 過程參數(大環境 / 族群,從極值前 20 根 → 極值 → 第 K 根):大盤量逐步放大、極值那根大盤量跳升、寬度 / 加權 前段走多急、委買賣比水準與變化、族群前段 / 最後 5 根變化、極值後大盤彈多快
import pandas as pd, numpy as np, os, json, sys
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
side=sys.argv[1]; Ks=[int(x) for x in sys.argv[2:]] or [3,5]; sg=-1 if side=='L' else 1
import gc
DAYF=sorted(os.listdir('build_cache')); ALL=[f[:10] for f in DAYF]; FOLD=np.array_split(np.array(ALL),6)
D0=pd.read_pickle('build_cache/'+DAYF[0])
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','族群檔數'}
F=[c for c in D0.columns if c not in skip and D0[c].dtype!=object]; del D0
rows=[]; X0L=[]; XkL=[]; prevD=None
for di,df in enumerate(DAYF):
    D=pd.read_pickle('build_cache/'+df).sort_values(['code','t']).reset_index(drop=True); d0=df[:10]
    TM={}; T2={}
    if os.path.exists(f'tickmin/{d0}.pkl'):
        for (c,),g in pd.read_pickle(f'tickmin/{d0}.pkl').groupby(['code']): TM[(d0,c)]=g.set_index('m')
    if os.path.exists(f'tickmin2/{d0}.pkl'):
        for (c,),g in pd.read_pickle(f'tickmin2/{d0}.pkl').groupby(['code']): T2[(d0,c)]=g.set_index('m')
    PREV={}
    if prevD is not None:
        pdD=prevD.groupby('code').agg(昨低=('l','min'),昨高=('h','max'),昨收=('c','last'))
        for c_,r_ in pdD.iterrows(): PREV[(d0,c_)]=r_
    prevD=D[['code','l','h','c']].copy()
    i0s=[]; iks=[]
    for (d,c),G in D.groupby(['day','code'],sort=False):
        ix=G.index.values; l=G.l.values; h=G.h.values; o=G.o.values; cl=G.c.values; v=G.v.values.astype(float); y=float(G['昨收'].iloc[0]); n=len(G); t=G.t.values
        if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
        tm=TM.get((d,c))
        if tm is not None: A=tm.reindex(t).fillna(0); bv=A.bv.values; sv=A.sv.values; bbv=A.bbv.values; bsv=A.bsv.values
        else: bv=sv=bbv=bsv=np.full(n,np.nan)
        if side=='H': bv,sv=sv,bv          # 高點:「順勢方」= 主動買,「反向方」= 主動賣 → 對調後同一套公式
        t2=T2.get((d,c))
        if t2 is not None: B2=t2.reindex(t); nb=B2['筆數'].values.astype(float); tot=B2['總張'].values.astype(float); mx=B2['最大單'].values.astype(float); spr=B2['價差'].values.astype(float); lo_v=B2['低價量'].values.astype(float); hi_v=B2['高價量'].values.astype(float); lo_n=B2['低價筆數'].values.astype(float); hi_n=B2['高價筆數'].values.astype(float); t20s=B2['尾20賣'].values.astype(float); t20b=B2['尾20買'].values.astype(float)
        else: nb=tot=mx=spr=lo_v=hi_v=lo_n=hi_n=t20s=t20b=np.full(n,np.nan)
        if side=='H': lo_v,hi_v,lo_n,hi_n,t20s,t20b=hi_v,lo_v,hi_n,lo_n,t20b,t20s
        pv_=PREV.get((d,c)); op=G.o.values[0]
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
                prevx=[q for q in range(1,j) if ((side=='L' and P[q]<=run[q] and P[q]<run[q-1]) or (side=='H' and P[q]>=run[q] and P[q]>run[q-1]))]
                e.update({'新_極值價成交量佔比':lo_v[j]/(tot[j]+1e-9),'新_極值價筆數':lo_n[j],'新_筆數對前20':nb[j]/(np.nanmean(nb[j-20:j])+1e-9),
                    '新_每筆張數對前20':(tot[j]/(nb[j]+1e-9))/(np.nanmean(tot[j-20:j]/(nb[j-20:j]+1e-9))+1e-9),'新_最大單對前20最大':mx[j]/(np.nanmax(mx[j-20:j])+1e-9),
                    '新_尾20順勢方佔比':t20s[j]/(tot[j]+1e-9),'新_尾20反向方佔比':t20b[j]/(tot[j]+1e-9),'新_價差對前20':spr[j]/(np.nanmean(spr[j-20:j])+1e-9),
                    '新_後K筆數對極值根':np.nanmean(nb[j+1:k+1])/(nb[j]+1e-9),'新_後K極值價成交量':np.nansum(lo_v[j+1:k+1]),
                    '新_離昨低':(P[j]/pv_['昨低']-1)*100 if pv_ is not None else np.nan,'新_離昨高':(P[j]/pv_['昨高']-1)*100 if pv_ is not None else np.nan,'新_離昨收':(P[j]/pv_['昨收']-1)*100 if pv_ is not None else np.nan,
                    '新_離開盤':(P[j]/op-1)*100,'新_今天第幾次創新極值':len(prevx)+1,'新_距上次創新極值根數':(j-prevx[-1]) if prevx else j,
                    '新_離另一端':((P[j]/h[:j+1].max()-1)*100) if side=='L' else ((P[j]/l[:j+1].min()-1)*100)})
                # 2026-12-25 14:44 使用者「最高點 抓得到 接近目標 再加強看看」:高點專用(低點用鏡像)
                rng_=h[j]-l[j]+1e-9; pj=prevx[-1] if prevx else None
                e.update({'強_極值根影線比':((h[j]-max(o[j],cl[j]))/rng_) if side=='H' else ((min(o[j],cl[j])-l[j])/rng_),
                    '強_極值根收盤位置':((cl[j]-l[j])/rng_) if side=='H' else ((h[j]-cl[j])/rng_),
                    '強_破極值量對上次':(v[j]/(v[pj]+1e-9)) if pj is not None else np.nan,
                    '強_破極值順勢主動對上次':(sv[j]/(sv[pj]+1e-9)) if pj is not None else np.nan,
                    '強_破極值幅度對上次':(abs(P[j]/P[pj]-1)*100) if pj is not None else np.nan,
                    '強_極值根大單反向':(bsv[j] if side=='H' else bbv[j]),'強_後K大單反向':np.nansum((bsv if side=='H' else bbv)[j+1:k+1]),
                    '強_後K大單順勢':np.nansum((bbv if side=='H' else bsv)[j+1:k+1]),
                    '強_離漲跌停':((y*1.1/P[j]-1)*100) if side=='H' else ((P[j]/(y*0.9)-1)*100),
                    '強_前5根創極值次數':sum(1 for q in prevx if q>=j-5),'強_前20根創極值次數':sum(1 for q in prevx if q>=j-20),
                    '強_極值前10根漲跌':(cl[j]/cl[j-10]-1)*100*(-sg)*-1,'強_極值前3根漲跌':(cl[j]/cl[j-3]-1)*100*(-sg)*-1,
                    '強_後K最大反彈對極值':(((h[j+1:k+1].max() if side=='H' else l[j+1:k+1].min())/P[j]-1)*100*(-sg)*-1)})
                rows.append(e); i0s.append(ix[j]); iks.append(ix[k])

    if i0s:
        X0L.append(D.loc[i0s,F].reset_index(drop=True)); XkL.append(D.loc[iks,F].reset_index(drop=True))
    del D,TM,T2; gc.collect(); print(d0,len(rows),flush=True)
R=pd.DataFrame(rows).replace([np.inf,-np.inf],np.nan)
X0=pd.concat(X0L,ignore_index=True).add_prefix('極值根·'); Xk=pd.concat(XkL,ignore_index=True).add_prefix('第K根·')
XD=pd.DataFrame(Xk.values-X0.values,columns=['變化·'+c for c in F]); R=pd.concat([R,X0,Xk,XD],axis=1)
PROC=[c for c in R.columns if c.startswith('過程_')]; NEW=[c for c in R.columns if c.startswith('新_')]; STR=[c for c in R.columns if c.startswith('強_')]; STK=[c for c in R.columns if c.startswith(('量_','主動_'))]+['離極值']; ULT=[c for c in R.columns if c.startswith(('極值根·','第K根·','變化·'))]
print(f'===== {"最低點" if side=="L" else "最高點"}')
for K in Ks:
    S=R[R.K==K].reset_index(drop=True); y=S['真'].values
    print(f'等 {K} 根:候選 {len(S)} 基準 {y.mean():.0%}')
    if K==Ks[-1]:
        au=[]#sorted(((abs(roc_auc_score(y[S[c].notna()],S.loc[S[c].notna(),c])-.5),c,S.loc[y==1,c].median(),S.loc[y==0,c].median()) for c in NEW+STR),reverse=True)
        print('  新參數單項(分辨力 / 真中位 / 假中位):'); [print(f'    {c[2:]:<20} {a+.5:.3f}  真 {m1:+.3f} 假 {m0:+.3f}') for a,c,m1,m0 in au[:0]]
    y_all=S['真'].values
    for nm,cols in (('只用新+加強',NEW+STR+STK),):
        # 2026-12-25 14:40 使用者「就 11/24 當分界 一般檢測 11/25 之後 需要驗證時 再 11/24 之前」:11/25~ 找(訓練),11/24 以前只拿來驗證
        y=y_all; tr=(S.day>'2026-11-24').values; te=~tr
        m=HistGradientBoostingClassifier(max_depth=4,max_iter=300,learning_rate=.04,min_samples_leaf=60,l2_regularization=1.0).fit(S.loc[tr,cols],y[tr])
        Pp=m.predict_proba(S.loc[te,cols])[:,1]; y=y[te]; Sv=S[te]
        o=np.argsort(-Pp); near=(Sv['再破'].values<=0.5)
        for q in (0.05,0.1,0.2):
            tq=Sv.iloc[o[:int(len(Sv)*q)]]
            print(f'    前{int(q*100)}%: {len(tq)} 個 {tq.day.nunique()} 天 嚴格 {tq["真"].mean():.0%} ≤0.5% {(tq["再破"]<=0.5).mean():.0%} ≤1% {(tq["再破"]<=1).mean():.0%} | 訊號時離最高中位 {tq["離極值"].median():.2f}% | 每天 {tq.groupby("day").size().to_dict()}')
        # 開發期(11/25~)自己內部輪流驗證(只在 11/25 以後)
        Sd=S[S.day>'2026-11-24'].reset_index(drop=True); yd=Sd['真'].values; dd=sorted(Sd.day.unique()); FD=np.array_split(np.array(dd),4); Pd=np.zeros(len(Sd))
        for fi in range(4):
            tt=Sd.day.isin(list(FD[fi])).values
            mm=HistGradientBoostingClassifier(max_depth=4,max_iter=300,learning_rate=.04,min_samples_leaf=60,l2_regularization=1.0).fit(Sd.loc[~tt,cols],yd[~tt]); Pd[tt]=mm.predict_proba(Sd.loc[tt,cols])[:,1]
        od=np.argsort(-Pd); print('    開發期內部輪流:',' '.join(f'前{int(q*100)}% 嚴格 {yd[od[:int(len(yd)*q)]].mean():.0%} ≤0.5% {(Sd["再破"].values[od[:int(len(yd)*q)]]<=0.5).mean():.0%}' for q in (0.05,0.1,0.2)))
        print(f'  {nm}(驗證 11/24 以前 {te.sum()} 個,基準 {y.mean():.0%}): AUC {roc_auc_score(y,Pp):.3f} | 嚴格 '+' '.join(f'前{q*100:g}% {y[o[:int(len(y)*q)]].mean():.0%}' for q in (0.02,0.05,0.1))+' | 再破≤0.5% '+' '.join(f'前{q*100:g}% {near[o[:int(len(y)*q)]].mean():.0%}' for q in (0.02,0.05,0.1)),flush=True)
