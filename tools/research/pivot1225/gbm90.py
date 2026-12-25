import pandas as pd, numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
exec(open('model.py').read().split("days=sorted")[0])
D=D.join(pd.read_pickle('tgt2.pkl'))
days=sorted(D.day.unique())
for side,cand,tg in (('高點做空','candH','sym_s'),('低點做多','candL','sym_l'),('高點做空','candH','short_ok'),('低點做多','candL','long_ok')):
    C=D[D[cand]]; res={q:[] for q in (0.001,0.005,0.01,0.05)}
    # 輪流:每次拿 4 天當驗證,其他 16 天訓練(5 輪,20 天全部都當過驗證)
    for k in range(5):
        te=set(days[k*4:(k+1)*4]); A=C[~C.day.isin(te)]; B=C[C.day.isin(te)]
        FF=[f for f in F if A[f].nunique()>1]
        m=HistGradientBoostingClassifier(max_depth=4,max_iter=200,learning_rate=.05,min_samples_leaf=200,l2_regularization=1.0).fit(A[FF],A[tg])
        p=m.predict_proba(B[FF])[:,1]; o=np.argsort(-p); y=B[tg].values[o]
        for q in res: n=max(1,int(len(B)*q)); res[q].append((y[:n].sum(),n))
    print(side,tg,'基準 %.2f'%C[tg].mean(),' '.join(f'前{q*100:g}%: {sum(a for a,b in v)/sum(b for a,b in v):.2f}({sum(b for a,b in v)}根)' for q,v in res.items()))
