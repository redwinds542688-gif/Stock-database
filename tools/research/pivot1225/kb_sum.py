import pandas as pd, numpy as np
E=pd.read_pickle('kb_E.pkl'); X=pd.concat([pd.read_pickle(f'kb_sim_{p}.pkl') for p in range(4)]).drop_duplicates(['day','code','i'])
M=E.merge(X,on=['day','code','i'],how='left'); M['ret']=(M.e-M.x)/M.e*100-0.22
S=pd.read_pickle('short_sigs.pkl'); n=len(S)
print('國巨:'); print(M[(M.code=='2327')&(M.day=='2026-12-23')][['combo','t','e','xt','x','why','ret']].round(2).to_string(index=False))
rows=[]
for cb,G in M.groupby('combo'):
    r=dict(組合=cb,筆數=len(G))
    for nm,Y in (('≤11/24',G[G.day<='2026-11-24']),('≥11/25',G[G.day>'2026-11-24'])):
        r[nm+'筆']=len(Y); r[nm+'每筆%']=round(Y.ret.mean(),2); r[nm+'賺']=f'{(Y.ret>0).mean():.0%}'; r[nm+'合計%']=round(Y.ret.sum(),1)
    rows.append(r)
print(pd.DataFrame(rows).to_string(index=False))
A=M[M.combo=='A']; print('\n藍點出場原因:'); print(A.groupby('why').ret.agg(['count','mean']).round(2).sort_values('count',ascending=False).head(8).to_string())
B=M[M.combo=='V0_cont_t0']; print('\n第二空點(主組合)出場原因:'); print(B.groupby('why').ret.agg(['count','mean']).round(2).sort_values('count',ascending=False).head(8).to_string())
# 同一筆訊號 藍點 vs 第二空點
J=A[['day','code','sig','ret']].merge(B[['day','code','sig','ret','t']],on=['day','code','sig'],suffixes=('_A','_B'))
print(f'\n同一批 {len(J)} 筆訊號:藍點 {J.ret_A.mean():+.2f}% → 第二空點 {J.ret_B.mean():+.2f}%;沒出現第二空點的 {n-len(J)} 筆 藍點 {A[~A.set_index(["day","code","sig"]).index.isin(J.set_index(["day","code","sig"]).index)].ret.mean():+.2f}%')
M.to_pickle('kb_result.pkl')
