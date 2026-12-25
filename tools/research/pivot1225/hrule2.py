# 最高點精簡組 → 看得懂的條件(2~3 條):11/25 以後找,11/24 以前驗證;每條規則開發期至少 40 次、6 天
import pandas as pd, numpy as np, itertools
R=pd.read_pickle('hl_H.pkl'); R['近']=(R['再破']<=0.5).astype(int)
FE=[c for c in R.columns if c.startswith(('新_','強_','量_','主動_'))]+['離極值']
Dv=R[R.day>'2026-11-24']; Va=R[R.day<='2026-11-24']
print('開發期',len(Dv),f'基準 {Dv["真"].mean():.0%}','| 驗證期',len(Va),f'基準 {Va["真"].mean():.0%}')
conds=[]
for f in FE:
    x=Dv[f]
    if x.notna().mean()<.8 or x.nunique()<5: continue
    for q in (.1,.2,.3,.4,.6,.7,.8,.9):
        th=float(x.quantile(q))
        for op in ('>','<'):
            m=(x>th) if op=='>' else (x<th)
            if m.sum()>=150: conds.append((Dv['真'][m].mean(),f,op,round(th,3)))
conds.sort(reverse=True); top=conds[:60]
def mask(rule,X):
    m=np.ones(len(X),bool)
    for f,op,th in rule: m&=((X[f]>th) if op=='>' else (X[f]<th)).fillna(False).values
    return m
beam=[()]; res=[]
for depth in (1,2,3):
    nb=[]
    for rule in beam:
        for p0,f,op,th in top:
            if any(f==r[0] for r in rule): continue
            r=tuple(sorted(rule+((f,op,th),))); m=mask(r,Dv)
            if m.sum()<40 or Dv.day[m].nunique()<6: continue
            nb.append((Dv['真'].values[m].mean(),m.sum(),r))
    nb=sorted(set(nb),key=lambda z:(-z[0],-z[1]))[:30]; beam=[r for _,_,r in nb]; res+=nb
res=sorted(set(res),key=lambda z:(-z[0],-z[1]))
print('\n開發期最準的規則 → 驗證期成績')
for p,n,r in res[:20]:
    mv=mask(r,Va)
    print(f'開發 {p:.0%}({n} 次 {Dv.day[mask(r,Dv)].nunique()} 天) | 驗證 嚴格 {Va["真"].values[mv].mean() if mv.sum() else float("nan"):.0%} 近 {Va["近"].values[mv].mean() if mv.sum() else float("nan"):.0%}({mv.sum()} 次 {Va.day[mv].nunique()} 天)| '+' 且 '.join(f'{f.split("_",1)[-1]} {op} {th}' for f,op,th in r))
