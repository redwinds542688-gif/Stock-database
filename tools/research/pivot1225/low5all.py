# 使用者「所有究極檢討裡面的參數通通可以應用上去」:真最低 vs 假底,用全部參數:低點那根的值 + 第 1/3/5 根的值 + 第5根−低點根的變化,模型 20 天輪流驗證
import pandas as pd, numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
ALL=sorted(D.day.unique())
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','族群檔數'}
F=[c for c in D.columns if c not in skip and D[c].dtype!=object]
TOP=[];FAKE=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    ix=G.index.values; l=G.l.values; h=G.h.values; y=float(G['昨收'].iloc[0])
    if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
    i0=int(np.argmin(l))
    for j in np.where(G.piv15.values==-1)[0]:
        if j+5>=len(G): continue
        if j==i0: TOP.append(ix[j])
        elif l[j]<=l[:j+1].min() and l[j]>l[i0]: FAKE.append(ix[j])
I=np.array(TOP+FAKE); y=np.r_[np.ones(len(TOP)),np.zeros(len(FAKE))]; day=D.loc[I,'day'].values
def block(off,tag): X=D.loc[I+off,F].reset_index(drop=True); X.columns=[f'{tag}·{c}' for c in F]; return X
X0=block(0,'低點根'); X1=block(1,'第1根'); X3=block(3,'第3根'); X5=block(5,'第5根')
DX=pd.DataFrame(X5.values-X0.values,columns=[f'5根變化·{c}' for c in F])
for name,X in (('只看低點那根',X0),('只看後面5根(第1/3/5根+變化)',pd.concat([X1,X3,X5,DX],axis=1)),('全部(低點根+後面5根)',pd.concat([X0,X1,X3,X5,DX],axis=1))):
    P=np.zeros(len(y))
    for f in range(5):
        te=np.isin(day,ALL[f*4:(f+1)*4])
        m=HistGradientBoostingClassifier(max_depth=4,max_iter=250,learning_rate=.05,min_samples_leaf=40,l2_regularization=1.0).fit(X[~te],y[~te]); P[te]=m.predict_proba(X[te])[:,1]
    o=np.argsort(-P)
    print(f'{name}: 參數 {X.shape[1]} 個 AUC {roc_auc_score(y,P):.3f} | '+' '.join(f'前{int(q*100)}% 準 {y[o[:int(len(y)*q)]].mean():.0%}' for q in (0.05,0.1,0.2,0.3)),flush=True)
print('基準 真最低',f'{y.mean():.0%}',len(TOP),len(FAKE))
