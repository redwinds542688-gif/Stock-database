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
for S in (3, 5, 8, 12):
    for N in (1, 2, 3):
        ms = []
        for s in SC:
            m = 0
            for i, (n, _) in enumerate(s):
                if n >= S: m |= 1 << i
            ms.append(m)
        r = ev_exit(ms)
        hits = [(TR[j]['d'][5:] + TR[j]['nm'], first(m)) for j, m in enumerate(ms) if first(m) is not None and first(m) <= TR[j]['cut']]
        print(f'異常≥{S} 連{N} → {r[1]}筆 總差{r[0]:+.2f}% 誤{r[2]} 天{r[3]}/{r[4]} 誤:', ' '.join(r[5][:4]), '| 觸發:', ' '.join(f'{a}@{b}' for a, b in hits[:8]))
if '--show' in sys.argv:
    for d, nm in [x.split(':') for x in sys.argv[sys.argv.index('--show') + 1].split(',')]:
        j = next(j for j, t in enumerate(TR) if t['d'] == d and t['nm'].startswith(nm))
        for i, (n, ab) in enumerate(SC[j][:40]): print(nm, i, f"帳面{TR[j]['X'][i]['帳面']:+.2f}", n, ' '.join(ab[:10]))
