# 時時監控極致版:每一根把每個參數跟「贏單在同一根(±2)」的分布比,跑出贏單範圍(<p 或 >1-p)算 1 個異常;異常數 ≥ S 連 N 根 → 出
import sys, json
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
P = float(sys.argv[3]) if len(sys.argv) > 3 else 0.03
K = [k for k in KEYS if not k.startswith('變') and k not in ('最有利至今', '回吐')]
REG = lambda tr: ((tr['X'][0].get('盤加權') or 0) > 0, (tr['X'][0].get('盤台指減加權') or 0) > 0)
def dist(excl, i):
    D = {}
    for j, tr in enumerate(TR):
        if j == excl or tr['raw'] <= 0 or REG(tr) != REG(TR[excl]): continue
        for q in range(max(0, i - 2), min(len(tr['X']), i + 3)):
            for k in K:
                v = tr['X'][q].get(k)
                if isinstance(v, (int, float)): D.setdefault(k, []).append(v)
    return {k: (q_(sorted(v), P), q_(sorted(v), 1 - P)) for k, v in D.items() if len(v) >= 20}
def q_(v, p): return v[min(len(v) - 1, int(p * len(v)))]
MAXB = 60
# 方向:每個參數跟「之後還會走多少」(原始 − 帳面)的相關;正相關 = 越低越不利
import statistics
ORI = {}
for k in K:
    xs = []; ys = []
    for tr in TR:
        for i in range(min(MAXB, tr['cut'] + 1)):
            v = tr['X'][i].get(k)
            if isinstance(v, (int, float)): xs.append(v); ys.append(tr['raw'] - tr['X'][i]['帳面'])
    if len(xs) > 50:
        try: c = statistics.correlation(xs, ys)
        except Exception: c = 0
        if abs(c) >= 0.05: ORI[k] = 1 if c > 0 else -1
print('有方向的參數', len(ORI))
SC = []
for j, tr in enumerate(TR):
    s = []
    for i in range(min(MAXB, tr['cut'] + 1)):
        R = dist(j, i); x = tr['X'][i]; n = 0; ab = []
        for k, (lo, hi) in R.items():
            v = x.get(k)
            if k in ORI and isinstance(v, (int, float)) and ((ORI[k] > 0 and v < lo) or (ORI[k] < 0 and v > hi)): n += 1; ab.append(k)
        s.append((n, ab))
    SC.append(s)

def ev_be(S, N):
    tot=0; bad=0; n=0; ex=[]; hit=[]
    for j,(tr,s_) in enumerate(zip(TR,SC)):
        run=0; mk_=None
        for i,(c,_) in enumerate(s_):
            run=run+1 if c>=S else 0
            if run>=N: mk_=i; break
        if mk_ is None or mk_>=tr['cut']: continue
        if tr['X'][mk_]['帳面']>=0: continue
        out=None
        for i in range(mk_+1, tr['cut']+1):
            if tr['X'][i]['最有利至今']>=0 and tr['X'][i]['帳面']>=-0.0001 or (i<len(tr['X']) and tr['X'][i]['帳面']>=0): out=0.0; break
        if out is None: continue
        d=out-tr['raw']; tot+=d; n+=1; hit.append(f"{tr['d'][5:]}{tr['nm']}@{mk_}({d:+.2f})")
        if d<-0.3: bad+=1
    return tot,n,bad,hit
for S in (3,5,8,12):
    for N in (1,2,3):
        t,n,b,h=ev_be(S,N); print(f'異常≥{S} 連{N} 註記後回本出 → {n}筆 總差{t:+.2f}% 誤{b}', ' '.join(h[:8]))
