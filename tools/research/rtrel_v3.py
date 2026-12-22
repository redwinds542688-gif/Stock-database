# 使用者 13:52「進場要有相對比較 相對變化 相對參考的能力」
# 每筆進場那一刻,每個數值算三種相對:
#   相對比較 = 同一分鐘全名單的百分位(對方向有利為大)、減全體中位數
#   相對變化 = 百分位 和 5 根前 / 15 根前 的差(這檔在全體裡是越排越前還是越後)
#   相對參考 = 和自己前 30 根比的 z 值(現在比自己平常高多少)
import json, glob, sys, statistics, collections
import featdb_load3 as FL
K = ['對昨收', '離VWAP', '離Ka', '離Kb', 'Ka斜', 'Kb斜', 'Ka離Kb', 'OBV減Ob', 'OBV減Oc', 'Oa斜', 'Ob斜', '量倍5', '量倍1', '前5', '前10', '前30', '比加權今', '比加權15', '比加權30', '區間位置', '契合度15', '跟動15']
mn = lambda s: int(s[:2]) * 60 + int(s[3:5]); hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'
OUT = collections.defaultdict(list)
for f in sorted(glob.glob('時時監控版/全軌跡_2026-*.json')):
    T = json.load(open(f, encoding='utf-8'))
    if not T: continue
    day = T[0]['d']; S, M = FL.load(day)
    bt = collections.defaultdict(list)
    for (c, tm), x in S.items(): bt[tm].append(x)
    pc = {}
    def pct(tm, k, v, sd):
        vs = pc.get((tm, k))
        if vs is None:
            vs = sorted(y[k] for y in bt.get(tm, []) if isinstance(y.get(k), float)); pc[(tm, k)] = vs
        if v is None or len(vs) < 20: return None, None
        import bisect
        lo = bisect.bisect_left(vs, v); p = lo / len(vs)
        return (p if sd > 0 else 1 - p), (v - vs[len(vs) // 2]) * sd
    for t in T:
        sd = t['sd']; m0 = mn(t['t']); R = {}
        x0 = S.get((t['code'], t['t']))
        if not x0: continue
        own = [S.get((t['code'], hm(m0 - i))) for i in range(1, 31)]
        for k in K:
            v = x0.get(k)
            if not isinstance(v, float): continue
            p0, d0 = pct(t['t'], k, v, sd)
            if p0 is None: continue
            R['相對' + k] = round(p0, 3); R['減中位' + k] = round(d0, 3)
            for back in (5, 15):
                xb = S.get((t['code'], hm(m0 - back)))
                if xb and isinstance(xb.get(k), float):
                    pb, _ = pct(hm(m0 - back), k, xb[k], sd)
                    if pb is not None: R[f'相對變{back}' + k] = round(p0 - pb, 3)
            hist = [y[k] for y in own if y and isinstance(y.get(k), float)]
            if len(hist) >= 15:
                s = statistics.pstdev(hist)
                if s > 0: R['自比' + k] = round((v - statistics.mean(hist)) / s * sd, 3)
        OUT[t['typ']].append(dict(d=day, code=t['code'], nm=t['nm'], t=t['t'], sd=sd, pnl=t['原始損益'], P=t['進場參數'], R=R))
for typ, L in OUT.items():
    json.dump(L, open(f'時時監控版/全相對_{typ}.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(typ, len(L))
