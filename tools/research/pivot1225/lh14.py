# 最高點做空 優化:進場(訊號收盤 / 下一根開盤)× 出場參數格;看兩半、去掉最好一天
import sys, os, re, itertools, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
exec(open('lh12.py',encoding='utf-8').read().split('for side,nm in')[0])
X=A[A.side==-1].reset_index(drop=True)
def cm(c):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
U=np.zeros(len(X),bool); which=np.array(['']*len(X),dtype=object)
for rn,cs in R[-1].items():
    m=np.logical_and.reduce([cm(c) for c in cs]); which[m&~U]=rn; U|=m
S=X[U].assign(規則=which[U]).sort_values(['day','code','t']).drop_duplicates(['day','code']).reset_index(drop=True)
D={}; TB={}
for r in S.itertuples():
    if r.day not in TB: TB={r.day:V.read_bars(r.day,{})}
    tb=TB[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code)
    o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float); kb=np.array(V._ma(pc+list(c),28)[n:],dtype=float)
    end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1)
    D[r.Index]=(T.index(r.t),T.index(r.t_ext),o,h,l,c,ka,kb,end)
def sim(k,ent,arm,trig,stop):
    i0,ie,o,h,l,c,ka,kb,end=D[k]
    if ent=='收': ei=i0; e=c[i0]
    else: ei=i0+1; e=o[i0+1]
    if ei>end: return np.nan
    hi=h[ie]
    for q in range(ei+ (1 if ent=='收' else 0),end+1):
        if stop=='破高' and h[q]>hi: return (e-hi)/e*100-0.22
        if stop.startswith('Kb') and c[q]>kb[q]*(1+float(stop[2:])/100): return (e-c[q])/e*100-0.22
        lo=l[ei:q+1].min(); fav=(e-lo)/e*100
        if arm is not None and fav>=arm:
            if (trig=='整根' and l[q]>ka[q] and c[q]>o[q]) or (trig=='收上' and c[q]>ka[q]): return (e-c[q])/e*100-0.22
    return (e-c[end])/e*100-0.22
P=(S.day<='2026-12-09').values; res=[]
for ent,arm,trig,stop in itertools.product(('收','開'),(1.0,1.5,2.0,3.0,None),('整根','收上'),('破高','Kb0.5','Kb1','Kb1.5','無')):
    if arm is None and trig=='收上': continue
    r=np.array([sim(k,ent,arm,trig,stop) for k in range(len(S))]); ok=~np.isnan(r)
    day=pd.Series(r[ok],index=S.day[ok]).groupby(level=0).sum()
    res.append(dict(進場=ent,啟動=arm,條件=trig if arm else '-',停損=stop,筆=ok.sum(),每筆=np.nanmean(r),勝=np.nanmean(r>0),前半=np.nanmean(r[P]),後半=np.nanmean(r[~P]),最差=np.nanmin(r),天平均=day.mean(),去最好一天=(day.sum()-day.max())/(len(day)-1),賺的天=(day>0).mean()))
Rz=pd.DataFrame(res); Rz['穩']=Rz[['前半','後半']].min(axis=1)
pd.set_option('display.width',220)
print('訊號',len(S),'筆;每檔每天一次')
print(Rz.sort_values('穩',ascending=False).head(15).round(2).to_string(index=False))
print('\n對照:'); print(Rz[(Rz.啟動==2.0)&(Rz.條件=='整根')&(Rz.停損=='Kb1')].round(2).to_string(index=False)); print(Rz[Rz.啟動.isna()].round(2).to_string(index=False))
Rz.to_pickle('lh14.pkl')
