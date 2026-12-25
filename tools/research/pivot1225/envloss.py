# 隨意多空版 空單(長紅1.2+低點):進場那一刻的大環境 / 族群 → 輸單(尤其大輸)跟贏單差在哪;也看「當天加權收盤漲跌」(事後,只用來說明)
import pandas as pd, numpy as np
R=pd.read_pickle('freever_nostop.pkl'); k='pct1.2+低點'
cols=['m_加權','m_加權近15','m_加權近30','m_加權對開盤','m_加權離Kb','m_加權Ka斜','m_台指近15','m_台指離Kb','m_台指Ka斜','m_寬度','m_寬度近15','m_寬度方向性','m_寬度離Kb','族群近15','族群對開盤','族群方向性','族群上漲比15','m_大盤委買賣比15']
rows=[]; day_ix={}
for d,G in R.groupby('day'):
    D=pd.read_pickle(f'build_cache/{d}.pkl'); D['code']=D.code.astype(str)
    day_ix[d]=D.sort_values('t').groupby('t')['m_加權'].first().iloc[-1]
    X=G.merge(D[['code','t']+cols],on=['code','t'],how='left'); rows.append(X)
X=pd.concat(rows); X['加權當天收']=X.day.map(day_ix); X['r']=X[k]
X['組']=np.where(X.r<=-3,'大輸≤-3%',np.where(X.r<=0,'小輸','贏'))
pd.set_option('display.width',250)
print(X.groupby('組')[cols+['加權當天收']].median().T.round(2).to_string())
print('\n各組筆數',X.組.value_counts().to_dict())
print('\n大輸的單:'); print(X[X.r<=-3][['day','code','t','r','m_加權','m_加權近15','m_台指近15','m_寬度','m_寬度方向性','族群近15','加權當天收']].round(2).sort_values('r').to_string(index=False))
print('\n依進場時加權漲跌(m_加權)分組:'); print(X.groupby(pd.cut(X.m_加權,[-9,-1,-0.5,0,0.5,1,9]),observed=True).r.agg(['count','mean',lambda s:(s>0).mean()]).round(2).to_string())
print('\n依族群近15分組:'); print(X.groupby(pd.qcut(X.族群近15,4,duplicates='drop'),observed=True).r.agg(['count','mean',lambda s:(s>0).mean()]).round(2).to_string())
X.to_pickle('envloss.pkl')
