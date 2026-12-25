# 虛擬C = 隨意多空(目前只有隨意空)每日虛擬:2026-12-26 使用者「增加 虛擬C=隨意多空」「先做紀錄版」
# 規格:隨意空版規格.md(6 組 + A 級加碼 2 倍、主導投資限額 12 檔 / 500 萬)。不下單。
# 用法:python3 rnd_virt.py <日期…>  → rnd_virt/<日>.json(trades、total)
# 資料鏈:featdb4/<日> → tickagg(tickmin)→ build.py(build_cache)→ lh2.py → lh5b.py → 這支模擬
import sys, os, re, math, json, subprocess, pandas as pd, numpy as np
here=os.path.dirname(os.path.abspath(__file__)); os.chdir(here)
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
PY=sys.executable
R={"H2b":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥7','m_台指近30創新低≥2'],
   "H1b":['m_台指≤-0.621','低後回收比≥0.4','m_加權對60前_Δ5≤-0.541'],
   "H3c":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥5','m_加權近30創新高_Δ5≤0','Ka斜變化5≤-0.629'],
   "H3b":['離Kb≤-0.041','m_寬度≤40.8','m_加權近30創新高_Δ5≤0','Kb斜變化5≤-0.0931','m_台指近5≤-0.489'],
   "N2b":['m_加權同向數≤-2','方向性_Δ5≤-0.202','極點離Ka≥1.06','K振幅≥0.637'],
   "N5a":['離今低_Δ5≤-1.49','m_加權對30前_Δ5≥0.149','K長度倍≤0.831','後5主動比≥1.53']}
PRI={k:i for i,k in enumerate(R)}
A_COND=['後5主動比≥1.78','m_加權對10前≥-0.625']; KA=2.0
ARM,SLOTS,AMT=3.0,12,5_000_000
def prep(d):
    steps=[(f'tickmin/{d}.pkl',['tickagg.py',d]),(f'build_cache/{d}.pkl',['build.py',d]),(f'lh2/{d}.pkl',['lh2.py',d]),(f'lh5/{d}.pkl',['lh5b.py',d])]
    if os.path.exists(f'lh5/{d}.pkl'): return
    for out,cmd in steps:
        if out.startswith('tickmin') and not os.path.exists(os.path.expanduser(f'~/mnt/bridge/ticks_yuanta/{d}.csv')): continue
        if not os.path.exists(out):
            r=subprocess.run([PY,'-W','ignore']+cmd,capture_output=True,text=True)
            if not os.path.exists(out): raise SystemExit(f'{d} {cmd[0]} 失敗:{(r.stderr or r.stdout)[-400:]}')
def cm(X,c):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
def lim_up(y): v=y*1.1; t=V.tick(v); return math.floor(v/t+1e-9)*t
def day(d):
    prep(d)
    X=pd.read_pickle(f'lh5/{d}.pkl'); X=X[(X.side==-1)&(X.是當天極值>=1)].sort_values(['code','t']).reset_index(drop=True)
    U=np.zeros(len(X),bool); wh=np.array(['']*len(X),dtype=object)
    for k,cs in R.items():
        m=np.logical_and.reduce([cm(X,c) for c in cs]); wh[m&~U]=k; U|=m
    A=np.logical_and.reduce([cm(X,c) for c in A_COND])
    S=X[U].assign(規則=wh[U],A=A[U]).drop_duplicates(['code']).reset_index(drop=True)
    TB=V.read_bars(d,{}); tr=[]
    for r in S.itertuples():
        tb=TB[r.code]; T=[q[0] for q in tb]; pb=V._pbar(d,r.code); y=V._prev_close(d,r.code)
        o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb])
        pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float)
        end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1); i0=T.index(r.t); ie=T.index(r.t_ext); hi=h[ie]; ei=i0+1
        if ei>end or T[ei]>'13:10': continue
        e=o[ei]; x=None
        for q in range(ei,end+1):
            if h[q]>hi: x,xt,w=hi,T[q],'破高'; break
            if (e-l[ei:q+1].min())/e*100>=ARM and l[q]>ka[q] and c[q]>o[q]: x,xt,w=c[q],T[q],'整根K在Ka上'; break
        if x is None: x,xt,w=c[end],T[end],'13:24'
        tr.append(dict(code=r.code,sig=r.t,t=T[ei],xt=xt,e=float(e),x=float(x),why=w,規則=r.規則,pri=PRI[r.規則],A=bool(r.A),lu=lim_up(y),hi=float(hi)))
    tr.sort(key=lambda z:(z['t'],z['pri'])); held=[]; turnover=0.0; out=[]
    for r in tr:
        held=[z for z in held if z['xt']>r['t']]
        nov=any(z['ov'] for z in held)
        if len(held)>=SLOTS-(1 if nov else 0): continue
        reserve=sum(z['n']*z['lu']*1000 for z in held)
        n=V.NEW(r['e']); ov=False
        if n: n=max(1,int(round(n*(KA if r['A'] else 1))))
        else:
            if r['e']*1000<=400000 and len(held)<4 and not nov: n,ov=1,True
            else: continue
        while n>=1 and turnover+reserve+(r['e']+r['lu'])*1000*n>AMT: n-=1
        if n<1: continue
        turnover+=(r['e']+r['x'])*1000*n; held.append(dict(xt=r['xt'],n=n,lu=r['lu'],ov=ov))
        out.append(dict(r,張=n,ov=ov,vnet=int(round(V.vnet_short(r['e'],r['x'],n)))))
    for z in out: z.pop('lu',None); z.pop('pri',None)
    res=dict(d=d,trades=out,total=sum(z['vnet'] for z in out))
    os.makedirs('rnd_virt',exist_ok=True); json.dump(res,open(f'rnd_virt/{d}.json','w',encoding='utf-8'),ensure_ascii=False)
    print(d,len(out),'筆',f"{res['total']:+,}",'A級',sum(z['A'] for z in out),flush=True)
for d in sys.argv[1:]: day(d)
