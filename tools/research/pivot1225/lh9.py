# 換組合:每輪隨機抽 K 個條件(不同參數),用矩陣乘法算全部兩兩組合,再挑前 150 對延伸到三個;重複到時間用完。分散限制:≥8 天、單日 ≤25%
import sys, glob, time, pickle, os, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
side=int(sys.argv[1]); MINP=int(sys.argv[2]); BUDGET=float(sys.argv[3]); K=int(sys.argv[4]) if len(sys.argv)>4 else 600; SEED=int(sys.argv[5]) if len(sys.argv)>5 else 0
rng=np.random.default_rng(SEED)
A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True); X=A[A.side==side].reset_index(drop=True); del A
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解'}
def bad(c): return any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c.replace('比加權','')
def grp(c): return 2 if c.startswith('m_') else 1 if ('族群' in c) else 0
feats=[c for c in X.columns if c not in SKIP and not bad(c) and grp(c)!=1 and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9]
y=X.正解.values.astype(bool); H=(X.day<='2026-12-09').values; DI=pd.factorize(X.day)[0]; ND=DI.max()+1; n=len(y)
names=[]; keys=[]; MS=[]; seen=set()
for k in feats:
    v=X[k].values.astype(float)
    if np.nanstd(v)==0: continue
    for qq in (0.1,0.2,0.3,0.4,0.6,0.7,0.8,0.9):
        th=np.nanquantile(v,qq); m=np.nan_to_num((v<=th) if qq<0.5 else (v>=th)).astype(bool)
        if (y&m).sum()<MINP: continue
        h=hash(np.packbits(m).tobytes())
        if h in seen: continue
        seen.add(h); names.append(f'{k}{"≤" if qq<0.5 else "≥"}{th:.3g}'); keys.append(k); MS.append(m)
MS=np.array(MS); keys=np.array(keys); C=len(MS); G=np.array([grp(k) for k in keys]); print('條件',C,'個股/族群/大盤',[(G==g).sum() for g in (0,1,2)],flush=True)
def dok(m):
    dc=np.bincount(DI[m],minlength=ND); return (dc>0).sum()>=8 and dc.max()/max(m.sum(),1)<=0.25
def sc(m):
    nh=(m&H).sum(); nn=(m&~H).sum(); ph=(m&H&y).sum(); pn=(m&~H&y).sum()
    if ph+pn<MINP or nh<30 or nn<30: return None
    return min(ph/nh,pn/nn),ph/nh,pn/nn,int(ph+pn),int(nh+nn)
out={}; t0=time.time(); it=0
rows=[H&y,~H&y,H,~H]
while time.time()-t0<BUDGET:
    it+=1
    fk=rng.choice(np.unique(keys),size=min(len(np.unique(keys)),K//6),replace=False); sel=np.where(np.isin(keys,fk))[0]
    S=MS[sel].astype(np.float32)
    cnt=[S[:,r]@S[:,r].T for r in rows]   # 兩兩交集在 4 種列上的筆數
    ph,pn,nh,nn=cnt; tot=ph+pn
    with np.errstate(divide='ignore',invalid='ignore'): prec=np.minimum(ph/nh,pn/nn)
    ok=(tot>=MINP)&(nh>=30)&(nn>=30); np.fill_diagonal(ok,False)
    same=G[sel][:,None]==G[sel][None,:]; ok&=~same
    prec=np.where(ok,prec,-1); iu=np.triu_indices(len(sel),1); pv=prec[iu]; order=np.argsort(-pv)[:80]
    for o in order:
        i,j=sel[iu[0][o]],sel[iu[1][o]]; m=MS[i]&MS[j]
        if not dok(m): continue
        s=sc(m)
        # 延伸到三個:跟所有條件交集
        rest=MS[:, m]; yy=y[m]; hh=H[m]
        a=rest[:,hh&yy].sum(1); b=rest[:,~hh&yy].sum(1); c_=rest[:,hh].sum(1); d=rest[:,~hh].sum(1)
        with np.errstate(divide='ignore',invalid='ignore'): p3=np.minimum(a/c_,b/d)
        p3[(a+b<MINP)|(c_<30)|(d<30)]=-1; p3[keys==keys[i]]=-1; p3[keys==keys[j]]=-1
        for k3 in np.argsort(-p3)[:3]:
            if p3[k3]<=0: break
            m3=m&MS[k3]
            if dok(m3):
                s3=sc(m3)
                if s3: out[frozenset((i,j,k3))]=s3
                r4=MS[:, m3]; y4=y[m3]; h4=H[m3]
                a4=r4[:,h4&y4].sum(1); b4=r4[:,~h4&y4].sum(1); c4=r4[:,h4].sum(1); d4=r4[:,~h4].sum(1)
                with np.errstate(divide='ignore',invalid='ignore'): p4=np.minimum(a4/c4,b4/d4)
                p4[(a4+b4<MINP)|(c4<30)|(d4<30)]=-1
                for kk in (i,j,k3): p4[keys==keys[kk]]=-1
                for k4 in np.argsort(-p4)[:2]:
                    if p4[k4]<=0: break
                    m4=m3&MS[k4]
                    if dok(m4):
                        s4=sc(m4)
                        if s4: out[frozenset((i,j,k3,k4))]=s4
    if it%3==0: print(f'第 {it} 輪 {time.time()-t0:.0f}s 目前最好 {max(v[0] for v in out.values()):.1%}',flush=True)
R=sorted(out.items(),key=lambda r:-r[1][0])
pickle.dump([(s,[names[i] for i in k]) for k,s in R[:300]],open(f'lh9b_{side}_{SEED}.pkl','wb'))
print(f"\n===== {'最高點' if side==-1 else '最低點'} 大環境+個股 組合 前 15(不同參數家族):")
fam=[]
for k,(s,a,b,p,nn_) in R:
    ks=frozenset(keys[i] for i in k)
    if any(len(ks&f)>=2 for f in fam): continue
    fam.append(ks); print(f'  {s:.1%}({a:.1%}/{b:.1%}) {p}/{nn_}:'+' 且 '.join(names[i] for i in k))
    if len(fam)>=15: break
