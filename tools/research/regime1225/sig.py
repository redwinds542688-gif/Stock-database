from lib import *
def turns(B, MX, D=1.5, N=2, R=0.5, SY=3, MR=0.15, MD=0.3, MINLEN=10):
    """B=[(t,o,h,l,c,v)];回 [(i, sd 轉向方向 +1=轉上 -1=轉下, strong)]"""
    T=[b[0] for b in B]; h=[b[2] for b in B]; l=[b[3] for b in B]; c=[b[4] for b in B]; mx=[MX.get(t) for t in T]
    out=[]
    for sd in (-1,1):
        done=set()
        for i in range(5,len(B)):
            a=max(0,i-40)
            j=min(range(a,i+1),key=lambda k:(l[k],k)) if sd<0 else max(range(a,i+1),key=lambda k:(h[k],-k))
            if j in done or i-j<N: continue
            k0=max(range(a,j+1),key=lambda k:h[k]) if sd<0 else min(range(a,j+1),key=lambda k:l[k])
            ext=l[j] if sd<0 else h[j]; st=h[k0] if sd<0 else l[k0]
            if abs(st/ext-1)*100<D or (c[i]/ext-1)*100*(-sd)<R or j-k0<MINLEN: continue
            done.add(j)
            rng=[k for k in range(max(a,j-SY),min(i,j+SY)+1) if mx[k] is not None]; strong=False
            if rng and mx[i] is not None:
                jm=min(rng,key=lambda k:mx[k]) if sd<0 else max(rng,key=lambda k:mx[k])
                seg=[mx[k] for k in range(k0,jm+1) if mx[k] is not None]; sa=[mx[k] for k in range(k0,i+1) if mx[k] is not None]
                mv=(max(seg)-mx[jm]) if sd<0 else (mx[jm]-min(seg)); rb=(mx[i]-mx[jm])*(-sd)
                newx=(mx[jm]<=min(sa)) if sd<0 else (mx[jm]>=max(sa))
                strong=mv>=MD and rb>=MR and newx
            out.append((i,-sd,strong))
    return sorted(out)
def exh(B, X=1.0, P=2.0, Q=1.2, LOOK=40):
    """回 [(i, kind)] kind=-1 下殺衰竭 / +1 拉抬衰竭(第一根)"""
    T=[b[0] for b in B]; c=[b[4] for b in B]; v=[b[5] for b in B]; ser=[]
    for i in range(len(B)):
        if i<20: ser.append((None,None)); continue
        pr=v[max(0,i-39):i-9]; base=sum(pr)/len(pr)*10
        ser.append(((c[i]/c[i-10]-1)*100, sum(v[i-9:i+1])/base if base else None))
    out=[]
    for sd in (-1,1):
        on=False
        for i,(ch,vr) in enumerate(ser):
            if ch is None or vr is None: on=False; continue
            pk=max([ser[j][0]*sd for j in range(max(0,i-LOOK),i) if ser[j][0] is not None and ser[j][1] is not None and mm(T[i])-mm(T[j])<=LOOK and ser[j][0]*sd>=X and ser[j][1]>=P] or [0])
            hit=pk>0 and vr<=Q and ch*sd<pk*0.5
            if hit and not on: out.append((i,sd))
            on=hit
    return sorted(out)
def mkt_eff(MX, W=60):
    ts=sorted(MX); out={}
    for k,t in enumerate(ts):
        xs=[MX[u] for u in ts[max(0,k-W):k+1]]
        out[t]=eff(xs) if len(xs)>=20 else None
    return out
