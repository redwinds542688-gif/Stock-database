# 盤中版最高點「再找」:①只在大環境轉弱 / 族群轉弱時判定(子集合)②用「≤0.5% 近」當學習目標 ③等 10 根 → 11/25~ 訓練、11/24 以前驗證
import pandas as pd, numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
def ev(R,name,target='真'):
    R=R.copy(); R['近']=(R['再破']<=0.5).astype(int)
    Dv=R[R.day>'2026-11-24']; Va=R[R.day<='2026-11-24']
    if len(Va)<80 or len(Dv)<150: print(name,'樣本太少',len(Dv),len(Va)); return
    FE=[c for c in R.columns if c.startswith(('新_','強_','量_','主動_','過程_','第K根·','極值根·'))]+['離極值']
    m=HistGradientBoostingClassifier(max_depth=3,max_iter=250,learning_rate=.04,min_samples_leaf=50,l2_regularization=2.0).fit(Dv[FE],Dv[target])
    P=m.predict_proba(Va[FE])[:,1]; o=np.argsort(-P); y=Va['真'].values; nr=Va['近'].values
    print(f'{name}: 開發 {len(Dv)} / 驗證 {len(Va)} 基準 嚴格 {y.mean():.0%} 近 {nr.mean():.0%} | AUC {roc_auc_score(y,P):.3f} | '+' '.join(f'前{int(q*100)}% 嚴格 {y[o[:max(1,int(len(y)*q))]].mean():.0%} 近 {nr[o[:max(1,int(len(y)*q))]].mean():.0%}' for q in (0.05,0.1,0.2,0.3)),flush=True)
for K in (5,10):
    R=pd.read_pickle(f'hl_H_盤中版K{K}.pkl')
    ev(R,f'K={K} 全部')
    R['近']=(R['再破']<=0.5).astype(int); ev(R,f'K={K} 全部(學「近」)',target='近')
    for col,th,nm in (('第K根·m_寬度方向性',-0.1,'寬度方向性≤−0.1'),('第K根·m_寬度方向性',0.0,'寬度方向性≤0'),('第K根·m_加權近15',0.0,'加權近15≤0'),('第K根·族群近15',0.0,'族群近15≤0'),('第K根·m_台指近15',0.0,'台指近15≤0')):
        if col in R: ev(R[R[col]<=th],f'K={K} 只在 {nm}')
