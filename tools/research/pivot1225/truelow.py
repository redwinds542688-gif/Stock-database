# 2026-12-25 使用者「盤中低點訊號做出來卻不是最低點 表示訊號是錯誤的」:重做低點訊號。
# 候選:某根創當天新低,之後 K 根都沒再破(K=2/5/10/15/20,等越久越確認);答案:這個低點之後到收盤都沒被跌破(= 真正的當天最低)
# 看:①只靠等待 K 根,準確率多少 ②加上全部參數(模型,20 天輪流驗證)能到多少 ③拿去當空單停利(虛擬 A / B)成績
import pandas as pd, numpy as np, json, re, sys
from sklearn.ensemble import HistGradientBoostingClassifier
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','族群檔數'}
F=[c for c in D.columns if c not in skip and D[c].dtype!=object]
ALL=sorted(D.day.unique())
Ks=[int(x) for x in sys.argv[1:]] or [2,5,10]
rows=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    ix=G.index.values; l=G.l.values; cl=G.c.values; y=G['昨收'].values[0]; n=len(G)
    if y and (l.min()/y-1)*100<=-7.0: continue
    mn=np.minimum.accumulate(l); sufmin=np.minimum.accumulate(l[::-1])[::-1]
    for i in range(1,n-2):
        if not (l[i]<=mn[i] and l[i]<mn[i-1]): continue
        for K in Ks:
            k=i+K
            if k>=n-1: continue
            if l[i+1:k+1].min()<l[i]: continue
            true=sufmin[k+1]>=l[i] if k+1<n else True
            rows.append((ix[k],ix[i],d,c,K,bool(true),(cl[k]/l[i]-1)*100))
R=pd.DataFrame(rows,columns=['idx','ilo','day','code','K','真最低','離低點%'])
print('候選(創新低後 K 根沒破):')
for K in Ks:
    S=R[R.K==K]; print(f'  等 {K:>2} 根: {len(S):>6} 次 真最低 {S["真最低"].mean():.0%}',flush=True)
X=D.loc[R.idx,F].reset_index(drop=True); R=pd.concat([R.reset_index(drop=True),X],axis=1)
R['離低點']=R['離低點%']
for K in Ks:
    S=R[R.K==K].reset_index(drop=True); FF=F+['離低點']; res={q:[0,0] for q in (0.01,0.05,0.1,0.2,0.5)}
    P=np.zeros(len(S))
    for f in range(5):
        te=set(ALL[f*4:(f+1)*4]); m=S.day.isin(te).values
        mdl=HistGradientBoostingClassifier(max_depth=4,max_iter=200,learning_rate=.05,min_samples_leaf=100,l2_regularization=1.0).fit(S.loc[~m,FF],S.loc[~m,'真最低'])
        P[m]=mdl.predict_proba(S.loc[m,FF])[:,1]
        y=S.loc[m,'真最低'].values; o=np.argsort(-P[m])
        for q in res: nq=max(1,int(m.sum()*q)); res[q][0]+=y[o[:nq]].sum(); res[q][1]+=nq
    S['p']=P; S.to_pickle(f'truelow_K{K}.pkl')
    print(f'  等 {K} 根 + 全部參數(20 天輪流驗證):'+' '.join(f'前{int(q*100)}% {a/b:.0%}({b})' for q,(a,b) in res.items()),flush=True)
