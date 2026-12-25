# 2026-12-25 13:00 使用者「先不用管要平倉還是做多 只要專注找最低點的參數組合與變化」
# 候選:每個創當天新低點,第 K 根(K=1/3/5)還沒破 → 答案:之後到收盤都沒破(= 當天最低)
# 特徵:①究極檢討全部參數(低點根 + 第 K 根 + 變化)②個股量能 ③主動買賣消長 ④族群同步(同族群有幾成也在創新低、族群離自己低點)⑤大盤同步(加權離自己的低點幾根、加權 / 寬度變化)
import pandas as pd, numpy as np, os, json, sys
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
ALL=sorted(D.day.unique()); IND=json.load(open('industry_map.json',encoding='utf-8'))
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','族群檔數'}
F=[c for c in D.columns if c not in skip and D[c].dtype!=object]
TM={}
for d in ALL:
    f=f'tickmin/{d}.pkl'
    if os.path.exists(f):
        for (c,),g in pd.read_pickle(f).groupby(['code']): TM[(d,c)]=g.set_index('m')
# 族群同步:每天每分鐘,每檔「是不是在 3 分鐘內創了當天新低」、「離自己當天低點 %」
D['run_lo']=D.groupby(['day','code']).l.cummin()
D['新低3']=(D.l<=D.run_lo)&(D.groupby(['day','code']).l.shift(1)>D.run_lo.fillna(np.inf)) 
D['新低3']=D.groupby(['day','code'])['新低3'].transform(lambda s:s.rolling(3,min_periods=1).max())
D['離自己低']=(D.c/D.run_lo-1)*100
D['grp']=D.code.map(IND).fillna('NA')
GS=D.groupby(['day','grp','t']).agg(族群創新低比例=('新低3','mean'),族群離自己低=('離自己低','mean'),族群數=('code','size')).reset_index()
D=D.merge(GS,on=['day','grp','t'],how='left')
D.loc[D['族群數']<3,['族群創新低比例','族群離自己低']]=np.nan
Ks=[int(x) for x in sys.argv[1:]] or [3,5]
rows=[]; idxs=[]; idxk=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    tm=TM.get((d,c)); ix=G.index.values
    l=G.l.values; h=G.h.values; o=G.o.values; cl=G.c.values; v=G.v.values.astype(float); y=float(G['昨收'].iloc[0]); n=len(G); t=G.t.values
    if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
    if tm is not None: A=tm.reindex(t).fillna(0); bv=A.bv.values; sv=A.sv.values; bbv=A.bbv.values; bsv=A.bsv.values
    else: bv=sv=bbv=bsv=np.full(n,np.nan)
    mk=G['m_加權'].values; wd=G['m_寬度'].values; gl=G['族群創新低比例'].values; gd=G['族群離自己低'].values
    run=np.minimum.accumulate(l); suf=np.minimum.accumulate(l[::-1])[::-1]
    for j in range(10,n-2):
        if not (l[j]<=run[j] and l[j]<run[j-1]): continue
        prevlows=[q for q in range(1,j) if l[q]<=run[q] and l[q]<run[q-1]]
        for K in Ks:
            k=j+K
            if k>=n-1 or l[j+1:k+1].min()<l[j]: continue
            mw=mk[max(0,j-30):k+1]; okm=~np.isnan(mw)
            mlo=(max(0,j-30)+int(np.nanargmin(mw))) if okm.any() else np.nan
            e=dict(day=d,code=c,K=K,真=int(suf[k+1]>=l[j]),離低點=(cl[k]/l[j]-1)*100,
                量_低點根對前20=v[j]/(v[j-20:j].mean()+1e-9),量_後K對低點根=v[j+1:k+1].mean()/(v[j]+1e-9),量_後K對前20=v[j+1:k+1].mean()/(v[j-20:j].mean()+1e-9),
                量_破底對上次=v[j]/(v[prevlows[-1]]+1e-9) if prevlows else np.nan,
                主動_低點根賣對前20=sv[j]/(np.nanmean(sv[j-20:j])+1e-9),主動_後K賣對低點根=np.nanmean(sv[j+1:k+1])/(sv[j]+1e-9),主動_後K買對前20=np.nanmean(bv[j+1:k+1])/(np.nanmean(bv[j-20:j])+1e-9),
                主動_低點根淨買比=(bv[j]-sv[j])/(bv[j]+sv[j]+1e-9),主動_後K淨買比=(np.nansum(bv[j+1:k+1])-np.nansum(sv[j+1:k+1]))/(np.nansum(bv[j+1:k+1])+np.nansum(sv[j+1:k+1])+1e-9),
                主動_破底賣對上次=sv[j]/(sv[prevlows[-1]]+1e-9) if prevlows else np.nan,主動_後K大單買減賣=np.nansum(bbv[j+1:k+1])-np.nansum(bsv[j+1:k+1]),
                族群_低點時創新低比例=gl[j],族群_第K根創新低比例=gl[k],族群_離自己低變化=gd[k]-gd[j] if not np.isnan(gd[k]-gd[j]) else np.nan,
                大盤_加權低點時差=(mlo-j) if not np.isnan(mlo) else np.nan,大盤_加權從低點變化=mk[k]-mk[j],大盤_寬度從低點變化=wd[k]-wd[j],
                個股_反包=float(cl[k]>h[j]),個股_後K紅K比例=float(np.mean(cl[j+1:k+1]>o[j+1:k+1])),個股_低點根下影比=(min(o[j],cl[j])-l[j])/(h[j]-l[j]+1e-9))
            rows.append(e); idxs.append(ix[j]); idxk.append(ix[k])
R=pd.DataFrame(rows).replace([np.inf,-np.inf],np.nan)
X0=D.loc[idxs,F].reset_index(drop=True).add_prefix('低點根·'); Xk=D.loc[idxk,F].reset_index(drop=True).add_prefix('第K根·')
XD=pd.DataFrame(Xk.values-X0.values,columns=['變化·'+c for c in F])
R=pd.concat([R,X0,Xk,XD],axis=1); R.to_pickle('lowcombo.pkl')
META=['day','code','K','真']
for K in Ks:
    S=R[R.K==K].reset_index(drop=True); y=S['真'].values
    groups={'只用究極檢討(低點根+第K根+變化)':[c for c in S.columns if c.startswith(('低點根·','第K根·','變化·'))],
            '量能+主動+族群+大盤+個股形態':[c for c in S.columns if c.split('_')[0] in ('量','主動','族群','大盤','個股')]+['離低點']}
    groups['全部']=groups['只用究極檢討(低點根+第K根+變化)']+groups['量能+主動+族群+大盤+個股形態']
    print(f'===== 等 {K} 根:候選 {len(S)} 基準真最低 {y.mean():.0%}',flush=True)
    for nm,cols in groups.items():
        P=np.zeros(len(y))
        for f in range(5):
            te=S.day.isin(list(np.array_split(np.array(ALL),5)[f])).values
            m=HistGradientBoostingClassifier(max_depth=4,max_iter=300,learning_rate=.04,min_samples_leaf=60,l2_regularization=1.0).fit(S.loc[~te,cols],y[~te]); P[te]=m.predict_proba(S.loc[te,cols])[:,1]
        S['p_'+nm]=P; o=np.argsort(-P)
        print(f'  {nm}: AUC {roc_auc_score(y,P):.3f} | '+' '.join(f'前{q*100:g}% 準 {y[o[:max(1,int(len(y)*q))]].mean():.0%}' for q in (0.01,0.02,0.05,0.1,0.2)),flush=True)
    S.to_pickle(f'lowcombo_K{K}.pkl')
