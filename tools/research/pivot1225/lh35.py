# 突破做多 換出場:lh34 同一批突破(下一根開盤買),停損改成 ① 收在 Kb 下 ② 收在 VWAP 下 ③ 收在 Ka 下;
# 共同:浮賺≥3% 後整根K在Ka下的黑K平、13:24。結果寫回 lh34/<日>.pkl 欄 r_kb / r_vw / r_ka
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
for day in sys.argv[1:]:
    f=f'lh34/{day}.pkl'; R=pd.read_pickle(f)
    if 'r_kb' in R.columns or len(R)==0: continue
    TB=V.read_bars(day,{}); cache={}; out={'r_kb':[],'r_vw':[],'r_ka':[]}
    for r in R.itertuples():
        if r.code not in cache:
            tb=TB[r.code]; T=[q[0] for q in tb]; o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb]); v=np.array([q[5] for q in tb],float)
            pb=V._pbar(day,r.code); pc=[q[4] for q in pb][-40:]; n=len(pc)
            ka=np.array(V._ma(pc+list(c),10)[n:],float); kb=np.array(V._ma(pc+list(c),28)[n:],float)
            tp=(h+l+c)/3; vw=np.cumsum(tp*v)/np.maximum(np.cumsum(v),1)
            cache[r.code]=(T,o,h,l,c,ka,kb,vw,next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1))
        T,o,h,l,c,ka,kb,vw,end=cache[r.code]; i=T.index(r.t); e=o[i+1]
        for key,line in (('r_kb',kb),('r_vw',vw),('r_ka',ka)):
            x=None
            for q in range(i+1,end+1):
                if c[q]<line[q]: x=c[q]; break
                if (h[i+1:q+1].max()-e)/e*100>=3 and h[q]<ka[q] and c[q]<o[q]: x=c[q]; break
            if x is None: x=c[end]
            out[key].append((x-e)/e*100-0.22)
    for k,vv in out.items(): R[k]=np.array(vv,dtype='float32')
    R.to_pickle(f); print(day,len(R),*[f'{k} {np.mean(vv):+.2f}%' for k,vv in out.items()],flush=True)
