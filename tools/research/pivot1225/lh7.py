# 第三輪:beam search(寬 30、最多 4 條件),條件 = 每個參數 10%~90% 分位門檻;至少命中 MINP、兩半各 ≥30 次;分數 = 兩半較低的準度
import sys, glob, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
side=int(sys.argv[1]); MINP=int(sys.argv[2]); DEPTH=int(sys.argv[3]) if len(sys.argv)>3 else 4; BEAM=int(sys.argv[4]) if len(sys.argv)>4 else 60
A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True)
X=A[A.side==side].reset_index(drop=True); del A
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解'}
def bad(c): return any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c.replace('比加權','')
feats=[c for c in X.columns if c not in SKIP and not bad(c) and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9]
y=X.正解.values.astype(bool); H=(X.day<='2026-12-09').values
DI=pd.factorize(X.day)[0]; ND=DI.max()+1; NN_=len(y)
def dok(a):
    m=np.unpackbits(a)[:NN_].astype(bool); dc=np.bincount(DI[m],minlength=ND)
    return (dc>0).sum()>=8 and dc.max()/max(m.sum(),1)<=0.25
LUT=np.array([bin(i).count('1') for i in range(256)],dtype=np.int32)
pk=lambda m:np.packbits(m); pc=lambda a:int(LUT[a].sum())
YH=pk(y&H); YN=pk(y&~H); HH=pk(H); NN=pk(~H)
names=[]; keys=[]; M=[]; seenm=set()
for k in feats:
    v=X[k].values.astype(float)
    if np.nanstd(v)==0: continue
    for qq in (0.1,0.2,0.3,0.4,0.6,0.7,0.8,0.9):
        th=np.nanquantile(v,qq); m=np.nan_to_num((v<=th) if qq<0.5 else (v>=th)).astype(bool)
        if (y&m).sum()<MINP: continue
        pm=pk(m); hsh=hash(pm.tobytes())
        if hsh in seenm: continue
        seenm.add(hsh); names.append(f'{k}{"≤" if qq<0.5 else "≥"}{th:.3g}'); keys.append(k); M.append(pm)
M=np.array(M); print('條件數',len(M),'正解',y.sum(),'基準',f'{y.mean():.1%}',flush=True)
def score(a):
    nh=pc(a&HH); nn=pc(a&NN); ph=pc(a&YH); pn=pc(a&YN)
    if ph+pn<MINP or nh<30 or nn<30: return -1,0,0,0,0
    return min(ph/nh,pn/nn),ph/nh,pn/nn,ph+pn,nh+nn
beam=[(score(M[i]),(i,),M[i]) for i in range(len(M))]
beam=[b for b in beam if b[0][0]>=0 and dok(b[2])]; beam.sort(key=lambda r:-r[0][0]); allres=list(beam[:200]); beam=beam[:BEAM]
for d in range(2,DEPTH+1):
    new={}
    for sc0,idx,a in beam[:BEAM]:
        ks={keys[i] for i in idx}
        for j in range(len(M)):
            if keys[j] in ks: continue
            t=tuple(sorted(idx+(j,)))
            if t in new: continue
            aa=a&M[j]; s=score(aa)
            if s[0]>sc0[0] and dok(aa): new[t]=(s,t,aa)
    beam=sorted(new.values(),key=lambda r:-r[0][0]); allres+=beam[:200]; print(f'深度{d} 完成,最好 {beam[0][0][0]:.1%}' if beam else f'深度{d} 無',flush=True)
allres.sort(key=lambda r:-r[0][0])
print(f"\n===== {'最高點' if side==-1 else '最低點'} 前 12 名(至少命中 {MINP}):")
shown=[]; cov=np.zeros(len(y),bool)
for (s,a,b,p,n),idx,m in allres:
    nmk=frozenset(names[i] for i in idx)
    if nmk in shown or any(nmk<=t or t<=nmk for t in shown): continue
    shown.append(nmk); mm=np.unpackbits(m)[:len(y)].astype(bool); cov|=mm
    print(f'  {s:.1%}({a:.1%}/{b:.1%}) 命中 {p}/{n}:'+' 且 '.join(names[i] for i in idx))
    if len(shown)>=12: break
print(f'  前 12 組合起來(任一成立):喊 {cov.sum()} 次,對 {(cov&y).sum()},準 {(cov&y).sum()/max(cov.sum(),1):.1%},涵蓋正解 {(cov&y).sum()/y.sum():.1%}')

import pickle
keep=[]
for (s_,a,b,p,n),idx,m in allres:
    if p<150: continue
    nm=[names[i] for i in idx]
    if any(set(nm)==set(k[1]) for k in keep): continue
    keep.append(((s_,a,b,p,n),nm))
    if len(keep)>=10: break
pickle.dump(keep,open(f'lh7d_{side}.pkl','wb')); print('存底',len(keep))
