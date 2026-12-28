# 四層:集合高 / 低點 → 高點自己比、低點自己比 → 高低合併分數(含突破 / 跌破)→ 和台指期 / 加權比。每分鐘只用「已確認」的轉折(右邊 W 分過了)
import sys,os,pickle
sys.path.insert(0,'rwmods'); sys.path.insert(1,os.environ['ZK_HERE'])
import v1zk_live as Z
sg=lambda a,b:(b>a)-(b<a)
def series(v,W):
    n=len(v); L=[];H=[]
    for j in range(W,n-W):
        s=v[j-W:j+W+1]
        if v[j]==min(s) and (not L or L[-1][0]<j-W): L.append((j,v[j]))
        if v[j]==max(s) and (not H or H[-1][0]<j-W): H.append((j,v[j]))
    out=[None]*n; li=hi=0
    for m in range(n):
        while li<len(L) and L[li][0]+W<=m: li+=1
        while hi<len(H) and H[hi][0]+W<=m: hi+=1
        if li>=3 and hi>=3:
            l=L[li-3:li]; h=H[hi-3:hi]
            sc=sg(h[0][1],h[1][1])+sg(h[1][1],h[2][1])+sg(l[0][1],l[1][1])+sg(l[1][1],l[2][1])+(1 if v[m]>h[2][1] else -1 if v[m]<l[2][1] else 0)
            out[m]=sc
    return out
C=pickle.load(open('bl28_cache.pkl','rb')); TX=pickle.load(open('tl28_tx.pkl','rb'))
F={}
done=pickle.load(open('hl28_F.pkl','rb')) if os.path.exists('hl28_F.pkl') else {}
for d,(T,ix) in C.items():
    if d in done: continue
    TB=Z.read_bars(d,{})
    tks=sorted(k for k in TX[d] if k>='09:00'); tv=[TX[d][k] for k in tks]; iks=sorted(ix); iv=[ix[k] for k in iks]
    M={}
    for W in (5,15):
        a=series(tv,W); M[('T',W)]={k:a[i] for i,k in enumerate(tks)}
        a=series(iv,W); M[('I',W)]={k:a[i] for i,k in enumerate(iks)}
    S={}
    for c in {z['code'] for z in T}:
        tb=TB.get(c) or []; v=[r[4] for r in tb]; k_=[r[0] for r in tb]
        for W in (5,10): a=series(v,W); S[(c,W)]={k:a[i] for i,k in enumerate(k_)}
    done[d]=(M,S); pickle.dump(done,open('hl28_F.pkl','wb')); print(d,flush=True)
