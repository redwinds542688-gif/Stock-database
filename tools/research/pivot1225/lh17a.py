# 用「空了會不會賺」當標準:①H 系列兩兩同時成立 ②每組加一條件 / 換一條件(大環境+個股,分散 ≥8 天、單日 ≤25%)
import sys, glob, re, pandas as pd, numpy as np, itertools, warnings; warnings.filterwarnings('ignore')
MINP=int(sys.argv[1]) if len(sys.argv)>1 else 30
X=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh17/*.pkl'))],ignore_index=True)
y=X.贏.values.astype(bool); H=(X.day<='2026-12-09').values; DI=pd.factorize(X.day)[0]; ND=DI.max()+1; r=X.r.values
print(f'所有當天新高候選照隨意空規則:{len(X)} 筆 勝率 {y.mean():.1%} 每筆 {r.mean():+.2f}%')
RU={"H1'":['契合度30≥0.499','m_台指≤-0.621','低後回收比≥0.4'],
    "H2'":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥7'],
    "H3'":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥5','m_加權近30創新高_Δ5≤0'],
    "H4+":['後5主動比≥3.83','前30≤0','m_加權≤-0.519','後5大單逆≤0'],
    "H5+":['Ka在上≤-1','m_大盤委買賣比15_Δ5≤-0.0117','m_台指減加權斜5≤-0.0332','K振幅≥0.322']}
def cm(c):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
def dok(m):
    dc=np.bincount(DI[m],minlength=ND); return (dc>0).sum()>=8 and dc.max()/max(m.sum(),1)<=0.25
def st(m): 
    if m.sum()==0: return '0'
    return f'勝 {y[m].mean():.0%}(前 {y[m&H].mean() if (m&H).sum() else 0:.0%}/後 {y[m&~H].mean() if (m&~H).sum() else 0:.0%}) 每筆 {r[m].mean():+.2f}% 筆 {m.sum()}'
M={k:np.logical_and.reduce([cm(c) for c in v]) for k,v in RU.items()}
print('\n各組單獨(以賺賠計):')
for k,m in M.items(): print(f'  {k:5s} {st(m)}')
print('\n兩組同時成立:')
for a,b in itertools.combinations(M,2):
    m=M[a]&M[b]
    if m.sum()>=10: print(f'  {a}+{b}: {st(m)}')
print('\n至少兩組成立:',st(sum(M[k].astype(int) for k in M)>=2))
# 加強:加一條件 / 換一條件
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解','r','贏'}
def bad(c): return (any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c.replace('比加權','')) or ('族群' in c) or c in ('v','均量30','v_Δ5','均量30_Δ5','開盤','c','h','l','o','VWAP','Ka','Kb','c_Δ5','h_Δ5','l_Δ5','o_Δ5','VWAP_Δ5','Ka_Δ5','Kb_Δ5')
feats=[c for c in X.columns if c not in SKIP and not bad(c) and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9]
names=[]; keys=[]; MS=[]; seen=set()
for k in feats:
    v=X[k].values.astype(float)
    if np.nanstd(v)==0: continue
    for qq in (0.05,0.1,0.2,0.3,0.4,0.6,0.7,0.8,0.9,0.95):
        th=np.nanquantile(v,qq); m=np.nan_to_num((v<=th) if qq<0.5 else (v>=th)).astype(bool)
        hh=hash(np.packbits(m).tobytes())
        if hh in seen: continue
        seen.add(hh); names.append(f'{k}{"≤" if qq<0.5 else "≥"}{th:.3g}'); keys.append(k); MS.append(m)
MS=np.array(MS); keys=np.array(keys)
def best(base,excl,top=2):
    R_=MS[:,base]; yy=y[base]; hb=H[base]
    a=R_[:,hb&yy].sum(1); b=R_[:,~hb&yy].sum(1); c=R_[:,hb].sum(1); d=R_[:,~hb].sum(1)
    with np.errstate(divide='ignore',invalid='ignore'): p=np.minimum(a/c,b/d)
    p[(c+d<MINP)|(c<12)|(d<12)]=-1; p[np.isin(keys,list(excl))]=-1; out=[]
    for j in np.argsort(-p)[:30]:
        if p[j]<=0: break
        m=base&MS[j]
        if dok(m): out.append((names[j],m))
        if len(out)>=top: break
    return out
for k,conds in RU.items():
    ks={re.match(r'(.+?)[≤≥]',c).group(1) for c in conds}; base=M[k]
    print(f'\n=== {k} 原本 {st(base)}')
    for nm,m in best(base,ks): print(f'   加 {nm:32s} → {st(m)}')
    for p in range(len(conds)):
        other=np.logical_and.reduce([cm(conds[q]) for q in range(len(conds)) if q!=p]); ko={re.match(r'(.+?)[≤≥]',conds[q]).group(1) for q in range(len(conds)) if q!=p}
        b_=best(other,ko,1)
        if b_ and y[b_[0][1]].mean()>y[base].mean(): print(f'   換掉「{conds[p]}」→ {b_[0][0]:28s} → {st(b_[0][1])}')
