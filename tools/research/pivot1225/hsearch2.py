# 「個股做頭 + 族群轉弱 + 台指轉弱」子集合:開發期內部輪流 + 11/24 以前驗證,兩段都看
import pandas as pd, numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
def run(R,name):
    R=R.copy().reset_index(drop=True); R['近']=(R['再破']<=0.5).astype(int)
    FE=[c for c in R.columns if c.startswith(('新_','強_','量_','主動_','過程_','第K根·','極值根·'))]+['離極值']
    Dv=R[R.day>'2026-11-24'].reset_index(drop=True); Va=R[R.day<='2026-11-24'].reset_index(drop=True)
    mk=lambda: HistGradientBoostingClassifier(max_depth=3,max_iter=250,learning_rate=.04,min_samples_leaf=40,l2_regularization=2.0)
    # 開發期內部 4 折
    dd=sorted(Dv.day.unique()); F=np.array_split(np.array(dd),4); P=np.zeros(len(Dv))
    for f in F:
        te=Dv.day.isin(list(f)).values; P[te]=mk().fit(Dv.loc[~te,FE],Dv.loc[~te,'近']).predict_proba(Dv.loc[te,FE])[:,1]
    o=np.argsort(-P)
    s1=' '.join(f'前{int(q*100)}% {Dv["真"].values[o[:int(len(Dv)*q)]].mean():.0%}/{Dv["近"].values[o[:int(len(Dv)*q)]].mean():.0%}' for q in (0.1,0.2,0.3))
    Pv=mk().fit(Dv[FE],Dv['近']).predict_proba(Va[FE])[:,1]; ov=np.argsort(-Pv)
    s2=' '.join(f'前{int(q*100)}% {Va["真"].values[ov[:int(len(Va)*q)]].mean():.0%}/{Va["近"].values[ov[:int(len(Va)*q)]].mean():.0%}' for q in (0.1,0.2,0.3))
    print(f'{name}: 基準(開發 {len(Dv)} 個 {Dv["真"].mean():.0%}/{Dv["近"].mean():.0%};驗證 {len(Va)} 個 {Va["真"].mean():.0%}/{Va["近"].mean():.0%})\n   開發期內部(嚴格/近): {s1}\n   11/24 以前驗證(嚴格/近): {s2}',flush=True)
for K in (5,10):
    R=pd.read_pickle(f'hl_H_盤中版K{K}.pkl')
    g=R['第K根·族群近15']; tx=R['第K根·m_台指近15']; wd=R['第K根·m_寬度方向性']
    run(R[g<=0],f'K={K} 族群近15≤0')
    run(R[(g<=0)&(tx<=0)],f'K={K} 族群近15≤0 且 台指近15≤0')
    run(R[(g<=0.2)],f'K={K} 族群近15≤0.2')
    run(R[(g<=-0.2)],f'K={K} 族群近15≤−0.2')
