# 南亞 12/23:已知的高低點 vs 兩條規則 / 模型分數亮在哪
import pandas as pd, numpy as np, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams['font.family']='Noto Sans CJK TC'; plt.rcParams['axes.unicode_minus']=False
exec(open('model.py').read().split("days=sorted")[0])
import sys
day,code=(sys.argv[1],sys.argv[2]) if len(sys.argv)>2 else ('2026-12-23','1303')
D['ruleS']=D.candH&(D['離Ka']>0.187)&(D['m_寬度對開盤']<=-18)&(D['m_加權離Kb']>0.155)
D['ruleL']=D.candL&(D['離Ka']<=-0.298)&(D['m_加權近30創新低']>10.5)
G=D[(D.day==day)&(D.code==code)].sort_values('t').reset_index(drop=True)
T=G.t.tolist(); x=np.arange(len(G))
print('高點',[(T[i],G.h[i]) for i in np.where(G.piv15==1)[0]]); print('低點',[(T[i],G.l[i]) for i in np.where(G.piv15==-1)[0]])
print('做空規則亮',[T[i] for i in np.where(G.ruleS)[0]]); print('做多規則亮',[T[i] for i in np.where(G.ruleL)[0]])
fig,(a1,a2)=plt.subplots(2,1,figsize=(16,9),sharex=True,gridspec_kw={'height_ratios':[3,1.2]})
for i in x:
    col='#c0392b' if G.c[i]>=G.o[i] else '#1e8449'; a1.vlines(i,G.l[i],G.h[i],color=col,lw=.7); a1.vlines(i,min(G.o[i],G.c[i]),max(G.o[i],G.c[i])+.02,color=col,lw=2.4)
rg=G.h.max()-G.l.min()
for i in np.where(G.piv15==1)[0]: a1.plot(i,G.h[i]+rg*.03,'o',color='#c0392b',ms=11,mfc='none',mew=2); a1.text(i,G.h[i]+rg*.065,f'高 {T[i]}',ha='center',fontsize=8.5,color='#c0392b',fontweight='bold')
for i in np.where(G.piv15==-1)[0]: a1.plot(i,G.l[i]-rg*.03,'o',color='#1e8449',ms=11,mfc='none',mew=2); a1.text(i,G.l[i]-rg*.08,f'低 {T[i]}',ha='center',fontsize=8.5,color='#1e8449',fontweight='bold')
for i in np.where(G.ruleS)[0]: a1.plot(i,G.h[i]+rg*.03,'v',color='#922b21',ms=9)
for i in np.where(G.ruleL)[0]: a1.plot(i,G.l[i]-rg*.03,'^',color='#117a65',ms=9)
a1.set_ylim(G.l.min()-rg*.15,G.h.max()+rg*.12); a1.grid(alpha=.25)
a1.set_title(f'{day[5:]} {code} 已知高點(紅圈)/ 低點(綠圈) vs 做空規則(▼)/ 做多規則(▲)',fontsize=14,loc='left')
a2.plot(x,G['m_寬度對開盤'],color='#34495e',lw=1.2,label='寬度對開盤'); a2.axhline(-18,color='#922b21',ls='--',lw=.8); a2.set_ylabel('寬度對開盤'); a2.grid(alpha=.25)
a2b=a2.twinx(); a2b.plot(x,G['m_加權離Kb'],color='#d35400',lw=1,alpha=.8); a2b.axhline(0.155,color='#d35400',ls=':',lw=.8); a2b.set_ylabel('加權離Kb',color='#d35400')
tk=[i for i,t in enumerate(T) if t[3:] in ('00','30')]; a2.set_xticks(tk); a2.set_xticklabels([T[i] for i in tk])
plt.savefig(f'{code}_{day}_高低點vs規則.png',dpi=105,bbox_inches='tight')
