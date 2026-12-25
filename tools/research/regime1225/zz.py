import lib,sys
from collections import defaultdict
def zz_exit(B,t,Z):
    """進場後即時追結構:做空 → 每確認一個反彈高(從低點反彈 ≥Z% 後又跌回 Z%,形成「較低的高點」),收盤站上最近一個反彈高就出;做多相反。沒破就照原出場"""
    ts=[b[0] for b in B]; sd=t['sd']
    i0=next((k for k,x in enumerate(ts) if x>t['te']),None)
    if i0 is None: return None
    ext=B[i0][4]; ext_k=i0; mode='trend'; cand=None; level=None
    for k in range(i0,len(B)):
        if ts[k]>=t['tx']: return None
        o,h,l,c,v=B[k][1:]
        if level is not None and (c-level)*sd<0: return (k,c,level)   # 破結構
        if mode=='trend':   # 順向延伸
            if (c-ext)*sd>0: ext=c
            elif abs(c/ext-1)*100>=Z: mode='pull'; cand=c
        else:               # 回檔中:記回檔極值
            if (c-cand)*sd<0: cand=c
            if (c-ext)*sd>0: ext=c; mode='trend'; level=cand   # 創新的順向極值 → 回檔極值成為新結構點
            elif abs(c/cand-1)*100>=Z and (c-cand)*sd>0: level=cand; mode='trend'; ext=c if (c-ext)*sd>0 else ext
    return None
for Z in map(float,sys.argv[1:]):
    for f in ('bt_fill.json','bt_fill_a.json'):
        T=lib.trades('/home/claude/stock-database/app/'+f); d=0; w=l_=0; days=defaultdict(int); big=[]
        for t in T:
            B=lib.bars(t['day']).get(t['code'])
            if not B: continue
            r=zz_exit(B,t,Z)
            if r:
                k,c,lv=r; new=(c-t['pe'])*t['q']*1000*t['sd']-t['fee']; dd=new-t['vnet']; d+=dd; days[t['day']]+=dd
                w+=dd>0; l_+=dd<0; big.append((round(dd),t['day'][5:],t['name'],B[k][0]))
        big.sort()
        print(f'Z={Z}',f,'觸發',w+l_,'變好',w,'變差',l_,'差 %+d'%d,'| 最差',big[:2],'最好',big[-2:])
