import pandas as pd, numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
import gc; gc.collect()
D=D.sort_values(['day','code','t']).reset_index(drop=True)
g=D.groupby(['day','code'])
D['hh15']=g['h'].rolling(15,min_periods=10).max().reset_index(level=[0,1],drop=True); D['ll15']=g['l'].rolling(15,min_periods=10).min().reset_index(level=[0,1],drop=True)
D['candH']=(D.h>=D.hh15)&D.hh15.notna(); D['candL']=(D.l<=D.ll15)&D.ll15.notna()
drop={'code','t','day','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','族群檔數','m_加權','m_台指','m_加權Ka','m_加權Kb','m_台指Ka','m_台指Kb','m_寬度','m_寬度Ka','m_寬度Kb','m_寬度今高','m_寬度今低','nearH','nearL','hh15','ll15','candH','candL'}
F=[c for c in D.columns if c not in drop and D[c].dtype!=object]
days=sorted(D.day.unique()); tr=days[:14]; te=days[14:]
for side,cand,y,mfe in (('做空(新高候選)','candH','short_ok','mfe_s'),('做多(新低候選)','candL','long_ok','mfe_l')):
    C=D[D[cand]]
    A=C[C.day.isin(tr)]; B=C[C.day.isin(te)]
    FF=[f for f in F if A[f].nunique()>1]
    m=HistGradientBoostingClassifier(max_depth=4,max_iter=200,learning_rate=.05,min_samples_leaf=200,l2_regularization=1.0)
    m.fit(A[FF],A[y]); p=m.predict_proba(B[FF])[:,1]
    print(side,'候選 K 數 訓練',len(A),'驗證',len(B),'基準成功率 訓練 %.3f 驗證 %.3f'%(A[y].mean(),B[y].mean()),'驗證 AUC %.3f'%roc_auc_score(B[y],p))
    B=B.assign(p=p).sort_values('p',ascending=False)
    for q in (0.01,0.05,0.1,0.2,0.5,1.0):
        top=B.head(max(1,int(len(B)*q))); print(f'   分數前 {q*100:>4.0f}%: {len(top):>6} 根 成功率 {top[y].mean():.3f}  近{"高" if "空" in side else "低"}點比例 {top["nearH" if "空" in side else "nearL"].mean():.3f}  之後60分最大順向均 {top[mfe].mean():.2f}%')
