# 整天最高點/最低點(沒破 ±7%)= 正確答案;候選 = 盤中波段極點(lh2,判斷點 = 極點後第 5 根收盤);參數組合交叉比對找最準
import sys, os, pandas as pd, numpy as np, itertools, warnings; warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
A=pd.read_pickle('lh2_all.pkl')
# 每檔每天 整天高/低 對昨收
dd={}
for d in A.day.unique():
    TB=V.read_bars(d,{})
    for code in A[A.day==d].code.unique():
        tb=TB.get(code); y=V._prev_close(d,code)
        if tb and y: dd[(d,code)]=((max(q[2] for q in tb)/y-1)*100,(min(q[3] for q in tb)/y-1)*100)
A['dH']=[dd.get((d,c),(np.nan,np.nan))[0] for d,c in zip(A.day,A.code)]; A['dL']=[dd.get((d,c),(np.nan,np.nan))[1] for d,c in zip(A.day,A.code)]
A['正解']=np.where(A.side==-1,(abs(A.極點對昨收-A.dH)<0.02)&(A.dH<7),(abs(A.極點對昨收-A.dL)<0.02)&(A.dL>-7)).astype(int)
A.to_pickle('lh3_all.pkl')
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解'}
MINPOS=int(sys.argv[1]) if len(sys.argv)>1 else 25
for side,nm in ((-1,'最高點'),(1,'最低點')):
    X=A[A.side==side].reset_index(drop=True); y=X.正解.values.astype(bool); H=(X.半=='前半').values
    print(f'\n===== {nm}:候選 {len(X)} 個,正解 {y.sum()} 個(基準 {y.mean():.1%})')
    feats=[c for c in X.columns if c not in SKIP and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9]
    conds=[]
    for k in feats:
        v=X[k].values.astype(float)
        for qq in (0.1,0.2,0.3,0.7,0.8,0.9):
            th=np.nanquantile(v,qq); m=(v<=th) if qq<0.5 else (v>=th); m=np.nan_to_num(m).astype(bool)
            if m.sum()<200: continue
            conds.append((f'{k}{"≤" if qq<0.5 else "≥"}{th:.3g}',m))
    def score(m):
        a=y[m&H].mean() if (m&H).sum() else 0; b=y[m&~H].mean() if (m&~H).sum() else 0; return min(a,b),a,b,int((y&m).sum()),int(m.sum())
    S=sorted([(score(m),n,m) for n,m in conds],key=lambda r:-r[0][0])
    print('  單一條件(兩半較低的那個準度):')
    for (s,a,b,p,n),nm1,_ in S[:6]: print(f'    {nm1:28s} 準 {s:.1%}(前 {a:.1%} 後 {b:.1%}) 命中 {p}/{n}')
    top=S[:70]; best=[]
    for (i1,(s1,n1,m1)),(i2,(s2,n2,m2)) in itertools.combinations(enumerate(top),2):
        if n1.split('≤')[0].split('≥')[0]==n2.split('≤')[0].split('≥')[0]: continue
        m=m1&m2
        if (y&m).sum()<MINPOS: continue
        best.append((score(m),f'{n1} 且 {n2}',m))
    best.sort(key=lambda r:-r[0][0])
    print('  兩個條件組合:')
    for (s,a,b,p,n),nn,_ in best[:8]: print(f'    {nn:58s} 準 {s:.1%}(前 {a:.1%} 後 {b:.1%}) 命中 {p}/{n}')
    tri=[]
    for (sc,nn,m) in best[:40]:
        for s3,n3,m3 in top[:70]:
            if n3.split('≤')[0].split('≥')[0] in nn: continue
            mm=m&m3
            if (y&mm).sum()<MINPOS: continue
            tri.append((score(mm),f'{nn} 且 {n3}'))
    tri.sort(key=lambda r:-r[0][0])
    print('  三個條件組合:')
    seen=set()
    for (s,a,b,p,n),nn in tri:
        if nn in seen: continue
        seen.add(nn); print(f'    {nn} → 準 {s:.1%}(前 {a:.1%} 後 {b:.1%}) 命中 {p}/{n}')
        if len(seen)>=8: break
