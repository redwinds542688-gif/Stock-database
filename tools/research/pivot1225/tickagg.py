# 逐筆 → 每檔每分鐘 主動買量 / 主動賣量 / 大單(≥20 張)主動買、賣量。主動買 = 成交價 ≥ 委賣價,主動賣 = 成交價 ≤ 委買價(和中繼 tf 同一套;中間價不算)
import pandas as pd, numpy as np, sys, os
SRC=os.path.expanduser('~/mnt/bridge/ticks_yuanta'); os.makedirs('tickmin',exist_ok=True)
for d in sys.argv[1:]:
    fo=f'tickmin/{d}.pkl'
    if os.path.exists(fo): continue
    T=pd.read_csv(f'{SRC}/{d}.csv',usecols=['code','time','price','vol','bid','ask'],dtype={'code':str,'time':str},engine='c')
    T=T[T.code.str[:1].str.isdigit()]
    T['m']=T.time.str[:5]; T=T[(T.m>='09:00')&(T.m<='13:30')]
    px=T.price.values; b=T.bid.values; a=T.ask.values
    sd=np.where((a<=0)&(b>0),1,np.where((b<=0)&(a>0),-1,np.where((a>0)&(px>=a-1e-9),1,np.where((b>0)&(px<=b+1e-9),-1,0))))
    lots=T.vol.values/1000.0 if T.vol.median()>=1000 else T.vol.values.astype(float)   # 有的檔案量是股
    T['bv']=np.where(sd>0,lots,0); T['sv']=np.where(sd<0,lots,0); big=lots>=20
    T['bbv']=np.where((sd>0)&big,lots,0); T['bsv']=np.where((sd<0)&big,lots,0)
    G=T.groupby(['code','m'],sort=False)[['bv','sv','bbv','bsv']].sum().reset_index()
    G.to_pickle(fo); print(d,len(T),'筆',len(G),'檔分鐘',f'量中位 {np.median(lots):.0f}',flush=True)
