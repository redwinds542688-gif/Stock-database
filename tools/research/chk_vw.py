# 時時監控版:單一進場類型,兩三個數值組合「連續 N 根成立」→ 模擬 出場 / 加碼(不看時間,每根都監控)
# 出場:成立那根收盤出,對比原始(3% 停損 / 13:24)→ 總差額、改善 / 變差天數、誤砍(比原始少賺 >0.3%)
# 加碼:成立那根收盤加一單位,跟原部位一起在原始出場點出 → 加碼損益、誤加(加碼那單位虧 >0.5%)
import json, glob, sys, collections, itertools
TYP = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 2; SL = 3.0
KEEP = {tuple(x) for x in json.load(open(f'u/剩_{TYP}.json', encoding='utf-8'))}
RK = json.load(open('時時監控版/逐根排名.json', encoding='utf-8')); VB = json.load(open('時時監控版/VWAP斜率逐根.json', encoding='utf-8'))
T = []
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')): T += [t for t in json.load(open(f, encoding='utf-8')) if t['typ'] == TYP and (t['d'], t['code'], t['t']) in KEEP]
DK = None
def rows(t):
    P = t['軌跡']; cut = next((i for i, b in enumerate(P) if b['t'] == t['原始出場']), len(P) - 1); out = []; mfe = 0
    for i in range(cut + 1):
        b = P[i]; mfe = max(mfe, b['最有利']); x = {k: v for k, v in b['F'].items() if isinstance(v, (int, float))}
        x['帳面'] = b['帳面']; x['最有利至今'] = mfe; x['回吐'] = mfe - b['帳面']
        vb = VB.get(f"{t['d']}|{t['code']}|{t['t']}|{t['typ']}")
        if vb and i + 1 < len(vb): x.update(vb[i + 1][1])
        rr = RK.get(f"{t['d']}|{t['code']}|{t['t']}|{t['typ']}")
        if rr and i < len(rr):
            r0 = rr[0][1]; ri = rr[i][1]; r5 = rr[max(0, i - 5)][1]
            for k, v in ri.items():
                x['排名' + k] = v
                if k in r0: x['排名比進場' + k] = round(v - r0[k], 3)
                if k in r5: x['排名比5根前' + k] = round(v - r5[k], 3)
        j = max(0, i - 3)
        for k, v in b['F'].items():
            a = P[j]['F'].get(k)
            if isinstance(v, (int, float)) and isinstance(a, (int, float)) and k not in ('Ka在上', 'Ob在上', '盤台指在上'): x['變' + k] = v - a
        out.append(x)
    return out, cut
TR = []
for t in T:
    X, cut = rows(t); sd = t['sd']; e = t['e']; raw = t['原始損益']; xpx = e * (1 + raw / 100 * sd)
    TR.append(dict(d=t['d'], nm=t['nm'], raw=raw, X=X, cut=cut, stop=raw <= -SL + 1e-9, c=[b['c'] for b in t['軌跡'][:cut + 1]], xpx=xpx, sd=sd))
VK = ['離Kb', '離Ka', 'Ka斜', 'Kb斜', 'Ka離Kb', 'OBV減Oc', 'OBV減Ob', '比加權15', '比加權今', '前5', '前10', '離VWAP', '量倍5', '契合度15', '跟動15', 'Oa斜', 'Ob斜', '盤加權', '盤台指', '盤寬度', '盤台指減加權', '盤加權Ka斜', '盤加權離Kb']
KEYS = [k for k in sorted({k for tr in TR for x in tr['X'] for k in x}) if (not k.startswith('變') or k[1:] in VK) and not k.startswith('盤台指Ka斜減') ]
def q(vals, p): vals = sorted(vals); return vals[min(len(vals) - 1, int(p * len(vals)))]
def first(m):
    for s in range(1, N): m &= m >> s
    if not m: return None
    return (m & -m).bit_length() - 1 + N - 1
