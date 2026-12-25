# ①「最低點」放寬:之後再破也不超過 0.3% / 0.5% / 1%(在最低點附近也算對)② 最重要的參數組合(淺樹,看得懂)
import pandas as pd, numpy as np
from sklearn.tree import DecisionTreeClassifier, export_text
D=pd.read_pickle('all2.pkl')[['day','code','t','h','l']].sort_values(['day','code','t']).reset_index(drop=True)
out={3:[],5:[]}
for (d,c),G in D.groupby(['day','code'],sort=False):
    l=G.l.values; h=G.h.values; n=len(G); y=None
    run=np.minimum.accumulate(l); dl=l.min()
    yv=None
    for j in range(10,n-2):
        if not (l[j]<=run[j] and l[j]<run[j-1]): continue
        for K in (3,5):
            k=j+K
            if k>=n-1 or l[j+1:k+1].min()<l[j]: continue
            out[K].append((d,c,l[j],l[k+1:].min()))
for K in (3,5):
    S=pd.read_pickle(f'lowcombo_K{K}.pkl'); Q=pd.DataFrame(out[K],columns=['day','code','lowp','after'])
    # lowcombo 有排除 ±7% 的股票日 → 對齊:用 day/code 過濾
    keep=set(zip(S.day,S.code)); Q=Q[[ (a,b) in keep for a,b in zip(Q.day,Q.code)]].reset_index(drop=True)
    assert len(Q)==len(S), (len(Q),len(S))
    S['再破幅度%']=np.maximum(0,(1-Q['after']/Q['lowp'])*100)
    p=S['p_全部'].values; o=np.argsort(-p)
    print(f'===== 等 {K} 根(候選 {len(S)})')
    for x in (0.0,0.3,0.5,1.0):
        ok=(S['再破幅度%']<=x+1e-9).values
        print(f'  之後再破 ≤ {x}% 也算對: 基準 {ok.mean():.0%} | '+' '.join(f'前{q*100:g}% {ok[o[:int(len(S)*q)]].mean():.0%}' for q in (0.02,0.05,0.1,0.2)))
    # 淺樹:看得懂的組合(目標 = 之後再破 ≤ 0.5%)
    yy=(S['再破幅度%']<=0.5).astype(int)
    cols=[c for c in S.columns if c.startswith(('低點根·','第K根·','變化·')) or c.split('_')[0] in ('量','主動','族群','大盤','個股')]+['離低點']
    X=S[cols].fillna(-999)
    ALL=sorted(S.day.unique()); tr=S.day.isin(ALL[:14])
    t=DecisionTreeClassifier(max_depth=3,min_samples_leaf=60).fit(X[tr],yy[tr])
    print(export_text(t,feature_names=cols,decimals=2))
    la=t.apply(X); 
    for leaf in sorted(set(la)):
        m=la==leaf; a=m&tr.values; b=m&~tr.values
        print(f'   葉{leaf}: 前14天 {a.sum()} 個 對 {yy[a].mean() if a.sum() else float("nan"):.0%} | 後6天 {b.sum()} 個 對 {yy[b].mean() if b.sum() else float("nan"):.0%}')
