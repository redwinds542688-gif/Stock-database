# 隨意空 主導$:同時 ≤12 檔、500 萬(當日買賣成交 + 未平倉漲停預留 + 新單(進場+漲停)×張)、20 萬分級張數、一分一檔(規則優先序)
import sys, os, re, math, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
exec(open('lh12.py',encoding='utf-8').read().split('for side,nm in')[0])
X=A[A.side==-1].reset_index(drop=True)
def cm(c):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
PRI={"H2'":0,"H3'":1,"H4+":2,"H1'":3,"H5+":4}
U=np.zeros(len(X),bool); which=np.array(['']*len(X),dtype=object)
for rn,cs in R[-1].items():
    m=np.logical_and.reduce([cm(c) for c in cs]); which[m&~U]=rn; U|=m
S=X[U].assign(規則=which[U]).sort_values(['day','code','t']).drop_duplicates(['day','code']).reset_index(drop=True)
ARM,SLOTS,AMT=3.0,12,5_000_000
def lim_up(y): v=y*1.1; t=V.tick(v); return math.floor(v/t+1e-9)*t
trades=[]; TB={}
for r in S.itertuples():
    if r.day not in TB: TB={r.day:V.read_bars(r.day,{})}
    tb=TB[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code); y=V._prev_close(r.day,r.code)
    o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float)
    end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1); i0=T.index(r.t); ie=T.index(r.t_ext); hi=h[ie]; ei=i0+1
    if ei>end or T[ei]>'13:10': continue
    e=o[ei]; x=None
    for q in range(ei,end+1):
        if h[q]>hi: x,xt,w=hi,T[q],'破高'; break
        if (e-l[ei:q+1].min())/e*100>=ARM and l[q]>ka[q] and c[q]>o[q]: x,xt,w=c[q],T[q],'整根K在Ka上'; break
    if x is None: x,xt,w=c[end],T[end],'13:24'
    trades.append(dict(day=r.day,code=r.code,t=T[ei],xt=xt,e=e,x=x,why=w,規則=r.規則,pri=PRI[r.規則],lu=lim_up(y),正解=r.正解))
Tr=pd.DataFrame(trades)
def lots_of(e): return V.NEW(e) or 1
def net(e,x,n): return V.vnet_short(e,x,n)
Tr['張']=Tr.e.map(lots_of); Tr['不限額$']=[net(a,b,n) for a,b,n in zip(Tr.e,Tr.x,Tr.張)]
rows=[]
for d,G in Tr.groupby('day'):
    G=G.sort_values(['t','pri']); held=[]; turnover=0.0; used_min=set()
    for r in G.itertuples():
        # 先處理已出場的
        for hh in [z for z in held if z['xt']<=r.t]: held.remove(hh)
        nov=any(z['ov'] for z in held)
        if len(held)>=SLOTS-(1 if nov else 0): continue
        reserve=sum(z['n']*z['lu']*1000 for z in held)
        n=V.NEW(r.e); ov=False
        if not n:
            if r.e*1000<=400000 and len(held)<4 and not nov: n,ov=1,True
            else: continue
        while n>=1 and turnover+reserve+(r.e+r.lu)*1000*n>AMT: n-=1
        if n<1: continue
        turnover+=(r.e+r.x)*1000*n; held.append(dict(xt=r.xt,n=n,lu=r.lu,ov=ov))
        rows.append(dict(day=d,code=r.code,t=r.t,xt=r.xt,e=r.e,x=r.x,張=n,why=r.why,規則=r.規則,主導=net(r.e,r.x,n),正解=r.正解))
M=pd.DataFrame(rows); M.to_pickle('lh15_cap.pkl'); Tr.to_pickle('lh15_all.pkl')
for nm,Z,col in (('不限額(訊號都做)',Tr,'不限額$'),('隨意空(主導投資限額)',M,'主導')):
    dd=Z.groupby('day')[col].sum()
    print(f'\n== {nm}:{len(Z)} 筆,合計 {Z[col].sum():+,.0f} 元,每筆 {Z[col].mean():+,.0f},賺 {(Z[col]>0).mean():.0%};{len(dd)} 天,輸天 {(dd<0).sum()},最好一天 {dd.max():+,.0f},最差一天 {dd.min():+,.0f}')
    for p,PP in (('11/25~12/09',Z.day<='2026-12-09'),('12/10~12/24',Z.day>'2026-12-09')): print(f'   {p}:{PP.sum()} 筆 合計 {Z[PP][col].sum():+,.0f}')
print('\n每天:'); print(M.groupby('day').agg(筆=('主導','size'),損益=('主導','sum')).astype(int).to_string())
print('\n主導 出場原因',M.groupby('why').主導.agg(['count','sum','mean']).round(0).to_dict('index'))