def ev_exit(ms):
    tot = 0; bad = 0; n = 0; day = collections.defaultdict(float); ex = []
    for tr, m in zip(TR, ms):
        i = first(m)
        if i is None or i > tr['cut'] or (i == tr['cut'] and tr['stop']): continue
        p = tr['X'][i]['帳面']; d = p - tr['raw']; tot += d; n += 1; day[tr['d']] += d
        if d < -0.3: bad += 1; ex.append(f"{tr['d'][5:]}{tr['nm']}{d:+.1f}")
    return tot, n, bad, sum(v > 0 for v in day.values()), sum(v < 0 for v in day.values()), ex
def ev_add(ms):
    tot = 0; bad = 0; n = 0; day = collections.defaultdict(float); ex = []
    for tr, m in zip(TR, ms):
        i = first(m)
        if i is None or i >= tr['cut']: continue
        p = (tr['xpx'] / tr['c'][i] - 1) * 100 * tr['sd']; tot += p; n += 1; day[tr['d']] += p
        if p < -0.5: bad += 1; ex.append(f"{tr['d'][5:]}{tr['nm']}{p:+.1f}")
    return tot, n, bad, sum(v > 0 for v in day.values()), sum(v < 0 for v in day.values()), ex
def search(ev, name):
    R1 = [(ev(MASK[a]), (a,)) for a in range(len(COND))]
    R2 = []
    for a in range(len(COND)):
        for b in range(a + 1, len(COND)):
            if COND[a][0] == COND[b][0]: continue
            if not (COND[a][0].startswith('排名') or COND[b][0].startswith('排名')): continue
            ms = [x & y for x, y in zip(MASK[a], MASK[b])]; r = ev(ms)
            if r[1] >= 5: R2.append((r, (a, b)))
    R2.sort(key=lambda z: (z[0][2], -z[0][0]))
    best = sorted(R2, key=lambda z: -z[0][0])[:40] + [z for z in R2 if z[0][2] == 0][:40]
    R3 = []
    for r, (a, b) in best:
        for c in range(len(COND)):
            if COND[c][0] in (COND[a][0], COND[b][0]): continue
            ms = [x & y & z for x, y, z in zip(MASK[a], MASK[b], MASK[c])]; rr = ev(ms)
            if rr[1] >= 5: R3.append((rr, (a, b, c)))
    out = [f'\n== {TYP} {name}(連續 {N} 根成立)']
    fmt = lambda r, ix: f"  {' + '.join(f'{COND[i][0]}{COND[i][1]}{COND[i][2]:.2f}' for i in ix)}  → {r[1]} 筆 總差 {r[0]:+.2f}% 誤 {r[2]}  天 {r[3]}好/{r[4]}壞  {' '.join(r[5][:4])}"
    for lab, RR in (('兩參數 0誤 依總差', [z for z in R2 if z[0][2] == 0]), ('兩參數 依總差', R2), ('三參數 0誤 依總差', [z for z in R3 if z[0][2] == 0]), ('三參數 依總差', R3)):
        out.append(' -- ' + lab)
        for r, ix in sorted(RR, key=lambda z: -z[0][0])[:12]: out.append(fmt(r, ix))
    return out

import functools
def mk(k, op, th):
    ms=[]
    for tr in TR:
        m=0
        for i,x in enumerate(tr['X']):
            v=x.get(k)
            if v is not None and (v>=th if op=='>=' else v<=th): m|=1<<i
        ms.append(m)
    return ms
CH = json.loads(sys.argv[3])
for combo in itertools.product(*[[(k,op,t) for t in ths] for k,op,ths in CH]):
    ms=[functools.reduce(lambda a,b:a&b,z) for z in zip(*[mk(*c) for c in combo])]
    r = ev_exit(ms)
    print(' + '.join(f'{k}{op}{t}' for k,op,t in combo), f'→ {r[1]} 筆 總差 {r[0]:+.2f}% 誤 {r[2]} 天 {r[3]}/{r[4]}', ' '.join(r[5][:5]))
