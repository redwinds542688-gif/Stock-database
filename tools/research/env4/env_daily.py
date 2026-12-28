# 2026-12-28 13:48 使用者「繼續」(四層大環境判斷:加權 15 分轉折的高 / 低點 → 高點自己比、低點自己比 → 合併分數 → 配寬度 / 台指領先 / 大盤量;跌破 / 突破第幾層)
# 每天收盤後跑:python3 env_daily.py <日期>(要 ZK_HERE)→ 時時監控版/四層大環境/<日期>.txt(今天每 10 分的分數 + 11/27 起累計準確率)、累計.csv
import sys,os,glob,json
sys.path.insert(0,'rwmods'); sys.path.insert(1,os.environ['ZK_HERE']); sys.path.append('.')
import v1zk_live as Z, featdb_load4 as F
from hl28b import series
D=sys.argv[1]; OUT='時時監控版/四層大環境'; os.makedirs(OUT,exist_ok=True)
days=sorted(os.path.basename(p) for p in glob.glob('featdb4/2026-*') if os.path.basename(p)>='2026-11-27')
if D not in days: days.append(D)
def pivots(v,W):
    L=[];H=[]
    for j in range(W,len(v)-W):
        s=v[j-W:j+W+1]
        if v[j]==min(s) and (not L or L[-1][0]<j-W): L.append((j,v[j]))
        if v[j]==max(s) and (not H or H[-1][0]<j-W): H.append((j,v[j]))
    return L,H
G={}; BR={}; today=[]
def add(T,k,v,i):
    for h in (30,60):
        if i+h<len(v): a=T.setdefault((k,h),[0,0,0.0,set()]); a[0]+=1; a[1]+=v[i+h]>v[i]; a[2]+=(v[i+h]/v[i]-1)*100; a[3].add(d)
for d in days:
    ix=Z.imp_ix(d)[1]
    if not ix: continue
    try: S,M=F.load(d)
    except Exception: M={}
    ks=sorted(ix); v=[100+ix[k] for k in ks]
    for W in (10,15):
        sc=series(v,W)
        for i,s in enumerate(sc):
            if s is None: continue
            m=M.get(ks[i]) or {}
            g='偏漲' if s>=1 else '偏跌' if s<=-1 else '盤整'; sd=1 if s>=1 else -1 if s<=-1 else 0
            add(G,(W,g),v,i)
            if sd:
                if m.get('寬度近15') is not None and m['寬度近15']*sd>0: add(G,(W,g+'+寬度同向'),v,i)
                if m.get('台指減加權斜5') is not None and m['台指減加權斜5']*sd>0: add(G,(W,g+'+台指領先同向'),v,i)
                if m.get('大盤量近15倍') is not None and m['大盤量近15倍']>=1.2: add(G,(W,g+'+帶量'),v,i)
            if d==D and W==15 and i%10==0: today.append((ks[i],s,round(ix[ks[i]],2)))
        L,H=pivots(v,W); seen=set()
        for m_ in range(len(v)):
            Lc=[p for p in L if p[0]+W<=m_]; Hc=[p for p in H if p[0]+W<=m_]
            if len(Lc)>=3 and Lc[-3][1]<Lc[-2][1]<Lc[-1][1]:
                for lvl,ref in ((1,Lc[-1]),(2,Lc[-2]),(3,Lc[-3])):
                    key=('跌',lvl,ref[0])
                    if v[m_]<ref[1] and key not in seen: seen.add(key); add(BR,(W,f'上漲中跌破第{lvl}層'),v,m_)
            if len(Hc)>=3 and Hc[-3][1]>Hc[-2][1]>Hc[-1][1]:
                for lvl,ref in ((1,Hc[-1]),(2,Hc[-2]),(3,Hc[-3])):
                    key=('漲',lvl,ref[0])
                    if v[m_]>ref[1] and key not in seen: seen.add(key); add(BR,(W,f'下跌中突破第{lvl}層'),v,m_)
lines=[f'四層大環境 {D}(11/27 起 {len(days)} 天)','今天加權 15 分尺度分數(每 10 分):'+' '.join(f'{t}:{s:+d}({x:+.2f}%)' for t,s,x in today)]
rows=[]
for T,nm in ((G,'分數'),(BR,'跌破突破')):
    lines.append(f'== {nm}')
    for (k,h) in sorted(T):
        a=T[(k,h)]; lines.append(f'{k} {h}分後:{a[0]}次({len(a[3])}天)漲 {a[1]*100/a[0]:.0f}% 均 {a[2]/a[0]:+.2f}%')
        rows.append(dict(日期=D,類=nm,尺度=k[0],組=k[1],分後=h,次數=a[0],天數=len(a[3]),漲比=round(a[1]*100/a[0],1),均=round(a[2]/a[0],3)))
open(f'{OUT}/{D}.txt','w',encoding='utf-8').write('\n'.join(lines))
import csv
fn=f'{OUT}/累計.csv'; old=[r for r in csv.DictReader(open(fn,encoding='utf-8'))] if os.path.exists(fn) else []
old=[r for r in old if r['日期']!=D]+[{k:str(v) for k,v in r.items()} for r in rows]
w=csv.DictWriter(open(fn,'w',encoding='utf-8',newline=''),fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(old)
print('\n'.join(lines[:2])); print('寫好',f'{OUT}/{D}.txt',len(rows),'列')
