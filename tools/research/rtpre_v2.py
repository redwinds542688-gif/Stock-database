# 使用者 13:58「個股進場前 也要看一下大盤台指期個股的走勢」
# 每筆進場前 30 根(個股收盤 / 加權 / 台指 / 寬度)的走勢形狀:
#   漲跌(30 根總變化)、斜率(線性回歸,每 10 根)、平順度(R²)、後段 vs 前段(近 10 根變化 − 前 20 根每 10 根變化 = 加速 / 減速)、
#   區間位置(現在在 30 根高低的哪裡)、最大回檔 / 最大反彈、上漲根數比例;方向一律轉成「對這筆有利為正」
import json, glob, collections
import featdb_load3 as FL
mn = lambda s: int(s[:2]) * 60 + int(s[3:5]); hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'
def shape(ys):
    n = len(ys)
    if n < 15: return {}
    xs = range(n); mx = (n - 1) / 2; my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs); sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx; ss = sum((y - my) ** 2 for y in ys); res = sum((y - (my + b * (x - mx))) ** 2 for x, y in zip(xs, ys))
    hi, lo = max(ys), min(ys)
    dd = 0; pk = ys[0]
    for y in ys: pk = max(pk, y); dd = max(dd, pk - y)
    ru = 0; tr = ys[0]
    for y in ys: tr = min(tr, y); ru = max(ru, y - tr)
    k = min(10, n // 3)
    return dict(漲跌=ys[-1] - ys[0], 斜率=b * 10, 平順=(1 - res / ss) if ss > 0 else 0, 加速=(ys[-1] - ys[-1 - k]) - (ys[-1 - k] - ys[0]) * k / (n - 1 - k),
                位置=(ys[-1] - lo) / (hi - lo) if hi > lo else 0.5, 回檔=dd, 反彈=ru, 上漲比=sum(1 for a, c in zip(ys, ys[1:]) if c > a) / (n - 1))
OUT = collections.defaultdict(list)
for f in sorted(glob.glob('時時監控版/全軌跡_2026-*.json')):
    T = json.load(open(f, encoding='utf-8'))
    if not T: continue
    day = T[0]['d']; S, M = FL.load(day)
    for t in T:
        sd = t['sd']; m0 = mn(t['t']); R = {}
        tms = [hm(m0 - i) for i in range(30, -1, -1)]
        st = [S[(t['code'], tm)]['c'] for tm in tms if (t['code'], tm) in S]
        if len(st) >= 15:
            ys = [(c / st[0] - 1) * 100 * sd for c in st]
            for k, v in shape(ys).items(): R['前走勢個股' + k] = round(v, 3)
        for nm, key, inv in (('加權', '加權', 1), ('台指', '台指', 1), ('寬度', '寬度', 1)):
            ys = [M[tm][key] for tm in tms if tm in M and isinstance(M[tm].get(key), float)]
            if len(ys) >= 15:
                ys = [y * sd for y in ys]
                for k, v in shape(ys).items(): R[f'前走勢{nm}' + k] = round(v, 3)
        if '前走勢個股漲跌' in R and '前走勢加權漲跌' in R: R['前走勢個股減加權'] = round(R['前走勢個股漲跌'] - R['前走勢加權漲跌'], 3)
        if '前走勢台指漲跌' in R and '前走勢加權漲跌' in R: R['前走勢台指減加權'] = round(R['前走勢台指漲跌'] - R['前走勢加權漲跌'], 3)
        OUT[t['typ']].append(dict(d=day, code=t['code'], nm=t['nm'], t=t['t'], sd=sd, pnl=t['原始損益'], P=t['進場參數'], R=R))
for typ, L in OUT.items():
    json.dump(L, open(f'時時監控版/全前走勢_{typ}.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(typ, len(L), sum(1 for r in L if r['R']))
