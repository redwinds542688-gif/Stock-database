# 使用者流程:藍點 = 啟動 → 等股價碰到 Kb → 往上衝(收在 Kb 上)不進;被壓回 Kb 下往下 → 空
# 變體:進場 V1 = 碰 Kb 那根收 < Kb 且黑 K → 那根收盤進;V2 = 碰 Kb 那根收 < Kb,下一根收盤更低 → 下一根收盤進
#       上衝後 abandon = 這筆放棄;cont = 繼續等下一次碰 Kb(直到股價過當天高或 12:30)
#       碰 Kb:最高 ≥ Kb − tol 檔
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
S=pd.read_pickle('short_sigs.pkl'); E=[]
for day,G0 in S.groupby('day'):
    TB=V.read_bars(day,{})
    for s in G0.itertuples():
        code=str(s.code); tb=TB.get(code) or []; T=[r[0] for r in tb]
        if s.t not in T: continue
        k=T.index(s.t); pb=V._pbar(day,code)
        o=np.array([r[1] for r in tb]); c=np.array([r[4] for r in tb]); h=np.array([r[2] for r in tb])
        pc=[r[4] for r in pb][-40:]; n0=len(pc); kb=V._ma(pc+list(c),28)[n0:]; dh=h[:k+1].max()
        for tol in (0,1):
            for mode in ('abandon','cont'):
                for ent in (('V0','V1','V2') if tol==0 else ('V1','V2')):
                    got=None; firsttouch=None
                    for i in range(k+1,len(tb)-1):
                        if T[i]>'12:30' or h[i]>=dh: break
                        if kb[i] is None or h[i]<kb[i]-tol*V.tick(kb[i]): continue
                        if firsttouch is None: firsttouch=T[i]
                        if c[i]>=kb[i]:                      # 往上衝
                            if mode=='abandon': break
                            continue
                        if ent=='V0': got=i; break
                        if ent=='V1':
                            if c[i]<o[i]: got=i; break
                            if mode=='abandon': break
                        else:
                            if c[i+1]<c[i] and h[i+1]<dh: got=i+1; break
                            if mode=='abandon': break
                    if got is not None: E.append(dict(day=day,code=code,sig=s.t,combo=f'{ent}_{mode}_t{tol}',i=got,t=T[got],e=float(c[got]),first=firsttouch))
        E.append(dict(day=day,code=code,sig=s.t,combo='A',i=k,t=s.t,e=float(c[k])))
E=pd.DataFrame(E); E.to_pickle('kb_E.pkl'); print(len(E),'unique',len(E.drop_duplicates(['day','code','i'])))
print(E[(E.code=='2327')&(E.day=='2026-12-23')][['combo','t','e','first']].to_string(index=False))
