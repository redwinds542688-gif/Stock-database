# 逐筆 → 每檔每分鐘「承接 / 恐慌」細項:筆數、平均每筆張數、最大一筆、這分鐘最低價成交量 / 筆數(低價承接)、最高價成交量 / 筆數、
# 最後 20 秒主動賣 / 主動買、平均買賣價差 %
import pandas as pd, numpy as np, sys, os
SRC=os.path.expanduser('~/mnt/bridge/ticks_yuanta'); os.makedirs('tickmin2',exist_ok=True)
for d in sys.argv[1:]:
    fo=f'tickmin2/{d}.pkl'
    if os.path.exists(fo): continue
    T=pd.read_csv(f'{SRC}/{d}.csv',usecols=['code','time','price','vol','bid','ask'],dtype={'code':str,'time':str})
    T=T[T.code.str[:1].str.isdigit()]; T['m']=T.time.str[:5]; T=T[(T.m>='09:00')&(T.m<='13:30')].copy()
    px=T.price.values; b=T.bid.values; a=T.ask.values; T['lots']=T.vol.astype(float)
    sd=np.where((a<=0)&(b>0),1,np.where((b<=0)&(a>0),-1,np.where((a>0)&(px>=a-1e-9),1,np.where((b>0)&(px<=b+1e-9),-1,0))))
    T['sd']=sd; T['sec']=T.time.str[6:8].astype(float,errors='ignore') if T.time.str.len().max()>=8 else 0
    T['sec']=pd.to_numeric(T.time.str[6:8],errors='coerce')
    T['spr']=np.where((a>0)&(b>0),(a-b)/px*100,np.nan)
    g=T.groupby(['code','m'],sort=False)
    A=g.agg(筆數=('lots','size'),總張=('lots','sum'),最大單=('lots','max'),pmin=('price','min'),pmax=('price','max'),價差=('spr','mean')).reset_index()
    T=T.merge(A[['code','m','pmin','pmax']],on=['code','m'])
    T['at_lo']=np.isclose(T.price,T.pmin); T['at_hi']=np.isclose(T.price,T.pmax); T['last20']=T.sec>=40
    T['低價量']=np.where(T.at_lo,T.lots,0); T['低價筆數']=T.at_lo.astype(int); T['高價量']=np.where(T.at_hi,T.lots,0); T['高價筆數']=T.at_hi.astype(int)
    T['尾20賣']=np.where((T.sd<0)&T.last20,T.lots,0); T['尾20買']=np.where((T.sd>0)&T.last20,T.lots,0)
    B=T.groupby(['code','m'],sort=False)[['低價量','低價筆數','高價量','高價筆數','尾20賣','尾20買']].sum().reset_index()
    A=A.merge(B,on=['code','m']); A.to_pickle(fo); print(d,len(A),flush=True)
