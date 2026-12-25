# 藍點啟動 → 等碰 Kb 收 K:收在 Kb 上(上衝)不進繼續等;收在 Kb 下 且 收盤離 Kb ≤ KD% → 空;收在 Kb 下但離太遠 → 不進,繼續等
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
S=pd.read_pickle('short_sigs.pkl'); E=[]
for day,G0 in S.groupby('day'):
    TB=V.read_bars(day,{})
    for s in G0.itertuples():
        code=str(s.code); tb=TB.get(code) or []; T=[r[0] for r in tb]
        if s.t not in T: continue
        k=T.index(s.t); pb=V._pbar(day,code); c=np.array([r[4] for r in tb]); h=np.array([r[2] for r in tb])
        pc=[r[4] for r in pb][-40:]; n0=len(pc); kb=V._ma(pc+list(c),28)[n0:]; dh=h[:k+1].max()
        for kd in (0.3,0.5,0.8,1.0,99):
            got=None
            for i in range(k+1,len(tb)-1):
                if T[i]>'12:30' or h[i]>=dh: break
                if kb[i] is None or h[i]<kb[i] or c[i]>=kb[i]: continue
                if (kb[i]/c[i]-1)*100<=kd: got=i; break
            if got is not None: E.append(dict(day=day,code=code,sig=s.t,sigp=float(c[k]),combo=f'KD{kd}',i=got,t=T[got],e=float(c[got])))
        E.append(dict(day=day,code=code,sig=s.t,sigp=float(c[k]),combo='A',i=k,t=s.t,e=float(c[k])))
E=pd.DataFrame(E); E.to_pickle('kd_E.pkl'); print(len(E),'unique',len(E.drop_duplicates(['day','code','i'])))
print(E[(E.day=='2026-12-23')&E.code.isin(['3704','2327','2481','3026'])][['code','combo','t','e','sigp']].to_string(index=False))
