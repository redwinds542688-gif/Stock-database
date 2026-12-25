import pandas as pd, numpy as np, os
U='../featdb4/'
DAYS=[d for d in sorted(os.listdir(U)) if d.startswith('2026-1') and os.path.exists(U+d+'/stocks.csv.gz')]
def zig(h,l,TH):
    n=len(h); lab=np.zeros(n,dtype=np.int8)  # +1 高點 / -1 低點
    hi=lo=0; mode=0; last=-1
    for i in range(1,n):
        if mode==0:
            if h[i]>h[hi]: hi=i
            if l[i]<l[lo]: lo=i
            if (h[hi]/l[lo]-1)*100>=TH:
                if lo<hi: lab[lo]=-1; mode=1; last=lo; hi=i if h[i]>=h[hi] else hi
                else: lab[hi]=1; mode=-1; last=hi; lo=i if l[i]<=l[lo] else lo
            continue
        if mode==1:
            if h[i]>=h[hi] or hi<=last: hi=i
            if (1-l[i]/h[hi])*100>=TH: lab[hi]=1; last=hi; mode=-1; lo=i
        else:
            if l[i]<=l[lo] or lo<=last: lo=i
            if (h[i]/l[lo]-1)*100>=TH: lab[lo]=-1; last=lo; mode=1; hi=i
    return lab
def fwd(c,h,l,W=60,G=1.0,B=0.5):
    """做空好:之後 W 根內先跌 G% 才漲 B%;做多好相反"""
    n=len(c); so=np.zeros(n,dtype=np.int8); lo_=np.zeros(n,dtype=np.int8); mfe_s=np.zeros(n); mfe_l=np.zeros(n)
    for i in range(n):
        p=c[i]; s_ok=l_ok=None
        for k in range(i+1,min(n,i+W+1)):
            up=(h[k]/p-1)*100; dn=(1-l[k]/p)*100
            if s_ok is None:
                if dn>=G and up<B: s_ok=1
                elif up>=B: s_ok=0
            if l_ok is None:
                if up>=G and dn<B: l_ok=1
                elif dn>=B: l_ok=0
            if s_ok is not None and l_ok is not None: break
        so[i]=s_ok or 0; lo_[i]=l_ok or 0
        seg=slice(i+1,min(n,i+W+1))
        if i+1<n: mfe_s[i]=(1-l[seg].min()/p)*100; mfe_l[i]=(h[seg].max()/p-1)*100
    return so,lo_,mfe_s,mfe_l
out=[]
os.makedirs('build_cache',exist_ok=True)
import sys as _sys
ONLY=_sys.argv[1:]
for d in DAYS:
    if ONLY and ONLY[0]!='all' and d not in ONLY: continue
    if os.path.exists(f'build_cache/{d}.pkl'):
        out.append(pd.read_pickle(f'build_cache/{d}.pkl')); continue
    S=pd.read_csv(U+f'{d}/stocks.csv.gz',dtype={'code':str}); M=pd.read_csv(U+f'{d}/market.csv.gz')
    M=M.add_prefix('m_').rename(columns={'m_t':'t'})
    S=S.merge(M,on='t',how='left'); S['day']=d
    parts=[]
    for code,g in S.groupby('code',sort=False):
        g=g.sort_values('t').copy(); h=g['h'].values; l=g['l'].values; c=g['c'].values
        g['piv15']=zig(h,l,1.5); g['piv10']=zig(h,l,1.0)
        so,lo_,ms,ml=fwd(c,h,l); g['short_ok']=so; g['long_ok']=lo_; g['mfe_s']=ms; g['mfe_l']=ml
        parts.append(g)
    S=pd.concat(parts)
    for _c in S.columns:
        if S[_c].dtype==np.float64: S[_c]=S[_c].astype(np.float32)
    S.to_pickle(f'build_cache/{d}.pkl'); out.append(S); print(d,len(S),(S.piv15==1).sum(),(S.piv15==-1).sum(),flush=True)
if ONLY and ONLY[0]!='all': print('cached',len(out)); _sys.exit()
D=pd.concat(out,ignore_index=True); D.to_pickle('all.pkl'); print(D.shape)
