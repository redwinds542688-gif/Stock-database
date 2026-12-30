# 補跌股(族群上漲比15 ≥0.9 + 寬度同向數 4 + 比族群15 ≤ −0.5)出現後,哪個進場點做多最好?各種進場點 → 抱到 13:24;不偷看
import sys, os, json
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(H))
import featdb_load4 as F
mn = lambda x: int(x[:2]) * 60 + int(x[3:5])
days = [d for d in F.days() if '2026-11-27' <= d <= '2026-12-30'][int(sys.argv[1])::int(sys.argv[2])]
g = lambda q, k, dflt=None: q.get(k) if q.get(k) is not None else dflt
TRIG = {
    '立刻': lambda q, s0, q1: True,
    '等5分': lambda q, s0, q1: mn(q['t']) - mn(s0['t']) >= 5,
    '等15分': lambda q, s0, q1: mn(q['t']) - mn(s0['t']) >= 15,
    '等30分': lambda q, s0, q1: mn(q['t']) - mn(s0['t']) >= 30,
    '站上Ka': lambda q, s0, q1: g(q, '離Ka', -1) > 0,
    '站上Ka且5分轉漲': lambda q, s0, q1: g(q, '離Ka', -1) > 0 and g(q, '前5', -1) > 0,
    '站上Kb': lambda q, s0, q1: g(q, '離Kb', -1) > 0,
    'Ka上穿Kb': lambda q, s0, q1: g(q, 'Ka在上', -1) > 0 and g(q1, 'Ka在上', -1) <= 0,
    'Ka斜轉正': lambda q, s0, q1: g(q, 'Ka斜', -1) > 0 and g(q1, 'Ka斜', 1) <= 0,
    '站上VWAP': lambda q, s0, q1: g(q, '離VWAP', -1) > 0,
    'OBV站上Oc': lambda q, s0, q1: g(q, 'OBV減Oc', -1) > 0,
    '收回訊號價+0.5%': lambda q, s0, q1: q['c'] >= s0['c'] * 1.005,
    '再跌0.5%才買': lambda q, s0, q1: q['c'] <= s0['c'] * 0.995,
    '比族群收斂0.5': lambda q, s0, q1: g(q, '比族群15', -9) >= g(s0, '比族群15', 0) + 0.5,
    '紅K帶量': lambda q, s0, q1: g(q, 'K實體', 0) > 0 and g(q, '量倍1', 0) >= 1.5,
}
out = []
for d in days:
    S, M = F.load(d); by = {}
    for (c, t), s in S.items(): by.setdefault(c, {})[t] = dict(s, t=t)
    for c, bars in by.items():
        ts = sorted(bars); last = None
        for i, t in enumerate(ts):
            if t > '13:00': break
            s = bars[t]; m = M.get(t) or {}
            try: ok = s['族群上漲比15'] >= 0.9 and s['族群檔數'] >= 2 and m['寬度同向數'] >= 4 and s['比族群15'] <= -0.5
            except (TypeError, KeyError): ok = False
            if not ok or (last and mn(t) - mn(last) < 30): continue
            last = t
            x24 = next((bars[u]['c'] for u in ts if u >= '13:24'), bars[ts[-1]]['c'])
            r = dict(d=d, code=c, t=t, 比族群=s['比族群15'])
            for nm, f in TRIG.items():
                for j in range(i + 1, len(ts)):
                    q = bars[ts[j]]
                    if mn(ts[j]) - mn(t) > 45 or ts[j] > '13:00': break
                    try: hit = f(q, s, bars[ts[j - 1]])
                    except Exception: hit = False
                    if hit:
                        rest = [bars[u]['c'] for u in ts[j + 1:] if u <= '13:24']
                        r[nm] = [ts[j], round((x24 / q['c'] - 1) * 100, 3), round((min(rest) / q['c'] - 1) * 100, 3) if rest else 0]; break
            out.append(r)
json.dump(out, open(f'{H}/lagt_{sys.argv[1]}.json', 'w'), ensure_ascii=False); print(sys.argv[1], len(out))
