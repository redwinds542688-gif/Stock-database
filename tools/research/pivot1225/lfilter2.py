# 擋掉「大環境還在漲」的空單後,剩下的成績(前 14 / 後 6 天、每天、門檻鄰近)
import pandas as pd, numpy as np
S=pd.read_pickle('lsig.pkl')
ALL=['2026-11-27','2026-11-30','2026-12-01','2026-12-02','2026-12-03','2026-12-04','2026-12-07','2026-12-08','2026-12-09','2026-12-10','2026-12-11','2026-12-14','2026-12-15','2026-12-16','2026-12-17','2026-12-18','2026-12-21','2026-12-22','2026-12-23','2026-12-24']
TR=set(ALL[:14])
def rep(name,keep):
    K=S[keep]; B=S[~keep]; a=K[K.day.isin(TR)]; b=K[~K.day.isin(TR)]
    print(f'{name}: 留 {len(K)} 筆 每筆 {K.ret.mean():+.2f}% 賺 {(K.ret>0).mean():.0%} 被突破 {K.broke.mean():.0%} | 前14天 {len(a)} 筆 {a.ret.mean():+.2f}% / 後6天 {len(b)} 筆 {b.ret.mean():+.2f}% | 擋掉 {len(B)} 筆(贏 {(B.ret>0).sum()})合計 {B.ret.sum():+.0f}% | 正天數 {(K.groupby("day").ret.sum()>0).sum()}/{K.day.nunique()}')
rep('原本(全部)',S.ret.notna())
for th in (0.0,0.1,0.2,0.3):
    rep(f'寬度方向性 ≥ {th}',S['m_寬度方向性']>=th)
for th in (0,1,2):
    rep(f'台指近30創新低 ≤ {th}',S['m_台指近30創新低']<=th)
for th in (-10,-5,0):
    rep(f'寬度近30 ≥ {th}',S['m_寬度近30']>=th)
for th in (0.0,0.1,0.2):
    rep(f'加權方向性 ≥ {th}',S['m_加權方向性']>=th)
