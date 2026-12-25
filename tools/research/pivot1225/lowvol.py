# 2026-12-25 12:37 使用者「真破底 假破底 個股量能應該多參考」:低點前後的個股量能細項(全部從 1 分 K 量算,低點後只用到第 K 根)
import pandas as pd, numpy as np, sys
from sklearn.metrics import roc_auc_score
from sklearn.ensemble import HistGradientBoostingClassifier
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
ALL=sorted(D.day.unique()); K=int(sys.argv[1]) if len(sys.argv)>1 else 5
rows=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    ix=G.index.values; l=G.l.values; h=G.h.values; o=G.o.values; cl=G.c.values; v=G.v.values.astype(float); y=float(G['昨收'].iloc[0]); n=len(G)
    if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
    i0=int(np.argmin(l)); pv=G.piv15.values
    for j in np.where(pv==-1)[0]:
        if j<10 or j+K>=n: continue
        if j==i0: lab=1
        elif l[j]<=l[:j+1].min() and l[j]>l[i0]: lab=0
        else: continue
        pre5=v[j-5:j].mean(); pre20=v[max(0,j-20):j].mean(); day_avg=v[:j].mean()+1e-9; aft=v[j+1:j+K+1]
        up=(cl[j+1:j+K+1]>o[j+1:j+K+1]); dn=~up
        # 下跌段:從低點前最近的 15 根最高點到低點
        k0=max(0,j-15)+int(np.argmax(h[max(0,j-15):j+1])); dseg=v[k0:j+1]
        half=max(1,len(dseg)//2)
        # 之前的低點(破底前的前一個當天低):破底那根量 vs 上一次創低那根量
        prevlows=[q for q in range(1,j) if l[q]<=l[:q+1].min() and l[q]<l[:q].min()]
        vprev=v[prevlows[-1]] if prevlows else np.nan
        rows.append(dict(day=d,code=c,真=lab,
            低點根量_對前5均=v[j]/(pre5+1e-9),低點根量_對前20均=v[j]/(pre20+1e-9),低點根量_對當天均=v[j]/day_avg,
            低點根是近30最大量=float(v[j]>=v[max(0,j-30):j+1].max()),低點根量_對當天最大=v[j]/(v[:j+1].max()+1e-9),
            破底量_對上次破底量=v[j]/(vprev+1e-9) if prevlows else np.nan,
            下跌段後半量_對前半=dseg[half:].mean()/(dseg[:half].mean()+1e-9),下跌段量_對當天均=dseg.mean()/day_avg,
            低點前5根量趨勢=np.polyfit(np.arange(5),v[j-5:j],1)[0]/(pre5+1e-9),
            低點後K根均量_對低點根=aft.mean()/(v[j]+1e-9),低點後K根均量_對前20=aft.mean()/(pre20+1e-9),
            低點後紅K量_對黑K量=(aft[up].mean() if up.any() else 0)/((aft[dn].mean() if dn.any() else 0)+1e-9),
            低點後紅K量佔比=aft[up].sum()/(aft.sum()+1e-9),
            低點後最大量_對低點根=aft.max()/(v[j]+1e-9),
            低點根下影線比=(min(o[j],cl[j])-l[j])/(h[j]-l[j]+1e-9),低點根收盤位置=(cl[j]-l[j])/(h[j]-l[j]+1e-9),
            寬度近30=float(G['m_寬度近30'].iloc[j]),大盤量近15倍=float(G['m_大盤量近15倍'].iloc[j+K])))
R=pd.DataFrame(rows); y=R['真'].values
print(f'真最低 {int(y.sum())} 假底 {int((1-y).sum())}(低點後看 {K} 根)')
res=[]
for c in R.columns[3:]:
    x=R[c]; ok=x.notna()&np.isfinite(x)
    a=roc_auc_score(y[ok],x[ok]); res.append((c,R.loc[ok&(R['真']==1),c].median(),R.loc[ok&(R['真']==0),c].median(),a))
T=pd.DataFrame(res,columns=['量能參數','真最低中位','假底中位','AUC']); T['分']=(T.AUC-.5).abs()
print(T.sort_values('分',ascending=False).round(3).to_string(index=False))
X=R[R.columns[3:]].replace([np.inf,-np.inf],np.nan)
for name,cols in (('只用個股量能',[c for c in X.columns if c not in ('寬度近30','大盤量近15倍')]),('個股量能+大盤(寬度近30、大盤量)',list(X.columns))):
    P=np.zeros(len(y))
    for f in range(5):
        te=R.day.isin(ALL[f*4:(f+1)*4]).values
        m=HistGradientBoostingClassifier(max_depth=3,max_iter=200,learning_rate=.05,min_samples_leaf=40,l2_regularization=1.0).fit(X.loc[~te,cols],y[~te]); P[te]=m.predict_proba(X.loc[te,cols])[:,1]
    o=np.argsort(-P); print(f'{name}: AUC {roc_auc_score(y,P):.3f} | '+' '.join(f'前{int(q*100)}% 準 {y[o[:int(len(y)*q)]].mean():.0%}' for q in (0.05,0.1,0.2,0.3)))
