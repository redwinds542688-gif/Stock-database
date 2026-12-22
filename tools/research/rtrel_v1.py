# 使用者 13:50「某一天的盤勢 vwap<1% 會贏 也許某一天盤勢不同了 vwap<0% 就會贏」
# → 把個股數值改成「當下相對值」:同一分鐘、名單全部股票裡的百分位(0~1)和 減去全體中位數;看門檻跨天穩不穩
import json, glob, sys, statistics, collections
import featdb_load3 as FL
TYP = sys.argv[1]; KS = sys.argv[2].split(',')
out = []
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')):
    T = [t for t in json.load(open(f, encoding='utf-8')) if t['typ'] == TYP]
    if not T: continue
    day = T[0]['d']; S, M = FL.load(day)
    bt = collections.defaultdict(list)
    for (c, tm), x in S.items(): bt[tm].append(x)
    for t in T:
        x = S.get((t['code'], t['t'])); allx = bt.get(t['t'], [])
        r = dict(d=day, nm=t['nm'], t=t['t'], pnl=t['原始損益'], P=t['進場參數'])
        for k in KS:
            v = x.get(k) if x else None; vs = [y[k] for y in allx if isinstance(y.get(k), float)]
            if v is None or len(vs) < 20: continue
            sd = t['sd']
            r['百分位' + k] = sum(1 for z in vs if z * sd < v * sd) / len(vs)
            r['減中位' + k] = (v - statistics.median(vs)) * sd
            r['全體中位' + k] = statistics.median(vs) * sd
        out.append(r)
json.dump(out, open(f'時時監控版/相對值_{TYP}.json', 'w', encoding='utf-8'), ensure_ascii=False)
print(TYP, len(out))
