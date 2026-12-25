# 第一根紅K站上Ka(空單浮賺≥2%後)→ 第二、三根:反抗變小(上影線遞減 或 主動賣遞減)、收盤往上、第三根最高碰到 Kb → 翻底確認
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
E=pd.read_pickle('kd_E.pkl'); E=E[E.combo=='KD0.5']; rows=[]; TBd={}; TMd={}
for r in E.itertuples():
    if r.day not in TBd:
        TBd={r.day:V.read_bars(r.day,{})}; f=f'tickmin/{r.day}.pkl'; TMd={r.day:pd.read_pickle(f) if os.path.exists(f) else None}
    if TMd[r.day] is None: continue
    tb=TBd[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code)
    o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float); kb=np.array(V._ma(pc+list(c),28)[n:],dtype=float)
    g=TMd[r.day]; g=g[g.code.astype(str)==r.code].set_index('m').reindex(T).fillna(0); sv=g.sv.values; bv=g.bv.values
    i0=int(r.i); end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1)
    for i in range(i0+1,end-3):
        if not (c[i]>ka[i] and c[i]>o[i] and (r.e-l[i0:i+1].min())/r.e*100>=2): continue
        us=h-np.maximum(o,c); a,b,d=i,i+1,i+2; lo=l[i0:i+1].min()
        fut=l[d+1:min(end,d+30)+1]
        rows.append(dict(day=r.day,code=r.code,t=T[i],t3=T[d],e=r.e,c1=c[a],c3=c[d],
            上影遞減=us[b]<=us[a] and us[d]<=us[b],主動賣遞減=sv[b]<=sv[a]*1.2 and sv[d]<=sv[b]*1.2 and False or (sv[d]<=sv[a]),
            收盤上=c[b]>=c[a] and c[d]>=c[b],碰Kb=h[d]>=kb[d],第3根買賣比=bv[d]/max(sv[d],1),
            真翻底=bool(len(fut)==0 or fut.min()>=lo),多30=(c[min(end,d+30)]/c[d]-1)*100-0.22,多收盤=(c[end]/c[d]-1)*100-0.22,
            平空第1根=(r.e-c[a])/r.e*100-0.22))
        break
R=pd.DataFrame(rows); R.to_pickle('red3.pkl'); P=R.day<='2026-11-24'
def show(nm,m):
    s=f'{nm:24s}'
    for p,PP in (('≤11/24',P),('≥11/25',~P)):
        Y=R[m&PP]; s+=f' | {p} {len(Y):2d} 個 真翻底 {Y.真翻底.mean():.0%} 做多30根 {Y.多30.mean():+.2f}%'
    print(s)
show('全部第一根紅K',R.t.notna())
show('收盤往上+碰Kb',R.收盤上&R.碰Kb)
show('上影遞減+收盤上+碰Kb',R.上影遞減&R.收盤上&R.碰Kb)
show('主動賣變小+收盤上+碰Kb',R.主動賣遞減&R.收盤上&R.碰Kb)
show('上影遞減+主動賣變小+收上+碰Kb',R.上影遞減&R.主動賣遞減&R.收盤上&R.碰Kb)
show('不符合(收上+碰Kb)',~(R.收盤上&R.碰Kb))
print(R[(R.code=='3704')&(R.day=='2026-12-23')].round(2).to_string(index=False))
