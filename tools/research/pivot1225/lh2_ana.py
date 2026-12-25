# 重做高低點:成功 = 判斷點後先往有利方向走 1.5%(沒先破極點)。11/25 以後開發;內部再分前後兩半看穩不穩
import pandas as pd, numpy as np, glob, warnings; warnings.filterwarnings('ignore')
from sklearn.ensemble import HistGradientBoostingClassifier
A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh2/*.pkl'))],ignore_index=True)
A['半']=np.where(A.day<='2026-12-09','前半','後半')
for side,nm in ((1,'低點(做多)'),(-1,'高點(做空)')):
    X=A[A.side==side].copy(); print(f'\n===== {nm}:候選 {len(X)} 個,成功率 {X.lab.mean():.1%}(前半 {X[X.半=="前半"].lab.mean():.1%} / 後半 {X[X.半=="後半"].lab.mean():.1%})')
    print('  只看當天極值(新高/新低)那種:',f"{X[X.是當天極值==1].lab.mean():.1%}({(X.是當天極值==1).sum()} 個)")
    feats=[c for c in X.columns if c not in ('day','code','side','t_ext','t','lab','mfe','半') and pd.api.types.is_numeric_dtype(X[c])]
    # 單一特徵:四分位最高組 vs 最低組,兩半都同方向的
    res=[]
    for k in feats:
        try: q=pd.qcut(X[k],5,duplicates='drop',labels=False)
        except Exception: continue
        if q.nunique()<4: continue
        g=X.groupby([q,'半']).lab.mean().unstack()
        top=g.iloc[-1]; bot=g.iloc[0]
        d1=top['前半']-bot['前半']; d2=top['後半']-bot['後半']
        if np.sign(d1)==np.sign(d2): res.append((k,min(abs(d1),abs(d2))*np.sign(d1),g.iloc[-1].mean() if d1>0 else g.iloc[0].mean()))
    res.sort(key=lambda r:-abs(r[1]))
    print('  兩半都穩定的特徵(最好那一組的成功率):')
    for k,dd,best in res[:15]: print(f'    {k:14s} 差 {dd:+.1%}  最好組 {best:.1%}')
    # 模型:用前半訓練→後半測;後半訓練→前半測
    Xf=X[feats].astype(float)
    for tr,te in (('前半','後半'),('後半','前半')):
        m=HistGradientBoostingClassifier(max_iter=200,learning_rate=0.05,max_leaf_nodes=15,min_samples_leaf=80).fit(Xf[X.半==tr],X.lab[X.半==tr])
        p=m.predict_proba(Xf[X.半==te])[:,1]; y=X.lab[X.半==te].values; o=np.argsort(-p)
        s=f'  模型 {tr}訓練→{te}測:'
        for pct in (0.05,0.1,0.2): n=int(len(o)*pct); s+=f' 前{int(pct*100)}% 成功 {y[o[:n]].mean():.1%}'
        print(s)
A.to_pickle('lh2_all.pkl')
