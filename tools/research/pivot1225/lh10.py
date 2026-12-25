# 加強 H1~H5 / L1~L4:①加一個條件 ②每個條件輪流換掉;候選條件 = 全部大環境+個股參數 10%~90% 門檻;分散 ≥8 天、單日 ≤25%
import sys, glob, re, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
side=int(sys.argv[1]); MINP=int(sys.argv[2])
RULES={-1:{'H1':['m_加權同向數_Δ5≤-2','m_台指≤-0.621','低後回收比≥0.4','是當天極值≥1'],
           'H2':['離Kb≤-0.041','m_寬度≤40.8','是當天極值≥1','後5主動比≥2.43'],
           'H3':['離Kb≤-0.041','m_寬度≤40.8','是當天極值≥1','後5主動比≥2.43','第1根主動比≥5'],
           'H4':['後5主動比≥3.83','前30≤0','m_加權≤-0.519','是當天極值≥1'],
           'H5':['Ka在上≤-1','m_大盤委買賣比15_Δ5≤-0.0117','m_台指減加權斜5≤-0.0332','是當天極值≥1']},
       1:{'L1':['Ka離Kb≥0.0375','是當天極值≥1','m_大盤量近15倍≥1.12','m_台指近30創新高≤0'],
          'L2':['離Kb≥0.195','m_大盤量近15倍≥1.12','是當天極值≥1','離今高≤1.93','連線斜率≥-0.321'],
          'L3':['m_大盤量近15倍≥1.24','收過Kb≥1','是當天極值≥1','Ka離Kb≥-0.0318','m_大盤量近15倍_Δ5≤0.14'],
          'L4':['m_寬度Ka在上_Δ5≤0','m_寬度離Kb≤-0.845','是當天極值≥1','離VWAP≥-0.157']}}
A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True); X=A[A.side==side].reset_index(drop=True); del A
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解'}
def bad(c): return (any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c.replace('比加權','')) or ('族群' in c)
feats=[c for c in X.columns if c not in SKIP and not bad(c) and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9]
y=X.正解.values.astype(bool); H=(X.day<='2026-12-09').values; DI=pd.factorize(X.day)[0]; ND=DI.max()+1
names=[]; keys=[]; MS=[]; seen=set()
for k in feats:
    v=X[k].values.astype(float)
    if np.nanstd(v)==0: continue
    for qq in (0.05,0.1,0.15,0.2,0.3,0.4,0.6,0.7,0.8,0.85,0.9,0.95):
        th=np.nanquantile(v,qq); m=np.nan_to_num((v<=th) if qq<0.5 else (v>=th)).astype(bool)
        h=hash(np.packbits(m).tobytes())
        if h in seen or (y&m).sum()<MINP: continue
        seen.add(h); names.append(f'{k}{"≤" if qq<0.5 else "≥"}{th:.3g}'); keys.append(k); MS.append(m)
MS=np.array(MS); keys=np.array(keys)
def cm(nm):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',nm).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
def dok(m):
    dc=np.bincount(DI[m],minlength=ND); return (dc>0).sum()>=8 and dc.max()/max(m.sum(),1)<=0.25
def sc(m):
    nh=(m&H).sum(); nn=(m&~H).sum(); ph=(m&H&y).sum(); pn=(m&~H&y).sum()
    if ph+pn<MINP or nh<25 or nn<25 or not dok(m): return None
    return min(ph/nh,pn/nn),ph/nh,pn/nn,int(ph+pn),int(nh+nn)
def best_with(base,excl,top=3):
    r=MS[:,base]; yy=y[base]; hh=H[base]
    a=r[:,hh&yy].sum(1); b=r[:,~hh&yy].sum(1); c=r[:,hh].sum(1); d=r[:,~hh].sum(1)
    with np.errstate(divide='ignore',invalid='ignore'): p=np.minimum(a/c,b/d)
    p[(a+b<MINP)|(c<25)|(d<25)]=-1; p[np.isin(keys,list(excl))]=-1
    out=[]
    for j in np.argsort(-p)[:40]:
        if p[j]<=0: break
        s=sc(base&MS[j])
        if s: out.append((s,names[j]))
        if len(out)>=top: break
    return out
fmt=lambda s:f'{s[0]:.1%}({s[1]:.1%}/{s[2]:.1%}) {s[3]}/{s[4]}'
for rn,conds in RULES[side].items():
    ms=[cm(c) for c in conds]; ks={re.match(r'(.+?)[≤≥]',c).group(1) for c in conds}
    base=np.logical_and.reduce(ms); s0=sc(base)
    print(f'\n=== {rn} 原本 {fmt(s0) if s0 else "(不符限制)"}:'+' 且 '.join(conds))
    for s,nm in best_with(base,ks): print(f'   加 {nm:34s} → {fmt(s)}')
    for p in range(len(conds)):
        other=np.logical_and.reduce([ms[q] for q in range(len(conds)) if q!=p]) if len(conds)>1 else np.ones(len(y),bool)
        ko={re.match(r'(.+?)[≤≥]',conds[q]).group(1) for q in range(len(conds)) if q!=p}
        bw=best_with(other,ko,1)
        if bw and (not s0 or bw[0][0][0]>s0[0]): print(f'   換掉「{conds[p]}」→ {bw[0][1]:30s} → {fmt(bw[0][0])}')
