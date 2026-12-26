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
# 隨意多(2026-12-26 研究,lh34~lh37):收盤創當天新高(當天第一次)→ 下一根開盤買;收在 VWAP 下 平、浮賺≥3% 後整根K在Ka下黑K平、13:24;已漲 ≥7% 不做
LONG=os.environ.get('RNDL','1')=='1'   # 2026-12-26 07:27 使用者「開」:虛擬C 隨意多空 多空都算(RNDL=0 只算隨意空)
RL={"L1":['m_台指近30創新高≥4','前5量倍≥1.72','跟動15≥1.01'],"L8":['m_加權近5≤0.0182','前5量倍≥2.97','m_寬度同向數≤2'],
    "L2":['m_加權近30創新高≥4','前5量倍≥1.72','跟動15≥1.01'],"L9":['m_加權離今低≥2.13','前5量倍≥1.72','比加權斜5≤0.633'],
    "L7":['m_台指連線斜率≥0.241','買量倍≥7.58','Ka斜≤0.171'],"L6":['m_加權近30創新高≥7','前5量倍≥1.72','高後回收比≥1']}
if os.environ.get('RNDXL')=='1': RL.update({"L11":['m_寬度≤36.3','前5量倍≥1.4'],"L12":['對昨收≤0','前5量倍≥1.4']})   # 研究:較寬的多單
PRIL={k:10+i for i,k in enumerate(RL)}
BASE=float(os.environ.get('RNDBASE','2'))   # 2026-12-27 00:32 使用者「多一倍」:全部張數 × 2(再乘 A 級倍數;RNDBASE=1 = 原本)
LA_COND=['m_加權≤0.508']; KAL=float(os.environ.get('RNDKAL','2'))   # 隨意多 A 級(大盤還沒漲過 0.5%):張數 × KAL(2026-12-26 07:54 使用者「改」= 2 倍)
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
def cap(tr):
    tr.sort(key=lambda z:(z['t'],z['pri'])); held=[]; turnover=0.0; out=[]
    for r in tr:
        held=[z for z in held if z['xt']>r['t']]
        if any(z['code']==r['code'] for z in held): continue
        nov=any(z['ov'] for z in held)
        if len(held)>=SLOTS-(1 if nov else 0): continue
        reserve=sum(z['n']*z['lu']*1000 for z in held)
        n=V.NEW(r['e']); ov=False
        if n: n=max(1,int(round(n*BASE*((KA if r['side']<0 else KAL) if r['A'] else 1))))
        else:
            if r['e']*1000<=400000 and len(held)<4 and not nov: n,ov=1,True
            else: continue
        while n>=1 and turnover+reserve+(r['e']+r['lu'])*1000*n>AMT: n-=1
        if n<1: continue
        turnover+=(r['e']+r['x'])*1000*n; held.append(dict(xt=r['xt'],n=n,lu=r['lu'],ov=ov,code=r['code']))
        r['用額']=int(turnover+sum(z['n']*z['lu']*1000 for z in held))
        vn=V.vnet_short(r['e'],r['x'],n) if r['side']<0 else V.vnet(1,r['e'],r['x'],n)
        out.append(dict(r,張=n,ov=ov,vnet=int(round(vn))))
    return out
def long_cands(d,TB):
    D=pd.read_pickle(f'build_cache/{d}.pkl'); D['code']=D.code.astype(str); D=D.set_index(['code','t'])
    tmf=f'tickmin/{d}.pkl'; TM=pd.read_pickle(tmf) if os.path.exists(tmf) else None
    if TM is None: return []
    TM['code']=TM.code.astype(str); G={c:g.set_index('m') for c,g in TM.groupby('code')}
    PARS=[re.match(r'(.+?)([≤≥])(.+)$',c).groups() for cs in RL.values() for c in cs]
    out=[]
    for code,tb in TB.items():
        if code not in G: continue
        T=[q[0] for q in tb]; o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb]); v=np.array([q[5] for q in tb],float)
        y=V._prev_close(d,code)
        if not y: continue
        end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1)
        i=next((i for i in range(5,end) if c[i]>h[:i].max() and T[i+1]<='13:10' and (c[i]/y-1)*100<7),None)   # 當天第一次收盤創新高(13:10 前、漲不到 7%)
        if i is None: continue
        try: row=D.loc[(code,T[i])].to_dict()
        except KeyError: continue
        g=G[code].reindex(T).fillna(0); av=max(v[max(0,i-20):i].mean(),1)
        row['前5量倍']=v[i-5:i+1].mean()/av; row['買量倍']=g.bv.values[i]*1000/av
        def ok(cs):
            for cc in cs:
                k,op,th=re.match(r'(.+?)([≤≥])(.+)$',cc).groups(); val=row.get(k,np.nan); th=float(th)
                if not (val==val) or not (val<=th if op=='≤' else val>=th): return False
            return True
        rule=next((k for k,cs in RL.items() if ok(cs)),None)
        if rule is None: continue
        pb=V._pbar(d,code); pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],float)
        tp=(h+l+c)/3; vw=np.cumsum(tp*v)/np.maximum(np.cumsum(v),1)
        e=o[i+1]; x=None
        for q in range(i+1,end+1):
            if c[q]<vw[q]: x,xt,w=c[q],T[q],'收在VWAP下'; break
            if (h[i+1:q+1].max()-e)/e*100>=ARM and h[q]<ka[q] and c[q]<o[q]: x,xt,w=c[q],T[q],'整根K在Ka下'; break
        if x is None: x,xt,w=c[end],T[end],'13:24'
        out.append(dict(code=code,sig=T[i],t=T[i+1],xt=xt,e=float(e),x=float(x),why=w,規則=rule,pri=PRIL[rule],A=ok(LA_COND),lu=lim_up(y),side=1))
    return out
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
    for z in tr: z['side']=-1
    if LONG: tr+=long_cands(d,TB)
    out=cap(tr)
    for z in out: z.pop('lu',None); z.pop('pri',None)
    res=dict(d=d,trades=out,total=sum(z['vnet'] for z in out),long=LONG)
    os.makedirs('rnd_virt',exist_ok=True); OD=os.environ.get('RNDOUT','rnd_virt'); os.makedirs(OD,exist_ok=True); json.dump(res,open(f'{OD}/{d}.json','w',encoding='utf-8'),ensure_ascii=False)
    print(d,len(out),'筆',f"{res['total']:+,}",'A級',sum(z['A'] for z in out),'多',sum(1 for z in out if z['side']>0),f"多 {sum(z['vnet'] for z in out if z['side']>0):+,}",flush=True)
for d in sys.argv[1:]: day(d)
