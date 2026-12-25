# 進場那一刻的大盤:開盤(對昨收)、前 20 分鐘、前 10 分鐘(加權 / 台指)→ 空單結果
import pandas as pd, numpy as np
X=pd.read_pickle('envloss.pkl'); out=[]
def mn(t): return int(t[:2])*60+int(t[3:5])
for d,G in X.groupby('day'):
    D=pd.read_pickle(f'build_cache/{d}.pkl')
    for nm in ('m_加權','m_台指'):
        s=D.groupby('t')[nm].first().dropna(); s.index=[mn(t) for t in s.index]; s=s.sort_index()
        G[nm+'開盤']=s.iloc[0] if len(s) else np.nan
        def at(t): 
            q=s[s.index<=t]; return q.iloc[-1] if len(q) else np.nan
        G[nm+'現']=[at(mn(t)) for t in G.t]
        G[nm+'前20']=[at(mn(t))-at(mn(t)-20) if mn(t)-20>=s.index[0] else at(mn(t))-s.iloc[0] for t in G.t]
        G[nm+'前10']=[at(mn(t))-at(mn(t)-10) if mn(t)-10>=s.index[0] else at(mn(t))-s.iloc[0] for t in G.t]
    out.append(G)
X=pd.concat(out); X.to_pickle('envopen.pkl')
f=lambda s:f'{len(s):3d} 筆 {s.mean():+.2f}% 賺 {(s>0).mean():.0%}'
for nm in ('m_加權','m_台指'):
    print(f'== {nm} ==')
    print('大輸/小輸/贏 中位:'); print(X.groupby('組')[[nm+'開盤',nm+'前20',nm+'前10',nm+'現']].median().round(2).T.to_string())
    for col,bins in ((nm+'開盤',[-9,-0.5,0,0.5,9]),(nm+'前20',[-9,-0.3,-0.1,0,0.1,0.3,9]),(nm+'前10',[-9,-0.2,-0.05,0,0.05,0.2,9])):
        print(col); 
        for p,Y in (('≤11/24',X[X.day<='2026-11-24']),('≥11/25',X[X.day>'2026-11-24'])):
            print('  ',p,' | '.join(f'{iv}:{f(g.r)}' for iv,g in Y.groupby(pd.cut(Y[col],bins),observed=True)))
for nm in ('m_加權','m_台指'):
    print(f'\n{nm} 前20 / 前10 方向組合:')
    X['k']=np.where(X[nm+'前20']>0,'20漲','20跌')+np.where(X[nm+'前10']>0,'10漲','10跌')
    for p,Y in (('≤11/24',X[X.day<='2026-11-24']),('≥11/25',X[X.day>'2026-11-24'])): print('  ',p,' | '.join(f'{k}:{f(g.r)}' for k,g in Y.groupby('k')))
