# 隨意空 主導$:同時 ≤12 檔、500 萬(當日買賣成交 + 未平倉漲停預留 + 新單(進場+漲停)×張)、20 萬分級張數、一分一檔(規則優先序)
import sys, os, re, math, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
exec(open('lh12.py',encoding='utf-8').read().split('for side,nm in')[0].replace("A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True)","A=pd.concat([(lambda d:d[(d.side==-1)&(d.是當天極值>=1)])(pd.read_pickle(f)) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True)"))
R[-1]={"H1'":['契合度30≥0.499','m_台指≤-0.621','低後回收比≥0.4','是當天極值≥1'],
 "H2a":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥7','m_台指連線斜率_Δ5≤-0.0311','是當天極值≥1'],
 "H3a":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥5','m_加權近30創新高_Δ5≤0','Kb斜變化5≤-0.0931','是當天極值≥1'],
 "H4a":['後5主動比≥3.83','前30≤0','m_加權≤-0.519','m_台指近15≤-0.148','是當天極值≥1']}
import pickle
NR=[['離VWAP≤0.151','對60前≥1.98','m_台指減加權≤-0.0616'],['m_加權同向數≤-2','方向性_Δ5≤-0.202','極點離Ka≥1.06'],['m_台指在上≤-1','m_加權離今高_Δ5≥0.479','契合度15≥0.531'],['m_加權同向數≤-4','後5大單順≥69','對開盤≤0.204'],['離今低_Δ5≤-1.49','m_加權對30前_Δ5≥0.149','K長度倍≤0.831'],['帶量漲跌_Δ5≤-3.49','m_寬度擺幅30_Δ5≥4.39','m_加權近30創新高≤3'],['離今低≤1.31','m_台指對10前_Δ5≤-0.849','m_台指方向性_Δ5≤-0.102'],['m_台指同向數≤-2','m_台指對10前_Δ5≤-0.671','跟動15≥1.41'],['m_加權同向數≤-4','後5大單順≥327','m_大盤委買賣比15_Δ5≤-0.0105']]
for ii,cs in enumerate(NR): R[-1][f'N{ii+1}']=cs+['是當天極值≥1']
for dk in ('H4a','N4','N8'): R[-1].pop(dk,None)
X=A[A.side==-1].reset_index(drop=True)
def cm(c):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
PRI={"H2a":0,"H1'":1,"H3a":2,"H4a":3,**{f'N{i}':3+i for i in range(1,30)}}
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
M=pd.DataFrame(rows); M.to_pickle('lh22_cap.pkl'); Tr.to_pickle('lh22_all.pkl')
for nm,Z,col in (('不限額(訊號都做)',Tr,'不限額$'),('隨意空(主導投資限額)',M,'主導')):
    dd=Z.groupby('day')[col].sum()
    print(f'\n== {nm}:{len(Z)} 筆,合計 {Z[col].sum():+,.0f} 元,每筆 {Z[col].mean():+,.0f},賺 {(Z[col]>0).mean():.0%};{len(dd)} 天,輸天 {(dd<0).sum()},最好一天 {dd.max():+,.0f},最差一天 {dd.min():+,.0f}')
    for p,PP in (('驗證 10/28~11/24',Z.day<='2026-11-24'),('開發 11/25~12/24',Z.day>='2026-11-25')): dq=Z[PP].groupby('day')[col].sum(); print(f'   {p}:{PP.sum()} 筆 合計 {Z[PP][col].sum():+,.0f} 勝 {(Z[PP][col]>0).mean():.0%} 天 {len(dq)} 輸天 {(dq<0).sum()} 最差 {dq.min():+,.0f}')
print('\n每天:'); print(M.groupby('day').agg(筆=('主導','size'),損益=('主導','sum')).astype(int).to_string())
print('\n主導 出場原因',M.groupby('why').主導.agg(['count','sum','mean']).round(0).to_dict('index'))

Tr['pct']=(Tr.e-Tr.x)/Tr.e*100-0.22
print('\n各組(每檔每天一次,不限額):')
for rn,G in Tr.groupby('規則'):
    a=G[G.day<='2026-11-24']; b=G[G.day>='2026-11-25']
    print(f'  {rn:5s} 驗證 {len(a)} 筆 勝 {(a.pct>0).mean():.0%} 每筆 {a.pct.mean():+.2f}% | 開發 {len(b)} 筆 勝 {(b.pct>0).mean():.0%} 每筆 {b.pct.mean():+.2f}%')
print('全部 不限額 勝率',f'{(Tr.pct>0).mean():.0%}','| 限額內 勝率',f'{(M.主導>0).mean():.0%}')
