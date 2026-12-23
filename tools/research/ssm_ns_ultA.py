import json,glob,itertools
T=[]
num=lambda v: v if isinstance(v,(int,float)) else None
for f in sorted(glob.glob('*_軌跡.json')):
    for r in json.load(open(f)):
        if r['類型']!='新空': continue
        B={b['相對訊號根']:b for b in r['根']}
        if 0 not in B: continue
        F={}
        for n in (5,10,20,30):
            if -n in B:
                a,b=B[-n],B[0]
                for src,k in (('個股','c'),('個股','對昨收'),('盤','加權'),('盤','台指'),('盤','寬度'),('個股','比加權今'),('個股','OBV減Oc'),('個股','Ka斜'),('個股','離Kb'),('盤','台指減加權'),('個股','離VWAP')):
                    x,y=num(a[src].get(k)),num(b[src].get(k))
                    if x is not None and y is not None:
                        F[f'{src}{k}變{n}']=(y/x-1)*100 if k=='c' and x else y-x
        win=[B[i] for i in range(-10,1) if i in B]
        F['近10最大量倍1']=max(num(b['個股'].get('量倍1')) or 0 for b in win)
        F['近10個股最高離今高']=max(num(b['個股'].get('離今高')) or -99 for b in win)
        for k,v in r['進場參數'].items():
            if num(v) is not None: F['進'+k]=v
        T.append(dict(id=(r['日期'][5:],r['名稱']),win=r['結果']=='贏',F=F,v=r['每張淨']))
L=[t for t in T if not t['win']]; W=[t for t in T if t['win']]
keys=sorted(set(k for t in T for k in t['F']))
ok=lambda t,k: t['F'].get(k) is not None
res=[]
for k in keys:
    if not all(ok(t,k) for t in L): continue
    for s in ('<','>'):
        th=max(t['F'][k] for t in L) if s=='<' else min(t['F'][k] for t in L)
        cut=[t for t in W if ok(t,k) and (t['F'][k]<=th if s=='<' else t['F'][k]>=th)]
        res.append((len(cut),k,s,round(th,3)))
res.sort(); print('單一(擋全部 6 輸):',res[:8])
best=[]
ks=[k for k in keys if all(ok(t,k) for t in L)]
for a,b in itertools.combinations(ks,2):
    for sa in '<>':
        for sb in '<>':
            ta=max(t['F'][a] for t in L) if sa=='<' else min(t['F'][a] for t in L)
            tb=max(t['F'][b] for t in L) if sb=='<' else min(t['F'][b] for t in L)
            cut=[t for t in W if ok(t,a) and ok(t,b) and (t['F'][a]<=ta if sa=='<' else t['F'][a]>=ta) and (t['F'][b]<=tb if sb=='<' else t['F'][b]>=tb)]
            best.append((len(cut),sum(t['v'] for t in cut),a,sa,round(ta,3),b,sb,round(tb,3)))
best.sort(); print('兩參數(擋全部 6 輸):'); [print(' ',x) for x in best[:8]]
# 只擋較大的兩筆輸單(力積電 12/01、旺宏 12/08)
L2=[t for t in L if t['v']<-900]
b2=[]
for a,b in itertools.combinations(ks,2):
    for sa in '<>':
        for sb in '<>':
            ta=max(t['F'][a] for t in L2) if sa=='<' else min(t['F'][a] for t in L2)
            tb=max(t['F'][b] for t in L2) if sb=='<' else min(t['F'][b] for t in L2)
            cut=[t for t in W if ok(t,a) and ok(t,b) and (t['F'][a]<=ta if sa=='<' else t['F'][a]>=ta) and (t['F'][b]<=tb if sb=='<' else t['F'][b]>=tb)]
            if not cut: b2.append((a,sa,round(ta,3),b,sb,round(tb,3)))
print('擋 2 筆大輸單 0 誤砍的兩參數組合數',len(b2)); [print(' ',x) for x in b2[:12]]
