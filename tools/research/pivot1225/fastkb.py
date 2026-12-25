# 空單進場那根碰 Kb 之前的速度:近 3 / 5 根從最低點拉上來多少 %(急速碰 Kb vs 慢慢靠近)→ 隨意多空版空單結果(pct1.2+低點,全靠訊號)
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
X=pd.read_pickle('envopen.pkl').reset_index(drop=True); TBd={}; f3=[]; f5=[]; nb=[]
for r in X.itertuples():
    if r.day not in TBd: TBd={r.day:V.read_bars(r.day,{})}
    tb=TBd[r.day][r.code]; T=[q[0] for q in tb]; i=T.index(r.t); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb]); h=np.array([q[2] for q in tb])
    f3.append((h[i]/l[max(0,i-3):i+1].min()-1)*100); f5.append((h[i]/l[max(0,i-5):i+1].min()-1)*100)
    a=max(1,i-5); nb.append(int((c[a:i]>c[a-1:i-1]).sum()))
X['急拉3']=f3; X['急拉5']=f5; X['前5根收漲數']=nb; X.to_pickle('fastkb.pkl'); P=X.day<='2026-11-24'
f=lambda s:f'{len(s):3d} 筆 {s.mean():+.2f}% 賺 {(s>0).mean():.0%}'
for k,bins in (('急拉3',[-1,0.5,1,1.5,2,99]),('急拉5',[-1,0.5,1,1.5,2,3,99]),('前5根收漲數',[-1,1,2,3,5])):
    print(k)
    for p,PP in (('≤11/24',P),('≥11/25',~P)): print('  ',p,' | '.join(f'{iv}:{f(g.r)}' for iv,g in X[PP].groupby(pd.cut(X[PP][k],bins),observed=True)))
M=X.m_加權現-X.m_加權開盤>=-1.0
for th in (1.0,1.5,2.0):
    s=f'大盤條件 + 急拉5 <{th}% 才空'
    for p,PP in (('≤11/24',P),('≥11/25',~P)): s+=f' | {p} {f(X[PP&M&(X.急拉5<th)].r)}(擋掉 {f(X[PP&M&(X.急拉5>=th)].r)})'
    print(s)
print(X[(X.day=='2026-12-23')&X.code.isin(['3704','2327','2481','3026'])][['code','t','急拉3','急拉5','r']].round(2).to_string(index=False))
