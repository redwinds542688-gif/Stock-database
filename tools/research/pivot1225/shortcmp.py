# 最高點做空規則(盤中版):①11/24 以前驗證(規則是用 11/27~12/24 找的)②和系統(虛擬 A / B)對照:重疊、規則獨有的空點、跟系統多單打架
import pandas as pd, numpy as np, json, re, os
DAYF=sorted(os.listdir('build_cache'))
sig=[]
for df in DAYF:
    D=pd.read_pickle('build_cache/'+df)[['day','code','t','h','l','c','昨收','量倍1','高後回收比','離VWAP','m_寬度方向性']].sort_values(['code','t'])
    for c,G in D.groupby('code',sort=False):
        h=G.h.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['高後回收比'].values; vw=G['離VWAP'].values; y=G['昨收'].values[0]; wd=G['m_寬度方向性'].values; t=G.t.values
        mx=np.maximum.accumulate(h); n=len(G); used=-1
        for i in range(1,n-3):
            if h[i]<mx[i] or h[i]<=mx[i-1] or v1[i]<2.0 or i<=used: continue
            if y and (h[i]/y-1)*100>=7.0: continue
            k=i+2
            if h[i+1:k+1].max()>h[i] or (cl[k]/h[i]-1)*100>-0.5 or not (rb[k]<=0.34) or not vw[k]<0: continue
            brk=np.where(h[k+1:]>h[i])[0]; used=k+1+brk[0] if len(brk) else n
            sig.append(dict(day=df[:10],code=c,t=t[k],price=float(cl[k]),wd=float(wd[k]),ret=(cl[k]-cl[-1])/cl[k]*100-0.22))
S=pd.DataFrame(sig); S['寬度轉弱']=S.wd<=-0.1
for nm,X in (('全部',S),('寬度轉弱',S[S['寬度轉弱']])):
    a=X[X.day<='2026-11-24']; b=X[X.day>'2026-11-24']
    print(f'{nm}: 11/24 以前(驗證) {len(a)} 筆 每筆 {a.ret.mean():+.2f}% 賺 {(a.ret>0).mean():.0%} | 11/25 以後 {len(b)} 筆 每筆 {b.ret.mean():+.2f}% 賺 {(b.ret>0).mean():.0%}')
# 和系統對照(App 期間 11/27~12/24)
RX=re.compile(r'(\S+) (\d{4,6}[A-Z]?) (?:出場|停利|停損|移平|出)'); RB=re.compile(r'(\d\d:\d\d) 做(多|空) (\d\d:\d\d) 進 ([\d.]+) → 現價 ([\d.]+) · (\d+)張')
W=S[S['寬度轉弱']&(S.day>='2026-11-27')]
for f,nm in (('app/bt_fill.json','虛擬A'),('app/bt_fill_a.json','虛擬B')):
    B=json.load(open(f,encoding='utf-8')); T=[]
    for d,L in B.items():
        for x in L:
            m=RX.search(x['title']); b=RB.search(x['body'])
            if m and b: T.append(dict(day=d,code=m.group(2),side=b.group(2),te=b.group(3),tx=b.group(1),vnet=x['vnet']))
    T=pd.DataFrame(T)
    ov=[]; own=[]; clash=[]
    for r in W.itertuples():
        s=T[(T.day==r.day)&(T.code==r.code)]
        sh=s[s.side=='空']; lg=s[(s.side=='多')&(s.te<=r.t)&(s.tx>r.t)]
        if len(sh): ov.append((r,sh.te.min()))
        else: own.append(r)
        if len(lg): clash.append((r,lg))
    print(f'\n{nm}:規則訊號(寬度轉弱,11/27~12/24){len(W)} 筆')
    print(f'  系統同一天同一檔也有空單:{len(ov)} 筆(系統比規則早進 {sum(1 for r,te in ov if te<=r.t)} 筆)')
    O=pd.DataFrame([r._asdict() for r in own])
    if len(O): print(f'  規則獨有(系統沒空的):{len(O)} 筆 每筆 {O.ret.mean():+.2f}% 賺 {(O.ret>0).mean():.0%} 合計 {O.ret.sum():+.1f}%(1 張約 {O.ret.sum()/100*O.price.mean()*1000:+,.0f} 元)')
    if clash:
        lv=sum(l.vnet.sum() for _,l in clash); print(f'  跟系統持有中的多單打架:{len(clash)} 次,那些多單合計 {lv:+,}')
        for r,l in clash[:8]: print('    ',r.day,r.code,r.t,'規則空',f'{r.ret:+.2f}%','| 多單',l[['te','tx','vnet']].to_dict('records'))
