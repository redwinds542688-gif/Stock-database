# 增加筆數:在隨意空模擬資料(勝/敗)上窮舉兩兩、延伸三個;每組含大環境+個股、兩半勝率≥WMIN、≥MINP 筆、分散≥6天;再貪婪疊組合
import sys, glob, re, pickle, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
WMIN=float(sys.argv[1]) if len(sys.argv)>1 else 0.8; MINP=int(sys.argv[2]) if len(sys.argv)>2 else 25
X=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh17/*.pkl'))],ignore_index=True)
X=X.sort_values(['day','code','t']).reset_index(drop=True)
y=X.贏.values.astype(bool); H=(X.day<='2026-12-09').values; DI=pd.factorize(X.day)[0]; ND=DI.max()+1; r=X.r.values; n=len(y)
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解','r','贏'}
ABS={'v','均量30','開盤','c','h','l','o','VWAP','Ka','Kb','今高','今低','昨收'}
def bad(c):
    b=c.replace('_Δ5','')
    return (any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c.replace('比加權','')) or ('族群' in c) or b in ABS
feats=[c for c in X.columns if c not in SKIP and not bad(c) and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9]
names=[]; keys=[]; MS=[]; seen=set()
for k in feats:
    v=X[k].values.astype(float)
    if np.nanstd(v)==0: continue
    for qq in (0.05,0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9,0.95):
        th=np.nanquantile(v,qq); m=np.nan_to_num((v<=th) if qq<=0.5 else (v>=th)).astype(bool)
        if m.sum()<MINP: continue
        hh=hash(np.packbits(m).tobytes())
        if hh in seen: continue
        seen.add(hh); names.append(f'{k}{"≤" if qq<=0.5 else "≥"}{th:.3g}'); keys.append(k); MS.append(m)
MS=np.array(MS); keys=np.array(keys); G=np.array([2 if k.startswith('m_') else 0 for k in keys]); C=len(MS)
print('條件',C,'筆',n,'基準勝率',f'{y.mean():.1%}',flush=True)
F=MS.astype(np.float32)
cnt=[F[:,m]@F[:,m].T for m in (H&y,~H&y,H,~H)]
ph,pn,nh,nn=cnt
with np.errstate(divide='ignore',invalid='ignore'): pr=np.minimum(ph/nh,pn/nn)
ok=(nh+nn>=MINP)&(nh>=10)&(nn>=10)&(keys[:,None]!=keys[None,:]); pr=np.where(ok,pr,-1)
iu=np.triu_indices(C,1); pv=pr[iu]; cand=np.argsort(-pv)[:3000]
def dok(m):
    dc=np.bincount(DI[m],minlength=ND); return (dc>0).sum()>=6 and dc.max()/max(m.sum(),1)<=0.3
rules={}
for o in cand:
    i,j=iu[0][o],iu[1][o]
    m=MS[i]&MS[j]
    if pv[o]>=WMIN and G[i]!=G[j] and dok(m): rules[(i,j)]=m
    # 延伸第三個
    R_=MS[:,m]; yy=y[m]; hb=H[m]
    a=R_[:,hb&yy].sum(1); b=R_[:,~hb&yy].sum(1); c=R_[:,hb].sum(1); d=R_[:,~hb].sum(1)
    with np.errstate(divide='ignore',invalid='ignore'): p3=np.minimum(a/c,b/d)
    p3[(c+d<MINP)|(c<10)|(d<10)]=-1; p3[keys==keys[i]]=-1; p3[keys==keys[j]]=-1
    for k3 in np.argsort(-p3)[:3]:
        if p3[k3]<WMIN: break
        m3=m&MS[k3]; gs={G[i],G[j],G[k3]}
        if len(gs)==2 and dok(m3): rules[(i,j,k3)]=m3
print('合格組合',len(rules),flush=True)
# 每檔每天只算第一次(同一檔同一天多個候選)
first=~X.duplicated(['day','code']).values
def dedup(m):
    idx=np.where(m)[0]; s=X.iloc[idx]; keep=~s.duplicated(['day','code']).values; out=np.zeros(n,bool); out[idx[keep]]=True; return out
U=np.zeros(n,bool); chosen=[]
for step in range(25):
    best=None
    for k,m in rules.items():
        nu=dedup(U|m); add=(nu&~U)
        if add.sum()==0: continue
        w=y[nu].mean()
        if w<WMIN: continue
        sc=(y[add]).sum()-0.5*(~y[add]).sum()
        if best is None or sc>best[0]: best=(sc,k,nu,w)
    if best is None or best[0]<=0: break
    U=best[2]; chosen.append(best[1])
    print(f'  加入 #{step+1}:'+' 且 '.join(names[i] for i in best[1])+f' → 累計 {U.sum()} 筆 勝 {y[U].mean():.1%}(前 {y[U&H].mean():.0%}/後 {y[U&~H].mean():.0%}) 每筆 {r[U].mean():+.2f}% {np.unique(DI[U]).size} 天',flush=True)
pickle.dump([[names[i] for i in k] for k in chosen],open(f'lh19_rules_{int(WMIN*100)}.pkl','wb'))
