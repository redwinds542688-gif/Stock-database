# 突破做多 加「主動買」:突破那根 / 前 5 根 主動買 ÷ 主動賣、主動買量 ÷ 前 20 根均量、大單買賣(tickmin)
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
for day in sys.argv[1:]:
    f=f'lh34/{day}.pkl'; R=pd.read_pickle(f)
    if '主動買比' in R.columns: continue
    tmf=f'tickmin/{day}.pkl'
    if not os.path.exists(tmf) or len(R)==0: R['主動買比']=np.nan; R.to_pickle(f); print(day,'沒有 tickmin'); continue
    TM=pd.read_pickle(tmf); TM['code']=TM.code.astype(str); TB=V.read_bars(day,{}); add=[]
    G={c:g.set_index('m') for c,g in TM.groupby('code')}
    for r in R.itertuples():
        tb=TB[r.code]; T=[q[0] for q in tb]; v=np.array([q[5] for q in tb],float); i=T.index(r.t)
        g=G.get(r.code); 
        if g is None: add.append({}); continue
        g=g.reindex(T).fillna(0); bv=g.bv.values; sv=g.sv.values; bbv=g.bbv.values; bsv=g.bsv.values
        av=max(v[max(0,i-20):i].mean(),1)
        add.append(dict(主動買比=bv[i]/max(sv[i],1),前5主動買比=bv[i-4:i+1].sum()/max(sv[i-4:i+1].sum(),1),主動買量倍=bv[i]/av,前5主動買量倍=bv[i-4:i+1].mean()/av,
                        大單買=bbv[i-4:i+1].sum(),大單賣=bsv[i-4:i+1].sum(),大單淨買=bbv[i-4:i+1].sum()-bsv[i-4:i+1].sum()))
    A=pd.DataFrame(add,index=R.index).astype('float32'); R=pd.concat([R,A],axis=1); R.to_pickle(f); print(day,len(R),'ok',flush=True)
