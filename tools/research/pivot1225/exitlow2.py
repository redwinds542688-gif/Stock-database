# 2026-12-25 11:58 使用者「低點 不一定非要做多 他也可能是停利位」:空單碰到「低點訊號」就停利,和原本出場比
# 低點訊號(盤中可知):爆量(量倍1≥V)創當天新低 → 之後 K 根沒再破低、收盤比低點高 ≥X%、低後回收比 ≤R(彈上來沒吐回)
import pandas as pd, numpy as np, json, re, sys
D=pd.read_pickle('all2.pkl')[['day','code','t','h','l','c','昨收','量倍1','低後回收比','離VWAP','m_寬度方向性','高後回收比','m_寬度近30','m_台指近30創新低']].sort_values(['day','code','t'])
GR={k:G for k,G in D.groupby(['day','code'],sort=False)}
ALL=sorted(D.day.unique()); TR=set(ALL[:14])
MF=None
def lowsig(G,V,X,R,K):
    wd=G['m_寬度方向性'].values; w30=G['m_寬度近30'].values; tl=G['m_台指近30創新低'].values
    l=G.l.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['低後回收比'].values; t=G.t.values; mn=np.minimum.accumulate(l); n=len(G); out=[]
    for i in range(1,n-K):
        if l[i]>mn[i] or l[i]>=mn[i-1] or v1[i]<V: continue
        k=i+K
        if l[i+1:k+1].min()<l[i] or (cl[k]/l[i]-1)*100<X or not (rb[k]<=R): continue
        if MF=='wd' and not wd[k]>=0: continue
        if MF=='w30' and not w30[k]>=-10: continue
        if MF=='tl' and not tl[k]<=1: continue
        out.append(k)
    return out
RX=re.compile(r'(\S+) (\d{4,6}[A-Z]?) (?:出場|停利|停損|移平|出)'); RB=re.compile(r'(\d\d:\d\d) 做(多|空) (\d\d:\d\d) 進 ([\d.]+) → 現價 ([\d.]+) · (\d+)張')
def app_trades(f):
    B=json.load(open(f,encoding='utf-8')); out=[]
    for d in ALL:
        for x in B.get(d,[]):
            m=RX.search(x['title']); b=RB.search(x['body'])
            if not (m and b) or b.group(2)!='空': continue
            pe,px,q=float(b.group(4)),float(b.group(5)),int(b.group(6)); gross=(pe-px)*q*1000
            out.append(dict(day=d,code=m.group(2),te=b.group(3),tx=b.group(1),pe=pe,q=q,vnet=x['vnet'],fee=gross-x['vnet'],typ=x.get('typ')))
    return out
def test(name,trades,V,X,R,K,need_profit):
    tot0=tot1=0; hit=better=worse=0; ta=tb=0
    for tr in trades:
        G=GR.get((tr['day'],tr['code']))
        if G is None: continue
        T=G.t.values; cl=G.c.values
        ks=[k for k in lowsig(G,V,X,R,K) if tr['te']<T[k]<tr['tx']]
        new=tr['vnet']
        for k in ks:
            if need_profit and cl[k]>=tr['pe']: continue
            new=(tr['pe']-cl[k])*tr['q']*1000-tr['fee']; hit+=1; better+=new>tr['vnet']; worse+=new<tr['vnet']; break
        tot0+=tr['vnet']; tot1+=new
        if tr['day'] in TR: ta+=new-tr['vnet']
        else: tb+=new-tr['vnet']
    print(f'{name} 量倍≥{V} 彈≥{X}% 吐回≤{R} {K}根 {"有賺才停利" if need_profit else ""}: {len(trades)} 筆 觸發 {hit}(變好 {better} 變差 {worse})| 原 {tot0:+,.0f} → {tot1:+,.0f} 差 {tot1-tot0:+,.0f}(前14天 {ta:+,.0f} / 後6天 {tb:+,.0f})',flush=True)
A=app_trades('app/bt_fill.json'); B=app_trades('app/bt_fill_a.json')
H=None
# 高點規則的空單(爆量新高→2根不再高、跌0.5%、回收≤1/3、破VWAP;加/不加 寬度方向性 ≤ −0.1)碰到低點訊號停利
def hrule(bw):
    out=[]
    for (d,c),G in GR.items():
        h=G.h.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['高後回收比'].values; vw=G['離VWAP'].values; y=G['昨收'].values[0]; t=G.t.values; wd=G['m_寬度方向性'].values
        mx=np.maximum.accumulate(h); n=len(G); used=-1
        for i in range(1,n-3):
            if h[i]<mx[i] or h[i]<=mx[i-1] or v1[i]<2.0 or i<=used: continue
            if y and (h[i]/y-1)*100>=7.0: continue
            k=i+2
            if h[i+1:k+1].max()>h[i] or (cl[k]/h[i]-1)*100>-0.5 or not (rb[k]<=0.34) or not vw[k]<0: continue
            if bw is not None and not (wd[k]<=bw): continue
            brk=np.where(h[k+1:]>h[i])[0]; end=k+1+brk[0] if len(brk) else n
            out.append(dict(day=d,code=c,te=t[k],tx='13:24',pe=cl[k],q=1,vnet=(cl[k]-cl[-1])*1000-cl[k]*1000*0.0022,fee=cl[k]*1000*0.0022)); used=end
    return out
for bw in (-0.1,):
    H=hrule(bw)
    tag='高點規則空單'+(' +寬度方向性≤−0.1' if bw is not None else '')
    for mf in ('wd','w30','tl'):
        MF=mf
        for V in (2.0,3.0):
            test(tag+' 低點要大盤'+{'wd':'寬度方向性≥0','w30':'寬度近30≥−10','tl':'台指近30創新低≤1'}[mf],H,V,0.5,0.34,2,True)
            test('虛擬A 空單 低點要大盤'+mf,A,V,0.5,0.34,2,True); test('虛擬B 空單 低點要大盤'+mf,B,V,0.5,0.34,2,True)
