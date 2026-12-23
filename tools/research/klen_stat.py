import gzip,csv,glob,collections
f=lambda x: float(x) if x not in ('',None) else None
S=collections.defaultdict(lambda:[0,0.0,0,0.0,0,0.0])
for fn in sorted(glob.glob('featdb4/*/stocks.csv.gz')):
    G=collections.defaultdict(list)
    for r in csv.DictReader(gzip.open(fn,'rt',encoding='utf-8')): G[r['code']].append(r)
    for code,L in G.items():
        L.sort(key=lambda r:r['t'])
        for i,r in enumerate(L):
            if not ('09:10'<=r['t']<='13:00') or i+30>=len(L): continue
            o,c,ka,kb,kl=f(r['o']),f(r['c']),f(r['Ka']),f(r['Kb']),f(r['K長度倍'])
            if None in (o,c,ka,kb,kl) or o==c: continue
            red=c>o; lo,hi=min(ka,kb),max(ka,kb)
            thru=(o<lo and c>hi) if red else (o>hi and c<lo)
            g='長(≥2)' if kl>=2 else '一般(<2)'
            k=('紅' if red else '黑', '貫穿KaKb' if thru else '沒貫穿', g)
            sg=1 if red else -1
            m10=(f(L[i+10]['c'])/c-1)*100*sg; m30=(f(L[i+30]['c'])/c-1)*100*sg
            # 收盤前最高 / 最低(同方向最多再走多少、反向最多回多少)
            nx=L[i+1:i+31]
            fav=max(((f(x['h']) if red else -f(x['l'])) for x in nx))
            fav=(fav/c-1)*100 if red else (1-(-fav)/c)*100
            x=S[k]; x[0]+=1; x[1]+=m10; x[2]+=m10>0; x[3]+=m30; x[4]+=m30>0; x[5]+=fav
print('顏色 貫穿 長度 | 筆數 | 後10根(平均, 續走比例) | 後30根(平均, 續走比例) | 後30根同方向最多再走')
for k in sorted(S):
    n,a,b,c3,d,fv=S[k]; print(k,n,f'{a/n:+.3f}% {b/n:.0%}',f'{c3/n:+.3f}% {d/n:.0%}',f'{fv/n:+.2f}%')
