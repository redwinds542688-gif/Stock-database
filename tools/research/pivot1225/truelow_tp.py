# 新的低點訊號(創新低後等 K 根沒破 + 模型分數高)當空單停利:虛擬 A / B、高點規則空單
import pandas as pd, numpy as np
exec(open('exitlow.py',encoding='utf-8').read().split("def test(")[0])
D2=pd.read_pickle('all2.pkl')[['day','code','t']].sort_values(['day','code','t']).reset_index(drop=True)
A=app_trades('app/bt_fill.json'); B=app_trades('app/bt_fill_a.json')
for K in (10,20,30):
    S=pd.read_pickle(f'truelow_K{K}.pkl'); S['t']=D2.loc[S.idx,'t'].values
    for q in (0.9,0.8,0.5):
        th=S.p.quantile(q); Sg=S[S.p>=th]
        SIG={}
        for r in Sg.itertuples(): SIG.setdefault((r.day,r.code),[]).append((r.t,r.idx))
        for nm,TT in (('虛擬A',A),('虛擬B',B)):
            o=n=0; hit=b=w=0
            for tr in TT:
                G=GR.get((tr['day'],tr['code']))
                if G is None: continue
                new=tr['vnet']
                for t_,ix_ in sorted(SIG.get((tr['day'],tr['code']),[])):
                    if tr['te']<t_<tr['tx']:
                        c_=float(G[G.t==t_].c.iloc[0])
                        if c_<tr['pe']:
                            new=(tr['pe']-c_)*tr['q']*1000-tr['fee']; hit+=1; b+=new>tr['vnet']; w+=new<tr['vnet']; break
                o+=tr['vnet']; n+=new
            print(f'等{K}根 分數前{int((1-q)*100)}% {nm} 空單: 觸發 {hit}(變好 {b} 變差 {w}) 差 {n-o:+,.0f}',flush=True)
