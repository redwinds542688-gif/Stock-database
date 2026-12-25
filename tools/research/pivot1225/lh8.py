# 第四個條件:以 lh7 存下的「命中 ≥150」底,在底裡重算門檻(20%~80%)再加一或兩個條件;命中 ≥MINP、兩半各 ≥25
import sys, glob, re, pickle, itertools, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
side=int(sys.argv[1]); MINP=int(sys.argv[2])
A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True); X=A[A.side==side].reset_index(drop=True); del A
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解'}
def bad(c): return any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c.replace('比加權','')
feats=[c for c in X.columns if c not in SKIP and not bad(c) and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9]
y=X.正解.values.astype(bool); H=(X.day<='2026-12-09').values
DI=pd.factorize(X.day)[0]; ND=DI.max()+1; MIND=int(sys.argv[3]) if len(sys.argv)>3 else 8; MAXS=float(sys.argv[4]) if len(sys.argv)>4 else 0.25
def cond(nm):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',nm).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool),k
def sc(m):
    nh=(m&H).sum(); nn=(m&~H).sum(); ph=(m&H&y).sum(); pn=(m&~H&y).sum()
    if ph+pn<MINP or nh<25 or nn<25: return -1,0,0,0,0
    dc=np.bincount(DI[m],minlength=ND)
    if (dc>0).sum()<MIND or dc.max()/m.sum()>MAXS: return -1,0,0,0,0
    return min(ph/nh,pn/nn),ph/nh,pn/nn,int(ph+pn),int(nh+nn)
for (s0,a0,b0,p0,n0),nms in pickle.load(open(f'lh7d_{side}.pkl','rb')):
    bm=np.ones(len(y),bool); ks=set()
    for nm in nms: m,k=cond(nm); bm&=m; ks.add(k)
    Xb=X[bm]; C=[]
    for k in feats:
        if k in ks: continue
        v=Xb[k].values.astype(float)
        if np.nanstd(v)==0: continue
        for qq in (0.2,0.3,0.4,0.6,0.7,0.8):
            th=np.nanquantile(v,qq); full=X[k].values.astype(float); m=np.nan_to_num(full<=th if qq<0.5 else full>=th).astype(bool)&bm
            s=sc(m)
            if s[0]>=0: C.append((s,f'{k}{"≤" if qq<0.5 else "≥"}{th:.3g}',k,m))
    C.sort(key=lambda r:-r[0][0]); best=C[:3]; pr=[]
    for (s1,n1,k1,m1),(s2,n2,k2,m2) in itertools.combinations(C[:40],2):
        if k1==k2: continue
        s=sc(m1&m2)
        if s[0]>=0: pr.append((s,f'{n1} 且 {n2}'))
    pr.sort(key=lambda r:-r[0][0])
    dc=np.bincount(DI[bm],minlength=ND); print(f'\n底 [{" 且 ".join(nms)}] {s0:.1%}({p0}/{n0}) 分布 {(dc>0).sum()} 天 最多一天占 {dc.max()/bm.sum():.0%}')
    for (s,a,b,p,n),nm,_,_ in best: print(f'   +1 {nm:34s} {s:.1%}({a:.1%}/{b:.1%}) {p}/{n}')
    for (s,a,b,p,n),nm in pr[:3]: print(f'   +2 {nm:60s} {s:.1%}({a:.1%}/{b:.1%}) {p}/{n}')
