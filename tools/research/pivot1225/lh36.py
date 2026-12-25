# 隨意多(突破做多)組合搜尋:每組 = 大盤條件 + 個股量能/主動買條件 + 任一個股條件;標籤 = 出場版本 COL 賺
# 兩期(驗證 ≤11/24、開發 ≥11/25)勝率最小值排序;每期 ≥ MINP 筆;≥6 天;單日 ≤30%
import sys, glob, re, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
COL=sys.argv[1] if len(sys.argv)>1 else 'r_vw'; MINP=int(sys.argv[2]) if len(sys.argv)>2 else 10
X=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh34/*.pkl'))]).sort_values(['day','code','t']).reset_index(drop=True)
X=X[X.主動買比.notna()].reset_index(drop=True)
X['買量倍']=X.主動買量倍*1000; X['前5買量倍']=X.前5主動買量倍*1000
first=~X.duplicated(['day','code']).values   # 用每檔每天第一次突破評估,避免同一檔重複算
y=(X[COL]>0).values; r=X[COL].values; P=[(X.day<='2026-11-24').values,(X.day>='2026-11-25').values]
SKIP={'day','code','t','why','r','r_kb','r_vw','r_ka','贏','主動量倍','主動買量倍','前5主動買量倍'}
ABS={'v','均量30','開盤','c','h','l','o','VWAP','Ka','Kb','今高','今低','昨收','大單買','大單賣','大單淨買'}
def bad(c): return ('族群' in c) or c in ABS or (any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c)
feats=[c for c in X.columns if c not in SKIP and not bad(c) and pd.api.types.is_numeric_dtype(X[c]) and X[c].notna().mean()>0.9 and X[c].std()>0]
VOLK=('量','主動','大單')
names=[];MS=[];kind=[];seen=set()
for k in feats:
    v=X[k].values.astype(float)
    for qq in (0.1,0.2,0.3,0.5,0.7,0.8,0.9,0.95):
        th=np.nanquantile(v,qq); m=np.nan_to_num((v<=th) if qq<0.5 else (v>=th)).astype(bool)
        hh=hash(np.packbits(m).tobytes())
        if hh in seen: continue
        seen.add(hh); names.append(f'{k}{"≤" if qq<0.5 else "≥"}{th:.3g}'); MS.append(m)
        kind.append('M' if k.startswith('m_') else ('V' if any(z in k for z in VOLK) else 'S'))
MS=np.array(MS)&first; kind=np.array(kind); C=len(MS)
print('條件',C,'市',(kind=='M').sum(),'量',(kind=='V').sum(),'個股',(kind=='S').sum(),'第一次突破',first.sum(),flush=True)
iM=np.where(kind=='M')[0]; iV=np.where(kind=='V')[0]
F=MS.astype(np.float32)
res=[]
for p in P:
    pass
# 先算 市×量 兩兩
def st(mask):
    out=[]
    for p in P:
        mm=mask&p; out.append((mm.sum(),y[mm].mean() if mm.sum() else 0))
    return out
pairs=[]
Wp=[F[:, (p&y)] for p in P]; Np=[F[:, p] for p in P]
cntM=[Np[k][iM]@Np[k][iV].T for k in range(2)]; winM=[Wp[k][iM]@Wp[k][iV].T for k in range(2)]
sc=np.minimum(np.where(cntM[0]>=MINP,winM[0]/np.maximum(cntM[0],1),0),np.where(cntM[1]>=MINP,winM[1]/np.maximum(cntM[1],1),0))
top=np.dstack(np.unravel_index(np.argsort(-sc,axis=None)[:300],sc.shape))[0]
days=X.day.values
cands=[]
for a,b in top:
    base=MS[iM[a]]&MS[iV[b]]
    # 加第三個條件(任何)
    c0=[base&p for p in P]
    cnt=[MS[:,c0[k]].sum(1) for k in range(2)]; win=[MS[:,c0[k]&y].sum(1) for k in range(2)]
    s3=np.minimum(np.where(cnt[0]>=MINP,win[0]/np.maximum(cnt[0],1),0),np.where(cnt[1]>=MINP,win[1]/np.maximum(cnt[1],1),0))
    cands.append(((iM[a],iV[b]),base))
    for k in np.argsort(-s3)[:5]: cands.append(((iM[a],iV[b],k),base&MS[k]))
rows=[]
for ids,m in cands:
    n=m.sum()
    if n<2*MINP: continue
    d=pd.Series(days[m]); vc=d.value_counts()
    if len(vc)<6 or vc.iloc[0]/n>0.3: continue
    w=[y[m&p].mean() for p in P]; nn=[(m&p).sum() for p in P]
    if min(nn)<MINP: continue
    rr=[r[m&p].mean() for p in P]
    rows.append((min(rr),min(w),n,len(vc),nn,w,rr,' 且 '.join(names[i] for i in ids)))
rows.sort(key=lambda z:(-z[0])); seen2=set(); k=0
print(f'出場 {COL}:兩期平均報酬最小值排序')
for mr,mw,n,nd,nn,w,rr,txt in rows:
    if txt in seen2: continue
    seen2.add(txt); k+=1
    print(f'  {n:3d} 筆 {nd:2d} 天 [驗 {nn[0]} {w[0]:.0%} {rr[0]:+.2f}% | 開 {nn[1]} {w[1]:.0%} {rr[1]:+.2f}%]  {txt}',flush=True)
    if k>=20: break
