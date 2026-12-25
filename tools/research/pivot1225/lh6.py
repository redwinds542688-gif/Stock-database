# 含「後五根變化」重跑:第一輪(單一→兩個→三個)+ 第二輪(以第一輪前 3 名為底再加兩個);兩半都要成立
import sys, glob, pandas as pd, numpy as np, itertools, warnings; warnings.filterwarnings('ignore')
A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True)
A['半']=np.where(A.day<='2026-12-09','前半','後半')
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解'}
def bad(c): return any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c.replace('比加權','')
MINP=int(sys.argv[1]) if len(sys.argv)>1 else 20
for side,nm in ((-1,'最高點'),(1,'最低點')):
    X=A[A.side==side].reset_index(drop=True); y=X.正解.values.astype(bool); H=(X.半=='前半').values
    feats=[c for c in X.columns if c not in SKIP and not bad(c) and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9]
    print(f'\n######## {nm}:候選 {len(X)},正解 {y.sum()}(基準 {y.mean():.1%}),參數 {len(feats)} 個')
    def sc(m,y=y,H=H):
        a=y[m&H].mean() if (m&H).sum()>=5 else 0; b=y[m&~H].mean() if (m&~H).sum()>=5 else 0
        return min(a,b),a,b,int((y&m).sum()),int(m.sum())
    def mk(Xs,ys,qs,minp):
        out=[]
        for k in feats:
            v=Xs[k].values.astype(float)
            if np.nanstd(v)==0: continue
            for qq in qs:
                th=np.nanquantile(v,qq); m=np.nan_to_num((v<=th) if qq<0.5 else (v>=th)).astype(bool)
                if (ys&m).sum()<minp: continue
                out.append((k,f'{k}{"≤" if qq<0.5 else "≥"}{th:.3g}',m))
        return out
    C=mk(X,y,(0.1,0.2,0.3,0.7,0.8,0.9),MINP*3)
    S=sorted([(sc(m),k,n,m) for k,n,m in C],key=lambda r:-r[0][0])
    print(' 第一輪 單一:'); [print(f'   {n:30s} {s:.1%}({a:.1%}/{b:.1%}) {p}/{N}') for (s,a,b,p,N),k,n,m in S[:5]]
    top=S[:80]; P2=[]
    for (s1,k1,n1,m1),(s2,k2,n2,m2) in itertools.combinations(top,2):
        if k1==k2: continue
        m=m1&m2
        if (y&m).sum()<MINP*2: continue
        P2.append((sc(m),{k1,k2},f'{n1} 且 {n2}',m))
    P2.sort(key=lambda r:-r[0][0])
    print(' 第一輪 兩個:'); [print(f'   {n:60s} {s:.1%}({a:.1%}/{b:.1%}) {p}/{N}') for (s,a,b,p,N),ks,n,m in P2[:5]]
    # 第二輪:以兩個組合前 3 名為底(不同參數),在底裡重算門檻再加兩個
    used=[]; bases=[]
    for r in P2:
        if any(len(r[1]&u)>0 for u in used): continue
        used.append(r[1]); bases.append(r)
        if len(bases)==3: break
    for (s0,a0,b0,p0,N0),ks,bn,bm in bases:
        Xb=X[bm].reset_index(drop=True); yb=y[bm]; Hb=H[bm]
        Cb=mk(Xb,yb,(0.2,0.3,0.4,0.6,0.7,0.8),MINP)
        Sb=sorted([(sc(m,yb,Hb),k,n,m) for k,n,m in Cb if k not in ks],key=lambda r:-r[0][0])[:50]
        R2=[]
        for (s1,k1,n1,m1),(s2,k2,n2,m2) in itertools.combinations(Sb,2):
            if k1==k2: continue
            m=m1&m2
            if (yb&m).sum()<MINP: continue
            R2.append((sc(m,yb,Hb),f'{n1} 且 {n2}'))
        R2.sort(key=lambda r:-r[0][0])
        print(f' 第二輪 底 [{bn}]({s0:.1%},{p0}/{N0}):')
        for (s,a,b,p,N),n in R2[:4]: print(f'   + {n:60s} {s:.1%}({a:.1%}/{b:.1%}) {p}/{N}')
