# 加強 H 系:37 天(驗證 10/28~11/24 + 開發 11/25~12/24)一起找;每個 H 規則試「加一個條件」與「換一個條件」
# 評分 = 三段(驗證/開發前半/開發後半)勝率的最小值;每段 ≥ MINP 筆
import sys, glob, re, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
MINP=int(sys.argv[1]) if len(sys.argv)>1 else 6
X=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh17/*.pkl'))],ignore_index=True)
X=X.sort_values(['day','code','t']).reset_index(drop=True)
y=X.贏.values.astype(bool); r=X.r.values; n=len(y)
P=[(X.day<='2026-11-24').values,((X.day>='2026-11-25')&(X.day<='2026-12-09')).values,(X.day>='2026-12-10').values]
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解','r','贏'}
ABS={'v','均量30','開盤','c','h','l','o','VWAP','Ka','Kb','今高','今低','昨收'}
def bad(c):
    b=c.replace('_Δ5','')
    return (any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c.replace('比加權','')) or ('族群' in c) or b in ABS
feats=[c for c in X.columns if c not in SKIP and not bad(c) and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9]
names=[]; MS=[]; seen=set(); keys=[]
for k in feats:
    v=X[k].values.astype(float)
    if np.nanstd(v)==0: continue
    for qq in (0.05,0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9,0.95):
        th=np.nanquantile(v,qq); m=np.nan_to_num((v<=th) if qq<=0.5 else (v>=th)).astype(bool)
        hh=hash(np.packbits(m).tobytes())
        if hh in seen: continue
        seen.add(hh); names.append(f'{k}{"≤" if qq<=0.5 else "≥"}{th:.3g}'); MS.append(m); keys.append(k)
MS=np.array(MS); keys=np.array(keys); C=len(MS)
def cm(c):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
first_idx=lambda m: m & ~X[['day','code']].where(m).duplicated().values  # 每檔每天第一次
def ev(m):
    m=m & ~pd.Series(list(zip(X.day,X.code))).where(m).duplicated().values
    out=[(m&p).sum() for p in P]; w=[y[m&p].mean() if (m&p).sum() else np.nan for p in P]
    return m.sum(),out,w,r[m].mean() if m.sum() else np.nan
def score_many(base):
    # 所有「base & 條件」三段勝率最小值(未去重,快速篩)
    sc=np.full(C,-1.0); cnt=np.zeros(C)
    for p in P:
        bp=base&p; a=MS[:,bp&y].sum(1); c=MS[:,bp].sum(1)
        with np.errstate(divide='ignore',invalid='ignore'): w=np.where(c>=MINP,a/c,-1)
        sc=np.where(sc<0,w,np.minimum(sc,w)) if p is P[0] else np.minimum(sc,w)
        cnt+=c
    return sc,cnt

E=cm('是當天極值≥1')
R=[['m_台指≤-0.621','低後回收比≥0.4','m_加權對60前_Δ5≤-0.541'],['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥7','m_台指近30創新低≥2'],
   ['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥5','m_加權近30創新高_Δ5≤0','Ka斜變化5≤-0.629'],['離Kb≤-0.041','m_寬度≤40.8','m_加權近30創新高_Δ5≤0','Kb斜變化5≤-0.0931','m_台指近5≤-0.489']]
oth=np.logical_or.reduce([np.logical_and.reduce([cm(c) for c in cs])&E for cs in R])
sd=(X.day+X.code.astype(str)).values; othsd=set(sd[oth]); nototh=~np.isin(sd,list(othsd))
P2=[P[0],P[1]|P[2]]
def ev2(m):
    m=m&nototh; m=m & ~pd.Series(list(zip(X.day,X.code))).where(m).duplicated().values
    return m.sum(),[(m&p).sum() for p in P2],[y[m&p].mean() if (m&p).sum() else np.nan for p in P2],r[m].mean() if m.sum() else np.nan
def show2(tag,cs):
    N,o,w,rm=ev2(np.logical_and.reduce([cm(c) for c in cs])&E)
    print(f'  {tag:6s} 只有它抓到 {N:3d} 筆 [驗 {o[0]} {w[0]:.0%} | 開發 {o[1]} {w[1]:.0%}] 每筆 {rm:+.2f}%  {" 且 ".join(cs)}',flush=True)
core=['後5主動比≥3.83','前30≤0','m_加權≤-0.519']
show2('H4a',core+['m_台指近15≤-0.148']); show2('H4b',core+['m_台指≤-1.59']); show2('核心',core)
rows=[]
for keep in (core,core+['m_台指≤-1.59'])+tuple([c for c in core if c!=d] for d in core):
    base=np.logical_and.reduce([cm(c) for c in keep])&E&nototh
    sc=None; cnt=0
    for p in P2:
        bp=base&p; a=MS[:,bp&y].sum(1); c=MS[:,bp].sum(1)
        with np.errstate(divide='ignore',invalid='ignore'): w=np.where(c>=MINP,a/c,-1)
        sc=w if sc is None else np.minimum(sc,w); cnt=cnt+c
    for k in np.argsort(-(sc+cnt*0.001))[:12]:
        if sc[k]>0: rows.append(keep+[names[k]])
res=[]
for cs in rows:
    N,o,w,rm=ev2(np.logical_and.reduce([cm(c) for c in cs])&E)
    if min(o)>=MINP: res.append((min(w)+N*0.001,cs))
res.sort(key=lambda z:-z[0]); seen2=set(); k=0
for _,cs in res:
    t=tuple(sorted(cs))
    if t in seen2: continue
    seen2.add(t); show2('候選',cs); k+=1
    if k>=12: break
