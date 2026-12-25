# 同樣的規則,改用「盤中版」資料(不事先拿掉整天超過 +7% 的股票)重新驗證 + 精簡組模型
import pandas as pd, numpy as np, sys
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
fn=sys.argv[1] if len(sys.argv)>1 else 'hl_H_盤中版.pkl'
R=pd.read_pickle(fn); R['近']=(R['再破']<=0.5).astype(int)
Dv=R[R.day>'2026-11-24']; Va=R[R.day<='2026-11-24']
print(fn,'開發期',len(Dv),f'基準 {Dv["真"].mean():.0%}','| 驗證期',len(Va),f'基準 {Va["真"].mean():.0%}')
RULES=[[('強_離漲跌停','<',4.224),('離極值','>',0.97)],
       [('強_後K最大反彈對極值','<',-0.237),('強_離漲跌停','<',4.224),('新_離另一端','>',4.762)],
       [('強_離漲跌停','<',4.224),('新_離另一端','>',5.365),('離極值','>',0.97)],
       [('強_後K最大反彈對極值','<',-0.154),('強_離漲跌停','<',4.224),('離極值','>',0.97)],
       [('強_破極值幅度對上次','>',0.463),('新_離昨收','>',4.796),('離極值','>',0.97)]]
for r in RULES:
    out=[]
    for X,nm in ((Dv,'開發'),(Va,'驗證')):
        m=np.ones(len(X),bool)
        for f,op,th in r: m&=((X[f]>th) if op=='>' else (X[f]<th)).fillna(False).values
        out.append(f'{nm} 嚴格 {X["真"].values[m].mean() if m.sum() else float("nan"):.0%} 近 {X["近"].values[m].mean() if m.sum() else float("nan"):.0%}({m.sum()} 次)')
    print(' | '.join(out),'|',' 且 '.join(f'{f.split("_",1)[-1]} {op} {th}' for f,op,th in r))
FE=[c for c in R.columns if c.startswith(('新_','強_','量_','主動_'))]+['離極值']
m=HistGradientBoostingClassifier(max_depth=4,max_iter=300,learning_rate=.04,min_samples_leaf=60,l2_regularization=1.0).fit(Dv[FE],Dv['真'])
P=m.predict_proba(Va[FE])[:,1]; o=np.argsort(-P); y=Va['真'].values; nr=Va['近'].values
print(f'精簡組模型 驗證 AUC {roc_auc_score(y,P):.3f} | '+' '.join(f'前{int(q*100)}% 嚴格 {y[o[:int(len(y)*q)]].mean():.0%} 近 {nr[o[:int(len(y)*q)]].mean():.0%}' for q in (0.05,0.1,0.2)))
