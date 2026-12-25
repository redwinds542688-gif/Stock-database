# 加兩個「準不準」的定義:sym = 之後先順向 0.5% 才逆向 0.5%(對稱);big = 先順向 1.0% 才逆向 1.0%
import pandas as pd, numpy as np
D=pd.read_pickle('all2.pkl')[['day','code','t','h','l','c']].sort_values(['day','code','t'])
def fw(c,h,l,G,B,W=60):
    n=len(c); s=np.zeros(n,np.int8); L=np.zeros(n,np.int8)
    for i in range(n):
        p=c[i]; a=b=None
        for k in range(i+1,min(n,i+W+1)):
            up=(h[k]/p-1)*100; dn=(1-l[k]/p)*100
            if a is None:
                if dn>=G and up<B: a=1
                elif up>=B: a=0
            if b is None:
                if up>=G and dn<B: b=1
                elif dn>=B: b=0
            if a is not None and b is not None: break
        s[i]=a or 0; L[i]=b or 0
    return s,L
out={}
for name,G,B in (('sym',0.5,0.5),('big',1.0,1.0)):
    S=[];L=[]; idx=[]
    for _,g in D.groupby(['day','code'],sort=False):
        a,b=fw(g.c.values,g.h.values,g.l.values,G,B); S.append(a); L.append(b); idx.append(g.index.values)
    ix=np.concatenate(idx); out[name+'_s']=pd.Series(np.concatenate(S),index=ix); out[name+'_l']=pd.Series(np.concatenate(L),index=ix)
pd.DataFrame(out).sort_index().to_pickle('tgt2.pkl'); print('ok')
