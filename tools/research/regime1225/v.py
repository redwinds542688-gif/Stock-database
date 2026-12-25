import sig,lib
from collections import defaultdict
import sys
for MD,MR in ((0.3,0.15),(0.6,0.3),(0.8,0.3),(1.0,0.3),(0.8,0.5)):
    for f in ('bt_fill.json','bt_fill_a.json'):
        T=lib.trades('/home/claude/stock-database/app/'+f); tot=0; hits=[]
        for t in T:
            B=lib.bars(t['day']).get(t['code'])
            if not B: continue
            TP=sig.turns(B,lib.ix(t['day']),MD=MD,MR=MR); ts=[b[0] for b in B]
            ev=[i for i,sd,s in TP if s and sd==-t['sd'] and t['te']<ts[i]<t['tx']]
            if ev:
                i=ev[0]; new=(B[i][4]-t['pe'])*t['q']*1000*t['sd']-t['fee']; d=new-t['vnet']; tot+=d; hits.append((t['day'][5:],t['name'],round(d)))
        print(f'大盤段≥{MD} 回≥{MR}',f,'觸發',len(hits),'差 %+d'%tot, '贏',sum(h[2]>0 for h in hits),'輸',sum(h[2]<0 for h in hits))
