# 時時監控版:每筆進場後逐根 → 標記「該出場 / 該加碼 / 續抱」(看之後怎麼走),再看當下個股 + 盤勢 所有數值的相應關係
# 1) 同日配對:同一天、同進場方式,該出場根 vs 該加碼根,每個數值差多少、幾天方向一致
# 2) 多參數組合(連續 N 根成立才算,不看時間):模擬出場 / 加碼,算總差額、誤砍 / 誤加筆數
import json, glob, sys, itertools, collections
import statistics
class np:
    median = staticmethod(statistics.median)
    sign = staticmethod(lambda x: (x > 0) - (x < 0))
SL = 3.0; N = 2
T = []
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')): T += [t for t in json.load(open(f, encoding='utf-8')) if len(sys.argv) < 2 or t['typ'] == sys.argv[1]]
KEYS = sorted({k for t in T for b in t['軌跡'] for k, v in b['F'].items() if isinstance(v, (int, float))})
DK = [k for k in KEYS if not k.startswith('盤') or k in ('盤加權', '盤台指', '盤寬度', '盤台指減加權')]
def rows(t):
    P = t['軌跡']; out = []; mfe = 0
    end = t['原始損益']; cut = next((i for i, b in enumerate(P) if b['t'] == t['原始出場']), len(P) - 1)
    for i in range(cut + 1):
        b = P[i]; mfe = max(mfe, b['最有利']); x = dict(b['F'])
        x['帳面'] = b['帳面']; x['最有利至今'] = mfe; x['回吐'] = mfe - b['帳面']
        for k in DK:
            j = max(0, i - 3); a, c = P[j]['F'].get(k), b['F'].get(k)
            x['變' + k] = None if a is None or c is None else c - a
        fut = P[i + 1:cut + 1]
        fmax = max([q['最有利'] for q in fut], default=b['帳面']) - b['帳面']
        fmin = min([q['最不利'] for q in fut], default=b['帳面']) - b['帳面']
        fend = end - b['帳面']
        lab = '出' if (fend <= -1.0 and fmax <= 0.5) else '加' if (fend >= 1.0 and fmin >= -1.0) else '抱'
        out.append((b['t'], lab, fend, x))
    return out
R = []
for ti, t in enumerate(T):
    for tm, lab, fend, x in rows(t): R.append((ti, t['d'], t['typ'], tm, lab, fend, x))
FK = sorted({k for r in R for k, v in r[6].items() if isinstance(v, (int, float))})
print('進場', len(T), '筆;逐根', len(R), '根;該出場', sum(r[4] == '出' for r in R), '該加碼', sum(r[4] == '加' for r in R))
# 1) 同日配對
ONE = sys.argv[1] if len(sys.argv) > 1 else None
out = []
for typ in ([ONE] if ONE else ['原多', '原空', '新多', '新空', '速多', '速空']):
    g = collections.defaultdict(lambda: {'出': [], '加': [], '抱': []})
    for r in R:
        if r[2] == typ: g[r[1]][r[4]].append(r[6])
    res = []
    for k in FK:
        ds = []
        for d, G in g.items():
            a = [x[k] for x in G['出'] if x.get(k) is not None]; b = [x[k] for x in G['加'] if x.get(k) is not None]
            if len(a) >= 3 and len(b) >= 3: ds.append((np.median(a), np.median(b)))
        if len(ds) < 4: continue
        diff = [a - b for a, b in ds]; same = sum(np.sign(x) == np.sign(np.median(diff)) for x in diff)
        res.append((same / len(ds), k, np.median([a for a, _ in ds]), np.median([b for _, b in ds]), len(ds), same))
    res.sort(key=lambda z: (-z[0], -abs(z[2] - z[3])))
    out.append(f'\n== {typ}:同日 該出場 vs 該加碼(中位數;天數一致)')
    for s, k, a, b, n, sm in res[:18]: out.append(f'  {k:<14} 該出場 {a:+8.3f}  該加碼 {b:+8.3f}   {sm}/{n} 天同方向')
open(f'時時監控版/出場加碼_相應關係_{ONE or "全部"}.txt', 'w', encoding='utf-8').write('\n'.join(out)); print('\n'.join(out))
