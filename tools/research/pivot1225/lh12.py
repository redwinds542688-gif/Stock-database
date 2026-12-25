# 各組合併(任一組成立就算喊):不重複的次數、準度、涵蓋多少真高低點
import glob, re, pandas as pd, numpy as np
A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True)
R={-1:{"H2'":['離Kb≤-0.041','m_寬度≤40.8','是當天極值≥1','第1根主動比≥7'],
       "H3'":['離Kb≤-0.041','m_寬度≤40.8','是當天極值≥1','第1根主動比≥5','m_加權近30創新高_Δ5≤0'],
       "H4+":['後5主動比≥3.83','前30≤0','m_加權≤-0.519','是當天極值≥1','後5大單逆≤0'],
       "H1'":['契合度30≥0.499','m_台指≤-0.621','低後回收比≥0.4','是當天極值≥1'],
       "H5+":['Ka在上≤-1','m_大盤委買賣比15_Δ5≤-0.0117','m_台指減加權斜5≤-0.0332','是當天極值≥1','K振幅≥0.322']},
   1:{"L2+":['離Kb≥0.195','m_大盤量近15倍≥1.12','是當天極值≥1','離今高≤1.93','連線斜率≥-0.321','m_寬度今低_Δ5≥0'],
      "L1+大單":['Ka離Kb≥0.0375','是當天極值≥1','m_大盤量近15倍≥1.12','m_台指近30創新高≤0','後5大單順≥40'],
      "L1+寬度":['Ka離Kb≥0.0375','是當天極值≥1','m_大盤量近15倍≥1.12','m_台指近30創新高≤0','m_寬度Ka離Kb開口5≥0.106'],
      "L3+":['m_大盤量近15倍≥1.24','收過Kb≥1','是當天極值≥1','Ka離Kb≥-0.0318','m_大盤量近15倍_Δ5≤0.14','後5大單逆≤0','m_加權近30創新低_Δ5≤0'],
      "L4+":['m_寬度Ka在上_Δ5≤0','m_寬度離Kb≤-0.845','是當天極值≥1','離VWAP≥-0.157','後5大單逆≤0']}}
for side,nm in ((-1,'最高點'),(1,'最低點')):
    X=A[A.side==side].reset_index(drop=True); y=X.正解.values.astype(bool); H=(X.day<='2026-12-09').values
    def cm(c):
        k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
        return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
    U=np.zeros(len(y),bool); print(f'\n== {nm}(真高低點共 {y.sum()} 個,22 天)')
    for rn,cs in R[side].items():
        m=np.logical_and.reduce([cm(c) for c in cs]); new=m&~U; U|=m
        print(f'  {rn:8s} 單獨 喊 {m.sum():3d} 對 {(m&y).sum():3d}({(m&y).sum()/m.sum():.0%}) | 加進來後新增 {new.sum():3d} 次 → 合計不重複 喊 {U.sum()} 對 {(U&y).sum()} 準 {(U&y).sum()/U.sum():.1%}(前 {(U&y&H).sum()/max((U&H).sum(),1):.1%} / 後 {(U&y&~H).sum()/max((U&~H).sum(),1):.1%})')
    d=X[U].day.nunique(); print(f'  合計:{U.sum()} 次、{d} 天、平均一天 {U.sum()/22:.1f} 次;涵蓋真{nm} {(U&y).sum()}/{y.sum()} = {(U&y).sum()/y.sum():.1%};涉及 {X[U].code.nunique()} 檔')
