"""趨勢多空 究極檢討用:每筆交易進場那根的個股 + 大盤參數(雲端從 1 分 K / TXF / TAIEX 自己算,照 特例漏洞究極檢討_進場與保利.md 第 3 節)
用法:GAP=1 python3 feat.py bt_all.json out.json
不用時間 / 第幾根 / 原始價位;只用進場那根當下看得到的值"""
import sys, os, csv, glob, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import tl2
T = json.load(open(sys.argv[1])); days = sorted({x["day"] for m in T for x in T[m]})
IND = json.load(open("tools/research/industry_map.json"))
def rows(pat):
    out = []
    for f in sorted(glob.glob(pat)):
        out += [(r["date"], r["time"], float(r["high"]), float(r["low"]), float(r["close"]), float(r["volume"]), float(r["open"])) for r in csv.DictReader(open(f))]
    return sorted(set(out))
ALL = {}
for p in sorted(glob.glob("kline_yuanta/*")):
    R = [r for r in rows(f"{p}/2026-W*.csv") if "09:00" <= r[1] <= "13:30" and r[0] >= "2026-11-15"]
    if R: ALL[os.path.basename(p)] = R
TX = [r for r in rows("kline_futures/TXF/2026-W*.csv")]; IX = [r for r in rows("kline_index/TAIEX/2026-W*.csv") if "09:00" <= r[1] <= "13:30"]
mn = lambda t: int(t[:2]) * 60 + int(t[3:])
def dayser(R, d):
    b = [r for r in R if r[0] == d]; pr = [r for r in R if r[0] < d]
    return b, (pr[-1][4] if pr else None)
def at(b, t):   # 最後一根 ≤ t 的收盤
    v = None
    for r in b:
        if r[1] <= t: v = r[4]
        else: break
    return v
MK = {}
for d in days:
    ib, ipc = dayser(IX, d); tb = [r for r in TX if r[0] == d]; tp = [r for r in TX if r[0] < d and r[1] <= "13:45"]
    # 寬度 = 有今天 K 棒的股票中,當下收盤 > 昨收 的比例(%)
    S = {}
    for c, R in ALL.items():
        b, pc = dayser(R, d)
        if len(b) > 100 and pc: S[c] = (b, pc)
    ts = [r[1] for r in ib]; W = {}
    ptr = {c: 0 for c in S}; cur = {c: pc for c, (b, pc) in S.items()}
    for t in ts:
        up = 0
        for c, (b, pc) in S.items():
            k = ptr[c]
            while k < len(b) and b[k][1] <= t: cur[c] = b[k][4]; k += 1
            ptr[c] = k; up += cur[c] > pc
        W[t] = up / len(S) * 100
    MK[d] = dict(ib=ib, ipc=ipc, tb=tb, tpc=tp[-1][4] if tp else None, W=W, ts=ts, S=S)
def back(ts, t, m):
    x = [u for u in ts if mn(u) <= mn(t) - m]; return x[-1] if x else ts[0]
