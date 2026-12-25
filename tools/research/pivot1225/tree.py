import pandas as pd, numpy as np
from sklearn.tree import DecisionTreeClassifier, export_text
exec(open('model.py').read().split("days=sorted")[0])
days=sorted(D.day.unique()); tr=days[:14]; te=days[14:]
for side,cand,y,mfe in (('做空','candH','short_ok','mfe_s'),('做多','candL','long_ok','mfe_l')):
    C=D[D[cand]]; A=C[C.day.isin(tr)]; B=C[C.day.isin(te)]
    FF=[f for f in F if A[f].nunique()>1]
    Af=A[FF].fillna(-999); Bf=B[FF].fillna(-999)
    t=DecisionTreeClassifier(max_depth=3,min_samples_leaf=1500).fit(Af,A[y])
    print('=====',side,'基準 訓練 %.3f 驗證 %.3f'%(A[y].mean(),B[y].mean()))
    print(export_text(t,feature_names=FF,decimals=3,show_weights=False))
    la=t.apply(Af); lb=t.apply(Bf)
    for leaf in sorted(set(la)):
        a=A[y][la==leaf]; b=B[y][lb==leaf]; bm=B[mfe][lb==leaf]
        print(f'  葉 {leaf}: 訓練 {len(a)} 根 成功 {a.mean():.3f} | 驗證 {len(b)} 根 成功 {b.mean() if len(b) else float("nan"):.3f} 順向均 {bm.mean() if len(b) else float("nan"):.2f}%')
