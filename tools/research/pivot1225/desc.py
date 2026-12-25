import pandas as pd, numpy as np
from sklearn.metrics import roc_auc_score
D=pd.read_pickle('all.pkl')
drop={'code','t','day','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','族群檔數','m_加權','m_台指','m_加權Ka','m_加權Kb','m_台指Ka','m_台指Kb','m_寬度','m_寬度Ka','m_寬度Kb','m_寬度今高','m_寬度今低'}
F=[c for c in D.columns if c not in drop and D[c].dtype!=object]
# near pivot ±2
for lab,v in (('H',1),('L',-1)):
    m=np.zeros(len(D),bool); idx=np.where(D.piv15.values==v)[0]
    for k in range(-2,3):
        j=idx+k; j=j[(j>=0)&(j<len(D))]; m[j]=True
    D['near'+lab]=m
print('基準:近高點', D.nearH.mean().round(4),'近低點',D.nearL.mean().round(4),'做空好',D.short_ok.mean().round(3),'做多好',D.long_ok.mean().round(3))
res=[]
for f in F:
    x=D[f]; ok=x.notna()
    if ok.mean()<.7: continue
    try:
        aH=roc_auc_score(D.nearH[ok],x[ok]); aL=roc_auc_score(D.nearL[ok],x[ok]); aS=roc_auc_score(D.short_ok[ok],x[ok]); aLg=roc_auc_score(D.long_ok[ok],x[ok])
    except Exception: continue
    res.append((f,aH,aL,aS,aLg))
R=pd.DataFrame(res,columns=['參數','近高點AUC','近低點AUC','做空好AUC','做多好AUC'])
R['高點分辨']=(R['近高點AUC']-.5).abs(); R['做空分辨']=(R['做空好AUC']-.5).abs()
pd.set_option('display.width',200); pd.set_option('display.max_rows',100)
print(R.sort_values('高點分辨',ascending=False).head(25).round(3).to_string(index=False))
print(R.sort_values('做空分辨',ascending=False).head(25).round(3).to_string(index=False))
R.to_csv('auc.csv',index=False); D.to_pickle('all2.pkl')
