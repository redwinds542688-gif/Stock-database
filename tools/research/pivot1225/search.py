# 找 90% 以上準的條件組合:前 14 天找、後 6 天驗;每條至少 150 次訊號、5 天以上
import pandas as pd, numpy as np, sys
exec(open('model.py').read().split("days=sorted")[0])
T2=pd.read_pickle('tgt2.pkl'); D=D.join(T2)
days=sorted(D.day.unique()); TR=set(days[:14])
side=sys.argv[1]; tgt=sys.argv[2]   # side: H / L ; tgt: short_ok / sym_s / big_s / nearH ...
cand='candH' if side=='H' else 'candL'
C=D[D[cand]].copy(); C['y']=C[tgt].astype(int); C['tr']=C.day.isin(TR)
A=C[C.tr]
FE=[f for f in F if A[f].notna().mean()>.8 and A[f].nunique()>5]
# 先挑單一條件裡最有用的 40 個參數
def prec(m,X): 
    n=m.sum(); return (X.y[m].mean() if n else 0), n
conds=[]
for f in FE:
    qs=A[f].quantile([.05,.1,.2,.3,.7,.8,.9,.95]).values
    for q in qs:
        for op in ('>','<'):
            m=(A[f]>q) if op=='>' else (A[f]<q)
            p,n=prec(m,A)
            if n>=2000: conds.append((p,f,op,float(q)))
conds.sort(reverse=True); top=conds[:120]
base=A.y.mean(); print(side,tgt,'候選',len(C),'訓練基準 %.3f 驗證基準 %.3f'%(base,C[~C.tr].y.mean()))
def mask(rule,X):
    m=np.ones(len(X),bool)
    for f,op,q in rule: m&=((X[f]>q) if op=='>' else (X[f]<q)).values
    return m
beam=[((),A.index)]; best=[]
for depth in range(1,6):
    nb=[]
    for rule,_ in beam:
        for p0,f,op,q in top:
            if any(f==r[0] for r in rule): continue
            r=rule+((f,op,q),); m=mask(r,A); n=m.sum()
            if n<150: continue
            if A.day[m].nunique()<5: continue
            p=A.y.values[m].mean(); nb.append((p,n,r))
    nb.sort(key=lambda x:(-x[0],-x[1])); 
    seen=set(); beam=[]
    for p,n,r in nb:
        k=tuple(sorted(r))
        if k in seen: continue
        seen.add(k); beam.append((r,None)); best.append((p,n,r))
        if len(beam)>=25: break
best.sort(key=lambda x:(-x[0],-x[1]))
B=C[~C.tr]; shown=0; seen=set()
for p,n,r in best:
    k=tuple(sorted(r))
    if k in seen: continue
    seen.add(k)
    mb=mask(r,B); pb=B.y.values[mb].mean() if mb.sum() else float('nan')
    print(f'訓練 {p:.2f} ({n} 根,{A.day[mask(r,A)].nunique()} 天) | 驗證 {pb:.2f} ({mb.sum()} 根,{B.day[mb].nunique()} 天) | '+' 且 '.join(f'{f}{op}{q:.3g}' for f,op,q in r))
    shown+=1
    if shown>=15: break
