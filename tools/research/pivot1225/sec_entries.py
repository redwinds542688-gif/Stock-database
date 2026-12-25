# 第二空點 進場點(快):每種參數組合找第一個成立的分鐘;也放藍點(A)
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
S=pd.read_pickle('short_sigs.pkl')
ALL=[(0.5,0.5,0.5),(0.5,0.5,0.3),(0.5,0.5,1.0),(0.5,0.5,99),(0.5,0.3,0.5),(0.5,0.7,0.5),(0.5,9,0.5),(0.3,0.5,0.5),(1.0,0.5,0.5),(0.0,0.5,0.5)]
E=[]
for day,G0 in S.groupby('day'):
    TB=V.read_bars(day,{})
    for s in G0.itertuples():
        code=str(s.code); tb=TB.get(code) or []; T=[r[0] for r in tb]
        if s.t not in T: continue
        k=T.index(s.t); pb=V._pbar(day,code)
        c=np.array([r[4] for r in tb]); h=np.array([r[2] for r in tb]); l=np.array([r[3] for r in tb]); v=np.array([r[5] for r in tb])
        pc=[r[4] for r in pb][-40:]; n0=len(pc); cc=pc+list(c); ka=V._ma(cc,10)[n0:]; kb=V._ma(cc,28)[n0:]
        vw=np.cumsum((h+l+c)/3*v)/np.maximum(np.cumsum(v),1); v0=v[:k+1].mean(); dh=h[:k+1].max()
        E.append(dict(day=day,code=code,sig=s.t,combo='A',i=k,t=s.t,e=float(c[k])))
        for (rr,vr,kd) in ALL:
            for i in range(k+2,min(len(tb)-1,k+91)):
                if h[k+1:i+1].max()>=dh: break
                if (h[k+1:i+1].max()/s.px-1)*100<rr: continue
                if ka[i] is None or kb[i] is None or ka[i-1] is None: continue
                if c[i]<vw[i] and c[i]<kb[i] and (kb[i]/c[i]-1)*100<=kd and ka[i]<ka[i-1] and v[i-2:i+1].mean()<=vr*v0:
                    E.append(dict(day=day,code=code,sig=s.t,combo=f'R{rr}V{vr}K{kd}',i=i,t=T[i],e=float(c[i]),close=float(c[-1]))); break
E=pd.DataFrame(E); E.to_pickle('sec_E.pkl'); U=E.drop_duplicates(['day','code','i']); print(len(E),'unique',len(U))
print(E[(E.code=='2327')&(E.day=='2026-12-23')][['combo','t','e']].to_string(index=False))
