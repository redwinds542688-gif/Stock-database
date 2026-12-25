# 隨意多空版 全部藍點跑一天循環;紅K站上Ka(BODY=實體下限)平空;加大盤條件(加權離開盤跌 ≤1% 才開空)
import os, sys, pandas as pd, numpy as np
from fvday import run
S=pd.read_pickle('short_sigs.pkl').sort_values('day'); S=S[S.day>='2026-11-02']; EO=pd.read_pickle('envopen.pkl')[['day','code','m_加權開盤']].drop_duplicates(['day','code'])
out=[]
SS=S.drop_duplicates(['day','code']) if os.environ.get('AUTO','0')=='1' else S
for s in SS.itertuples():
    try: R=run(s.day,str(s.code),s.t)
    except Exception as ex: continue
    for (oi,k,op),(xi,xp,w),r in R['tr']: out.append(dict(day=s.day,code=str(s.code),side=k,t=R['T'][oi],xt=R['T'][xi],why=w,r=r))
O=pd.DataFrame(out); O.to_pickle(f"fvall_{os.environ.get('BODY','0.0')}_{os.environ.get('ARM','2.0')}_{os.environ.get('WR','1')}_{os.environ.get('ENTS',os.environ.get('ENT','kb'))}{os.environ.get('ENTL','')}_{os.environ.get('NOLOW','0')}_{os.environ.get('PB','3')}_{os.environ.get('ACC','1')}_{os.environ.get('RS','1')}_{os.environ.get('NEAR','0.2')}_{os.environ.get('OBVC','1')}_{os.environ.get('ENTL2','')}{os.environ.get('BASER','')}_M{os.environ.get('MKT','0')}{os.environ.get('MKTT','1')}_S{os.environ.get('STN','0')}{os.environ.get('STL','0')}_NB{os.environ.get('NB','0900').replace(':','')}_A{os.environ.get('AUTO','0')}{os.environ.get('AMKT','0')}{os.environ.get('HLD','0')}{os.environ.get('NOLOW','0')}_L{os.environ.get('LREQ','0')}{os.environ.get('LWIN','30')}.pkl")
for sd in ('空','多'):
    for p,X in (('≤11/24',O[(O.side==sd)&(O.day<='2026-11-24')]),('≥11/25',O[(O.side==sd)&(O.day>'2026-11-24')])):
        print(sd,p,f'{len(X)} 筆 每筆 {X.r.mean():+.2f}% 賺 {(X.r>0).mean():.0%} 最差 {X.r.min():+.1f}%',X.why.value_counts().to_dict())

T=O.groupby('day').r.sum(); print('每天合計 平均',round(T.mean(),2),'% 賺的天數',f'{(T>0).mean():.0%}')
for p,X in (('≤11/24',O[O.day<='2026-11-24']),('≥11/25',O[O.day>'2026-11-24'])): print('全部',p,f'{len(X)} 筆 每筆 {X.r.mean():+.2f}% 賺 {(X.r>0).mean():.0%}')

O['n']=O.groupby(['day','code']).cumcount(); F=O[O.n==0]
EO=pd.read_pickle('envopen.pkl')[['day','code','m_加權開盤']].drop_duplicates(['day','code'])
for p,Y in (('≤11/24',F[F.day<='2026-11-24']),('≥11/25',F[F.day>'2026-11-24'])): print('第1筆空單',p,f'{len(Y)} 筆 每筆 {Y.r.mean():+.2f}% 賺 {(Y.r>0).mean():.0%}',Y.why.value_counts().to_dict())

MK=EO.merge(pd.read_pickle('envopen.pkl')[['day','code','m_加權現']].drop_duplicates(['day','code']),on=['day','code'])

for wy in sorted(O.why.unique()): pass

for d in ('2026-11-11','2026-12-16'):
    Y=O[O.day==d]; print(d,'全部',len(Y),'筆 合計',round(Y.r.sum(),1),'% | 空',(Y.side=='空').sum(),'多',(Y.side=='多').sum())