pct = lambda a, b: (a / b - 1) * 100 if a and b else None
LC = {}
out = {}
for m in T:
    out[m] = []
    for x in T[m]:
        d, c, t = x["day"], x["code"], x["ent"]; R = ALL[c]; mk = MK[d]
        key = (c, d)
        if key not in LC: LC[key] = tl2.lines(R, d)
        L = LC[key]; I = [i for i, r in enumerate(R) if r[0] == d]; i = max(j for j in I if R[j][1] <= t)
        b = [R[j] for j in I]; pc = mk["S"][c][1] if c in mk["S"] else None
        h, l, cl, v, o = R[i][2], R[i][3], R[i][4], R[i][5], R[i][6]
        pv = [R[j][5] for j in range(max(0, i - 30), i)]; a30 = sum(pv) / len(pv) if pv else 1
        pv5 = [R[j][5] for j in range(max(0, i - 4), i + 1)]
        tb = [r for r in b if r[1] <= t]; hi, lo = max(r[2] for r in tb), min(r[3] for r in tb)
        vw = sum((r[2] + r[3] + r[4]) / 3 * r[5] for r in tb) / (sum(r[5] for r in tb) or 1)
        ka, kb = L["ka"][i], L["kb"][i]
        gl = lambda j: (L["ka"][j] - L["kb"][j]) / L["kb"][j] * 100
        ts = mk["ts"]; t15, t5, t30 = back(ts, t, 15), back(ts, t, 5), back(ts, t, 30)
        s15 = pct(cl, at(b, t15)); i_now = at(mk["ib"], t)
        grp = [g for g, ind in IND.items() if ind == IND.get(c) and g != c and g in mk["S"]]
        gr = [pct(at(mk["S"][g][0], t), at(mk["S"][g][0], t15)) for g in grp]; gr = [z for z in gr if z is not None]
        tx_now = at(mk["tb"], t)
        f = {
            "對昨收": pct(cl, pc), "量倍1": v / (a30 or 1), "量倍5": sum(pv5) / len(pv5) / (a30 or 1),
            "離VWAP": pct(cl, vw), "離Ka": pct(cl, ka), "離Kb": pct(cl, kb),
            "Ka斜": pct(ka, L["ka"][i - 5]), "Kb斜": pct(kb, L["kb"][i - 5]),
            "GL": gl(i), "GT": sum(gl(j) for j in range(i - 9, i + 1)) / 10,
            "比加權15": (s15 - pct(i_now, at(mk["ib"], t15))) if s15 is not None else None,
            "比族群15": (s15 - sum(gr) / len(gr)) if gr and s15 is not None else None,
            "族群上漲比15": (sum(z > 0 for z in gr) / len(gr)) if gr else None,
            "離今高": pct(cl, hi), "離今低": pct(cl, lo), "今日振幅": (hi - lo) / pc * 100 if pc else None,
            "K實體": pct(cl, o), "實體比": abs(cl - o) / (h - l) if h > l else 0,
            "OBV減Ob": (L["oa"][i] - L["ob"][i]) / (a30 or 1), "OBV減Oc": (L["oa"][i] - L["oc"][i]) / (a30 or 1),
            "加權對昨收": pct(i_now, mk["ipc"]), "加權對開盤": pct(i_now, mk["ib"][0][6]),
            "加權近5": pct(i_now, at(mk["ib"], t5)), "加權近15": pct(i_now, at(mk["ib"], t15)), "加權近30": pct(i_now, at(mk["ib"], t30)),
            "加權離今高": pct(i_now, max(r[2] for r in mk["ib"] if r[1] <= t)), "加權離今低": pct(i_now, min(r[3] for r in mk["ib"] if r[1] <= t)),
            "台指減加權": (pct(tx_now, mk["tpc"]) - pct(i_now, mk["ipc"])) if tx_now and mk["tpc"] else None,
            "台指近15": pct(tx_now, at(mk["tb"], t15)) if tx_now else None,
            "寬度": mk["W"].get(t), "寬度近5": mk["W"].get(t, 0) - mk["W"].get(t5, 0), "寬度近15": mk["W"].get(t, 0) - mk["W"].get(t15, 0),
        }
        # 浮盈最高(進場後到出場,用 high / low)
        xs = [R[j] for j in I if t < R[j][1] <= x["ext"]]
        mfe = max([((r[2] - x["ep"]) if x["sd"] > 0 else (x["ep"] - r[3])) / x["ep"] * 100 for r in xs], default=0)
        y = dict(x); y["f"] = f; y["mfe"] = mfe
        y["cls"] = "贏" if x["net"] > 0 else ("保利" if mfe >= 1.5 and (mfe - x["gross"]) >= 0.7 * mfe else "進場錯誤")
        out[m].append(y)
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False)
for m in out:
    from collections import Counter; print(m, Counter(y["cls"] for y in out[m]))
