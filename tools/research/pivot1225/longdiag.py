# 隨意多空版(09:35 自動判斷+看大盤)多單:進場那根的特徵,贏/輸差在哪;每個特徵分四組看兩段勝率與每筆
import pandas as pd, numpy as np
O=pd.read_pickle('fvall_0_2_1_combouser5_1_3_1_1_0.2_1__M01_S00_NB0935_A11.pkl'); L=O[O.side=='多'].copy()
cols=['對昨收','離VWAP','離今高','離今低','區間位置','對開盤','跳空','今日振幅','離Ka','離Kb','Ka離Kb','Kb斜','OBV減Ob','OBV減Oc','量倍5','比加權今','比加權15','族群近15','族群對開盤','m_加權','m_加權近15','m_加權對開盤','m_寬度','m_寬度方向性','高後跌幅','低後漲幅','前30','對60前','VWAP斜','方向性']
rows=[]
for d,G in L.groupby('day'):
    D=pd.read_pickle(f'build_cache/{d}.pkl'); D['code']=D.code.astype(str)
    rows.append(G.merge(D[['code','t']+[c for c in cols if c in D.columns]],on=['code','t'],how='left'))
X=pd.concat(rows); X['贏']=X.r>0; P=X.day<='2026-11-24'; X.to_pickle('longdiag.pkl')
print('多單',len(X),'≤11/24',P.sum(),'≥11/25',(~P).sum())
print(X.groupby(P.map({True:'≤11/24',False:'≥11/25'}))[['r','贏']].mean().round(2))
out=[]
for k in cols:
    if k not in X: continue
    try: q=pd.qcut(X[k],4,duplicates='drop')
    except Exception: continue
    g1=X[P].groupby(q[P],observed=True).r.mean(); g2=X[~P].groupby(q[~P],observed=True).r.mean()
    n=X.groupby(q,observed=True).size()
    out.append((k,[f'{iv}:{a:+.2f}/{b:+.2f}' for iv,a,b in zip(g1.index,g1.values,g2.reindex(g1.index).values)]))
for k,v in out: print(k,' | '.join(v))
