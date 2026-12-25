import pandas as pd, numpy as np
exec(open('model.py').read().split("days=sorted")[0])
days=sorted(D.day.unique()); tr=set(days[:14])
H=D[D.candH]; L=D[D.candL]
def rep(name,X,y,mfe):
    a=X[X.day.isin(tr)]; b=X[~X.day.isin(tr)]
    pd_=X.groupby('day')[y].mean()
    return f'{name}: 訓練 {len(a)} 根 {a[y].mean():.2f} | 驗證 {len(b)} 根 {b[y].mean():.2f} 順向 {b[mfe].mean():.2f}% | 有訊號天數 {X.day.nunique()} 天 成功>基準天數 {(pd_>0.26).sum()}'
print('做空:新高候選 + 離Ka > A + 寬度對開盤 ≤ B + 加權離Kb > C   (基準 0.26)')
for A_ in (0.1,0.187,0.3):
    for B_ in (-12,-18,-25):
        for C_ in (0.0,0.155,0.3):
            X=H[(H['離Ka']>A_)&(H['m_寬度對開盤']<=B_)&(H['m_加權離Kb']>C_)]
            print('  ',rep(f'離Ka>{A_} 寬度對開盤≤{B_} 加權離Kb>{C_}',X,'short_ok','mfe_s'))
print('做多:新低候選 + 離Ka ≤ A + 加權近30創新低 > B   (基準 0.20)')
for A_ in (-0.2,-0.298,-0.5):
    for B_ in (5,10.5,15):
        X=L[(L['離Ka']<=A_)&(L['m_加權近30創新低']>B_)]
        print('  ',rep(f'離Ka≤{A_} 加權近30創新低>{B_}',X,'long_ok','mfe_l').replace('>基準天數','>0.20天數') )
