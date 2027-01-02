# -*- coding: utf-8 -*-
"""2026-12-10 21:42 使用者「判一~判十封存 … 現在通知 該 v1+扎空」「只通知 不真實進場」:
扎空(最後掙扎做空)盤中通知。引擎開工時開一條背景執行緒(run),每分鐘讀中繼本機檔:
  bars_yuanta/<日>.csv(今天 + 前一個交易日 1 分 K)、engine_data/ix/<日>.csv(加權)、kline_futures/TXF/<日>.csv(台指期)、engine_data/codes_<日>.json(名單)
照研究版(PC 桌面 unique_v1/lastfight:lf29.py → zk_day.py,判別式任務.md「扎空 / 扎多」段)逐分鐘重算到「已收完的最後一根」,
新的進場 / 出場推雲端通知(只推 Worker,不寫本機通知檔 → 中繼不會下單;不等中繼結果 → 不會被標未進場)。
狀態存 engine_data/zk_<日>.json(重開不重推)。ENGINE_ZK=0 / ENGINE_V1=0 關掉。
2026-12-11 01:xx 改成只推「訊號」:監控區當下累計成交量前 15 檔(ENGINE_SIG_TOPN)出扎空 / v1 訊號才推(kind=sig);
進場 / 出場不推(ENGINE_ZK_TRADE_NOTIFY=1 才推回)。
"""
import csv, json, math, os, re, threading, time, datetime
IMP_EXIT_HM = "13:24"   # 2026-12-17 13:38 使用者「解鎖改」:收盤平倉 13:20 → 13:24(和 trader IRON_EXIT 一致;回測 / 檢討的出場時間)
from pathlib import Path

HERE = Path(os.environ.get("ZK_HERE") or Path(__file__).resolve().parent)
LABEL = "扎空"
IRON_FROM, IRON_TO = "09:30", "12:30"   # 鐵律 ③ 進場時間
IRON_PCT, IRON_FAV = 5.0, 7.0   # 鐵律 ①(trader.IRON_PCT / IRON_FAV 同一套):不利方向最遠 5%、有利方向最遠 7%


def _ma(X, n):
    """和研究版同一種算法(每根重加,不用滾動和:平盤時 Ka 是否往下要和研究版一樣,滾動和的小數誤差會翻掉)"""
    return [sum(X[i - n + 1:i + 1]) / n if i >= n - 1 and None not in X[i - n + 1:i + 1] else None for i in range(len(X))]


def tick(p): return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5
def ceil_tick(p):
    t = tick(p); return round(math.ceil(p / t - 1e-9) * t, 2)
def mn(t): return int(t[:2]) * 60 + int(t[3:5])
def NEW(e): return 0 if e * 1000 > 200000 else 3 if e * 3000 <= 200000 else 2 if e * 2000 <= 200000 else 1   # 2026-12-22 20:21 使用者「虛擬改進版 還是一樣20萬 分級」:回測 / App 虛擬(改進版)維持 20 萬分級;實盤時時監控版張數在中繼 imp_auto_lots(25 萬能買幾張)


def _bars_dir(cfg): return Path(cfg.get("BARS_DIR") or (HERE / "bars_yuanta"))


def prev_day(day, cfg):
    fs = sorted(f.stem for f in _bars_dir(cfg).glob("20??-??-??.csv") if f.stem < day)
    return fs[-1] if fs else ""


def read_bars(day, cfg, upto="13:31"):
    """{code: [(hm, o, h, l, c, v), …]}(09:00 ≤ hm < upto)"""
    out = {}
    f = _bars_dir(cfg) / f"{day}.csv"
    if not f.exists(): return out
    with open(f, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            t = (r.get("time") or "")[:5]
            if r.get("date") != day or not ("09:00" <= t < upto) or t > "13:30": continue
            try: out.setdefault(str(r["code"]), {})[t] = (t, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]), float(r["volume"]))
            except Exception: continue
    return {c: [d[k] for k in sorted(d)] for c, d in out.items()}


_PB = {"d": "", "rows": {}}
def prev_bars(pday, codes):
    """前一個交易日的 1 分 K:engine_data/kline_yuanta/<代碼>/<週>.csv(歷史 K,每檔都有;bars_yuanta 只有當天訂閱的檔)。一天讀一次"""
    if _PB["d"] != pday: _PB.update(d=pday, rows={})
    wk = "%d-W%02d" % datetime.date.fromisoformat(pday).isocalendar()[:2]
    for code in codes:
        if code in _PB["rows"]: continue
        rows = {}
        try:
            fs = sorted(f for f in (HERE / "engine_data" / "kline_yuanta" / str(code)).glob("*.csv") if f.name[:8] <= wk)[-2:]
            for f in fs:
                with open(f, encoding="utf-8") as fh:
                    for r in csv.DictReader(fh):
                        t = (r.get("time") or "")[:5]
                        if r.get("date") == pday and "09:00" <= t <= "13:30":
                            rows[t] = (t, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]), float(r["volume"]))
        except Exception: pass
        _PB["rows"][code] = [rows[k] for k in sorted(rows)]
    return {c: _PB["rows"].get(c) or [] for c in codes}


def read_close(path, day, upto="13:31"):
    S = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                d = r.get("date") or day; t = (r.get("time") or "")[:5]
                if d == day and "09:00" <= t < upto and t <= "13:30": S[t] = float(r["close"])
    except Exception: pass
    return S


def idx_series(kind, day, pday, cfg, upto):
    """加權 / 台指期:{hm: (收, Ka10, Kb28, 前一根 Ka, 前一根 Kb)}(接前一天)"""
    if kind == "ix": p = lambda d: HERE / "engine_data" / "ix" / f"{d}.csv"
    else: p = lambda d: HERE / "kline_futures" / "TXF" / f"{d}.csv"
    a = read_close(p(pday), pday) if pday else {}; b = read_close(p(day), day, upto)
    K = [(pday, t) for t in sorted(a)] + [(day, t) for t in sorted(b)]
    c = [a[t] if d == pday else b[t] for d, t in K]; ka, kb = _ma(c, 10), _ma(c, 28)
    return {K[i][1]: (c[i], ka[i], kb[i], ka[i - 1], kb[i - 1]) for i in range(1, len(K)) if K[i][0] == day and kb[i - 1] is not None}


def weak(S, t):
    v = S.get(t)
    if not v or None in v: return False
    c, a, b, a0, b0 = v; return a < b and a < a0 and c < a


def iron1_ok(sd, e, y):
    """鐵律 ①(對昨收):做多 −5%~+7%、做空 −7%~+5%;沒昨收 → 不做"""
    if not y or y <= 0: return False
    p = (e / y - 1) * 100
    return (-IRON_PCT <= p <= IRON_FAV) if sd > 0 else (-IRON_FAV <= p <= IRON_PCT)


def short_trades(pb, tb, day):
    """一檔的扎空原始訊號 + 原出場(lf29 做空那一半;只用已收完的 K)。pb = 前一天 K、tb = 今天 K"""
    K = [("p", r[0]) for r in pb] + [("t", r[0]) for r in tb]; R = pb + tb
    if len(R) < 40 or not tb or not pb: return [], None
    o_ = [r[1] for r in R]; h_ = [r[2] for r in R]; l_ = [r[3] for r in R]; c = [r[4] for r in R]; v = [r[5] for r in R]
    ka, kb = _ma(c, 10), _ma(c, 28)
    O = [0.0]
    for i in range(1, len(c)): O.append(O[-1] + (v[i] if c[i] > c[i - 1] else -v[i] if c[i] < c[i - 1] else 0))
    O10, O28 = _ma(O, 10), _ma(O, 28)
    d0 = len(pb); gap = (o_[d0] / c[d0 - 1] - 1) * 100
    x = lambda a, b: -(a - b)
    st = 0; busy = ""; prevsig = False; okd = False; out = []; sig = None; sigs = []
    for i in range(len(R)):
        if K[i][0] != "t" or i < 30: continue
        t = K[i][1]; hh, ll, cl, vv = h_[i], l_[i], c[i], v[i]
        if None in (ka[i], kb[i], ka[i - 1], kb[i - 1], O10[i], O28[i]): prevsig = False; continue
        # 2026-12-11 15:48 使用者「改」:訊號不看 Ka、Kb 誰上誰下(只要 Ka、Kb 同向、收在 Ka 外、OBV 在 OBV10 外)
        sigcond = x(ka[i], ka[i - 1]) > 0 and x(kb[i], kb[i - 1]) > 0 and x(cl, ka[i]) > 0 and x(O[i], O10[i]) > 0   # 2026-12-11 15:54 使用者「Oa已經在ob之下 不需要在oc之下」「改」:訊號不看 OBV vs OBV28(第 10 層進場篩選照舊)
        newsig = sigcond and not prevsig; prevsig = sigcond
        if t < busy: continue
        if st > 0 and mn(t) - mn(sig[0]) > 60: st = 0
        ok = t >= "09:05"
        if abs(gap) >= 1:
            hi = max(h_[d0:i + 1]); lo = min(l_[d0:i + 1])
            if lo <= kb[i] <= hi and lo <= ka[i] <= hi: okd = True
            ok = ok and okd
        if st == 0 and newsig and not ok: continue
        if st == 0 and newsig: st = 1; sig = (t, cl); ska, skb = ka[i], kb[i]; sigs.append((t, cl)); continue
        if st == 1 and x(hh, ka[i]) < 0: st = 2; fz = t; continue
        press = x(hh, ka[i]) <= 0 and x(cl, ka[i]) > 0; betw = min(ka[i], kb[i]) < cl < max(ka[i], kb[i])
        if st == 2 and (press or betw) and x(ka[i], ska) > 0 and x(kb[i], skb) > 0 and "09:05" <= t <= "13:00":
            e = cl; av = sum(v[i - 20:i]) / 20; ext = ll; xp = None; xt = None
            for q in range(i + 1, len(R)):
                tq = K[q][1]; hq, lq, cq, vq = h_[q], l_[q], c[q], v[q]
                if (hq / e - 1) * 100 >= 1: xp = round(e * 1.01, 2); xt = tq; break
                if q - i >= 2 and vq >= 3 * av and lq >= ext: xp = cq; xt = tq; break
                if O[q] - O28[q] > 0: xp = cq; xt = tq; break
                if tq >= IMP_EXIT_HM: xp = cq; xt = tq; break
                ext = min(ext, lq)
            out.append(dict(i=i, t=t, sig=sig[0], sigp=sig[1], fz=fz, e=e, xt0=xt))
            st = 0; busy = xt or "99:99"
            if xt is None: break
    arr = dict(R=R, K=K, c=c, v=v, h=h_, l=l_, ka=ka, kb=kb, O=O, O28=O28, d0=d0, gap=gap, sigs=sigs)
    return out, arr


def trail_exit(A, i, TRP=0.4, BUFP=0.1):
    """扎空出場:停損 1%、13:20、0.4% 移動停利(跌過成本 + 0.5% 啟動)。還沒出場回 None
    2026-12-11 14:38 使用者「都拿掉」:量大價不破、OBV 穿回 OBV28 拿掉(台玻 12/11 多單被兩個都洗掉;9 天扎空 全部 +7,283 / 兩個都拿掉 +7,109,差不多)"""
    R, K, c, v, O, O28 = A["R"], A["K"], A["c"], A["v"], A["O"], A["O28"]
    e = c[i]; av = sum(v[i - 20:i]) / 20 or 1; ext = A["l"][i]; be = e * (1 - 0.00221); low = e; act = False
    for q in range(i + 1, len(R)):
        tq = K[q][1]; o, h, l, cq = R[q][1], R[q][2], R[q][3], R[q][4]; vq = R[q][5]; stop = ceil_tick(low * (1 + TRP / 100))
        if act and h >= stop: return tq, stop, "移動停利"
        if (h / e - 1) * 100 >= 1: return tq, round(e * 1.01, 2), "停損"
        if tq >= IMP_EXIT_HM: return tq, cq, IMP_EXIT_HM
        ext = min(ext, l); low = min(low, l)
        if not act and low * (1 + (TRP + BUFP) / 100) <= be: act = True
        stop = ceil_tick(low * (1 + TRP / 100))
        if act and cq >= stop: return tq, stop, "移動停利"
    return None


def zk_day(day, cfg, upto="13:31", codes=None, sigs_out=None):
    """扎空到 upto(不含)為止:回傳主導$ 一分一檔挑出的單 [{code,t,e,lots,ov,sl,xt,x,why,score}](xt None = 還在持倉)"""
    pday = prev_day(day, cfg)
    if not pday: return []
    tb_all = read_bars(day, cfg, upto)
    IX = idx_series("ix", day, pday, cfg, upto); TX = idx_series("txf", day, pday, cfg, upto)
    if codes is None:
        try: codes = json.load(open(HERE / "engine_data" / f"codes_{day}.json", encoding="utf-8"))["codes"]
        except Exception: codes = sorted(tb_all)
    pb_all = prev_bars(pday, codes)
    S = []
    for code in codes:
        tb = tb_all.get(code) or []; pb = pb_all.get(code) or []
        if not tb or not pb: continue
        trs, A = short_trades(pb, tb, day)
        if sigs_out is not None and A:
            for t, p in A["sigs"]: sigs_out.append(dict(code=code, sd=-1, t=t, e=p))
        for r in trs:
            t = r["t"]; i = r["i"]
            if mn(t) > 780 or not (weak(IX, t) and weak(TX, t)): continue
            if mn(t) < 570 and abs(A["gap"]) >= 1: continue
            if not iron1_ok(-1, A["c"][i], pb[-1][4]): continue   # 2026-12-11 15:34 使用者「台玻 第一次做空應該不會成立 跌太多了」:進場也套鐵律 ①
            if mn(t) - mn(r["sig"]) >= 15: continue
            c = A["c"]; v = A["v"]; d0 = A["d0"]
            if (max(A["h"][i - 9:i + 1]) - min(A["l"][i - 9:i + 1])) / c[i] * 100 < 0.5: continue
            av = sum(v[i - 20:i]) / 20 or 1
            if sum(v[i - 5:i]) / 5 / av >= 1.57: continue
            pv = sum((A["h"][q] + A["l"][q] + c[q]) / 3 * v[q] for q in range(d0, i + 1)); vs = sum(v[d0:i + 1]); vw = pv / vs if vs else c[i]
            if (vw - c[i]) / c[i] * 100 < -0.17: continue
            ix = IX[t]
            S.append(dict(code=code, t=t, i=i, A=A, e=c[i], obv28=(A["O28"][i] - A["O"][i]) / av, dkb=(A["kb"][i] - c[i]) / c[i] * 100,
                          ixka=(ix[1] - ix[0]) / ix[0] * 100, dist=(A["kb"][i] - A["ka"][i]) / c[i] * 100))
    S.sort(key=lambda r: r["t"]); seen = set(); S3 = []
    for r in S:
        if r["code"] in seen: continue
        seen.add(r["code"])
        if r["dkb"] < 0.93 and r["ixka"] < 0.3 and r["obv28"] >= 0.03: S3.append(r)
    T = []
    for r in S3:
        ex = trail_exit(r["A"], r["i"])
        T.append(dict(code=r["code"], t=r["t"], e=r["e"], xt=ex[0] if ex else None, x=ex[1] if ex else None, why=ex[2] if ex else "",
                      score=r["obv28"] / 1.958 + r["dist"] / 0.201))
    T.sort(key=lambda r: (r["t"], -r["score"]))
    openp = []; taken = []; lastm = None
    for r in T:
        openp = [p for p in openp if p["xt"] is None or p["xt"] > r["t"]]
        if r["t"] == lastm or any(p["code"] == r["code"] for p in openp): continue
        lots = NEW(r["e"]); ov = False
        if not lots:
            if r["e"] * 1000 <= 400000 and len(openp) < 4 and not any(p["ov"] for p in openp): lots = 1; ov = True
            else: continue
        if len(openp) >= 7 - (1 if any(p["ov"] for p in openp) else 0): continue
        r = dict(r, lots=lots, ov=ov, sl=round(r["e"] * 1.01, 2)); openp.append(r); taken.append(r); lastm = r["t"]
    return taken


IMP_TIGHT = 1.5     # 2026-12-13 做空爆量前 15 分鐘振幅上限 %
IMP_VOLN = 5.0       # 2026-12-13 做空進場爆量倍數(前 5 根平均)
IMP_SHORT_KB = 2.0   # 2026-12-13 空訊號收盤離 Kb 上限 %
IMP_IXB = 60         # 2026-12-13 14:39 使用者「照結論」+ 選「加權60分>0.2%+強過加權≥1%」:做多要加權近 60 分鐘(分 K 根數)漲 > IMP_IXT %
IMP_IXT = 0.2
IMP_RS = 1.0         # 2026-12-13 同上:做多進場時 個股對昨收漲跌% − 加權對昨收漲跌% ≥ IMP_RS(8 天前 15 名:做多 −76,815 → +13,871、合計 −50,052 → +40,634)
IMP_LVOLN = 5.0      # 2026-12-13 15:01 使用者「改」:做多超過 ±7% 只認爆量紅 K(量 ≥ 前 5 根平均 5 倍),最低到昨收 IMP_LLOW %
IMP_LLOW = -7.5   # 2026-12-19 09:28 使用者「改」(做多不能離跌停很近):−9.5% → −7.5%(停損 2% 最遠 −9.5%,離跌停 0.5%;22 天 3 筆 −7.06~−7.46% 都留著)
IMP_FAST_LHI = 6.0   # 2026-12-19 10:54 使用者「+6%:多出來的速多訊號只有 12/14 兩則,但都沒被選進場,結果完全一樣。 改這樣」:速多上限對昨收 +5% → +6%(原多維持 IMP_LHI 5%、新多 7%)
IMP_SHORT_MAX = 6.5   # 2026-12-19 09:28 同上(做空不能離漲停很近):做空最高到昨收 +6.5%(停損 3% 最遠 +9.5%;22 天做空最高 +5.78%,沒擋到)
IMP_DN = -2.0        # 2026-12-13 15:01 同上:做多 B 路「大跌日止跌」:加權對昨收 ≤ IMP_DN %、近 15 分轉漲、離今天最低 ≥ IMP_UPLO 個百分點、個股近 30 分比加權多漲 ≥ IMP_RS30
IMP_UPLO = 0.3
IMP_RS30 = 0.8
IMP_LONG_END = "11:17"   # 2026-12-13 19:15 使用者「改」(贏單邊際):做多只在 11:17 前進場(8 天贏單最晚 11:17;逐日驗證 +19,140 → +24,593)
IMP_SKA = 1.7        # 2026-12-13 19:15 同上:做空收盤要在 Ka 下方(> 0)且離 Ka 不超過 1.7%(贏單 0.02~1.68%;逐日驗證 +26,763 → +29,635)
IMP_IXSTALE = 3      # 2026-12-13 18:48 使用者「改」(找漏洞 2):加權最後一筆離訊號超過 3 分鐘 = 加權斷,不做多


_IXC = {}
def imp_ix(day):
    """做多大盤條件用的加權:中繼 ix_poll 寫的 engine_data/ix_live/<日期>.json → (排序後時間, {HH:MM: 對昨收%});沒有回 None
       2027-01-01 20:24 使用者「加強速度」:檔案沒變(修改時間 + 大小一樣)就用上次讀的(保利每分鐘要叫幾十次)"""
    f = HERE / "engine_data" / "ix_live" / f"{day}.json"
    try: st = f.stat(); key = (day, st.st_mtime_ns, st.st_size)
    except Exception: key = None
    if key and _IXC.get(day, (None,))[0] == key: return _IXC[day][1]
    try:
        j = json.loads(f.read_text(encoding="utf-8")); y = float(j.get("y") or 0); m = j.get("m") or {}
        if not (y and m): r = None
        else: ts = sorted(m); r = (ts, {t: (float(m[t]) / y - 1) * 100 for t in ts})
    except Exception: r = None
    if key: _IXC[day] = (key, r)
    return r


def imp_long_ok(ix, pb, t, e, tb=None):
    """做多大盤 + 個股強度,A、B 任一成立就放行;加權缺資料 / 沒昨收 → 不做多(缺資料改擋)。回傳 (ok, 說明)
    A:加權近 IMP_IXB 根漲 > IMP_IXT % 且 個股漲跌% − 加權漲跌% ≥ IMP_RS
    B(大跌日止跌):加權對昨收 ≤ IMP_DN %、近 15 根轉漲(> 0)、離今天最低 ≥ IMP_UPLO 個百分點、個股近 30 根漲幅 − 加權近 30 根漲幅 ≥ IMP_RS30"""
    if not ix or not pb: return False, "加權缺"
    ts, m = ix; k = [j for j, x in enumerate(ts) if x <= t]
    if not k: return False, "加權缺"
    i = k[-1]
    if _hm_m(t) - _hm_m(ts[i]) > IMP_IXSTALE: return False, f"加權斷 {ts[i]}"   # 2026-12-13 18:48 使用者「改」(找漏洞 2):加權最後一筆離訊號超過 3 分鐘 = 缺資料,不做多
    now = m[ts[i]]; ch = now - m[ts[max(0, i - IMP_IXB)]]; rs = (e / pb[-1][4] - 1) * 100 - now
    if ch > IMP_IXT and rs >= IMP_RS: return True, f"A 加權{IMP_IXB}分{ch:+.2f}% 強過加權{rs:+.2f}%"
    if imp_dn(ix, pb, t, e, tb): return True, "B 大跌止跌"
    return False, f"加權{IMP_IXB}分{ch:+.2f}% 強過加權{rs:+.2f}%"


def _hm_m(t): return int(str(t)[:2]) * 60 + int(str(t)[3:5])


def imp_ska(pb, tb, t, e):
    """做空收盤離 Ka(跨日 10 根收盤平均)往下幾 %:(Ka − 收) / Ka × 100;算不出來回 0(不擋)"""
    try:
        c = [r[4] for r in list(pb) + list(tb)]; i = len(pb) + [r[0] for r in tb].index(t)
        if i < 9: return 0.0
        ka = sum(c[i - 9:i + 1]) / 10; return (ka - e) / ka * 100
    except Exception: return 0.0


def imp_dn(ix, pb, t, e, tb):
    """做多 B 路「大跌日止跌」四個條件(獨立判,等級的 ✓大跌止跌 也用這個;2026-12-13 18:48 找漏洞 7:原本 A 先過時大跌止跌永遠標 ✗)"""
    try:
        if not (ix and pb and tb): return False
        ts, m = ix; k = [j for j, x in enumerate(ts) if x <= t]
        if not k: return False
        i = k[-1]; now = m[ts[i]]; T = [r[0] for r in tb]
        if t not in T or now > IMP_DN or _hm_m(t) - _hm_m(ts[i]) > IMP_IXSTALE: return False
        q = T.index(t); c15 = now - m[ts[max(0, i - 15)]]; up = now - min(m[x] for x in ts[:i + 1])
        r30 = (e / tb[max(0, q - 30)][4] - 1) * 100 - (now - m[ts[max(0, i - 30)]])
        return c15 > 0 and up >= IMP_UPLO and r30 >= IMP_RS30
    except Exception: return False


def imp_sigs(pb, tb):
    """2026-12-12 12:53 使用者「一樣前15名 一檔只最多通知二次 改以進場為通知」:改進版進場點(只通知、不下單、不算出場)
    做空(新寫法):訊號 = Ka 往下、收 < Ka、OBV < OBV10、實心黑 K、Kb 往下(12/12 23:11 加 Kb);進場 = 訊號之後,上面那組再加 Kb 往下剛成立那根(不能同一根);
                 當天第一個空訊號(±7% 內)的收盤當基準,進場價高於基準不算
    做多(原本寫法):訊號 = Ka、Kb 都往上、收 > Ka、OBV > OBV10、實心紅 K;進場 = 訊號之後第一根實心紅 K 碰 Ka(Ka 四捨五入到檔位)又收回
                 或收在 Ka、Kb 之間,Ka、Kb 都比訊號時高
    訊號 09:05 起、跳空 ≥1% 要等補位、新訊號取代舊訊號;進場 09:15~12:45(12/12 16:33 使用者「改進版 進場時間 改為9.15到12.45」,原 09:05~13:00)、對昨收 ±7%;進場後要等下一個訊號才會再有進場。回傳 [(sd, t, 收)]"""
    R = pb + tb
    if len(R) < 40 or not tb or not pb: return []
    o_ = [r[1] for r in R]; h_ = [r[2] for r in R]; l_ = [r[3] for r in R]; c = [r[4] for r in R]; v = [r[5] for r in R]
    ka, kb = _ma(c, 10), _ma(c, 28)
    O = [0.0]
    for i in range(1, len(c)): O.append(O[-1] + (v[i] if c[i] > c[i - 1] else -v[i] if c[i] < c[i - 1] else 0))
    O10 = _ma(O, 10); O28 = _ma(O, 28); d0 = len(pb); y = c[d0 - 1]; gap = abs(o_[d0] / y - 1) * 100; out = []
    for sd in (-1, 1):
        x = lambda a, b: sd * (a - b); prev = fprev = False; okd = False; sig = None; first = None
        for i in range(d0, len(R)):
            if None in (ka[i], kb[i], ka[i - 1], kb[i - 1], O10[i]): prev = fprev = False; continue
            t = tb[i - d0][0]; solid = x(c[i], o_[i]) > 0
            base = x(ka[i], ka[i - 1]) > 0 and x(c[i], ka[i]) > 0 and x(O[i], O10[i]) > 0 and solid
            cond = base and (kb[i] < kb[i - 1] if sd < 0 else kb[i] > kb[i - 1])
            if cond and sd < 0: cond = abs(c[i] / kb[i] - 1) * 100 <= IMP_SHORT_KB   # 2026-12-13 使用者「訊號裡kb太遠也不好」「做空這部分」:空訊號收盤離 Kb 不超過 2%(資通 12/11 09:13 −2.02% 急跌後追空)   # 2026-12-12 23:11 使用者「Kb還向上」「改」:空訊號也要 Kb 往下(原本不看 Kb;台玻 12/11 11:18 Kb 還往上被當第一個空當基準、擋掉 12:41 好空點)
            new = cond and not prev; prev = cond
            if gap >= 1 and not okd:
                hi = max(h_[d0:i + 1]); lo = min(l_[d0:i + 1])
                if lo <= kb[i] <= hi and lo <= ka[i] <= hi: okd = True
            p = (c[i] / y - 1) * 100; hit = False; inwin = "09:15" <= t <= "12:45" and -7 <= p <= 7
            if sd < 0:   # 2026-12-13 02:41 使用者「訊號之後,順方向的K、量是前5根平均的N倍以上,就進場 這個測看看 可以就改」:做空進場 = 訊號後的黑 K、量 ≥ 前 5 根平均 5 倍(爆量例外 ±7%;8 天前 15 名空 99 筆 −55,067 → 94 筆 −7,048);做多測了變差(−85,745 → −122,330)不改
                av5 = sum(v[i - 5:i]) / 5 if i >= 5 else 0
                rng15 = (max(h_[i - 15:i]) - min(l_[i - 15:i])) / c[i] * 100 if i >= 15 else 99   # 2026-12-13 11:15 使用者「改」:爆量前 15 分鐘振幅 ≤ 1.5%(縮得很緊才算;資通 12/11 10:17 前面亂震 1.93% 排除)
                if sig and sig[0] < i and solid and av5 > 0 and v[i] >= IMP_VOLN * av5 and "09:15" <= t <= "12:45" and abs(c[i] / kb[i] - 1) * 100 <= IMP_SHORT_KB and rng15 <= IMP_TIGHT and -7 <= p <= 7 and not (first is not None and c[i] > first): hit = True   # 2026-12-13 09:52「都改」(02:50「爆量也不能離kb太遠」):爆量進場那根離 Kb 也 ≤ 2%
            elif sig and not (-7 <= p <= 7):   # 2026-12-13 15:01 使用者「改」:做多超過 ±7% 只認爆量紅 K(量 ≥ 前 5 根平均 IMP_LVOLN 倍、昨收 −9.5%~+7%;台玻 12/11 10:49 訊號 −9.0% → 10:57 59.4 爆量 8.2 倍進場)
                av5 = sum(v[i - 5:i]) / 5 if i >= 5 else 0
                if sig[0] < i and solid and av5 > 0 and v[i] >= IMP_LVOLN * av5 and "09:15" <= t <= "12:45" and IMP_LLOW <= p <= 7: hit = True
            elif sig:
                tk_ = tick(ka[i]); kr = round(round(ka[i] / tk_) * tk_, 2)
                if (l_[i] <= kr < c[i] or min(ka[i], kb[i]) < c[i] < max(ka[i], kb[i])) and solid and ka[i] > sig[1] and kb[i] > sig[2] and inwin: hit = True
            if sd < 0 and not hit and (not sig or sig[0] < i) and O28[i] is not None and ka[i] < ka[i - 1] and solid and h_[i] >= ka[i] and c[i] < ka[i] and c[i] < kb[i] \
                    and O[i] < O10[i] and O[i] < O28[i] and "09:15" <= t <= "12:45" and -7 <= p <= 7: hit = "N"
            if sd > 0 and not hit and (not sig or sig[0] < i) and O28[i] is not None and ka[i] > ka[i - 1] and solid and l_[i] <= ka[i] and c[i] > ka[i] and c[i] > kb[i] \
                    and O[i] > O10[i] and O[i] > O28[i] and "09:15" <= t <= "12:45" and -7 <= p <= 7: hit = "N"   # 2026-12-16 00:51 使用者「改」:做多新進場(鏡像:Ka 轉上、實心紅 K 最低碰 Ka、收 Ka/Kb 上、Oa > Ob 且 Oa > Oc),只在寬度 ≥ IMP_BRL 時用   # 2026-12-15 22:42 使用者「改」(新規:ka轉下 實心綠k碰觸ka 且在ka,kb之下 oa小於ob,oc 即可進場):做空第二種進場,不用先有訊號、不用爆量(訊號欄前面加 N,imp_day 拿掉)
            if hit: out.append((sd, t, c[i], ("N" if hit == "N" else "") + ((tb[sig[0] - d0][0] if sig[0] >= d0 else "") if sig else t))); sig = None; continue
            okg = okd or (sd > 0 and o_[d0] > y)   # 2026-12-15 17:35 使用者「先改」:開高做多不用等補位(16 天只有 12/01 有差 +20,641,證據少,先改再觀察)
            ok = t >= "09:05" and (gap < 1 or okg) and (-7 <= p <= 7 or (sd > 0 and IMP_LLOW <= p < -7))   # 2026-12-13 15:01「改」:做多訊號可到昨收 −9.5%(進場要爆量紅 K)   # 2026-12-13 12:27 使用者「改」:做空恢復 ±7%(「爆量例外」原本是講台玻 10:57 做多;跌停邊緣不空)   # 2026-12-12 23:11 使用者「超過+-7%的多空點都不算」:訊號也要在昨收 ±7% 內(台玻 12/11 10:08 −9% 的空訊號放到 12:07 才進場)
            if sd < 0 and new and (gap < 1 or okd) and -7 <= p <= 7: first = c[i] if first is None else max(first, c[i])   # 2026-12-13 00:04 使用者「多個做空點 以最高的為基準」「這樣可以」:基準價 = 之前空訊號的最高收盤(台玻 12/11 12:07 61.0 / 12:23 61.2 / 12:39 61.7 → 12:41 61.3 進場)
            if new and ok: sig = (i, ka[i], kb[i])
    return out


def imp_grade(pb, tb, t, sd, dn=False):
    """2026-12-13 12:20 使用者「改」(通知下單拖曳裡標等級):改進版做空等級(只做空;做多回 None)。
    ① Kb 剛轉:Kb 前 15 分鐘沒有已經往下走超過 0.5%;② OBV 有力:OBV 5 分鐘往下 ≥ 前 30 分鐘 OBV 區間的 40%。兩項 A、一項 B、零項 C(8 天前 15 名:兩項 38 筆 +24,883,但多來自 12/02,僅供參考)"""
    if sd > 0:   # 2026-12-13 15:07 使用者「改」:做多兩級 —— A = 進場那根量 ≥ 前 5 根平均 IMP_LVOLN 倍(沖)或走 B 路大跌止跌(dn);其他 B。回傳 (級, 爆量?, 大跌止跌?, 量倍)
        try:   # (8 天 49 筆多:量 ≥ 5 倍 5 筆全賺 +10,852、B 路 4 筆 +9,593;做空那套鏡像到做多是反的,不用)
            R = list(pb) + list(tb); v = [r[5] for r in R]; i = len(pb) + [r[0] for r in tb].index(t); av5 = sum(v[i - 5:i]) / 5 if i >= 5 else 0
            vr = v[i] / av5 if av5 else 0; f1 = vr >= IMP_LVOLN
            return ("A" if f1 or dn else "B"), f1, bool(dn), round(vr, 1)
        except Exception: return None
    try:
        R = list(pb) + list(tb); d0 = len(pb); c = [r[4] for r in R]; v = [r[5] for r in R]; i = d0 + [r[0] for r in tb].index(t)
        if i < 45: return None
        O = [0.0]
        for k in range(1, len(c)): O.append(O[-1] + (v[k] if c[k] > c[k - 1] else -v[k] if c[k] < c[k - 1] else 0))
        kb = lambda k: sum(c[k - 27:k + 1]) / 28; r30 = (max(O[i - 30:i + 1]) - min(O[i - 30:i + 1])) or 1
        f1 = -(kb(i) / kb(i - 15) - 1) * 100 <= 0.5; f2 = (O[i - 5] - O[i]) / r30 * 100 >= 40
        return ("A" if f1 and f2 else "B" if f1 or f2 else "C"), f1, f2
    except Exception: return None


IMP_LKA, IMP_SI60 = 0.04, 0.55   # 2026-12-14 22:04 做多 Ka 斜率下限 % / 做空加權 60 根漲幅上限 %(前 30 名 14 天 246 筆 +110,958 → 208 筆 +165,429)
def imp_ka_slope(pb, tb, t):
    """Ka(10)現在 vs 5 根前的漲幅 %(接前一天);算不出來 → 99(不擋)"""
    try:
        c = [r[4] for r in list(pb) + list(tb)]; j = len(pb) + [r[0] for r in tb].index(t)
        if j < 14: return 99.0
        return (sum(c[j - 9:j + 1]) / sum(c[j - 14:j - 4]) - 1) * 100
    except Exception: return 99.0
IMP_VUP = 2.5   # 2026-12-16 14:26 使用者「改 照建議 先上」:V 翻轉 —— 加權離當天低點已漲 ≥ 2.5 個百分點 → 不做新進場空(只跳過這次);23 天主導$ +357,558 → +365,527,只 12/16 觸發(−3.47% → +1.5% 後 12:07~12:38 的 6 筆新空),20 檔 +1,402,468 → +1,422,850
def imp_vup(ix, t, th=None):
    """加權到 t 為止:最新 − 當天最低 ≥ th(預設 IMP_VUP)→ True;缺資料 → False(不擋)"""
    try:
        ts, m = ix; v = [m[x] for x in ts if x <= t]
        return bool(v) and v[-1] - min(v) >= (IMP_VUP if th is None else th)
    except Exception: return False
IMP_OPN_TOL, IMP_OPN_DIP = 0.05, 0.3   # 2026-12-16 16:08 使用者「結論:上 突破開盤 改」:加權當天曾跌到開盤(09:00 第一筆)下 ≥ 0.3 個百分點、之後回到開盤上 ≥ 0.05 → 開放新進場多(和寬度 ≥ 85% 任一成立);23 天主導$ 7 檔 +365,677 → +457,853、輸天 4 → 2,20 檔 +1,423,150 → +1,609,783(12/16 +57,702、11/23 +32,497、12/08 +6,633、12/03 +744、12/09 −5,400)
def imp_opbrk(ix, t):
    """加權到 t 為止:最新 ≥ 開盤 + IMP_OPN_TOL 且 當天最低 ≤ 開盤 − IMP_OPN_DIP → True;缺資料 → False"""
    try:
        ts, m = ix; v = [m[x] for x in ts if x <= t]
        if not ts or ts[0] > "09:01": return False   # 2026-12-16 21:01 防呆:加權第一筆不是 09:00 / 09:01 → 開盤抓不準,不判
        return bool(v) and v[-1] >= v[0] + IMP_OPN_TOL and min(v) <= v[0] - IMP_OPN_DIP
    except Exception: return False
IMP_TXD, IMP_TXBNL = 0.3, 0.03   # 2026-12-16 20:50 使用者「改」:台指期強過加權 ≥ 0.3 個百分點(都對昨收;台指期昨收 = 前一天日盤最後一根)且 寬度不在當天新低(09:05 起最低 + 3 點內)→ 不做新進場空;23 天主導$ 7 檔 +457,853 → +485,156、輸天 2 → 1(12/03 −8,010 → +13,135、11/23 +6,057 → +16,185、12/14 −3,970),20 檔 +1,609,783 → +1,639,632
# 2026-12-23 16:36 使用者「台指期 大盤 程式跟元大 一樣嗎」→「改」:台指期漲跌 % 的昨天價改用「結算價」(元大 / 期交所一樣;12/22 結算 38926,程式原用日盤最後一根收 38952,差 0.07%)。
#   期交所每日結算價 = 收盤前 1 分鐘(13:44)所有成交的量加權平均;沒有逐筆(中繼逐筆 13:36 就停)→ 用 13:44 那根 (開 + 高 + 低 + 收) ÷ 4 四捨五入(12/22:38926.75 → 38927,差 1 點)。
#   False = 回到舊的「日盤最後一根收盤」
TXF_REF_SETTLE = True
def txf_settle(prev_rows):
    r = [x for x in prev_rows if x["time"][:5] == "13:44"] or prev_rows[-1:]
    x = r[-1]
    try: return float(round((float(x["open"]) + float(x["high"]) + float(x["low"]) + float(x["close"])) / 4))
    except Exception: return float(x["close"])
_TXC = {}
def imp_txf(day):
    """台指期:(前一天日盤收, {HH:MM: 收});讀不到 → None(盤中檔案會長:2027-01-01 20:24 當天檔修改時間 + 大小沒變就用上次的)"""
    try:
        _f = HERE / "kline_futures" / "TXF" / f"{day}.csv"; _st = _f.stat(); _k = (day, _st.st_mtime_ns, _st.st_size)
        if _TXC.get(day, (None,))[0] == _k: return _TXC[day][1]
    except Exception: _k = None
    r = _imp_txf0(day)
    if _k: _TXC[day] = (_k, r)
    return r
def _imp_txf0(day):
    try:
        D = HERE / "kline_futures" / "TXF"; fs = sorted(f.stem for f in D.glob("20??-??-??.csv") if f.stem < day)
        if not fs: return None
        prev = [r for r in csv.DictReader(open(D / f"{fs[-1]}.csv", encoding="utf-8")) if r["date"] == fs[-1] and "08:45" <= r["time"][:5] <= "13:45"]
        cur = {r["time"][:5]: float(r["close"]) for r in csv.DictReader(open(D / f"{day}.csv", encoding="utf-8")) if r["date"] == day}
        if not (prev and cur): return None
        return (txf_settle(prev) if TXF_REF_SETTLE else float(prev[-1]["close"]), cur)
    except Exception: return None
IMP_NS_MKT = (5, 0.2, 15, 0.3)   # 2026-12-21 12:56 使用者「改」(「沒有把大盤台指期寬度算進來嗎」):馬上空新空(等破低 / 速空 / 原空 / 速單加碼併成的不套)進場後第 5 分 加權(對昨收 %)比進場那刻漲 > 0.2 且 第 15 分 台指期比進場那刻漲 > 0.3 → 第 15 分收盤出(空下去大盤和期貨馬上一起轉強);馬上空 99 筆(16 天 + 12/21)符合的 4 筆全是輸單(11/27 元晶 6443、12/10 資通 2471、12/21 力積電 6770、台玻 1802),門檻 加權 0.17~0.2 / 台指期 0.25~0.3 結果相同;不限額 16 天 +11,399(規則本身 +4,751、連鎖 +6,648,0 誤砍)、主導 16 天 0;不綁時間的版本(任何時候都漲過門檻)誤砍 17~44 筆不採;None = 關
IMP_NS_MKT_KA = 0.0   # 2026-12-22 10:12 使用者「改」(「我一直在強調要合邏輯 這種ka向下的 做空是對的 這種平倉怎麼有合邏輯」):新空大盤轉強出 第 15 分還要 Ka(10)比 5 根前漲 > 0(個股自己轉強)才出;17 天 4 筆該出的 Ka 斜 +0.27~+0.58,華經 12/22 −0.04;0 誤砍、門檻 −0.04~+0.27 之間一樣;None = 關
IMP_NS_MKT_RS = 0.0   # 2026-12-22 10:03 使用者「改」(華經 2468 12/22 09:53 被大盤轉強出 72.6,之後跌回 72.1):新空大盤轉強出 第 15 分還要 個股從進場起漲跌 − 加權從進場起漲跌 > 0(個股自己比大盤強)才出;大盤拉、個股沒跟上(比大盤弱)= 空單還對 → 照原本出場;17 天 4 筆大盤轉強出 比大盤 +0.33~+0.88(元晶 11/27、資通 12/10、力積電 12/21、台玻 12/21,照出)、華經 12/22 −0.38(不出);0 誤砍,門檻 −0.3~+0.3 一樣;None = 關(只看大盤)
IMP_NS_MKT_EARLY = 10   # 2026-12-26 16:22 使用者「改」(檢討 A 保守版):新空大盤轉強出 不等第 15 分 —— 進場後第 10~15 分之間,第 5 分加權比進場漲 > 0.2 且 台指期從進場漲到當下 > 0.3(含個股比大盤強)一成立就出;11/27~12/24 實跑 主導 +1,500、不限額 +700(12/21 台玻 −3,055→−2,455、力積電 −1,814→−914;12/10 資通 −1,142→−1,942);第 5~10 分就出的版本誤砍 12/15 南亞 / 漢翔(主導 −14,087)不採用;None = 原本只看第 15 分
def imp_ns_mkt(day, t0, upto=None, tb=None, tq=None):
    """IMP_NS_MKT:True(要出)/ False(不用)/ None(資料不夠或還沒到第 15 分);給 tb 時再看 IMP_NS_MKT_RS(個股比大盤強才出)"""
    try:
        W = IMP_NS_MKT
        if not W: return False
        ix = imp_ix(day); tx = imp_txf(day)
        if not ix or not tx: return None
        hm_ = lambda v: "%02d:%02d" % divmod(v, 60); t5, t15 = hm_(mn(t0) + W[0]), hm_(mn(t0) + W[2])
        if tq: t15 = tq   # 2026-12-26 IMP_NS_MKT_EARLY:看到當下這根
        if upto and upto < t15: return None
        ixv = lambda t: (lambda k: ix[1][k[-1]] if k else None)([z for z in ix[0] if z <= t])
        txv = lambda t: (lambda k: (tx[1][max(k)] / tx[0] - 1) * 100 if k else None)([z for z in tx[1] if z <= t])
        a0, a5, b0, b15 = ixv(t0), ixv(t5), txv(t0), txv(t15)
        if None in (a0, a5, b0, b15): return None
        if not (a5 - a0 > W[1] and b15 - b0 > W[3]): return False
        if IMP_NS_MKT_RS is not None and tb:
            c0 = [r[4] for r in tb if r[0] <= t0]; c1 = [r[4] for r in tb if r[0] <= t15]; a15 = ixv(t15)
            if c0 and c1 and c0[-1] > 0 and a15 is not None and (c1[-1] / c0[-1] - 1) * 100 - (a15 - a0) <= IMP_NS_MKT_RS: return False
            if IMP_NS_MKT_KA is not None and len(c1) >= 15 and (sum(c1[-10:]) / sum(c1[-15:-5]) - 1) * 100 <= IMP_NS_MKT_KA: return False   # 2026-12-22 10:12 Ka 還往下 = 空方趨勢沒變 → 不出
        return True
    except Exception: return None
def imp_txstrong(tx, ix, BR, t):
    """台指期% − 加權% ≥ IMP_TXD 且 寬度不在今低 IMP_TXBNL 內 → True(不做新進場空);缺資料 → False"""
    try:
        if not tx or not ix: return False
        y, cur = tx; ks = [k for k in cur if k <= t]; ts, m = ix; kk = [k for k in ts if k <= t]
        if not ks or not kk: return False
        if (cur[max(ks)] / y - 1) * 100 - m[kk[-1]] < IMP_TXD: return False
        v = [BR[k] for k in sorted(BR) if "09:05" <= k <= t]
        return not (v and v[-1] <= min(v) + IMP_TXBNL)
    except Exception: return False
IMP_SHI = 5.0   # 2026-12-16 22:52 使用者「看總額:跌 ≥5% 多 2.4 萬,最好。改」:個股從當天最高(到訊號那根為止)已跌 ≥ 5% → 不做新進場空(空在低點);23 天主導$ 7 檔 +498,011 → +522,166,輸天 1 → 3(11/17 −3,149、11/24 −2,343、12/11 −1,035);12/16 +20,763、11/18 +16,222、11/25 +6,435、11/24 −6,979、11/17 −5,672
def imp_shi(tb, t, e, th=None):
    """個股離今高跌幅 % ≥ th(預設 IMP_SHI)→ True;缺資料 → False"""
    try:
        hh = max(r[2] for r in tb if r[0] <= t)
        return hh > 0 and (1 - e / hh) * 100 >= (IMP_SHI if th is None else th)
    except Exception: return False
IMP_RSO, IMP_RSD = 1.0, 2.5   # 2026-12-17 01:28 使用者「改」:訊號時加權跌門檻 2 → 2.5%(11/27 起 14 天主導$ 12 檔:1.0 −18,896、1.2~1.6 −24,917、1.8 −6,245、2.0 +465,252、2.2 / 2.5 +471,174、3.0 +467,067;只動 12/15 +5,922)   # 2026-12-17 00:05 使用者「改」:開盤強過加權門檻 2 → 1(11/27 起 1 / 1.5 / 2 結果一樣 +12,876;涵蓋 12/16 華經 強過 1.19 這種)   # 2026-12-16 23:42 使用者「好 改」(「大盤下跌 他卻不是下跌開出 大盤止跌 他立馬往上衝」先阻止做空):逆勢強股 —— 這檔第一根 1 分 K 收盤對昨收 % − 同時間加權 % ≥ 2,且訊號時加權對昨收 ≤ −2% → 不做空(原空、新空都擋,只跳過這筆);11/27 起 14 天主導$ 7 檔 +342,331 → +355,207、輸天 1 → 0(12/11 +4,942、12/16 +6,461、12/07 +1,473)
def imp_rso(tb, pb, ix, t):
    """逆勢強股(大跌日開盤強過加權 IMP_RSO 以上、訊號時加權 ≤ −IMP_RSD)→ True(不做空);缺資料 → False"""
    try:
        f = tb[0]; ts, m = ix; k0 = [x for x in ts if x <= f[0]]; kt = [x for x in ts if x <= t]
        if not kt or not pb or not pb[-1][4]: return False
        so = (f[4] / pb[-1][4] - 1) * 100; io = m[k0[-1]] if k0 else m[ts[0]]
        return so - io >= IMP_RSO and m[kt[-1]] <= -IMP_RSD
    except Exception: return False
IMP_END_NS = "12:00"   # 2026-12-17 19:08 使用者「先改新空 可以進場」:新空(新進場空)11:30 後照做到 12:00 前(主導$ 12 檔 14 天 +2,662、0 天變差,7 筆幾乎都 12/01 → 樣本小,觀察);原空 / 原多 / 新多照 11:30
IMP_END = "11:30"   # 2026-12-17 04:46 使用者「改」(找輸單相似處):11:30 以後不做改進版新進場(多空、新進場 / 原本都算);11/27 起 14 天主導$ 12 檔 +471,174 → +483,681、輸天 0(11:30~11:59 進場 11 筆勝率 36%、12:00 後 8 筆 37%);11:15 +10,566、11:45 +11,748、12:00 +4,900、11:00 −5,295。另測時間停損(30/60/90 分未達 0.5/1%)都變差、不採用
def imp_ix_ch(ix, t, n=60):
    """加權近 n 根(到 t 為止)漲跌 %;缺資料 → −99(不擋)"""
    try:
        ts, m = ix; k = [q for q, x in enumerate(ts) if x <= t]
        if not k: return -99.0
        return m[ts[k[-1]]] - m[ts[max(0, k[-1] - n)]]
    except Exception: return -99.0
def imp_pkb(pb, tb, t):
    """前一根 K 實體 %((收−開)/開;接前一天)"""
    try:
        R = list(pb) + list(tb); j = len(pb) + [r[0] for r in tb].index(t)
        return round((R[j - 1][4] - R[j - 1][1]) / R[j - 1][1] * 100, 3) if j >= 1 and R[j - 1][1] else None
    except Exception: return None
IMP_SOBV = 1.0   # 2026-12-15 01:24 做空 OBV 近 15 根往下力道下限
def imp_obv15(pb, tb, t):
    """做空方向 OBV 近 15 根變化 ÷ 前 30 根平均量(往下 = 正);算不出來 → 99(不擋)"""
    try:
        R = list(pb) + list(tb); i = len(pb) + [r[0] for r in tb].index(t)
        if i < 31: return 99.0
        c = [r[4] for r in R]; v = [r[5] for r in R]; O = [0.0]
        for j in range(1, i + 1): O.append(O[-1] + (v[j] if c[j] > c[j - 1] else -v[j] if c[j] < c[j - 1] else 0))
        a30 = sum(v[i - 30:i]) / 30 or 1
        return -(O[i] - O[i - 15]) / a30
    except Exception: return 99.0
IMP_SKW, IMP_SMUL = 0.2, 2   # 2026-12-14 22:43 做空 Ka/Kb 拉開門檻(百分點)/ 張數倍數
def imp_kakb_wide(pb, tb, t, n=5):
    """做空方向的 Ka−Kb 距離近 n 根擴大幾個百分點:−[(Ka/Kb−1) − (n 根前 Ka/Kb−1)] × 100;算不出來 → 99(不擋)"""
    try:
        c = [r[4] for r in list(pb) + list(tb)]; j = len(pb) + [r[0] for r in tb].index(t)
        if j < 28 + n: return 99.0
        g = lambda q: sum(c[q - 9:q + 1]) / 10 / (sum(c[q - 27:q + 1]) / 28) - 1
        return -(g(j) - g(j - n)) * 100
    except Exception: return 99.0
IMP_LPOP, IMP_LRS60 = 0.5, 0.5   # 2026-12-15 01:45 做多:近 10 根漲幅上限 % / 近 60 根強過加權下限 %(兩個都中才擋)
IMP_S30 = 2.1   # 2026-12-14 22:33 做空近 30 根跌幅上限 %
IMP_LOCK = 5   # 2026-12-15 20:23 使用者「好 改」:做多 Oc 往下看幾根
def imp_obvdn(pb, tb, t, n=None):
    """做多量能轉弱:進場那根 Oa(OBV)< Ob(OBV 10 均)且 Oa < Oc(OBV 28 均)且 Oc 比 n 根前低 → True(不做多);算不出來 → False(不擋)"""
    try:
        n = n or IMP_LOCK; R = list(pb) + list(tb); c = [r[4] for r in R]; v = [r[5] for r in R]; O = [0.0]
        for k in range(1, len(c)): O.append(O[-1] + (v[k] if c[k] > c[k - 1] else -v[k] if c[k] < c[k - 1] else 0))
        i = len(pb) + [r[0] for r in tb].index(t)
        if i < 28 + n: return False
        ob = sum(O[i - 9:i + 1]) / 10; oc = sum(O[i - 27:i + 1]) / 28; oc0 = sum(O[i - n - 27:i - n + 1]) / 28
        return O[i] < ob and O[i] < oc and oc < oc0
    except Exception: return False


def imp_sunf(pb, tb, t, st=None, ix=None):
    """2026-12-15 20:39 使用者「改」(檢討方法:不利參數兩三個同時成立才排除):做空進場那根的不利組合,中一組 → 回組名(不空),都沒中 → ""。
    A Ka 轉上 + 碰 Kb;(B Oc 往上 + 追到低點 + 加權漲:12/15 20:55 使用者「把B拿掉 南亞就可以進場」已拿掉);C Oc 往上 + 碰 Kb + 訊號那根量縮(< 前一根一半);
    D Oc 往上 + 碰 Kb + 追到低點附近;E Ob 往上(5 根)+ 訊號量縮;
    F(12/15 21:18 使用者「改這個」)Ka 變緩 + Kb 變緩 + 對昨收已跌 ≥ 4%(變緩 = 15 根前的 5 根斜率往下、現在 5 根斜率不到它的一半;長榮航 12/15 09:50)。算不出來 → ""(不擋)"""
    try:
        pb = list(pb); tb = list(tb); R = pb + tb; d0 = len(pb); T = [r[0] for r in tb]; i = d0 + T.index(t)
        if i < 40: return ""
        s = d0 + T.index(st) if st in T else i
        h = [r[2] for r in R]; l = [r[3] for r in R]; c = [r[4] for r in R]; v = [r[5] for r in R]; O = [0.0]
        for k in range(1, len(c)): O.append(O[-1] + (v[k] if c[k] > c[k - 1] else -v[k] if c[k] < c[k - 1] else 0))
        ma = lambda a, j, n: sum(a[j - n + 1:j + 1]) / n
        kaup = ma(c, i, 10) > ma(c, i - 1, 10); kb = h[i] >= ma(c, i, 28); ocup = ma(O, i, 28) > ma(O, i - 5, 28); obup = ma(O, i, 10) > ma(O, i - 5, 10)
        dh = max(h[d0:i + 1]); dl = min(l[d0:i + 1]); low = dh > dl and (c[i] - dl) / (dh - dl) <= 0.1
        vs = v[s - 1] > 0 and v[s] < 0.5 * v[s - 1]; ixu = ix is not None and imp_ix_ch(ix, t, 60) > 0
        sl = lambda n, j: (ma(c, j, n) / ma(c, j - 5, n) - 1) * 100
        slow = lambda n: sl(n, i - 15) < 0 and sl(n, i) > 0.5 * sl(n, i - 15)
        drop4 = d0 > 0 and pb[-1][4] > 0 and (c[i] / pb[-1][4] - 1) * 100 <= -4
        for nm, hit in (("Ka轉上+碰Kb", kaup and kb), ("Oc上+碰Kb+訊號量縮", ocup and kb and vs),
                        ("Oc上+碰Kb+追低", ocup and kb and low), ("Ob上+訊號量縮", obup and vs), ("Ka/Kb變緩+已跌4%", i >= 48 and slow(10) and slow(28) and drop4)):
            if hit: return nm
        return ""
    except Exception: return ""


def imp_mv(pb, tb, t, n):
    """近 n 根漲跌 %(接前一天);算不出來 → 0"""
    try:
        c = [r[4] for r in list(pb) + list(tb)]; j = len(pb) + [r[0] for r in tb].index(t)
        return (c[j] / c[j - n] - 1) * 100 if j >= n else 0.0
    except Exception: return 0.0
IMP_LTP = 4.5   # 2026-12-17 15:16 使用者「解鎖 改」:原多固定停利 4.5%(trader.IMP_LONG_TP;碰到就出,不套無量暫緩)
IMP_SSL, IMP_STP = 3.0, 4.0   # 2026-12-15 00:52 改進版做空停損 / 停利 %(trader.IMP_SHORT_SL / IMP_SHORT_TP)
IMP_AMT5, IMP_LGAP = 10_000_000, 3   # 2026-12-15 00:00 近 5 分成交金額下限(元)/ 停損離漲跌停最少檔數
def imp_amt5(tb, t):
    """進場那根(含)近 5 根成交金額(收 × 量,元);算不出來 → 很大(不擋)"""
    try:
        T = [r[0] for r in tb]; i = T.index(t)
        return sum(tb[j][4] * tb[j][5] for j in range(max(0, i - 4), i + 1))
    except Exception: return 1e18
def imp_lim_gap(pb, e, sd, sl=None):
    """2% 停損價離跌停(做多)/ 漲停(做空)幾檔;沒昨收 → 99(不擋)"""
    try:
        y = pb[-1][4]
        if not (y > 0): return 99
        v = y * (1.1 if sd < 0 else 0.9); tk = tick(v)
        L = round((math.floor(v / tk + 1e-9) if sd < 0 else math.ceil(v / tk - 1e-9)) * tk, 2)
        sl = sl if sl is not None else (0.02 if sd > 0 else IMP_SSL / 100)   # 2026-12-15 做空停損改 3%
        stop = e * (1 - sl * sd)
        return round(((stop - L) if sd > 0 else (L - stop)) / tick(L))
    except Exception: return 99
IMP_LHI = 5.0   # 2026-12-14 23:41 改進版做多上限(對昨收 %;trader.IMP_LONG_HIGH 同步)
IMP_LFL = 4.0   # 2026-12-14 17:54 做多離今低上限 %
def imp_fromlo(tb, t, e):
    """進場價離今天(到進場那根為止)最低點幾 %"""
    try:
        lo = min(r[3] for r in tb if r[0] <= t)
        return (e / lo - 1) * 100 if lo > 0 else 0.0
    except Exception: return 0.0
IMP_SACC = 1.3   # 2026-12-14 16:53 做空量加速度門檻(近 5 分平均每分量 ÷ 前 10 分平均每分量)
def imp_sacc_ok(tb, t):
    """做空量加速度:進場那根(含)近 5 根平均量 ≥ 再往前 10 根平均量 × IMP_SACC 才算真跌;今天不到 15 根 / 前 10 根沒量 → 放行"""
    try:
        T = [r[0] for r in tb]; i = T.index(t); v = [r[5] for r in tb]
        if i < 15: return True
        p = sum(v[i - 14:i - 4]) / 10
        return p <= 0 or (sum(v[i - 4:i + 1]) / 5) / p >= IMP_SACC - 1e-9
    except Exception: return True


IMP_BRS = 0.90   # 2026-12-17 15:43 使用者「改」:原空(非新進場空)寬度 ≥ 90% 不做(新空是 ≥ 85%;原空用 85% 會擋 12/01 2413 +14,176)
IMP_BRL, IMP_BRHI, IMP_BRP = 0.85, 0.93, 4.0   # 2026-12-16 02:21 使用者「改」:±3% → ±4%(2~6% 測過 4% 最好 +156,456)   # 2026-12-16 00:51 使用者「改」:寬度 ≥ 85% 新進場改做多(不做新進場空)、< 85% 做新進場空;寬度 ≥ 93% 做多要個股對昨收 ±3% 內(不追高)
IMP_EQTH = 0.6   # 2026-12-16 14:01 使用者「改」:開盤名單等權平均是漲的、09:00→09:15 再漲 < 0.6%(開高沒再往上)→ 當天 09:15 起不套寬度切換(照舊做新空、不做新多);23 天主導$ 7 檔 +292,861 → +357,558(11/13 −32,756 → +311、12/10 +1,676 → +27,530、11/24 −1,140 → +4,636,其他天不變);0.9 會誤擋 12/03


def imp_brd(tb_all, pc):
    """寬度(自算):{HH:MM: 名單上漲家數比例};名單 = 今天 1 分 K 有的代碼、對前一天最後一根收盤(和回測 brd.py 同一套)"""
    cs = [c for c in tb_all if pc.get(c, 0) > 0 and tb_all[c]]
    ts = sorted({r[0] for c in cs for r in tb_all[c]}); last = {}; ix = {c: 0 for c in cs}; out = {}
    for t in ts:
        for c in cs:
            L = tb_all[c]; i = ix[c]
            while i < len(L) and L[i][0] <= t: last[c] = L[i][4]; i += 1
            ix[c] = i
        n = [c for c in cs if c in last]
        if n: out[t] = sum(1 for c in n if last[c] > pc[c]) / len(n)
    return out


def imp_obr(b, eqoff, t, th=None):
    """2026-12-17 原空寬度擋:寬度 ≥ IMP_BRS 且不是「開高沒再往上 09:15 起」→ True(不做原空)"""
    th = IMP_BRS if th is None else th
    return b is not None and b >= th and not (eqoff and t >= "09:15")


def imp_eqoff(tb_all, pc, th=None):
    """2026-12-16 開高沒再往上:名單等權平均(對昨收)09:00 > 0 且 09:15 − 09:00 < th → True(當天 09:15 起不套寬度切換)"""
    th = IMP_EQTH if th is None else th
    cs = [c for c in tb_all if pc.get(c, 0) > 0 and tb_all[c]]
    def eq(t):
        v = [L[-1][4] / pc[c] - 1 for c in cs for L in [[r for r in tb_all[c] if r[0] <= t]] if L]
        return sum(v) / len(v) * 100 if v else None
    e0, e1 = eq("09:00"), eq("09:15")
    return e0 is not None and e1 is not None and e0 > 0 and e1 - e0 < th


def imp_day(day, cfg, upto="13:31", codes=None):
    """改進版進場點(全監控區,只用 < upto 的 K):[{code, sd, t, e}]"""
    pday = prev_day(day, cfg)
    if not pday: return []
    tb_all = read_bars(day, cfg, upto)
    if codes is None:
        try: codes = json.load(open(HERE / "engine_data" / f"codes_{day}.json", encoding="utf-8"))["codes"]
        except Exception: codes = sorted(tb_all)
    pb_all = prev_bars(pday, codes); S = []; ix = imp_ix(day)
    try: _pba = prev_bars(pday, list(tb_all)); BR = imp_brd(tb_all, {c: (_pba.get(c) or [[0] * 5])[-1][4] for c in tb_all})   # 2026-12-16 寬度
    except Exception: BR = {}
    TX = imp_txf(day)   # 2026-12-16 20:50 台指期強過加權不做新空
    try: EQOFF = imp_eqoff(tb_all, {c: (_pba.get(c) or [[0] * 5])[-1][4] for c in tb_all})   # 2026-12-16 14:01 開高沒再往上 → 09:15 起不套寬度切換
    except Exception: EQOFF = False
    brd = lambda t: (lambda ks: BR[max(ks)] if ks else None)([k for k in BR if k <= t])
    _obbs = set()   # IMP_NL_OBBR 擋過的股票
    for code in codes:
        tb = tb_all.get(code) or []; pb = pb_all.get(code) or []; sblk = lblk = False
        for sd, t, e, st in imp_sigs(pb, tb):
            if sd > 0 and code in _obbs and not imp_nl_obgo(ix, t, pb, tb): continue   # 2026-12-21 21:15 IMP_NL_OBBR 擋過的股票:加權近 15 分仍漲 > 0.45 才放行做多
            nw = str(st).startswith("N"); st = st[1:] if nw else st   # 2026-12-15 22:42 做空新進場(Ka 轉下黑 K 碰 Ka、Oa < Ob / Oc):不看量加速;其他過濾不過只跳過這次、不封這檔當天之後的空
            if t >= (IMP_END_NS if (sd < 0 and nw) else IMP_END): continue   # 2026-12-17 04:46 11:30 以後不做新進場;19:08 使用者「先改新空 可以進場」:新空延到 12:00
            _pc0 = (e / pb[-1][4] - 1) * 100 if pb and pb[-1][4] else None
            if _pc0 is not None and ((sd > 0 and _pc0 < IMP_LLOW) or (sd < 0 and _pc0 > IMP_SHORT_MAX)): continue   # 2026-12-19 09:28 使用者「改」:原多 / 新多最低 −7.5%、原空 / 新空最高 +6.5%(離漲跌停太近不做)
            if sd < 0 and imp_rso(tb, pb, ix, t): continue   # 2026-12-16 23:42 逆勢強股不做空(原空 / 新空,只跳過這筆)
            if IMP_OS_KAUP and sd < 0 and not nw and imp_ka_slope(pb, tb, t) > 0: continue   # 2026-12-19 15:28 使用者「改」:原空進場時 Ka 已往上(斜率 > 0)→ 不做這筆
            if nw:   # 2026-12-16 00:51 使用者「改」:寬度切換新進場方向
                _b = brd(t); _up = _b is not None and _b >= IMP_BRL and not (EQOFF and t >= "09:15")   # 2026-12-16 14:01 開高沒再往上:09:15 起當寬度 < 85% 看
                if sd < 0 and _up: continue   # 寬度 ≥ 85%:不做新進場空
                if sd < 0 and imp_txstrong(TX, ix, BR, t): continue   # 2026-12-16 20:50 台指期強過加權 ≥ 0.3、寬度不在今低 → 不做新進場空
                if sd < 0 and imp_vup(ix, t): continue
                if sd < 0 and imp_shi(tb, t, e): continue   # 2026-12-16 22:52 個股離今高跌 ≥ 5% 不做新進場空
                if sd < 0 and imp_opbrk(ix, t): continue   # 2026-12-16 21:01 使用者「改」:突破開盤(已開放新多)後不做新進場空(23 天主導$ +485,156 → +498,011)   # 2026-12-16 14:26 V 翻轉:加權離今低 ≥ 2.5 不做新進場空
                if sd > 0 and not _up and t >= "09:15" and imp_opbrk(ix, t):   # 2026-12-16 16:08 突破開盤:寬度沒到 85% 也開放新進場多(不套 ±4%)
                    _d = imp_nl_dly(pb, tb, t, e)   # 2026-12-19 20:54 使用者「改」:新多 今高 ≥15 分前 + Kb 往下 → 等 1 根,Kb 與 Oc 都往下不做
                    if _d and not imp_nl_txw(TX, ix, pb, tb, _d[0]) and not imp_nl_obk(ix, pb, tb, _d[0]):
                        if imp_nl_obself(tb, pb, _d[0]): pass   # 2026-12-25 00:24 使用者「改」:大盤翻上、個股自己沒跟(在自己開盤下 + Ka 沒往上 + 沒量)→ 這筆不做
                        elif imp_nl_obbr(BR, pb, tb, _d[0], ix): _obbs.add(code)   # 2026-12-21 21:15 寬度暴衝追高 → 不做,這檔之後做多要大盤還在推才放行
                        else: S.append(dict(code=code, sd=sd, t=_d[0], e=_d[1], sig=st, nw=True, mul=1, br=round(_b or 0, 3), ob=True, **({"dly": t} if _d[0] != t else {})))
                    continue
                if sd > 0:   # 新進場多只在寬度 ≥ 85%(不套做多其他過濾);≥ 93% 個股對昨收要 ±3% 內
                    _pc = (e / pb[-1][4] - 1) * 100 if pb and pb[-1][4] else 99
                    if _up and (_b < IMP_BRHI or abs(_pc) <= IMP_BRP):
                        _d = imp_nl_dly(pb, tb, t, e)   # 2026-12-19 20:54 使用者「改」:新多 今高 ≥15 分前 + Kb 往下 → 等 1 根,Kb 與 Oc 都往下不做
                        if _d and not imp_nl_txw(TX, ix, pb, tb, _d[0]): S.append(dict(code=code, sd=sd, t=_d[0], e=_d[1], sig=st, nw=True, mul=1, br=round(_b, 3), **({"dly": t} if _d[0] != t else {})))
                    continue
            if sd > 0 and t > IMP_LONG_END: continue   # 2026-12-13 19:15 使用者「改」(贏單邊際):做多只在 11:17 前
            if sd < 0 and not (0 < imp_ska(pb, tb, t, e) <= IMP_SKA): continue   # 2026-12-13 19:15 同上:做空收盤要在 Ka 下方、離 Ka 不超過 1.7%(贏單範圍 0.02~1.68%;實際排掉的是收盤還在 Ka 上方的空:2409 12/11 11:29、2408 12/09 11:35)
            if sd < 0 and (sblk or (not nw and not imp_sacc_ok(tb, t))): sblk = sblk or not nw; continue   # 2026-12-14 16:53 使用者「改」(無量下跌到真跌要抓到參數變化):做空進場那根近 5 分平均量 < 前 10 分平均量 × 1.3 = 無量下跌 → 這次放棄,這檔今天之後的空也不發(14 天 +45,600 → +74,610,9 天好 4 天差)
            if sd > 0 and not imp_long_ok(ix, pb, t, e, tb)[0]: continue   # 2026-12-13 14:39 使用者「照結論」:做多要加權近 60 分漲 > 0.2% 且個股強過加權 ≥ 1%
            if sd > 0 and (lblk or imp_fromlo(tb, t, e) >= IMP_LFL): lblk = True; continue   # 2026-12-14 17:54 使用者「改」:做多進場價離今天最低點 ≥ 4% = 追高 → 這次放棄,這檔今天之後的多也不發(14 天 77 筆多單:≥ 4% 26 筆 81% 輸 −36,957;門檻 3.5~5% 都大虧;回測 14 天 +75,008 → +111,965)
            if sd > 0 and pb and pb[-1][4] > 0 and (e / pb[-1][4] - 1) * 100 >= IMP_LHI: continue   # 2026-12-14 23:41 使用者「解鎖改 我們現在只有針對改進版」:改進版做多上限昨收 +7% → +5%(14 天 15 筆 4 贏 −20,339;前 30 名回測 +230,271 → +250,610,前後兩段都變好)
            if sd > 0 and imp_ka_slope(pb, tb, t) <= IMP_LKA: lblk = True; continue   # 2026-12-14 22:04 使用者「改12」① 做多 Ka 5 分鐘斜率 ≤ 0.04%(Ka 走平)不進,這檔今天之後的多也不發(前 20 名 14 天 62 筆多單:10 筆 80% 輸 −16,276;門檻 0~0.08% 都虧)
            if sd > 0 and imp_mv(pb, tb, t, 10) > IMP_LPOP and imp_mv(pb, tb, t, 60) - imp_ix_ch(ix, t, 60) < IMP_LRS60: lblk = True; continue   # 2026-12-15 01:45 使用者「改」:做多近 10 根已漲 > 0.5% 但近 60 根強過加權 < 0.5% = 短線彈、整段沒比大盤強 → 不進,這檔今天之後的多也不發(14 天 57 筆多單:擋 12 筆 10 輸 −9,301;門檻 0.4~0.8% × 0~1% 都虧)
            if sd > 0 and imp_obvdn(pb, tb, t): continue   # 2026-12-15 20:23 使用者「好 改」:做多進場那根 Oa < Ob、Oa < Oc、Oc 比 5 根前低(量能轉弱)→ 這次不進(華邦電 12/15 09:17;16 天 53 筆多只擋這筆、0 誤擋,+1,808;不封這檔之後的多)
            if sd < 0 and imp_ix_ch(ix, t) >= IMP_SI60: sblk = sblk or not nw; continue   # 2026-12-14 22:04 同上 ② 做空時加權近 60 根漲 ≥ 0.55% 不空,這檔今天之後的空也不發(93 筆空單:16 筆 81% 輸 −21,175)
            if sd < 0 and imp_mv(pb, tb, t, 30) <= -IMP_S30: sblk = sblk or not nw; continue   # 2026-12-14 22:33 使用者「改」:做空時近 30 根已跌 ≥ 2.1% = 追空 → 不空,這檔今天之後的空也不發(前 30 名 14 天 8 筆 88% 輸 −11,560;門檻 1.5~3% 都正;+165,429 → +176,989,4 天好 0 天差)
            if sd < 0 and imp_obv15(pb, tb, t) < IMP_SOBV: sblk = sblk or not nw; continue   # 2026-12-15 01:24 使用者「改」(贏單邊界):做空時 OBV 近 15 根往下力道 < 1(÷ 前 30 根平均量)= 賣量不夠 → 不空,這檔今天之後的空也不發(14 天 104 筆空單:擋 4 筆全輸 −8,468、4 天;門檻 0.5~1.14 都只擋輸單)
            if sd < 0 and (sblk or imp_sunf(pb, tb, t, st, ix)): sblk = sblk or not nw; continue   # 2026-12-15 20:39 使用者「改」:做空不利參數兩三個同時成立(imp_sunf 五組)→ 不空,這檔今天之後的空也不發(16 天 151 筆空:擋 6 筆輸單 −11,766、0 誤擋;不封的話南亞 11/30 會在 10:44 補進輸 8,046)
            smul = IMP_SMUL if (sd < 0 and imp_kakb_wide(pb, tb, t) >= IMP_SKW) else 1   # 2026-12-15 01:06 使用者「全部做 ka下拉開乘以2 改」:做空不再只做 Ka 拉開的(出場改抱到 13:20 後沒拉開的也賺),Ka 往下拉開(近 5 根擴大 ≥ 0.2 個百分點)的張數 ×2、其他 1 倍(14 天做空 24 筆 +142,676 → 104 筆 +259,893)
            if imp_amt5(tb, t) < IMP_AMT5 or imp_lim_gap(pb, e, sd) < IMP_LGAP:   # 2026-12-15 00:00 使用者「解鎖改」:近 5 分成交金額 < 1,000 萬不進(14 天擋 9 筆 8 輸 −3,883);停損價(2%)離跌停(做空:漲停)< 3 檔不進(防鎖死出不來;14 天擋 2 筆 +4,667,當保險)
                if sd > 0: lblk = True
                else: sblk = True   # 成交金額不夠 / 離漲停太近:新進場也封(回測版本照這樣)
                continue
            if sd < 0 and not nw and imp_obr(brd(t), EQOFF, t): sblk = True; continue   # 2026-12-17 15:43 使用者「改」:原空寬度 ≥ 90% 不做(開高沒再往上 09:15 起照關),這檔今天之後的空也不發;14 天 0 變化、12/17 +5,491(3 筆寬度 97%)
            dn = sd > 0 and imp_dn(ix, pb, t, e, tb)   # 2026-12-13 18:48 找漏洞 7:大跌止跌獨立判(A 先過也照標)
            g = imp_grade(pb, tb, t, sd, dn)
            pkb = imp_pkb(pb, tb, t) if sd > 0 else None   # 2026-12-14 22:53 使用者「好」:做多前一根 K 實體 %(黑 K ≤ −0.45% 的先記錄觀察,之後再決定要不要加倍)
            _bu = sd > 0 and not nw and imp_ol_brup(BR, t)   # 2026-12-26 使用者「改」:原多 寬度 5 分內急拉 ≥ IMP_OL_BRUP 點 → 開新倉不做(加碼照常,_imp_pick 判)
            if g and sd > 0: S.append(dict(code=code, sd=sd, t=t, e=e, sig=st, grade=g[0], gsurge=g[1], gdn=g[2], gvr=g[3], pkb=pkb, **({"brup": True} if _bu else {}))); continue
            if IMP_NS_DLY and sd < 0 and nw:   # 2026-12-19 19:14 使用者「改」(方向對只是太早):新空離今高 ≥4% 且寬度近 15 分從最高掉 ≥10 點 → 先不空,60 分內收破訊號那根最低才在那根收盤空(過 12:00 / 等不到就不做)
                _T = [r[0] for r in tb]; _q = _T.index(t); _hh = max(r[2] for r in tb[:_q + 1])
                _bv = [BR[k] for k in sorted(BR) if mn(k) >= mn(t) - IMP_NS_DLY[1] and k <= t]
                if _hh > 0 and (1 - e / _hh) * 100 >= IMP_NS_DLY[0] and _bv and (max(_bv) - _bv[-1]) * 100 >= IMP_NS_DLY[2]:
                    _lw = tb[_q][3]; _hit = None
                    for _r in tb[_q + 1:]:
                        if _r[0] >= IMP_END_NS or mn(_r[0]) - mn(t) > IMP_NS_DLY[3]: break
                        if _r[4] < _lw: _hit = _r; break
                    if _hit is None: continue
                    S.append(dict(code=code, sd=sd, t=_hit[0], e=_hit[4], sig=st, mul=smul, pkb=pkb, nw=nw, dly=t, **({"grade": g[0], "gkb": g[1], "gobv": g[2]} if g else {}))); continue
            S.append(dict(code=code, sd=sd, t=t, e=e, sig=st, mul=smul if sd < 0 else 1, pkb=pkb, nw=nw, **({"brup": True} if (sd > 0 and _bu) else {}), **({"grade": g[0], "gkb": g[1], "gobv": g[2]} if g else {}), **({"ggx": True} if sd < 0 and not nw and imp_gg_red(tb, BR, t) else {})))   # 2026-12-14 22:43 做空 ×2
    return S


IMP_NS_LOW = (-2.0, -0.6)   # 2026-12-21 23:15 使用者「這個 測 可以就 改」(究極檢討 進場好壞 ①):馬上空新空(等破低 / 速空 / 原空 / 加碼不套)開新倉時 個股對昨收已跌 < -2.0%,但進場那根收盤比 10 根前只跌 > -0.6%(早就跌過、近 10 根跌不動 = 空在低點)→ 不做,這檔當天不再開新的做空倉(速空不套;已抱著的部位加碼不受影響);17 天馬上空 99 筆擋 7 筆全輸 −12,054(5 天)、0 誤砍;門檻 對昨收 −1.9 ~ −3.6、前 10 根 −0.44 ~ −0.63 結果一樣;不限額 17 天 +1,118,283 → +1,137,775(+19,492,群創 12/16 改做速多 +3,705)、主導 +890,242 → +899,787(+9,545:規則本身 +6,618、連鎖 +2,927);None = 關
def imp_ns_low(tb, pb, t, e):
    """IMP_NS_LOW:對昨收 < IMP_NS_LOW[0]% 且 t 那根收盤比 10 根前 > IMP_NS_LOW[1]% → True(空在低點,這檔當天不再開新的做空倉)"""
    try:
        if IMP_NS_LOW is None or not pb or not tb or not pb[-1][4]: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        cl = [r[4] for r in pb] + [r[4] for r in tb]; j = len(pb) + T.index(t)
        return j >= 10 and cl[j - 10] > 0 and (e / pb[-1][4] - 1) * 100 < IMP_NS_LOW[0] and (cl[j] / cl[j - 10] - 1) * 100 > IMP_NS_LOW[1]
    except Exception: return False

IMP_NS_STRONG = (3.0, 0.0)   # 2026-12-22 14:58 使用者「改」(「強者恆強 弱者恆弱」「不要出現那個股票明明在上漲忽然出現一個下跌的指標然後一頭就塞進去做空」;12/22 兆赫 佳能 全球傳動):馬上空新空(等破低 / 速空 / 原空 / 加碼不套)開新倉那根 個股對昨收 − 加權對昨收 > [0]%(比大盤強很多)且 收盤在今天 VWAP 上 > [1]%(還站在均價上)→ 這筆不做(只擋這一筆,不封鎖當天:盤勢變了下一個訊號照判);18 天不限額 新空馬上空 112 筆:擋 4 = 3 輸(12/22 兆赫 −3.0 佳能 −2.8 全球傳動 −0.6)+ 1 贏(12/07 零壹 +0.3);⚠ 輸單集中 12/22 一天;None = 關
# 2026-12-23 18:45 使用者「先驗證這個 正確 再改」(強者恆強,補 IMP_NS_STRONG 比加權強 1~3% 那段):馬上空新空(等破低 / 速空 / 原空 / 加碼不套)開新倉那根
#   離今低 > [0]%(還在高檔)且 近 15 分 個股漲跌 − 加權漲跌 > [1](沒有比大盤弱 = 沒轉弱)且 比加權今 > [2]%(今天比大盤強)→ 這筆不做(不封鎖當天)
#   結算價版 19 天:不限額 +14,348(擋 5 筆全是輸單:11/27 6443、12/09 定穎、12/14 3704、12/22 台塑化、12/23 定穎;0 誤砍、加碼份沒動到)
#   主導 963,572 → 976,962(+13,390:規則本身 +9,417、名額連鎖 +3,973);[3]=True 當天不再開空。None = 關
IMP_NS_HIGH = (2.5, -0.9, 1.0)
def imp_ns_high(ix, tb, t, pb=None):
    try:
        if IMP_NS_HIGH is None or not ix or not tb: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t)
        if q < 15: return False
        c = tb[q][4]; dl = min(r[3] for r in tb[:q + 1])
        mnf = lambda x: int(x[:2]) * 60 + int(x[3:5]); t15 = '%02d:%02d' % divmod(mnf(t) - 15, 60)
        ks = [k for k in ix[0] if k <= t]; k15 = [k for k in ix[0] if k <= t15]
        if not ks or not k15 or not dl: return False
        iv = ix[1][ks[-1]]; i15 = ix[1][k15[-1]]
        cl15 = tb[q - 15][4]
        if len(IMP_NS_HIGH) > 2 and IMP_NS_HIGH[2] is not None:
            if not pb or not pb[-1][4] or (c / pb[-1][4] - 1) * 100 - iv <= IMP_NS_HIGH[2]: return False
        return (c / dl - 1) * 100 > IMP_NS_HIGH[0] and (c / cl15 - 1) * 100 - (iv - i15) > IMP_NS_HIGH[1]
    except Exception: return False
def imp_ns_strong(ix, tb, pb, t):
    """IMP_NS_STRONG:t 那根 比加權今 > IMP_NS_STRONG[0] 且 離 VWAP > IMP_NS_STRONG[1] → True(強勢股,這筆不空);VWAP = 今天到 t 的 Σ收盤×量 ÷ Σ量(和研究資料庫 featdb3 同算法)"""
    try:
        if IMP_NS_STRONG is None or not ix or not pb or not tb or not pb[-1][4]: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t); c = tb[q][4]; vv = sum(r[5] for r in tb[:q + 1]); vw = sum(r[4] * r[5] for r in tb[:q + 1]) / vv if vv else c
        ks = [k for k in ix[0] if k <= t]
        if not ks or not c or not vw: return False
        return (c / pb[-1][4] - 1) * 100 - ix[1][ks[-1]] > IMP_NS_STRONG[0] and (c / vw - 1) * 100 > IMP_NS_STRONG[1]
    except Exception: return False

IMP_NS_DLB = (0.1, -3.5)   # 2026-12-21 23:40 使用者「改 只要0誤砍 邏輯合理」(究極檢討 進場好壞 ④):等破低新空開新倉時 加權(對昨收)> +0.1% 且 跌破那根 (OBV − Oc) ÷ 前 30 根均量 > −3.5(大盤往上、跌破沒帶量 = 假跌破)→ 不做,這檔當天不再開新的做空倉(和 IMP_NS_LOW 共用;速空不套、加碼不受影響);17 天等破低 14 筆擋 5 筆全輸 −5,013(3 天)、0 誤砍;門檻 加權 +0.05~+0.15、OBV −2.6~−3.75 一樣;不限額 +1,137,775 → +1,142,788(+5,013)、主導 +899,787 → +914,080(+14,293:規則本身 +4,759、連鎖 +9,534);None = 關
def imp_ns_dlb(ix, tb, pb, t):
    """IMP_NS_DLB:t 那刻 加權 > IMP_NS_DLB[0] 且 (OBV − Oc) ÷ 前 30 根均量 > IMP_NS_DLB[1] → True(假跌破,這檔當天不再開新的做空倉)"""
    try:
        if IMP_NS_DLB is None or not ix or not pb or not tb: return False
        ks = [k for k in ix[0] if k <= t]
        if not ks or ix[1][ks[-1]] <= IMP_NS_DLB[0]: return False
        T = [r[0] for r in tb]
        if t not in T or len(pb) < 30: return False
        R = pb + tb; j = len(pb) + T.index(t); cl = [r[4] for r in R]; v = [r[5] for r in R]
        O = [0.0]
        for k in range(1, len(R)): O.append(O[-1] + (v[k] if cl[k] > cl[k - 1] else -v[k] if cl[k] < cl[k - 1] else 0))
        a30 = sum(v[j - 30:j]) / 30 or 1
        return (O[j] - sum(O[j - 27:j + 1]) / 28) / a30 > IMP_NS_DLB[1]
    except Exception: return False

IMP_OL_WEAK = (1.3, 0.62)   # 2026-12-22 00:01 使用者「改」(究極檢討 進場好壞 ⑧;0 誤砍 + 邏輯合理):原多(新多 / 速多 / 加碼不套)開新倉時 前 30 根(含昨天 K)收盤漲 < 1.3% 且 個股近 15 分漲跌 − 加權近 15 分漲跌 < 0.62%(沒有自己的力道、只跟大盤漂)→ 不做,這檔當天不再開新的原多倉;17 天原多 20 筆擋 3 筆全輸 −4,340(12/08 緯創、12/11 康霈、12/21 華經,3 天)、0 誤砍;前 30 根 1.0~1.65 一樣,比大盤只能在 0.59~0.66(康霈 0.57 輸 / 群創 12/21 0.70 贏)→ 取中間 0.62;不限額 +1,147,128 → +1,151,468(+4,340)、主導 +914,080 → +915,247(+1,167,無連鎖);None = 關
def imp_ol_weak(ix, pb, tb, t):
    """IMP_OL_WEAK:前 30 根漲 < [0]% 且 個股近 15 分 − 加權近 15 分 < [1]% → True(原多沒力道,這檔當天不再開新的原多倉)"""
    try:
        if IMP_OL_WEAK is None or not ix or not pb or not tb: return False
        T = [r[0] for r in tb]
        if t not in T or len(pb) < 30: return False
        R = pb + tb; j = len(pb) + T.index(t); cl = [r[4] for r in R]
        m = int(t[:2]) * 60 + int(t[3:5]) - 15; t15 = "%02d:%02d" % divmod(m, 60)
        k1 = [x for x in ix[0] if x <= t]; k0 = [x for x in ix[0] if x <= t15]
        if not k1 or not k0 or cl[j - 30] <= 0 or cl[j - 15] <= 0: return False
        rs = (cl[j] / cl[j - 15] - 1) * 100 - (ix[1][k1[-1]] - ix[1][k0[-1]])
        return (cl[j] / cl[j - 30] - 1) * 100 < IMP_OL_WEAK[0] and rs < IMP_OL_WEAK[1]
    except Exception: return False

IMP_L_P30 = -1.2   # 2026-12-21 16:30 使用者「改1.2」(「只要做多第一次出現超過的 再出現做多訊息就不再理會 只能理會做反向的訊號」「尤其是 開高走低不做多」):做多訊號(原多 / 新多;速多不套)出現時 今天開盤 > 昨收(開高)且 前 30 根(含昨天 K)收盤跌 ≥ 1.2% → 這筆不做,這檔當天之後不再開新的做多倉(速多也不開),只理做空;16:45 使用者「改」:已經抱著速多時來的新多照常當加碼(11/23 世紀 5314 / 台塑化 6505 加碼被擋 −5,140 才加這個例外);17 天只擋 12/21 盟立 2464 突破開盤路新多(−1.74%、開高 +0.76% 衝到 +5.8% 後急殺,停損 −6,426),不限額 +6,426、主導 0、0 誤砍;最近的贏單 11/30 華經 寬度路 −1.07%;速多不套(12/07 宏致 −4.45% 開低、12/14 資拓宏宇 −1.37% 都是抓急跌反彈的贏單);只 1 筆樣本(保險型)
def imp_l_p30x(tb, pb, t):
    """IMP_L_P30:今天開高(開盤 > 昨收)且 t 那根收盤比 30 根前跌 ≥ |IMP_L_P30|% → True(這檔當天不再開新的做多倉)"""
    try:
        if IMP_L_P30 is None or not pb or not tb or not (tb[0][1] > pb[-1][4]): return False
        T = [r[0] for r in tb]
        if t not in T: return False
        cl = [r[4] for r in pb] + [r[4] for r in tb]; j = len(pb) + T.index(t)
        return j >= 30 and cl[j - 30] > 0 and (cl[j] / cl[j - 30] - 1) * 100 <= IMP_L_P30
    except Exception: return False



def imp_note(day, rec):
    """2026-12-12 17:06 使用者「改」:改進版每則推出去的通知記進 engine_data/imp_log/<日>_notes.jsonl(收盤後 imp_review 和拖曳下單比)"""
    try:
        d = HERE / "engine_data" / "imp_log"; d.mkdir(parents=True, exist_ok=True)
        with open(d / f"{day}_notes.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception: pass


def _jl(path):
    """一行一筆 JSON;壞掉 / 還在寫的那一行跳過,不擋整份(2026-12-27 14:21 使用者「檢查看看」:原本一行壞掉整份回空 → 時時監控版 ×2 / 後到加碼整天讀不到)"""
    out = []
    try:
        for x in open(path, encoding="utf-8"):
            if not x.strip(): continue
            try: out.append(json.loads(x))
            except Exception: continue
    except Exception: return []
    return out


IMP_SNOV = (1.0, 15, 4.0)   # 2026-12-14 13:10 使用者「好 解鎖 改」:改進版除 13:20 總平、鐵律 ②(改進版本來就不套)外,出場遇台指期無量(近 15 分量 < 前 10 日同時段平均 × 1,= trader.slvol 1:15:4)一律先不出,2% 硬停延到 4%(前 8 天 +54,803 → +80,415,最差 −3,540 → −7,904;12/14 定穎 3715 被誤殺)
_TXV = {}
def tx_vol_ok(day, hm, ratio=IMP_SNOV[0], win=IMP_SNOV[1]):
    """台指期近 win 分 1 分 K 量合計(不含 t−win、含 t)≥ 前 10 個交易日同時段平均 × ratio(trader.sl_vol_ok 同一套);缺資料 → True"""
    try:
        D = HERE / "kline_futures" / "TXF"
        def rd(d):
            if d not in _TXV:
                m = {}
                try:
                    with open(D / f"{d}.csv", encoding="utf-8") as fh:
                        for r in csv.DictReader(fh):
                            if r.get("date") == d and r.get("volume") not in (None, ""): m[r["time"][:5]] = float(r["volume"])
                except Exception: pass
                if d != datetime.date.today().isoformat(): _TXV[d] = m
                else: return m
            return _TXV[d]
        mi = lambda t: int(t[:2]) * 60 + int(t[3:5]); t1 = mi(hm); t0 = t1 - win
        T = rd(day)
        if not T: return True
        P = [m for m in (rd(f.stem) for f in sorted(D.glob("????-??-??.csv")) if f.stem < day) if m][-10:]
        if not P: return True
        sw = lambda m: sum(v for t, v in m.items() if t0 < mi(t) <= t1)
        avg = sum(sw(m) for m in P) / len(P)
        return avg <= 0 or sw(T) >= avg * ratio - 1e-9
    except Exception: return True

IMP_BE_S = 4.0   # 2026-12-19 12:16 使用者「要保本 改」:做空曾賺到 4% 後,停損移到成本(保本);22 天 16 天 −1,000、前 6 天 −3,001(換「賺過 4% 不會變虧」)
IMP_STP_S = 6.0   # 2026-12-19 12:13 使用者「照建議」:改進版做空(原空 / 新空 / 速空)停利 4% → 6%(新多 imp_sim_fix 停利仍 IMP_STP 4%);22 天 16 天 +36,117、前 6 天 +5,103


def imp_lim_tp(y, d):
    """2026-12-19 12:13 使用者「做空跌停 做多漲停 只要讓1檔就好」:停利價最遠只到 跌停 + 1 檔(做空)/ 漲停 − 1 檔(做多);沒昨收回 None"""
    if not y or y <= 0: return None
    if d < 0:
        v = y * 0.9; x = round(math.ceil(v / tick(v) - 1e-9) * tick(v), 2); return round(x + tick(x), 2)
    v = y * 1.1; x = round(math.floor(v / tick(v) + 1e-9) * tick(v), 2); return round(x - tick(x - 1e-9), 2)


IMP_FINAL_SL = 8.5   # 2026-12-19 09:36 使用者「停損點最遠到 改設+-8.5%好了」(09:32 原 ±9%)(同 trader.IMP_FINAL_SL):做多跌到昨收 −9%、做空漲到 +9% 一律出場


def imp_final_px(y, d):
    """最終停損價:做多昨收 −9% 往上取到升降單位、做空昨收 +9% 往下取;沒昨收回 None"""
    if not y or y <= 0: return None
    v = y * (1 - IMP_FINAL_SL / 100 * d)
    return round((math.ceil(v / tick(v) - 1e-9) if d > 0 else math.floor(v / tick(v) + 1e-9)) * tick(v), 2)


_PCC = {}
def _prev_close(day, code):
    """昨收(回測出場算最終停損用;每天快取)"""
    D = _PCC.setdefault(day, {})
    if code not in D:
        try:
            if "_pd" not in D: D["_pd"] = prev_day(day, {})
            pb = prev_bars(D["_pd"], [code]).get(code) or []; D[code] = pb[-1][4] if pb else None
        except Exception: D[code] = None
    return D[code]


IMP_BT_SLOTS = 12   # 2026-12-20 回測 / 虛擬同時檔數(實盤 12 檔);研究驗證用「有訊號就做」時設很大(使用者 19:18「檢討 驗證 不用管資金額度 有訊號的都做 這樣才能有更多的樣板」:IMP_BT_AMT = 0、IMP_BT_SLOTS = 999、IMP_FAST_CAP = 999)
IMP_BT_PX = True   # 2026-12-20 19:49 使用者「改」:回測進場 / 加碼也照實盤 trader.force_block 範圍(現價在改進版範圍內、指定價 = 現價 ± 追價 2 檔要在範圍 ± 0.5% 內),不然實盤會擋、回測卻有做(12/17 定穎 3715 +7.52%、11/26 緯創 3231 +5.59%);False = 只看進場價
IMP_BT_AMT = 5000000   # 2026-12-20 19:13 使用者「改」(「資金運用 一進一出都要算 當沖就是當日買 當日賣」「買賣合計不超過500萬 買250賣也是250」):回測 / 虛擬額度照實盤 trader 鐵律 ⑤ —— 今天買賣成交合計 + 還沒平倉的張數 × 漲停價預留 + 新單 (進場價 + 漲停價) × 張數 ≤ 500 萬,不夠減張數、不夠 1 張不進(加碼 / 回本加碼也一樣);原本是「同時持有 ≤ 500 萬」;22 天 16 天 +960,683 → +838,148、前 6 天 +244,557 → +203,006;0 = 舊算法
IMP_NL_PBA, IMP_PBA_END = 0.8, "13:10"   # 2026-12-20 13:32 使用者「改」(「新多的贏單很多是先漲一段、回測成本附近 剛回到成本附近要不要考慮加碼」「輸單我們有提前平倉出場的機制啊」):新多(突破開盤路、寬度路都套;速多 / 原多不套)曾漲到進場價 +0.8% 以後,價格回到進場價 → 用進場價加碼同張數,併成同一筆、出場照原單規則;不另佔名額、500 萬照算、每筆最多加碼一次(和速單加碼合計)、停進後 / 13:10(trader 最後進場)後不加;22 天 16 天 +76,486(8 天好 0 天壞)、前 6 天 +45,677,0.8~2% 都正;回到成本那一刻分不出哪些會再跌(40 次 32 次再漲);None = 關
IMP_PBA_OBV = 3.0   # 2026-12-20 17:40 使用者「改」(「找出新多進場 一樣走突破開盤路 一樣回本加碼 贏錢的單子 來比較」「很多同樣方式的贏單 就會告訴我們 輸單為什麼輸」):突破開盤路新多(寬度路不套)回本加碼那一刻,(OBV − Oc) ÷ 進場前 30 根均量 ≥ 3 → 量價背離(大量買進卻跌回成本 = 買盤被吃掉)→ 不加碼、原單在進場價出(「量價背離回本出」);突破開盤路回本加碼 26 筆:20 贏單最高 1.67,輸單 合勤控 12/16 8.86、緯創 12/08 6.61、富喬 12/08 4.63,門檻 2 / 3 / 4 結果相同;22 天 16 天 +10,490(只動這 3 筆、0 誤砍,規則本身,無名額連鎖)、前 6 天 0;只不加碼 +5,698;寬度路也套 −7,780 不採;None = 關
IMP_PBA_OBV_X = False   # 2026-12-21 15:49 使用者「改」(「原本是有加碼 看情況不對換成出場」→ 三種做法比較後選「只不加碼」):量價背離時只取消回本加碼、原單照原本規則出場(不再回本出);17 天 不限額 +698、主導 −999(12/08),量價背離分不出加碼好壞(加碼份 3 輸 −9,491 / 2 贏 +8,776),只不加碼最不傷贏單(環科 12/08 原單照抱 +6,506、華邦電 12/21 +2,270);True = 舊做法(不加碼 + 原單回本出)
def imp_pba_obv(tb, pb, t0, ta):
    """回本加碼那根的 (OBV − Oc) ÷ 原單進場前 30 根均量;資料不夠回 None"""
    try:
        R = (pb or []) + tb; n0 = len(pb or []); T = [z[0] for z in tb]; i = T.index(t0); j = n0 + T.index(ta)
        if j < 40: return None
        cl = [z[4] for z in R]; v = [z[5] for z in R]; O = [0.0]
        for k in range(1, j + 1): O.append(O[-1] + (v[k] if cl[k] > cl[k - 1] else -v[k] if cl[k] < cl[k - 1] else 0))
        a30 = sum(v[max(0, n0 + i - 30):n0 + i]) / 30 or 1
        return (O[j] - sum(O[j - 27:j + 1]) / 28) / a30
    except Exception: return None
IMP_GG_ADD = True   # 2026-12-20 15:21 使用者「改」(「訊號重疊加碼機制 原空沒有吃到嗎」):新空(非速單)還抱著、同檔原空訊號來了 → 加碼一次(原本一般 + 一般不加、同檔同方向第二則直接跳過);加碼單出場照新空(同一筆、xt / xp 跟新空),不另佔名額、500 萬照算、每筆最多加碼一次(和速單 / 回本加碼合計);只做空(原多 → 新多 16 天多 +2,592 但壞天 2 → 4 不做);22 天 16 天 +15,256(7 好 2 壞)、前 6 天 +902;改原空規則均價出場 +16,257 / −3,600 不採;None = 關
# 2026-12-24 17:28 使用者「改」(虛擬A 輸單按進場找分界:原空加碼新空):加碼那根黑 K 實體 ≤ −0.45% 且 寬度近 30 分已跌 ≥ 10 點(個股剛殺長黑、大盤寬度早崩 = 加碼空在低點)→ 不加碼
#   20 天研究版只擋 3 筆加碼輸單 12/09 盟立 10:56(−2,500)、12/15 群創 09:58(−300)、12/24 定穎 10:18(−9,335 含缺口失真),0 誤砍,不限額 +12,698、主導 +10,015;
#   黑 K 0.42~0.51(0.41 擋 12/09 友達 +1,050、0.52 放 12/15 群創)、寬度 8~16(6.8 擋 12/15 華邦電 +200)結果一樣。None = 關
IMP_GG_RED = (0.45, 10.0)
def imp_gg_red(tb, BR, t):
    """原空訊號那根:黑 K 實體 ≤ −W[0]% 且 寬度近 30 分跌 ≥ W[1] 點 → True(這則原空不拿來加碼新空)"""
    try:
        W = IMP_GG_RED
        if not W or not BR: return False
        r = [q for q in tb if q[0] == t]
        if not r or not r[0][1]: return False
        if (r[0][4] / r[0][1] - 1) * 100 > -W[0]: return False
        ks = [k for k in BR if k <= t]; ks0 = [k for k in BR if k <= "%02d:%02d" % divmod(mn(t) - 30, 60)]
        return bool(ks and ks0 and (BR[max(ks)] - BR[max(ks0)]) * 100 <= -W[1])
    except Exception: return False
IMP_NL_OBW = (15, 1.0, -1.0)   # 2026-12-20 10:33 使用者「改」(12/08 台玻、11/23 華經 vs 11/30 華通「15 分鐘版只套突破開盤路:華通照賺,台玻、華經少輸」):突破開盤路的新多(寬度 < 85% 靠突破開盤進的),進場那根後第 15 分(要今天第 30 根以後)比大盤弱 ≥1.0%(個股漲幅 − 加權漲幅,從進場那根起)且 (OBV − Oc) ÷ 進場前 30 根均量 < −1 → 那根收盤馬上出;寬度路新多不套;22 天 16 天 +6,502(12/08)、前 6 天 +2,539(11/23),0 天變差(門檻 0.8~1.2、OBV <0 / <−1 結果相同);None = 關
IMP_NL_ZB = (10, 0.1, 3.5)   # 2026-12-20 16:15 使用者「改」(「假設一檔 10分鐘 出現 判定可能是輸單 那麼我們就等 等到一回本價就立刻出」):寬度路新多(突破開盤路不套、速多 / 原多不套),進場那根後第 10 根收完時,從進場那根起最高價沒超過進場價 +0.1%(進場後一次都沒漲過)且進場價對昨收 < 3.5%(不是強勢股)→ 判定可能輸,之後價格一回到進場價就出(沒回到就照原本出場);邏輯:漲 4% 以上的強勢股先回是洗盤(11/30 2344、3701、12/03 1815 都先跌再大漲),漲不到 3% 的又站不上進場價 = 買盤沒跟;22 天 16 天 +3,819(規則本身 +2,944:鴻海 11/30 −2,993 → −498、世紀 12/17 −589 → −140;名額連鎖 +875)、前 6 天 0,0 天變差,門檻 3 / 3.5 / 4% 結果相同;第 10 分直接出 +23,472 但規則本身只 +549(其餘名額連鎖)不採;None = 關
IMP_NL_ZB_GO = (0.0, 0.0)   # 2026-12-22 07:34 使用者「改」(「有沒有那種 進場沒多久 就會被莫名的條件平倉出去的」→ 究極檢討):第 10 根沒漲時,如果 加權從進場起漲 > [0]% 且 Ka(10)比 5 根前漲 > [1]%(大盤還在推、Ka 還往上 = 只是橫盤整理)→ 不做沒漲回本出,照原本出場;17 天 6 筆沒漲回本出:出錯 台塑 11/30(加權 +0.36、Ka +0.02,−408 → 不出 +1,388)、華邦電 12/17(+0.07、+0.05,−230 → 不出 +1,267 + 回本加碼 +1,267),出對 鴻海 11/30(−0.54、−0.49)、世紀 12/17(−0.38、−0.10)、友達 12/17(−0.33、−0.22),緯創 12/17(+0.04、−0.07)兩種結果一樣;樣本 6 筆 2 天、空隙窄(Ka +0.02 vs −0.07);None = 關
def imp_nl_zb(tb, t0, y, pb=None, ix=None):
    """寬度路新多 10 分沒漲(IMP_NL_ZB):回 (要等回本出?, 進場那根收盤) / None(第 N 根還沒收完);IMP_NL_ZB_GO:大盤還在推且 Ka 往上 → 不判"""
    try:
        W = IMP_NL_ZB
        if not W or not y or y <= 0: return (False, None)
        T = [r[0] for r in tb]; i = T.index(t0); q = i + W[0]
        if q >= len(tb): return None
        e = tb[i][4]
        mfe = (max(r[2] for r in tb[i:q + 1]) / e - 1) * 100
        hit = mfe <= W[1] and (e / y - 1) * 100 < W[2]
        if hit and IMP_NL_ZB_GO and ix and pb is not None:
            a = [x for x in ix[0] if x <= T[i]]; b = [x for x in ix[0] if x <= T[q]]
            c = [r[4] for r in pb] + [r[4] for r in tb]; j = len(pb) + q
            if a and b and j >= 14 and ix[1][b[-1]] - ix[1][a[-1]] > IMP_NL_ZB_GO[0] and (sum(c[j - 9:j + 1]) / sum(c[j - 14:j - 4]) - 1) * 100 > IMP_NL_ZB_GO[1]: hit = False
        return (hit, e)
    except Exception: return (False, None)
def imp_nl_obw(tb, ix, t0):
    """突破開盤路新多 15 分轉弱(IMP_NL_OBW):回 True(要出)/ False(不用)/ None(那根還沒收完)"""
    try:
        W = IMP_NL_OBW
        if not W or not ix: return False
        T = [r[0] for r in tb]; i = T.index(t0); q = next((k for k in range(i + 1, len(T)) if mn(T[k]) - mn(t0) == W[0]), None)
        if q is None: return None if (not T or mn(T[-1]) - mn(t0) < W[0]) else False
        if q < 30: return False
        e = tb[i][4]; c = [r[4] for r in tb]; O = [0.0]
        for k in range(1, q + 1): O.append(O[-1] + (tb[k][5] if c[k] > c[k - 1] else -tb[k][5] if c[k] < c[k - 1] else 0))
        a30 = sum(r[5] for r in tb[max(0, i - 30):i]) / max(1, min(30, i)) or 1
        wob = (O[q] - sum(O[q - 27:q + 1]) / 28) / a30
        ts, m = ix; a = [x for x in ts if x <= T[i]]; b = [x for x in ts if x <= T[q]]
        if not (a and b): return False
        rs = (c[q] / e - 1) * 100 - (m[b[-1]] - m[a[-1]])
        return rs <= -W[1] and wob < W[2]
    except Exception: return False
def imp_sim_fix(tb, i, d, e, y=None, day=None, ob=False, zb=True, pb=None):
    """2026-12-16 新進場多(和做空同一套):停損 IMP_SSL% / 停利 IMP_STP% / 13:20;2026-12-19 停損不超過最終停損 ±9%"""
    T = [r[0] for r in tb]; h_ = [r[2] for r in tb]; l_ = [r[3] for r in tb]; c_ = [r[4] for r in tb]
    ptx = lambda p, up: round((math.ceil(p / tick(p) - 1e-9) if up else math.floor(p / tick(p) + 1e-9)) * tick(p), 2)
    slx = ptx(e * (1 - d * IMP_SSL / 100), d < 0); tpx = ptx(e * (1 + d * IMP_STP / 100), d > 0); swy = f"停損{IMP_SSL:g}%"
    lt = imp_lim_tp(y, d)
    if lt: tpx = min(tpx, lt) if d > 0 else max(tpx, lt)   # 2026-12-19 停利最遠到漲停 − 1 檔 / 跌停 + 1 檔
    fp = imp_final_px(y, d)
    if fp and ((fp > slx) if d > 0 else (fp < slx)): slx, swy = fp, f"最終停損{IMP_FINAL_SL:g}%"
    wq = None
    if ob and day and d > 0 and IMP_NL_OBW and imp_nl_obw(tb, imp_ix(day), T[i]):   # 2026-12-20 10:33 突破開盤路新多 15 分轉弱 → 那根收盤出
        wq = next((k for k in range(i + 1, len(T)) if mn(T[k]) - mn(T[i]) == IMP_NL_OBW[0]), None)
    zq = None   # 2026-12-20 16:15 IMP_NL_ZB:寬度路新多第 10 根沒漲過且對昨收 < 3.5% → 之後回到進場價就出
    if zb and not ob and d > 0 and IMP_NL_ZB and y:
        _z = imp_nl_zb(tb, T[i], y, pb, imp_ix(day) if (day and IMP_NL_ZB_GO) else None)   # 2026-12-22 IMP_NL_ZB_GO 大盤還在推 + Ka 往上 → 不判
        if _z and _z[0]: zq = i + IMP_NL_ZB[0]
    for q in range(i + 1, len(T)):
        if T[q] >= IMP_EXIT_HM: return T[q], c_[q], IMP_EXIT_HM
        if (l_[q] <= slx) if d > 0 else (h_[q] >= slx): return T[q], slx, swy
        if wq is not None and q == wq: return T[q], c_[q], "新多15分轉弱出"
        if (h_[q] >= tpx) if d > 0 else (l_[q] <= tpx): return T[q], tpx, f"停利{IMP_STP:g}%"
        if zq is not None and q > zq and h_[q] >= e: return T[q], e, "新多沒漲回本出"
    return T[-1], c_[-1], "收盤"


IMP_NS_FB = (8, 0.4)   # 2026-12-20 11:50 使用者「改 8分鐘那個」(新空等破低 15 筆 4 輸 −17,607、平均 −4,402;輸單都是跌破後馬上被拉回 = 假跌破):等破低進場的新空(IMP_NS_DLY 延後那種),進場那根後第 8 分收盤比進場價反彈 ≥ 0.4% → 馬上出;只看那一根(不限時會砍到之後才反彈的贏單:不限時 0.4% −23,249);22 天 16 天 +7,367(12/15 +3,365、12/18 +4,002)、0 天變差、前 6 天 0;6~8 分、0.3~0.5% 都 +6,665~+10,867,4 分 −9,229、9 分 +3,565;None = 關
IMP_OS_REV = True   # 2026-12-21 01:59 使用者「改」(「原空要不要試著套看看」):原空(開新倉;速單加碼併成的不套)也套「新空10分轉強出」(IMP_NS_REV 五項全中 → 第 10 分收盤出),出場原因「原空10分轉強出」;不限額 / 主導 16 天都只動 12/10 台玻 1802(−6,104 → −3,103,+3,001,0 誤砍);None / False = 關
IMP_NS_WARN_GAIN = 1.0   # 2026-12-21 10:55 使用者「改」(「回本出 應該有一個浮贏多少才啟動的機制」):新空 10 分警訊回本出,改成有警訊且進場後曾浮贏 ≥ 1%(最低價離進場價 ≥ 1%)之後漲回進場價才出(保本式);沒賺到 1% 就照原本出場(停損 / 停利 / 13:24);不限額 16 天 +3,901(12/02 中鋼 2002 +900、12/09 事欣科 4916 +3,001,0 誤砍;0.5% +3,901、2% +4,201)、主導 +20,838(規則本身 +900,其餘名額連鎖);None = 關(一回本就出)
IMP_NS_DRS = (4, 0.55)   # 2026-12-21 14:40 使用者「改」(「這成績不好 照原邏輯 先找看看是否0.4設的不好」):0.4 → 0.55;17 天等破低新空第 4 根(個股 − 加權)由大到小 資通 1.495 輸 / 頎邦 0.731 輸 / 華經 0.677 輸 / 華經 0.640 輸 / 事欣科 0.453 贏 / 華通 0.408 輸 / 盟立 0.388 贏(+9,653,舊 0.4 只差 0.012);0.453~0.640 中間沒有單 → 取中間 0.55(0.5 / 0.6 結果一樣);不限額 17 天 +501(事欣科不誤砍 +2,001、華通改由假跌破出 −1,500)、主導 +2,023、0 誤砍。原註: 2026-12-20 17:58 使用者「改」(「再找同樣的方式 進場路徑 找出輸單」「再找解法」):等破低新空(馬上空 / 速空 / 原空不套)進場那根後第 4 根收完,個股從進場那根起的漲跌 − 加權漲跌 > 0.4%(跌破後反而比大盤強 = 不是大盤帶下去、賣壓沒跟)→ 註記,之後價格一回到進場價就出(沒回到照原本出場);等破低 9 筆:第 5 分比大盤贏單最高 0.19、輸單 華經 12/15 0.76 / 華通 12/18 0.80 / 華經 12/14 1.03,門檻 0.3~0.5、第 3~6 分都正;22 天 16 天 +5,901(華經 12/14 −4,712 → −311、華通 12/18 −1,905 → −405;規則本身、0 誤砍、無名額連鎖)、前 6 天 0;第 5 分直接出 −4,564(名額連鎖 −8,465)不採;None = 關
def imp_ns_drs(tb, ix, t0):
    """等破低新空 跌破後比大盤強(IMP_NS_DRS):回 (要等回本出?, 進場那根收盤) / None(第 N 根還沒收完)"""
    try:
        W = IMP_NS_DRS
        if not W or not ix: return (False, None)
        T = [r[0] for r in tb]; i = T.index(t0); q = i + W[0]
        if q >= len(tb): return None
        e = tb[i][4]; ts, m = ix; a = [x for x in ts if x <= T[i]]; b = [x for x in ts if x <= T[q]]
        if not (a and b): return (False, e)
        return ((tb[q][4] / e - 1) * 100 - (m[b[-1]] - m[a[-1]]) > W[1], e)
    except Exception: return (False, None)
def imp_ns_fb(tb, t0):
    """等破低新空 假跌破(IMP_NS_FB):回 True(要出)/ False(不用)/ None(第 N 分那根還沒收完)"""
    try:
        W = IMP_NS_FB
        if not W: return False
        T = [r[0] for r in tb]; i = T.index(t0); q = next((k for k in range(i + 1, len(T)) if mn(T[k]) - mn(t0) == W[0]), None)
        if q is None: return None if (not T or mn(T[-1]) - mn(t0) < W[0]) else False
        return tb[q][4] >= tb[i][4] * (1 + W[1] / 100)
    except Exception: return False
IMP_NS_REV = (10, 0.23, 0.30, -0.02, -0.68, 0.24)   # 2026-12-20 12:56 使用者「改」(新空馬上空 大輸只有 元太 12/10 −4,805、群創 12/16 −2,736;「的確往不利的方向走」):馬上空的新空(等破低另有 8 分假跌破出;速空、原空不套),進場那根後第 10 分收盤 5 項同時比 90% 的贏單更不利 → 馬上出:① 比進場那根收盤反彈 > 0.23% ② 比大盤強 > 0.30%(個股漲幅 − 加權漲幅,從進場那根起)③ Kb 5 根斜率 > −0.02%(轉上)④ (OBV − Oc) ÷ 進場前 30 根均量 > −0.68(OBV / Kb 接前一天)⑤ 加權從進場那根起漲 > 0.24%;16 天只中 元太 / 群創、前 6 天只中 世紀 11/20,3 筆都是輸單、0 筆贏單;22 天完整回測 16 天為負(12/10 元太提早出,空出名額被 10:10 京元電拿走,資通 10:48 原多 +6,648 進不去 = 名額連鎖),使用者決定照邏輯上;None = 關
_PBC = {}
def _pbar(day, code):
    """前一天 1 分 K(回測出場判 IMP_NS_REV 用;每天快取)"""
    D = _PBC.setdefault(day, {})
    if code not in D:
        try:
            if "_pd" not in D: D["_pd"] = prev_day(day, {})
            D[code] = prev_bars(D["_pd"], [code]).get(code) or []
        except Exception: D[code] = []
    return D[code]
def imp_ns_rev(tb, pb, ix, t0):
    """馬上空新空 10 分轉強(IMP_NS_REV):回 True(要出)/ False(不用)/ None(第 N 分那根還沒收完)"""
    try:
        W = IMP_NS_REV
        if not W or not ix or not pb or len(pb) < 30: return False
        T = [r[0] for r in tb]; i = T.index(t0); q = next((k for k in range(i + 1, len(T)) if mn(T[k]) - mn(t0) == W[0]), None)
        if q is None: return None if (not T or mn(T[-1]) - mn(t0) < W[0]) else False
        R = list(pb) + list(tb[:q + 1]); cl = [r[4] for r in R]; v = [r[5] for r in R]; n0 = len(pb); j = n0 + q
        O = [0.0]
        for k in range(1, len(R)): O.append(O[-1] + (v[k] if cl[k] > cl[k - 1] else -v[k] if cl[k] < cl[k - 1] else 0))
        KB = lambda j_: sum(cl[j_ - 27:j_ + 1]) / 28; OC = sum(O[j - 27:j + 1]) / 28
        a30 = sum(v[n0 + i - 30:n0 + i]) / 30 or 1
        e = tb[i][4]; pr = (cl[j] / e - 1) * 100
        ts, m = ix; a = [x for x in ts if x <= T[i]]; b = [x for x in ts if x <= T[q]]
        if not (a and b): return False
        dix = m[b[-1]] - m[a[-1]]
        return pr > W[1] and pr - dix > W[2] and (KB(j) / KB(j - 5) - 1) * 100 > W[3] and (O[j] - OC) / a30 > W[4] and dix > W[5]
    except Exception: return False
IMP_NS_PU = (0.2, 1.0, 0.3, True, 2)   # 2026-12-21 19:47 使用者「改 A」(5 項版;另測過再加 Ka 斜 > 0.3、帳面虧 ≥ 0.8 的 B 版:不限額一樣 +16,188、主導只 +3,490,沒採;可在 tuple 加第 6 / 7 項開啟); 2026-12-21 19:29 使用者「改」(「大盤 台指期 寬度 量能 都加上去」「你有比較贏單跟輸單嗎」「這樣不是分開了嗎」):新空馬上空 追空(進場前 30 根已跌)進場後 連續 2 根 同時:加權從進場漲 > 0.2、近 5 根均量 > 進場前 30 根均量 1.0 倍且收盤比 5 根前高(帶量上漲)、收盤站上 Kb、個股從進場起比大盤多漲 > 0.3% → 註記,之後回到進場那根收盤就出(註記時在成本上方 = 跌回成本出);台塑 12/14(贏)觸發那根比大盤 −0.04、離 Kb +0.16、Ka 平、OBV−Oc −4 = 只是跟著大盤漂,三筆輸單比大盤 +0.32~+0.84、離 Kb +0.57~+1.32、Ka 急拉;不限額 17 天 +16,188(台玻 12/09 含加碼 −11,568→−382、零壹 12/21 −5,359→−357)、主導 +11,766(含連鎖 12/10 台玻做多 +8,276)、0 誤砍;量門檻 ≥1.0 倍才 0 誤砍(0.8 會砍富喬 12/09),零壹觸發那根量 1.01 倍 / 連 3 根就抓不到(勉強);None = 關
def imp_ns_pu(tb, pb, ix, t0, q):
    """IMP_NS_PU 第 q 根是否「大盤漲 + 個股帶量自己往上推」:True / False;不是追空回 None(之後不用再看)"""
    try:
        W = IMP_NS_PU
        if not W or not ix: return False
        T = [r[0] for r in tb]; i = T.index(t0)
        if q >= len(tb) or q <= i: return False
        R = list(pb or []) + list(tb); cl = [r[4] for r in R]; v = [r[5] for r in R]; n0 = len(pb or []); j0 = n0 + i; j = n0 + q; e = tb[i][4]
        if j0 < 30 or not cl[j0] < cl[j0 - 30]: return None
        a = [x for x in ix[0] if x <= T[i]]; b = [x for x in ix[0] if x <= T[q]]
        if not (a and b) or j < 28: return False
        di = ix[1][b[-1]] - ix[1][a[-1]]; a30 = sum(v[j0 - 30:j0]) / 30 or 1; KB = sum(cl[j - 27:j + 1]) / 28
        KA = sum(cl[j - 9:j + 1]) / 10; KA5 = sum(cl[j - 14:j - 4]) / 10
        return (di > W[0] and sum(v[j - 4:j + 1]) / 5 / a30 > W[1] and cl[j] > cl[j - 5] and (cl[j] / e - 1) * 100 - di > W[2] and (cl[j] > KB or not W[3])
                and (len(W) < 6 or (KA / KA5 - 1) * 100 > W[5]) and (len(W) < 7 or (cl[j] / e - 1) * 100 >= W[6]))
    except Exception: return False
IMP_NS_UP2 = (0.15, 2.0, 0.5, 5)   # 2026-12-22 00:30 使用者「改」(究極檢討 出場 ①:9 項不利參數組合網格唯一 0 誤砍的回本出;只救 11/27 華新 2449 −1,404→+?、旺宏 2337 −734→+? 同一天 2 筆,不限額 +1,300):馬上空新空(等破低 / 速空 / 原空 / 加碼併成的不套)進場後 連續 5 根 同時:Ka 比 5 根前漲 > 0.15%(均線拐頭往上)、(OBV − Oc) ÷ 進場前 30 根均量 > 2(買量進來)、加權從進場起漲 > 0.5%(大盤往上)→ 註記,之後價格回到進場價就出(和追空帶量轉強共用 npu_wf,出場原因「新空逆勢轉強回本出」);鄰近門檻 4/6 也 0 誤砍;None = 關
_NU2_OBV = {}
def imp_ns_up2(tb, pb, ix, t0, q):
    """IMP_NS_UP2 第 q 根是否「Ka 拐頭往上 + OBV 站上 Oc + 加權從進場漲」:True / False"""
    try:
        W = IMP_NS_UP2
        if not W or not ix: return False
        T = [r[0] for r in tb]; i = T.index(t0)
        if q >= len(tb) or q <= i: return False
        R = list(pb or []) + list(tb); cl = [r[4] for r in R]; v = [r[5] for r in R]; n0 = len(pb or []); j0 = n0 + i; j = n0 + q
        if j0 < 30 or j < 28: return False
        a = [x for x in ix[0] if x <= T[i]]; b = [x for x in ix[0] if x <= T[q]]
        if not (a and b): return False
        ck = (id(tb), id(pb), len(tb), len(pb or []), tuple(tb[0][:5]), tuple(tb[-1][:5]))   # 同一組 K 線算過的 OBV 重用(回測逐根呼叫很多次)
        O = _NU2_OBV.get(ck)
        if O is None:
            O = [0.0]
            for k in range(1, len(R)): O.append(O[-1] + (v[k] if cl[k] > cl[k - 1] else -v[k] if cl[k] < cl[k - 1] else 0))
            if len(_NU2_OBV) > 256: _NU2_OBV.clear()
            _NU2_OBV[ck] = O
        a30 = sum(v[j0 - 30:j0]) / 30 or 1; OC = sum(O[j - 27:j + 1]) / 28
        KA = sum(cl[j - 9:j + 1]) / 10; KA5 = sum(cl[j - 14:j - 4]) / 10
        return (KA / KA5 - 1) * 100 > W[0] and (O[j] - OC) / a30 > W[1] and ix[1][b[-1]] - ix[1][a[-1]] > W[2]
    except Exception: return False
IMP_NS_CS = None   # 2026-12-21 18:36 使用者「改」撤掉(「第二十根 這種時間差的 有很大可能是巧合」:同條件第 8 / 10 / 15 / 30 根抓到的單完全不同、第 10 / 30 根還誤砍 1 / 3 贏 → 第 20 根 4 輸 0 贏是剛好切到,不穩);原設定 (20, 0.25, 0.0, -0.65)。原註: 2026-12-21 18:13 使用者「門檻設0.65% 以後如今有問題再調整」(「看一下 贏跟輸差別變化」→「測」):新空馬上空 追空(進場前 30 根已跌)第 20 根 收盤離 Kb < 0.25%(對空單有利方向)且 Ka 5 根斜率 < 0(拐頭向上)且 個股比大盤(從進場起)強 > 0.65% → 註記,之後價格回到進場那根收盤就出(註記時在成本上方 = 跌回成本出;在成本下方 = 漲回成本出);17 天追空第 20 根符合前兩項的 比大盤強:華邦電 11/27 1.03 輸 / 合勤控 12/14 0.93 輸 / 長榮航 12/15 0.90 輸 / 台塑化 12/15 0.67 輸 / 合勤控 12/18 0.40 贏 / 敬鵬 12/09 0.38 贏;不限額 +15,168(合勤控 −4,179→−277 再接做多 +3,464、長榮航含加碼 −7,915→−113)、主導 +3,902、0 誤砍;None = 關
def imp_ns_cs(tb, pb, ix, t0):
    """IMP_NS_CS 追空轉弱:回 (要等回本出?, 進場那根收盤, 註記時在成本上方?) / None(第 N 根還沒收完)"""
    try:
        W = IMP_NS_CS
        if not W: return (False, None, False)
        T = [r[0] for r in tb]; i = T.index(t0); q = i + W[0]
        if q >= len(tb): return None
        R = list(pb or []) + list(tb); cl = [r[4] for r in R]; n0 = len(pb or []); j0 = n0 + i; j = n0 + q; e = tb[i][4]
        if j0 < 30 or j < 28 or not (cl[j0] < cl[j0 - 30]): return (False, e, False)   # 不是追空(前 30 根沒跌)
        KA = lambda x: sum(cl[x - 9:x + 1]) / 10; KB = lambda x: sum(cl[x - 27:x + 1]) / 28
        kb = -(cl[j] / KB(j) - 1) * 100; kas = -(KA(j) / KA(j - 5) - 1) * 100
        if not ix: return (False, e, False)
        a = [x for x in ix[0] if x <= T[i]]; b = [x for x in ix[0] if x <= T[q]]
        if not (a and b): return (False, e, False)
        rs = -((cl[j] / e - 1) * 100 - (ix[1][b[-1]] - ix[1][a[-1]]))
        return (kb < W[1] and kas < W[2] and rs < W[3], e, cl[j] > e)
    except Exception: return (False, None, False)
def imp_sim(tb, i, d, e, day=None, y=None, ns=False, dl=False, pbr=None, osr=False):
    """改進版出場(和 trader.imp_hit 同一套,用 1 分 K 模擬):回傳 (出場分鐘, 價, 原因)。Kb 只用今天的收盤(trader 的 _mc 也只有今天)"""
    T = [r[0] for r in tb]
    if d < 0:   # 2026-12-15 00:52 使用者「改這個」:做空只看停損 3%(碰到就出,不套無量暫緩)/ 固定停利 4% / 13:20(同 trader IMP_SHORT_SL / IMP_SHORT_TP)
        h_ = [r[2] for r in tb]; l_ = [r[3] for r in tb]; c_ = [r[4] for r in tb]
        ptx = lambda p, up: round((math.ceil(p / tick(p) - 1e-9) if up else math.floor(p / tick(p) + 1e-9)) * tick(p), 2)
        slx = ptx(e * (1 + IMP_SSL / 100), True); tpx = ptx(e * (1 - IMP_STP_S / 100), False); swy = f"停損{IMP_SSL:g}%"   # 2026-12-19 做空停利 6%
        lt = imp_lim_tp(y, -1)
        if lt: tpx = max(tpx, lt)   # 2026-12-19 停利最遠到跌停 + 1 檔
        bst = e; _nwf = None; _dzq = None; _csq = None; _csup = False; _puq = None; _pun = 0; _puup = False; _u2q = None; _u2n = 0; _u2up = False; bex = round(math.floor(e / tick(e) + 1e-9) * tick(e), 2)   # 2026-12-19 保本價(成本往下取到升降單位,碰到 = 不賠)
        fp = imp_final_px(y, -1)
        if fp and fp < slx: slx, swy = fp, f"最終停損{IMP_FINAL_SL:g}%"   # 2026-12-19 最終停損 +9%
        for q in range(i + 1, len(T)):
            if T[q] >= IMP_EXIT_HM: return T[q], c_[q], IMP_EXIT_HM
            if h_[q] >= slx: return T[q], slx, swy
            if ((ns and not dl) or osr) and pbr and IMP_NS_REV and day and mn(T[q]) - mn(T[i]) == IMP_NS_REV[0] and imp_ns_rev(tb, pbr, imp_ix(day), T[i]): return T[q], c_[q], ("原空10分轉強出" if osr else "新空10分轉強出")   # 2026-12-20 12:56 馬上空新空 第 10 分 5 項全轉不利 → 出
            if ns and not dl and not osr and pbr and IMP_NS_MKT and day and ((mn(T[q]) - mn(T[i]) == IMP_NS_MKT[2] and imp_ns_mkt(day, T[i], tb=tb[:q + 1])) or (IMP_NS_MKT_EARLY and IMP_NS_MKT_EARLY <= mn(T[q]) - mn(T[i]) < IMP_NS_MKT[2] and imp_ns_mkt(day, T[i], tb=tb[:q + 1], tq=T[q]))): return T[q], c_[q], "新空大盤轉強出"   # 2026-12-21 12:56 使用者「改」:馬上空新空 進場後 5 分加權漲 > 0.2% 且 15 分台指期漲 > 0.3% → 第 15 分出
            if dl and IMP_NS_FB and mn(T[q]) - mn(T[i]) == IMP_NS_FB[0] and c_[q] >= e * (1 + IMP_NS_FB[1] / 100): return T[q], c_[q], "等破低假跌破出"   # 2026-12-20 11:50 等破低新空 第 8 分反彈 ≥0.4% → 出
            if ns and IMP_NS_WARN and day:   # 2026-12-20 00:17 使用者「改」:新空 10 分警訊 → 之後回到進場價就出(trader on_tick 同一套,警訊由中繼 imp_ns_warn_tick 判)
                if _nwf is None and mn(T[q]) - mn(T[i]) == IMP_NS_WARN[0]:
                    _r = imp_ns_warn(tb, _ixc(day), T[i]); _nwf = bool(_r and _r[0])
                elif _nwf and not IMP_NS_WARN_GAIN and l_[q] <= e: return T[q], min(e, tb[q][1]), "10分警訊回本出"
                elif _nwf and IMP_NS_WARN_GAIN and (1 - bst / e) * 100 >= IMP_NS_WARN_GAIN and h_[q] >= e: return T[q], max(e, tb[q][1]), "10分警訊回本出"   # 2026-12-21 10:55 使用者「改」:有警訊且曾浮贏 ≥ 1% 後漲回進場價才出(保本式);沒賺到 1% 照原本出場
            if ns and not dl and not osr and pbr and IMP_NS_PU and day and _u2q is None:   # 2026-12-21 19:29 使用者「改」:追空 大盤漲 + 個股帶量自己往上推 連 2 根 → 之後回到進場價就出
                if _puq is None:
                    _pr = imp_ns_pu(tb, pbr, _ixc(day), T[i], q)
                    _pun = _pun + 1 if _pr else 0
                    if _pr is None: _puq = -1
                    elif _pun >= IMP_NS_PU[4]: _puq = q; _puup = c_[q] > tb[i][4]
                elif _puq >= 0 and q > _puq:
                    if _puup and l_[q] <= e: return T[q], min(e, tb[q][1]), "追空帶量轉強回本出"
                    if not _puup and h_[q] >= e: return T[q], max(e, tb[q][1]), "追空帶量轉強回本出"
            if ns and not dl and not osr and pbr and IMP_NS_UP2 and day and not (_puq is not None and _puq >= 0):   # 2026-12-22 00:30 使用者「改」:馬上空 Ka 拐頭往上 + OBV 站上 Oc + 加權漲 連 5 根 → 之後回到進場價就出
                if _u2q is None:
                    _u2n = _u2n + 1 if imp_ns_up2(tb, pbr, _ixc(day), T[i], q) else 0
                    if _u2n >= IMP_NS_UP2[3]: _u2q = q; _u2up = c_[q] > tb[i][4]
                elif q > _u2q:
                    if _u2up and l_[q] <= e: return T[q], min(e, tb[q][1]), "新空逆勢轉強回本出"
                    if not _u2up and h_[q] >= e: return T[q], max(e, tb[q][1]), "新空逆勢轉強回本出"
            if ns and not dl and not osr and pbr and IMP_NS_CS and day:   # 2026-12-21 18:13 使用者「改」:追空 第 20 根轉弱(貼 Kb、Ka 拐頭、比大盤強 > 0.65%)→ 之後回到進場價就出
                if _csq is None and q == i + IMP_NS_CS[0]:
                    _r = imp_ns_cs(tb, pbr, _ixc(day), T[i]); _csq = q if (_r and _r[0]) else -1; _csup = bool(_r and _r[2])
                elif _csq is not None and _csq >= 0 and q > _csq:
                    if _csup and l_[q] <= e: return T[q], min(e, tb[q][1]), "追空轉弱回本出"
                    if not _csup and h_[q] >= e: return T[q], max(e, tb[q][1]), "追空轉弱回本出"
            if IMP_BE_S and (1 - bst / e) * 100 >= IMP_BE_S and h_[q] >= bex: return T[q], bex, "保本"   # 2026-12-19 曾賺到 4% 後回到成本 → 出
            if l_[q] <= tpx: return T[q], tpx, f"停利{IMP_STP_S:g}%"
            if dl and IMP_NS_DRS and day:   # 2026-12-20 17:58 使用者「改」:等破低新空 第 4 根比大盤強 > 0.4% → 之後回到進場價就出
                if _dzq is None and q == i + IMP_NS_DRS[0]:
                    _r = imp_ns_drs(tb, _ixc(day), T[i]); _dzq = q if (_r and _r[0]) else -1
                elif _dzq is not None and _dzq >= 0 and q > _dzq and l_[q] <= e: return T[q], e, "等破低比大盤強回本出"
            bst = min(bst, l_[q])
        return T[-1], c_[-1], "收盤"
    T = [r[0] for r in tb]; h = [r[2] for r in tb]; l = [r[3] for r in tb]; c = [r[4] for r in tb]
    pt = lambda p, up: round((math.ceil(p / tick(p) - 1e-9) if up else math.floor(p / tick(p) + 1e-9)) * tick(p), 2)
    sl = pt(e * (1 - 0.02 * d), d < 0); best = e; act = False; turned = None; kb_at = i
    sl4 = pt(e * (1 - IMP_SNOV[2] / 100 * d), d < 0)
    if y and y > 0 and d > 0:   # 2026-12-15 01:53 使用者「全修正」(停損漏洞 4):無量延後的 4% 硬停不低於跌停 + 3 檔(同 trader.lim_guard)
        v_ = y * 0.9; L_ = round(math.ceil(v_ / tick(v_) - 1e-9) * tick(v_), 2)
        for _ in range(3): L_ = round(L_ + tick(L_), 2)
        sl4 = max(sl4, L_)
    nov = lambda tq: bool(day) and not tx_vol_ok(day, tq)   # 無量先不出(13:20 除外)
    ltp_ = pt(e * (1 + IMP_LTP / 100), True); _lt = imp_lim_tp(y, 1)
    if _lt and d > 0: ltp_ = min(ltp_, _lt)   # 2026-12-19 原多停利 4.5% 最遠到漲停 − 1 檔
    fp = imp_final_px(y, d)   # 2026-12-19 09:32 使用者「最終停損 設+-9%」:碰到昨收 −9% 一律出(不套無量暫緩)
    for q in range(i + 1, len(T)):
        tq = T[q]
        if tq >= IMP_EXIT_HM: return tq, c[q], IMP_EXIT_HM
        if fp and l[q] <= fp: return tq, fp, f"最終停損{IMP_FINAL_SL:g}%"
        if ((d < 0 and h[q] >= sl) or (d > 0 and l[q] <= sl)) and not nov(tq): return tq, sl, "硬停損2%"
        if day and ((d < 0 and h[q] >= sl4) or (d > 0 and l[q] <= sl4)): return tq, sl4, f"硬停{IMP_SNOV[2]:g}%"
        if d > 0 and IMP_LTP > 0 and h[q] >= ltp_: return tq, ltp_, f"停利{IMP_LTP:g}%"   # 2026-12-17 原多固定停利
        best = min(best, l[q]) if d < 0 else max(best, h[q])
        if (best / e - 1) * 100 * d >= 4:
            stp = pt(best * (1 - 0.01 * d), d < 0)
            if ((d < 0 and h[q] >= stp) or (d > 0 and l[q] <= stp)) and not nov(tq): return tq, stp, "走4%回1%"
        if not act and ((d > 0 and best * 0.995 >= e * 1.00221) or (d < 0 and best * 1.005 <= e * (1 - 0.00221))): act = True
        cl = c[:q + 1]; mins = mn(tq) - mn(T[i])
        if len(cl) >= 33:
            fav = d * (sum(cl[-28:]) - sum(cl[-33:-5])) / 28
            if turned is None: turned = fav > 0; kb_at = q if i + 1 < 33 else i   # 2026-12-12 18:38:進場時 Kb 算不出來 → 10 分鐘從算得出來那分鐘起算(和 trader 一樣)
            if fav > 0: turned = True
            _ka, _kb = sum(cl[-10:]) / 10, sum(cl[-28:]) / 28
            if turned and fav < 0 and ((_ka < _kb) if d > 0 else (_ka > _kb)) and not nov(tq): return tq, c[q], "Kb轉向"   # 2026-12-19 11:33 使用者「改」:Kb 轉向還要 Ka 在 Kb 不利側(同 trader)
            if not turned and mn(tq) - mn(T[kb_at]) >= 10 and not nov(tq): return tq, c[q], "10分Kb沒轉"
        if not act and mins >= 30 and not nov(tq): return tq, c[q], "30分未啟動"
        if act and len(cl) >= 10:
            ka = sum(cl[-10:]) / 10; g = max(0.004, 3 * tick(ka) / ka)
            kbv = sum(cl[-28:]) / 28 if len(cl) >= 28 else None   # 2026-12-13 09:52「都改」:收盤離 Ka 還要 Ka 穿 Kb(和 trader 一樣)
            if kbv is not None and ((c[q] < ka * (1 - g) and ka < kbv) if d > 0 else (c[q] > ka * (1 + g) and ka > kbv)) and not nov(tq): return tq, c[q], "收盤離Ka且Ka穿Kb"
    return T[-1], c[-1], "收盤"


def imp_review(day, cfg=None):
    """2026-12-12 17:06 使用者「改」:改進版今天每則通知 → 有拖曳下單的用實際成交算輸贏,沒做的用改進版出場模擬(張數照 NEW);回傳 (列, 摘要文字)"""
    cfg = cfg or {}; d0 = HERE / "engine_data" / "imp_log"
    notes = _jl(d0 / f"{day}_notes.jsonl"); tr = _jl(d0 / f"{day}_trades.jsonl")
    if not notes and not tr: return [], ""
    TB = read_bars(day, cfg); rows = []; used = set()
    try: PC = prev_bars(prev_day(day, cfg), sorted({str(n.get("code")) for n in notes}))   # 2026-12-15 昨收(硬停不低於跌停 + 3 檔用)
    except Exception: PC = {}
    ex_ = [x for x in tr if x.get("ev") == "exit"]
    for nt in notes:
        code, d, e = nt["code"], int(nt["sd"]), float(nt["e"]); tb = TB.get(code) or []
        T = [r[0] for r in tb]; sim = None
        if nt["t"] in T: xt, x, why = imp_sim_fix(tb, T.index(nt["t"]), d, e, (PC.get(code) or [[0] * 5])[-1][4] if PC else None, day, bool(nt.get("ob")), pb=PC.get(code) if PC else None) if (nt.get("nw") and d > 0) else imp_sim(tb, T.index(nt["t"]), d, e, day, (PC.get(code) or [[0] * 5])[-1][4] if PC else None, ns=bool(d < 0 and nt.get("nw") and not nt.get("fast")), dl=bool(d < 0 and nt.get("nw") and nt.get("dly") and not nt.get("fast")), pbr=(PC.get(code) if PC else None) if (d < 0 and nt.get("nw") and not nt.get("dly") and not nt.get("fast")) else None); n = (NEW(e) or 1) * max(1, int(nt.get("mul", 1) or 1)); sim = dict(xt=xt, x=x, why=why, lots=n, net=vnet(d, e, x, n))
        en = next((j for j, x in enumerate(tr) if j not in used and x.get("ev") == "enter" and x.get("code") == code and int(x.get("dir") or 0) == d and str(x.get("at", "")) >= nt["sent"]), None)
        real = None
        if en is not None:
            used.add(en); xo = next((x for x in ex_ if x.get("code") == code and str(x.get("at", "")) >= str(tr[en].get("at", ""))), None)
            if xo and xo.get("lots") and xo.get("entry") and xo.get("exit"):
                real = dict(t0=xo.get("t0"), e=float(xo["entry"]), x=float(xo["exit"]), lots=int(xo["lots"]), why=xo.get("why", ""), net=vnet(d, float(xo["entry"]), float(xo["exit"]), int(xo["lots"])))
            else: real = dict(pending=1)
        rows.append(dict(nt, did=en is not None, real=real, sim=sim))
    did = [r for r in rows if r["did"]]; nod = [r for r in rows if not r["did"]]
    rn = sum(r["real"]["net"] for r in did if r["real"] and "net" in r["real"]); dsim = sum(r["sim"]["net"] for r in did if r["sim"]); nsim = sum(r["sim"]["net"] for r in nod if r["sim"])
    txt = (f"通知 {len(rows)} 則 · 做 {len(did)} 筆 實際 {rn:+,}(同幾筆照規則模擬 {dsim:+,})· 沒做 {len(nod)} 則 模擬 {nsim:+,}"
           + (f" · 你的挑選 vs 全做:{rn - (dsim + nsim):+,}" if rows else "")
           + (lambda pk: f" · 做多前K黑(≤−0.45%){len(pk)} 則 模擬 {sum(r['sim']['net'] for r in pk):+,}(觀察中,加倍會再多這麼多)" if pk else "")([r for r in rows if r.get("sd") == 1 and r.get("pkb") is not None and r["pkb"] <= -0.452 and r["sim"]]))
    try:
        with open(d0 / f"{day}_review.json", "w", encoding="utf-8") as f: json.dump(dict(day=day, rows=rows, text=txt), f, ensure_ascii=False)
    except Exception: pass
    return rows, txt


def vnet_short(e, x, lots):
    return round((e - x) * 1000 * lots - ((e + x) * 1000 * lots * 0.001425 * 0.25 + e * 1000 * lots * 0.0015))



# ───────────────────────── v1(唯一判別式 v1,凍結版:Stock-logic test-unique-v1 studies/unique_v1/e5.py + alloc9.py,RECHK=1 SL=1 MODE=time)─────────────────────────
class OFReader:
    """逐筆 → 每檔每分鐘 [主動買, 主動賣](價 ≥ 委賣 = 買、價 ≤ 委買 = 賣;和 mk_of.py 同一套)。中繼 ticks_yuanta/<日>.csv 只讀新增的部分"""
    def __init__(self, tdir=None): self.tdir = Path(tdir) if tdir else HERE / "ticks_yuanta"; self.day = ""; self.off = 0; self.hdr = None; self.F = {}; self.rest = ""
    def update(self, day):
        if day != self.day: self.day = day; self.off = 0; self.hdr = None; self.F = {}; self.rest = ""
        f = self.tdir / f"{day}.csv"
        if not f.exists(): return self.F
        with open(f, "rb") as fh:
            fh.seek(self.off); data = fh.read(); self.off += len(data)
        txt = self.rest + data.decode("utf-8", "ignore"); lines = txt.split("\n"); self.rest = lines.pop()
        for ln in lines:
            ln = ln.strip("\r")
            if not ln: continue
            if self.hdr is None: self.hdr = ln.split(","); continue
            r = dict(zip(self.hdr, ln.split(",")))
            try: p = float(r["price"]); v = float(r["vol"]); b = float(r.get("bid") or 0); a = float(r.get("ask") or 0)
            except Exception: continue
            k = f"{r['code']}|{(r.get('time') or '')[:5]}"
            if a and p >= a: self.F.setdefault(k, [0.0, 0.0])[0] += v
            elif b and p <= b: self.F.setdefault(k, [0.0, 0.0])[1] += v
        return self.F


def _hm(m): return f"{m // 60:02d}:{m % 60:02d}"


def v1_day(day, cfg, upto="13:31", OF=None, codes=None, SL=1.0, sigs_out=None, done=None):
    """v1 到 upto(不含)為止:回傳主導$ 挑出的單 [{code,sd,t,e,lots,ov,xt,x,why}](xt None = 還在持倉)"""
    pday = prev_day(day, cfg)
    if not pday: return []
    OF = OF if OF is not None else {}
    tb_all = read_bars(day, cfg, upto)
    if codes is None:
        try: codes = json.load(open(HERE / "engine_data" / f"codes_{day}.json", encoding="utf-8"))["codes"]
        except Exception: codes = sorted(tb_all)
    pb_all = prev_bars(pday, codes)
    # 台指期:最近 4 天(≤ 今天)08:45~13:45
    tfs = sorted(f for f in (HERE / "kline_futures" / "TXF").glob("20??-??-??.csv") if f.stem <= day)[-4:]
    TB = {}
    for f in tfs:
        try:
            with open(f, encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    d = r.get("date") or f.stem; t = (r.get("time") or "")[:5]
                    if d <= day and "08:45" <= t <= "13:45" and not (d == day and t >= upto): TB[(d, t)] = (float(r["open"]), float(r["close"]))
        except Exception: pass
    TK = sorted(TB); TCL = [TB[k][1] for k in TK]; TKA = _ma(TCL, 10); TKB = _ma(TCL, 28)
    TC = {k[1]: TB[k][1] for k in TK if k[0] == day}
    if not TC: return []
    t0 = min(TC); op = TB[(day, t0)][0]
    TKi = {k: j for j, k in enumerate(TK)}
    def trend(t):
        p = mn(t) - 60; pt = _hm(p); base = TC.get(pt) if pt >= t0 else op
        return (TC.get(t) - base) if (t in TC and base) else 0
    def tx_rev(sd, t):
        tk = [k for k in TK if k[0] == day and k[1] <= t]
        if not tk: return None
        j = TKi[tk[-1]]
        if j < 29 or None in (TKA[j], TKB[j], TKA[j - 1], TKB[j - 1]): return None
        ta, tb, ta0, tb0 = TKA[j], TKB[j], TKA[j - 1], TKB[j - 1]
        return (abs(tb - ta) < abs(tb0 - ta0)) if sd * (tb - ta) > 0 else None
    def ofg(code, t): return OF.get(f"{code}|{t}", [0, 0])
    cand = []
    for code in codes:
        tb = tb_all.get(code) or []; pb = pb_all.get(code) or []
        if not tb or not pb: continue
        R = pb + tb; K = [("p", r[0]) for r in pb] + [("t", r[0]) for r in tb]
        C = [r[4] for r in R]; ka, kb = _ma(C, 10), _ma(C, 28)
        def ok_i(i): return K[i][0] == "t" and i >= 29 and None not in (ka[i], kb[i], ka[i - 1], kb[i - 1])
        # 09:30~09:45 基本規矩
        for sd in (1, -1):
            arm = False
            for i in range(len(R)):
                if not ok_i(i): continue
                a, b, a0, b0 = ka[i], kb[i], ka[i - 1], kb[i - 1]; o, h, l, c = R[i][1], R[i][2], R[i][3], R[i][4]; t = K[i][1]
                if sd * (a - b) <= 0: arm = False; continue
                if sd * (a0 - b0) <= 0 < sd * (a - b) and sd * (c - a) > 0: arm = True; continue
                hl = l if sd > 0 else h
                if arm and min(a, b) <= hl <= max(a, b) and sd * (c - C[i - 1]) > 0 and sd * (a - a0) > 0 and sd * (b - b0) > 0 and "09:30" <= t < "09:45":
                    arm = False; cand.append((code, sd, i, t, c, R, K, C, ka, kb))
        # 09:45~12:30 逆向位 → 乖離第一次縮小
        for sd in (1, -1):
            arm = False; wait = None
            for i in range(len(R)):
                if not ok_i(i): continue
                a, b, a0, b0 = ka[i], kb[i], ka[i - 1], kb[i - 1]; o, h, l, c = R[i][1], R[i][2], R[i][3], R[i][4]; t = K[i][1]
                if wait is not None:
                    if sd * (b - a) > 0 and abs(b - a) < abs(b0 - a0):
                        if mn(t) <= mn("13:10"): cand.append((code, sd, i, t, c, R, K, C, ka, kb))
                        wait = None; arm = False; continue
                    if sd * (b - a) <= 0: wait = None
                    continue
                if -sd * (a - b) <= 0: arm = False; continue
                if -sd * (a0 - b0) <= 0 < -sd * (a - b) and -sd * (c - a) > 0: arm = True; continue
                hl = h if sd > 0 else l
                if arm and min(a, b) <= hl <= max(a, b) and -sd * (c - C[i - 1]) > 0 and -sd * (a - a0) > 0 and -sd * (b - b0) > 0 and "09:45" <= t <= "12:30" \
                        and sd * trend(t) > (0.0 if sd > 0 else 0.001) * TC.get(t, 0): wait = t
    T = []
    for code, sd, i0, t, e, R, K, C, ka, kb in cand:
        if not tx_rev(sd, t): continue
        _np = sum(1 for k in K if k[0] == "p")
        if _np and not iron1_ok(sd, e, R[_np - 1][4]): continue   # 2026-12-11 鐵律 ① 進場範圍
        b = s = 0.0
        for dd in range(3):
            x_, y_ = ofg(code, _hm(mn(t) - dd)); b += x_; s += y_
        if sd < 0: b, s = s, b
        if not (s >= 2 * b and s > 0): continue
        if sigs_out is not None: sigs_out.append(dict(code=code, sd=sd, t=t, e=e))
        x = None; xt = None; why = ""; pend = None
        for i in range(i0 + 1, len(R)):
            tq = K[i][1]; h, l, c = R[i][2], R[i][3], R[i][4]
            if tq >= IMP_EXIT_HM: x = c; xt = tq; why = IMP_EXIT_HM; break
            if pend:
                kind, ref = pend; pend = None
                if (kind == "sl" and sd * (c / e - 1) * 100 <= -SL) or (kind == "ka" and sd * (ka[i] - kb[i]) < 0) or (kind == "vp" and (c <= ref if sd > 0 else c >= ref)):
                    x = c; xt = tq; why = {"sl": "停損", "ka": "Ka 反穿 Kb", "vp": "量大價不破"}[kind]; break
            if SL and sd * ((l if sd > 0 else h) / e - 1) * 100 <= -SL: pend = ("sl", 0); continue
            if sd * (ka[i - 1] - kb[i - 1]) >= 0 > sd * (ka[i] - kb[i]): pend = ("ka", 0); continue
            if i - i0 < 5: continue
            bb, ss = ofg(code, tq); pbv = [ofg(code, K[q][1]) for q in range(i - 10, i)]; avb = sum(p[0] for p in pbv) / 10; avs = sum(p[1] for p in pbv) / 10
            ph = max(R[q][2] for q in range(i - 5, i)); pl = min(R[q][3] for q in range(i - 5, i))
            if (sd > 0 and bb >= 2 * ss and bb >= 2 * avb and h <= ph) or (sd < 0 and ss >= 2 * bb and ss >= 2 * avs and l >= pl): pend = ("vp", ph if sd > 0 else pl); continue
        T.append(dict(code=code, sd=sd, t=t, e=e, xt=xt, x=x, why=why))
    T.sort(key=lambda r: (r["t"], not NEW(r["e"]), r["code"]))
    openp = []; taken = []; done = set(done or ())
    for r in T:
        openp = [p for p in openp if p["xt"] is None or p["xt"] > r["t"]]
        if any(p["code"] == r["code"] for p in openp): continue
        if (r["code"], r["sd"]) in done: continue   # 2026-12-11 14:04 使用者「改」:一檔一天最多一多一空(v1 / 扎空 / 扎多 合算)
        done.add((r["code"], r["sd"]))
        lots = NEW(r["e"]); ov = False
        if not lots:
            if r["e"] * 1000 <= 400000 and len(openp) < 4 and not any(p["ov"] for p in openp): lots = 1; ov = True
            else: continue
        if len(openp) >= 7 - (1 if any(p["ov"] for p in openp) else 0): continue
        r = dict(r, lots=lots, ov=ov, sl=round(r["e"] * (1 - r["sd"] * SL / 100), 2)); openp.append(r); taken.append(r)
    return taken


def vnet(sd, e, x, lots):
    sell = x if sd > 0 else e
    return round(sd * (x - e) * 1000 * lots - ((e + x) * 1000 * lots * 0.001425 * 0.25 + sell * 1000 * lots * 0.0015))

class ZKLive:
    """扎空 + v1 盤中通知(只推雲端)。狀態 engine_data/zk_<日>.json:{"in": {鍵: …}, "out": {鍵: …}},鍵 = 標籤|代碼|進場那根"""
    def __init__(self, eng, cfg, log):
        self.eng = eng; self.cfg = cfg; self.log = log; self.day = ""; self.st = {"in": {}, "out": {}}; self.ofr = OFReader(cfg.get("TICK_DIR")); self.prevc = {}

    def _sf(self): return HERE / "engine_data" / f"zk_{self.day}.json"

    def _load(self):
        try: self.st = json.load(open(self._sf(), encoding="utf-8"))
        except Exception: self.st = {"in": {}, "out": {}}

    def _save(self):
        try:
            p = self._sf(); tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(self.st, ensure_ascii=False), encoding="utf-8"); os.replace(tmp, p)
        except Exception as e: self.log("[扎空/v1] 狀態存檔失敗", repr(e))

    def _send(self, it):
        try: return bool(self.eng._cloud_send(it, None))
        except Exception as e: self.log("[扎空/v1] 推通知失敗", repr(e)); return False

    def notify(self, day, now_hm, taken, label):
        names = getattr(self.eng, "names", {}) or {}
        for r in taken:
            sd = r.get("sd", -1); side = "做多" if sd > 0 else "做空"; k = f"{label}|{r['code']}|{r['t']}"; nm = names.get(r["code"], r["code"])
            if k not in self.st["in"]:
                if mn(now_hm) - mn(r["t"]) > 3: self.st["in"][k] = {"late": 1}; self._save(); self.log(f"[{label}] {k} 太晚才算到(現在 {now_hm}),不推"); continue
                it = {"d": day, "t": now_hm, "title": f"{nm} {r['code']} {side}進場 {r['e']:.2f}", "kind": "long" if sd > 0 else "short", "key": k,
                      "body": f"{r['t']} {'多' if sd > 0 else '空'} · 停損 {r['sl']:.2f} · {'超額' if r['ov'] else str(r['lots']) + '張'} · {label}"}
                if self._send(it): self.st["in"][k] = {"lots": r["lots"], "ov": r["ov"], "e": r["e"], "sd": sd}; self._save(); self.log(f"[{label}] 進場 {nm} {r['code']} {side} {r['t']} {r['e']}")
            if r.get("xt") and k in self.st["in"] and not self.st["in"][k].get("late") and k not in self.st["out"]:
                pl = sd * (r["x"] - r["e"]) / r["e"] * 100; why = r["why"]; net = vnet(sd, r["e"], r["x"], r["lots"])
                title = (f"⚠⚠ {nm} {r['code']} {why} {pl:+.1f}% 立即平倉" if net <= 0 else f"✅ {nm} {r['code']} {why} {pl:+.1f}%")
                it = {"d": day, "t": now_hm, "title": title, "kind": "loss" if net <= 0 else "profit", "key": f"{k}|出", "pos": k,
                      "body": f"{r['xt']} {side} {r['t']} 進 {r['e']:.2f} → 現價 {r['x']:.2f} · {'超額' if r['ov'] else str(r['lots']) + '張'} · {label}"}
                if self._send(it):
                    self.st["out"][k] = {"x": r["x"], "xt": r["xt"], "net": net}; self._save(); self.log(f"[{label}] 出場 {nm} {r['code']} {r['xt']} {r['x']} {why} {net:+,}")

    def notify_sigs(self, day, now_hm, sigs, label, rank_fn, word="訊號", cap=0, grp=""):   # 2026-12-18 grp="F" = 改進版加速(自己一組:鍵 / 一天一次都和一般改進版分開)
        """2026-12-11 00:57 使用者「v1跟扎空 訊號一出 就通知 掙扎跟進場不用」「監控區裡 當下交易量最高的前15檔股票有訊號再通知」「其他不用」:
        訊號那根收完就推;只推那時當日累計成交量前 TOPN 檔(監控區 = codes_<日>.json)。kind = sig(App 不當成部位卡、看盤版 / 夥伴版不推)"""
        pend = []   # 2026-12-17 ② 改進版:這一輪先把本機通知檔全部寫好,最後才一則一則推雲端
        if getattr(self, "_imp_noted_d", None) != day: self._imp_noted_d = day; self._imp_noted = {}; self._imp_nw = set()   # 2026-12-17 ② 今天已寫進本機通知檔的改進版(推雲端失敗下一輪重推時不重寫)
        names = getattr(self.eng, "names", {}) or {}; S = self.st.setdefault("sig", {})
        for r in sorted(sigs, key=lambda r: r["t"]):
            k = f"{label}{grp}|{r['code']}|{r['t']}"
            if k in S: continue
            _gg = label == "改進版" and not grp and IMP_GG_ADD and r["sd"] < 0 and not r.get("nw")   # 2026-12-20 15:21 使用者「改」:原空只算之前的原空(新空推過不佔原空這一則,讓中繼能加碼新空)
            _ggx = (lambda kk, nw_: not (_gg and nw_))
            if cap and sum(1 for kk, vv in S.items() if kk.startswith(f"{label}{grp}|{r['code']}|") and "rk" in vv and vv.get("sd") == r["sd"] and _ggx(kk, vv.get("nw"))) + (sum(1 for kk, sd_ in self._imp_noted.items() if label == "改進版" and kk != k and kk not in S and kk.startswith(f"{label}{grp}|{r['code']}|") and sd_ == r["sd"] and _ggx(kk, kk in self._imp_nw))) >= cap:   # 2026-12-17 ② 已寫本機、還沒推上雲端的也算   # 2026-12-12 12:56 使用者「一檔最多二次」「同方向只一通」:同一檔同方向只推 cap 次(預設 1 → 一檔最多一多一空)
                S[k] = {"cap": 1}; continue
            if label != "改進版" and not (IRON_FROM <= r["t"] <= IRON_TO): S[k] = {"iron3": 1}; continue   # 2026-12-11 11:37 使用者「套」:鐵律 ③ 進場時間 09:30~12:30,範圍外的訊號不推;2026-12-12 改進版照自己的 09:15~12:45(16:33「改進版 進場時間 改為9.15到12.45」、16:38 強制進場不受 ③)
            if mn(now_hm) - mn(r["t"]) > 3: S[k] = {"late": 1}; continue
            rk = r.get("rk0") or rank_fn(r["code"], r["t"])   # 2026-12-18 加速空等確認:名次用訊號那根的(和回測一樣)
            if not rk: S[k] = {"top": 0}; continue
            # 2026-12-11 11:33 使用者「通知沒有套鐵律1 連快跌停也在通知」:鐵律 ① 進場範圍(對昨收)做多 −5%~+7%、做空 −7%~+5%,範圍外的訊號不推
            y = float((getattr(self.eng, "prev", {}) or {}).get(r["code"]) or 0) or self.prevc.get(r["code"], 0)
            if not y > 0: S[k] = {"noprev": 1}; self.log(f"[{label}] {r['code']} {r['t']} 缺昨收,鐵律 ① 沒辦法檢查,不推"); continue
            pct = (r["e"] / y - 1) * 100
            if label != "改進版" and ((r["sd"] > 0 and not (-IRON_PCT <= pct <= IRON_FAV)) or (r["sd"] < 0 and not (-IRON_FAV <= pct <= IRON_PCT))):   # 2026-12-13 15:27 使用者「解鎖 改」:改進版不套鐵律 ①(範圍照 imp_sigs:做多 −9.5%~+7% 且超過 ±7% 只認爆量紅 K、做空 ±7%;台玻 12/11 10:57 −8.0% 才會通知)
                S[k] = {"iron1": round(pct, 2)}; self.log(f"[{label}] {r['code']} {r['t']} 離昨收 {pct:+.1f}% 超出鐵律 ① 範圍,不推"); continue
            # 2026-12-11 11:37 使用者「套」:鐵律 ⑧(台指期方向 60 分、台指期 vs 加權強弱 0.7%、急彈不做空 / 急殺不做多、空單離今低、缺資料不發)
            # 用引擎同一套 tx_ok,照判別式 ENGINE_SIG_TXRS(預設判一)的 ⑧ 設定判;引擎沒有 tx_ok / 出錯 = 不推
            if label != "改進版":   # 2026-12-13 17:20 使用者「解鎖 改」:改進版通知不套鐵律 ⑧(大盤只看改進版自己的條件:做多加權 60 分 / 大跌止跌;8 天前 15 名套 ⑧ 合計 +45,903 → +26,380,12/11 華經 10:56、台玻 10:57 都被 ⑧ 擋)
                fn = getattr(self.eng, "tx_ok", None); rs = str(self.cfg.get("ENGINE_SIG_TXRS", "一") or "一")
                try: ok8 = bool(fn and fn(rs, r["code"], r["t"], r["sd"]))
                except Exception as e: ok8 = False; self.log(f"[{label}] {r['code']} {r['t']} ⑧ 檢查出錯", repr(e))
                if not ok8: S[k] = {"iron8": 1}; self.log(f"[{label}] {r['code']} {r['t']} 鐵律 ⑧ 沒過,不推"); continue
            sd = r["sd"]; nm = names.get(r["code"], r["code"]); side = "做多" if sd > 0 else "做空"
            it = {"d": day, "t": now_hm, "title": f"{nm} {r['code']} {label}{word} {side} {r['e']:.2f}", "kind": "sig", "key": k + "|" + word,
                  "body": f"{r['t']} {'多' if sd > 0 else '空'}{word} {r['e']:.2f} · " + (f"訊號 {r['sig']} · " if r.get("sig") else "") + f"成交量第 {rk} · {label}{word}" + (f" · 加碼×{int(r['mul'])}" if int(r.get("mul", 1) or 1) > 1 else "") + (" · 新多 停損3% 停利4%" if r.get("nw") and sd > 0 else "") + ((" · 速多" if r["sd"] > 0 else " · 速空") if grp else "") + ((f" · {r['grade']}級 爆量{r.get('gvr', 0)}倍{'✓' if r.get('gsurge') else '✗'} 大跌止跌{'✓' if r.get('gdn') else '✗'}" if sd > 0 else f" · {r['grade']}級 Kb剛轉{'✓' if r.get('gkb') else '✗'} OBV有力{'✓' if r.get('gobv') else '✗'}") if r.get("grade") else "")}   # 2026-12-13 15:07 做多兩級(爆量 / 大跌止跌)   # 2026-12-12 改進版帶訊號時間(手機彈出視窗畫訊號虛線)
            if label == "改進版" and k in self._imp_noted: pend.append((k, it, r, rk, nm, side)); continue   # 已寫過本機(上一輪推雲端失敗)→ 只重推
            if label == "改進版":   # 2026-12-17 19:xx 使用者「1,2 改這二項」②:先寫本機通知檔(中繼馬上自動進場),再推手機;原本要等推雲端成功(網路來回,失敗重試每次等 2 秒)才寫
                fill_only = str(self.cfg.get("IMP_NOTIFY_AFTER_FILL", "1")) != "0"   # 2026-12-17 20:5x 使用者「已經是自動交易 先改 要元大確定已經成交 再發通知 監控區」:引擎不推,中繼元大成交後才推這張卡
                self._imp_noted[k] = r["sd"]; (self._imp_nw.add(k) if r.get("nw") else None); imp_note(day, {"t": r["t"], "sig": r.get("sig", ""), "code": r["code"], "name": nm, "sd": sd, "e": r["e"], "rk": rk, "sent": now_hm, "mul": int(r.get("mul", 1) or 1), "pkb": r.get("pkb"), "nw": bool(r.get("nw")), **({"ggx": True} if r.get("ggx") else {}), **({"brup": True} if r.get("brup") else {}), **({"ob": True} if r.get("ob") else {}), **({"dly": r["dly"]} if r.get("dly") else {}), **({"fast": True} if grp else {}), **({"card": it} if fill_only else {})})
                if fill_only: S[k] = {"rk": rk, "e": r["e"], "sd": r["sd"], "fill": 1, **({"nw": 1} if r.get("nw") else {})}; self.log(f"[{label}] {word} {nm} {r['code']} {side} {r['t']} {r['e']} 量第{rk}(交給中繼,元大成交後才推)")
                else: pend.append((k, it, r, rk, nm, side))
                continue
            if self._send(it):
                S[k] = {"rk": rk, "e": r["e"], "sd": r["sd"], **({"nw": 1} if r.get("nw") else {})}; self.log(f"[{label}] {word} {nm} {r['code']} {side} {r['t']} {r['e']} 量第{rk}")
        for k, it, r, rk, nm, side in pend:   # 改進版:本機通知檔都寫好了,才推雲端(手機)
            if self._send(it):
                S[k] = {"rk": rk, "e": r["e"], "sd": r["sd"], **({"nw": 1} if r.get("nw") else {})}; self.log(f"[{label}] {word} {nm} {r['code']} {side} {r['t']} {r['e']} 量第{rk}")
        self._save()

    def round(self, day, now_hm):
        """now_hm = 現在這分鐘(還在形成;只用 < now_hm 的 K)"""
        if day != self.day: self.day = day; self._load()
        topn = int(self.cfg.get("ENGINE_SIG_TOPN", 15) or 15); trade = str(self.cfg.get("ENGINE_ZK_TRADE_NOTIFY", "0")) == "1"
        cap = int(self.cfg.get("ENGINE_SIG_CAP", 1) or 0)   # 2026-12-12 12:56 使用者「V1跟扎空 也是一樣 一檔最多二次」「同方向只一通」:扎空 / v1 / 改進版各自,同一檔同方向一天只推 1 次(一檔最多一多一空 = 2 次);0 = 不限
        try:
            try: codes = set(json.load(open(HERE / "engine_data" / f"codes_{day}.json", encoding="utf-8"))["codes"])
            except Exception: codes = None
            TB = read_bars(day, self.cfg, now_hm); CV = {}
            if getattr(self, "_pcday", "") != day:
                self._pcday = day; self.prevc = {}
                try:
                    pd_ = prev_day(day, self.cfg)
                    if pd_: self.prevc = {c: rows[-1][4] for c, rows in prev_bars(pd_, sorted(codes or TB)).items() if rows}
                except Exception as e: self.log("[扎空/v1] 昨收讀不到", repr(e))
            for code, rows in TB.items():
                if codes is not None and code not in codes: continue
                s = 0.0
                for r in rows: s += r[5]; CV[(code, r[0])] = s
            cache = {}
            def rank_fn(code, t, n=None):
                n = n or topn
                if (t, n) not in cache:
                    vs = sorted(((v, c) for (c, tt), v in CV.items() if tt == t), reverse=True)[:n]; cache[(t, n)] = {c: j + 1 for j, (_, c) in enumerate(vs)}
                return cache[(t, n)].get(code, 0)
            imp_n = int(self.cfg.get("ENGINE_IMP_TOPN", 30) or 30)   # 2026-12-14 21:40 使用者「改成前30」(20:56「前15 改 前20」):改進版通知改成當下累計成交量前 30 檔(扎空 / v1 照 ENGINE_SIG_TOPN)
            rank_imp = lambda code, t: rank_fn(code, t, imp_n)
        except Exception as e: self.log("[扎空/v1] 成交量排名出錯", repr(e)); return
        # 2026-12-17 19:xx 使用者「改 加快改進版進場速度 1~3」② 改進版排第一個算(會自動下單),扎空 / v1(只通知)排後面
        if str(self.cfg.get("ENGINE_IMP", "1")) == "1":   # 2026-12-12 12:53 使用者「一樣前15名 一檔只最多通知二次 改以進場為通知」:改進版進場點通知(前 TOPN 檔 + 鐵律 ①③⑧ + 晚 3 分不推,一檔一天最多推 2 次)
            try: self.notify_sigs(day, now_hm, imp_day(day, self.cfg, upto=now_hm, codes=sorted(codes) if codes else None), "改進版", rank_imp, word="進場", cap=cap)
            except Exception as e: self.log("[改進版] 這輪出錯", repr(e))
            if str(self.cfg.get("ENGINE_IMP_FAST", "1")) == "1":   # 2026-12-18 19:57 使用者「解鎖改」:改進版加速(自己一組,中繼自動進場同時 ≤ 5 檔)
                try: self.notify_sigs(day, now_hm, imp_fast_day(day, self.cfg, upto=now_hm, codes=sorted(codes) if codes else None), "改進版", rank_imp, word="進場", cap=cap, grp="F")
                except Exception as e: self.log("[改進版加速] 這輪出錯", repr(e))
        zk_done = set()   # 2026-12-11 14:04 使用者「改」:一檔一天最多一多一空 —— 扎空做過空的股票,v1 不再做空
        if str(self.cfg.get("ENGINE_ZK", "0")) == "1":   # 2026-12-17 18:2x 使用者「先關閉 扎空 v1 通知 避免干擾」:預設關(bridge.env 寫 =1 才開)
            try:
                sg = []; T = zk_day(day, self.cfg, upto=now_hm, sigs_out=sg); self.notify_sigs(day, now_hm, sg, LABEL, rank_fn, cap=cap)
                zk_done = {(r["code"], -1) for r in T}
                if trade: self.notify(day, now_hm, [dict(r, sd=-1) for r in T], LABEL)
            except Exception as e: self.log("[扎空] 這輪出錯", repr(e))
        if str(self.cfg.get("ENGINE_V1", "0")) == "1":   # 2026-12-17 18:2x 使用者「先關閉 扎空 v1 通知 避免干擾」:預設關(bridge.env 寫 =1 才開)
            try:
                sg = []; T = v1_day(day, self.cfg, upto=now_hm, OF=self.ofr.update(day), sigs_out=sg, done=zk_done); self.notify_sigs(day, now_hm, sg, "v1", rank_fn, cap=cap)
                if trade: self.notify(day, now_hm, T, "v1")
            except Exception as e: self.log("[v1] 這輪出錯", repr(e))


IMP_FAST_TX = 0.1     # 2026-12-18 19:57 使用者「解鎖改」(加速版):加速多要台指期強過加權 > 0.1 個百分點(都對昨收)
IMP_FAST_BR = 0.20    # 加速空要寬度 > 20%,且加權還沒突破 09:00~09:04 的高點(開高走低)
IMP_FAST_LBR = 0.85   # 2026-12-18 20:37 使用者「改」:加速多只在寬度 < 85% 才做(≥85% 交給新多;11/26 開高震盪寬度 90~97% 加速多 9 筆贏 1;22 天 +40,380 → +55,714)
IMP_FAST_BR15 = 10.0   # 2026-12-20 18:19 使用者「改」(「速多 勝率 76% 太低」「找出輸單」):速多加速點那根,寬度近 15 分(含那根往前 16 個點)掉 ≥10 點 → 這筆不做(這檔今天不再速多);邏輯:市場上漲家數正在快速退潮,逆著大盤轉弱加速買進;速多輸最多 4 筆 台塑 / 所羅門 12/14(−13.3)、長榮航 / 中華電 11/23(−36.5 / −40.4),贏單最多掉 5.8 點,門檻 6~12 結果相同;22 天 16 天 +6,482、前 6 天 +7,121,0 天變差(規則本身 +7,811、其餘名額連鎖);None = 關
IMP_FAST_SW = 30   # 2026-12-18 21:04 使用者「那就加」:加速空訊號出來先不進,等收 Kb 下、Ka < Kb、OBV < Ob 才空;30 分內沒成立就不做(22 天 +21,196、變差 2 天都小)
IMP_FAST_ADD = True   # 2026-12-18 21:35 使用者「要」:速單還抱著時同檔同方向一般訊號 → 合併加碼(不佔名額;出場照一般單規則、均價、從加碼那根起算)
IMP_NS_WARN = (10, 0.5, -2.0)   # 2026-12-20 00:17 使用者「改」(新空 贏輸單參數變化、延緩平倉、加 Ob 角度):新空進場那根後第 10 分(要今天第 30 根以後):比大盤強(個股漲幅 − 加權漲幅,從進場那根起)≥0.5% 且 OBV−Oc ÷ 進場前 30 根均量 >−2 且 Ob(OBV 10 均)比 5 根前高 → 警訊,之後回到進場價(那根收盤)就出;22 天 16 天 +8,193、前 6 天 +1,500、0 天變差(11/19、12/02、12/10);None = 關
def imp_ns_warn(tb, ix, t0, n=None):
    """新空 10 分警訊(IMP_NS_WARN):tb = 今天 1 分 K、ix = imp_ix(day)、t0 = 進場那根;回 (警訊?, 進場那根收盤) / None(還不能判)"""
    try:
        W = IMP_NS_WARN
        if not W or not ix: return (False, None)
        T = [r[0] for r in tb]; i = T.index(t0); q = next((k for k in range(i + 1, len(T)) if mn(T[k]) - mn(t0) == W[0]), None)
        if q is None: return None if (not T or mn(T[-1]) - mn(t0) < W[0]) else (False, tb[i][4])
        e = tb[i][4]
        if q < 30: return (False, e)
        c = [r[4] for r in tb]; O = [0.0]
        for k in range(1, q + 1): O.append(O[-1] + (tb[k][5] if c[k] > c[k - 1] else -tb[k][5] if c[k] < c[k - 1] else 0))
        a30 = sum(r[5] for r in tb[max(0, i - 30):i]) / max(1, min(30, i)) or 1
        wob = (O[q] - sum(O[q - 27:q + 1]) / 28) / a30
        ts, m = ix; a = [x for x in ts if x <= T[i]]; b = [x for x in ts if x <= T[q]]
        if not (a and b): return (False, e)
        rs = (c[q] / e - 1) * 100 - (m[b[-1]] - m[a[-1]])
        obu = sum(O[q - 9:q + 1]) > sum(O[q - 14:q - 4])
        return (rs >= W[1] and wob > W[2] and obu, e)
    except Exception: return (False, None)
def _ixc(day):
    return imp_ix(day)
IMP_NL_TXW = (-0.2, 0.9)   # 2026-12-20 03:03 使用者「改」(12/01 線索「台指期一整天都比加權弱」「是線索 卻不是絕對」「台指期要低於大盤 又寬度大於85 不多見」):新多進場那根 台指期% − 加權%(都對昨收)≤ −0.2 時,只做 Ka 離 Kb ≥ 0.9% 的(強勢股),其他不做;22 天只有 12/01 觸發(新多 10 筆 → 做定穎 +6,132、華經 +5,278,不做萬海 +5,553 與 7 筆輸單 −10,451),16 天 +4,739、前 6 天 0;放寬到 ≤ −0.1 / ≤ 0 會讓 12/08、12/09、12/15、12/17 變差;None = 關
IMP_OL_BRUP = 9.0   # 2026-12-26 12:22 使用者「改」(虛擬A 究極檢討;11/27~12/24 實跑 只擋開新倉:不限額 +7,314 0 誤砍、主導 +295 = 規則本身 +4,499 / 連鎖 −4,204):原多訊號那根 寬度比 5 分前拉高 ≥ 9 點 → 這筆不做(寬度急拉的假新高);研究:贏單最多 +6.2、擋到輸單 +12.6~+14.7(12/22 2355、12/08 1301 / 6505);None = 關
def imp_ol_brup(BR, t):
    """IMP_OL_BRUP:t 的寬度 − 5 分前寬度(百分點)≥ IMP_OL_BRUP → True;缺資料 → False"""
    try:
        if IMP_OL_BRUP is None or not BR: return False
        ks = [k for k in BR if k <= t]
        if not ks: return False
        k0 = [k for k in ks if mn(k) <= mn(t) - 5]
        if not k0: return False
        return (BR[max(ks)] - BR[max(k0)]) * 100 >= IMP_OL_BRUP
    except Exception: return False
IMP_NS_KAUP = (0.65, 0.1)   # 2026-12-26 12:47 使用者「改」(究極檢討 再找 ①;11/27~12/24 實跑 主導 +10,033 0 誤砍 = 擋 12/23 啟碁 −9,118、敬鵬 −390、12/15 華經 −1,519,連鎖兆赫多 −994;不限額 −143 = 規則本身 +11,409、連鎖 12/09 台玻沒空改做多停損 −11,552):新空開新倉,訊號前一根 Ka 斜(Ka10 比 5 根前 %)比 5 根前加速 ≥ [0] 且 前一根比 10 根前漲 ≥ [1]% → 這筆不做(漲勢中的回檔,空了被軋);None = 關
def imp_ns_kaup(tb, pb, t):
    """IMP_NS_KAUP:用 t 的前一根算 Ka斜變化5 與 前10;缺資料 → False"""
    try:
        if IMP_NS_KAUP is None or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        j = len(pb or []) + T.index(t) - 1; c = [r[4] for r in R]
        if j < 25: return False
        ma = lambda k: sum(c[k - 9:k + 1]) / 10
        ks = lambda k: (ma(k) / ma(k - 5) - 1) * 100
        return ks(j) - ks(j - 5) >= IMP_NS_KAUP[0] and (c[j] / c[j - 10] - 1) * 100 >= IMP_NS_KAUP[1]
    except Exception: return False
IMP_OS_LOWOB = (-0.295, -1.15)   # 2026-12-26 13:05 使用者「改」(究極檢討 再找 ②;11/27~12/24 實跑 不限額 +1,879、主導 +6,083 = 擋 12/22 零壹 3029 −1,879 + 連鎖華電網空 +4,204,0 誤砍):原空開新倉,訊號前一根 離 Ka ≤ [0]% 且 (Ob − Oc) ÷ 前 30 根均量 ≤ [1](已跌破 Ka、量能也已轉弱 = 空在低點)→ 這筆不做;None = 關
def imp_os_lowob(tb, pb, t):
    """IMP_OS_LOWOB:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_OS_LOWOB is None or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        j = len(pb or []) + T.index(t) - 1; c = [r[4] for r in R]; v = [r[5] for r in R]
        if j < 31: return False
        O = [0.0]
        for k in range(1, j + 1): O.append(O[-1] + (v[k] if c[k] > c[k - 1] else -v[k] if c[k] < c[k - 1] else 0))
        ka = sum(c[j - 9:j + 1]) / 10; ob = sum(O[j - 9:j + 1]) / 10; oc = sum(O[j - 27:j + 1]) / 28; a30 = sum(v[j - 30:j]) / 30 or 1
        return (c[j] / ka - 1) * 100 <= IMP_OS_LOWOB[0] and (ob - oc) / a30 <= IMP_OS_LOWOB[1]
    except Exception: return False
IMP_OL_VWUP = 0.5   # 2026-12-26 13:31 使用者「改」(究極檢討 再找 ③;11/27~12/24 實跑 不限額 +1,114、主導 +3,696 = 擋 12/15 協易機 4533 −1,114 + 連鎖南亞空 +2,582,0 誤砍):原多開新倉,訊號前一根 VWAP 比 5 根前漲 ≥ 0.5%(今天均價已被急拉 = 追高)→ 這筆不做;None = 關
def imp_ol_vwup(tb, t):
    """IMP_OL_VWUP:VWAP = 今天到那根 Σ收盤×量 ÷ Σ量;用 t 的前一根和再 5 根前比;缺資料 → False"""
    try:
        if IMP_OL_VWUP is None or not tb: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        j = T.index(t) - 1
        if j < 5: return False
        pv = vv = 0.0; W = []
        for r in tb[:j + 1]: pv += r[4] * r[5]; vv += r[5]; W.append(pv / vv if vv else r[4])
        return W[j - 5] > 0 and (W[j] / W[j - 5] - 1) * 100 >= IMP_OL_VWUP
    except Exception: return False
IMP_NS_OBLO = (-1.32, -1.75)   # 2026-12-26 13:56 使用者「1 改」(究極檢討 第二輪 ①;11/27~12/24 實跑 不限額 +1,989 = 擋 12/24 敬鵬 2355 −1,587、南亞 1303 −402,主導 0,0 誤砍):新空開新倉,訊號前一根 Oa 斜((OBV − 5 根前 OBV)÷ 前 30 根均量)≤ [0] 且 比加權今(個股對昨收 − 加權對昨收)≤ [1]%(量能已崩、今天已比大盤弱很多 = 追空在低點)→ 這筆不做;None = 關
def imp_ns_oblo(ix, tb, pb, t):
    """IMP_NS_OBLO:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_NS_OBLO is None or not tb or not pb or not ix or not pb[-1][4]: return False
        R = pb + tb; T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1
        if q < 0: return False
        j = len(pb) + q; c = [r[4] for r in R]; v = [r[5] for r in R]
        if j < 31: return False
        O = [0.0]
        for k in range(1, j + 1): O.append(O[-1] + (v[k] if c[k] > c[k - 1] else -v[k] if c[k] < c[k - 1] else 0))
        a30 = sum(v[j - 30:j]) / 30 or 1
        ks = [k for k in ix[1] if k <= T[q]]
        if not ks: return False
        rs = (c[j] / pb[-1][4] - 1) * 100 - ix[1][max(ks)]
        return (O[j] - O[j - 5]) / a30 <= IMP_NS_OBLO[0] and rs <= IMP_NS_OBLO[1]
    except Exception: return False
IMP_FL_WIDE = (0.343, 0.626)   # 2026-12-26 14:03 使用者「改」(究極檢討 第二輪 ②;11/27~12/24 實跑 不限額 +5,803、主導 +14,581,規則本身擋 6 筆全輸 0 誤砍:12/07 定穎 −3,325 友達 −163 群創 −221、12/08 台塑 −1,007 / −407、12/24 華通 −394):速多開新倉,訊號前一根 K 振幅 ≤ [0]% 且 Ka 離 Kb 比 5 根前擴大 ≥ [1] 個百分點(開口已拉很大、這根卻沒力 = 漲多追價)→ 這筆不做;None = 關
def imp_fl_wide(tb, pb, t):
    """IMP_FL_WIDE:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_FL_WIDE is None or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        j = len(pb or []) + T.index(t) - 1; c = [r[4] for r in R]
        if j < 34 or not c[j - 1]: return False
        ma = lambda k, m: sum(c[k - m + 1:k + 1]) / m
        kk = lambda k: (ma(k, 10) / ma(k, 28) - 1) * 100
        amp = (R[j][2] - R[j][3]) / c[j - 1] * 100
        return amp <= IMP_FL_WIDE[0] and kk(j) - kk(j - 5) >= IMP_FL_WIDE[1]
    except Exception: return False
IMP_OS_HIKB = (3.83, 0.097)   # 2026-12-26 14:14 使用者「改」(究極檢討 第二輪 ③;11/27~12/24 實跑 不限額 +3,103 = 擋 12/10 台玻 1802 −3,103,主導 0,0 誤砍):原空開新倉,訊號前一根 離今高(今高 ÷ 收盤 − 1)≥ [0]% 且 Kb 斜比 5 根前轉強 ≥ [1](已跌一大段、Kb 開始翻上)→ 這筆不做;None = 關
def imp_os_hikb(tb, pb, t):
    """IMP_OS_HIKB:用 t 的前一根;今高只算今天;缺資料 → False"""
    try:
        if IMP_OS_HIKB is None or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1; j = len(pb or []) + q; c = [r[4] for r in R]
        if q < 0 or j < 38: return False
        dh = max(r[2] for r in tb[:q + 1])
        kb = lambda k: sum(c[k - 27:k + 1]) / 28
        ks = lambda k: (kb(k) / kb(k - 5) - 1) * 100
        return (dh / c[j] - 1) * 100 >= IMP_OS_HIKB[0] and ks(j) - ks(j - 5) >= IMP_OS_HIKB[1]
    except Exception: return False
IMP_NL_FUTK = (0.123, 0.644)   # 2026-12-26 14:32 使用者「改」(究極檢討 第三輪 ①;11/27~12/24 實跑 不限額 +16,597、主導 +18,732,規則本身擋的全是輸單 0 誤砍:11/30 鴻海 −498、12/01 友達 −2,126、12/09 台玻 −5,776×2、12/17 世紀 −140、12/21 台玻 −1,259):新多開新倉,訊號前一根 (台指期% − 加權%) 比 15 分前擴大 ≥ [0](期貨領漲)且 那根 K 振幅 ÷ 今天前 20 根平均振幅 ≤ [1](個股自己沒力)→ 這筆不做;None = 關
def imp_nl_futk(tx, ix, tb, pb, t):
    """IMP_NL_FUTK:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_NL_FUTK is None or not tx or not ix or not tb: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1
        if q < 5: return False
        y, cur = tx; ts, m = ix
        def sp(u):
            a = [k for k in cur if k <= u]; b = [k for k in m if k <= u]
            return None if not a or not b or not y else (cur[max(a)] / y - 1) * 100 - m[max(b)]
        tq = T[q]; t15 = f"{(mn(tq) - 15) // 60:02d}:{(mn(tq) - 15) % 60:02d}"
        s0, s15 = sp(tq), sp(t15)
        if s0 is None or s15 is None: return False
        y0 = pb[-1][4] if pb else None
        amp = lambda i: (tb[i][2] - tb[i][3]) / (tb[i - 1][4] if i else y0) * 100 if (tb[i - 1][4] if i else y0) else None
        pa = [amp(i) for i in range(max(0, q - 20), q)]; pa = [x for x in pa if x is not None]
        a0 = amp(q)
        if a0 is None or len(pa) < 5 or sum(pa) <= 0: return False
        return s0 - s15 >= IMP_NL_FUTK[0] and a0 / (sum(pa) / len(pa)) <= IMP_NL_FUTK[1]
    except Exception: return False
IMP_NL_OBVW = (-0.777, -0.822)   # 2026-12-26 16:53 使用者「改」(究極檢討 第四輪 ①;11/27~12/24 實跑 不限額 +6,299、主導 +3,322 = 擋 12/17 資通 2471 −3,322、大聯大 3702 −2,977,0 誤砍):新多 前一根 OBV減Oc ≤ [0](OBV 跌破長線,÷30 根均量)且 離VWAP ≤ [1]% → 不做(主動買盤沒進來、股價在均價下);None = 關
def imp_nl_obvw(tb, pb, t):
    """IMP_NL_OBVW:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_NL_OBVW is None or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1; j = len(pb or []) + q; c = [r[4] for r in R]; v = [r[5] for r in R]
        if q < 0 or j < 30: return False
        O = [0.0]
        for k in range(1, j + 1): O.append(O[-1] + (v[k] if c[k] > c[k - 1] else -v[k] if c[k] < c[k - 1] else 0))
        a30 = sum(v[j - 30:j]) / 30 or 1
        pv = sum(r[4] * r[5] for r in tb[:q + 1]); vv = sum(r[5] for r in tb[:q + 1]); vw = pv / vv if vv else c[j]
        return (O[j] - sum(O[j - 27:j + 1]) / 28) / a30 <= IMP_NL_OBVW[0] and (c[j] / vw - 1) * 100 <= IMP_NL_OBVW[1]
    except Exception:
        return False
IMP_NL_OCTX = (-1.21, 0.382)   # 2026-12-26 17:03 使用者「改」(究極檢討 第四輪 ②;11/27~12/24 實跑 不限額 +2,433、主導 +4,684 = 擋 12/09 合勤控 3704 −1,919、12/17 群創 3481 −362、友達 2409 −152,0 誤砍):新多 前一根 Oc斜 ≤ [0](28 根 OBV 均線 5 根變化 ÷30 根均量)且 台指期連線斜率 ≤ [1](開盤→60→30→10 分前→現在 5 點回歸,對昨收 % 點)→ 不做;None = 關
def imp_nl_octx(tx, ix, tb, pb, t):
    """IMP_NL_OCTX:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_NL_OCTX is None or not tx or not ix or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1; j = len(pb or []) + q; c = [r[4] for r in R]; v = [r[5] for r in R]
        if q < 0 or j < 36: return False
        O = [0.0]
        for k in range(1, j + 1): O.append(O[-1] + (v[k] if c[k] > c[k - 1] else -v[k] if c[k] < c[k - 1] else 0))
        oc = lambda k: sum(O[k - 27:k + 1]) / 28
        a30 = sum(v[j - 30:j]) / 30 or 1
        if (oc(j) - oc(j - 5)) / a30 > IMP_NL_OCTX[0]: return False
        y, cur = tx; ck = sorted(cur); tq = T[q]
        def tv(u):
            a = [k for k in ck if k <= u]; return (cur[a[-1]] / y - 1) * 100 if a and y else None
        G = [k for k in sorted(ix[1]) if k <= tq]
        vs = [(k, tv(k)) for k in G]; vs = [(k, z) for k, z in vs if z is not None]
        if len(vs) < 2: return False
        o = vs[0][1]; now = vs[-1][1]; m = mn(tq)
        ago = lambda n: ([z for k, z in vs if mn(k) <= m - n] or [o])[-1]
        ys = [p - o for p in (o, ago(60), ago(30), ago(10), now)]; my = sum(ys) / 5
        return sum((x - 2) * (yy - my) for x, yy in zip(range(5), ys)) / 10 <= IMP_NL_OCTX[1]
    except Exception:
        return False
IMP_NL_GAPTX = (-0.599, -0.233)   # 2026-12-26 19:56 使用者「改」(第四輪重做 同一天同進場+大環境 C;11/27~12/24 實跑 不限額 +4,496、主導 0 = 擋 12/16 合勤控 3704 停損 −4,496,0 誤砍;只 1 天、12/16 11:00 同時觸發 8 檔,當保險):新多 個股跳空 ≤ [0]%(開盤對昨收)且 前一根 台指減加權斜5 ≤ [1](台指期對昨收 % − 加權對昨收 %,5 分變化;期貨比現貨轉弱)→ 不做;None = 關
def imp_nl_gaptx(tx, ix, tb, pb, t):
    """IMP_NL_GAPTX:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_NL_GAPTX is None or not tx or not ix or not tb or not pb or not pb[-1][4]: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1
        if q < 0 or not tb[0][1] or (tb[0][1] / pb[-1][4] - 1) * 100 > IMP_NL_GAPTX[0]: return False
        y, cur = tx; m = ix[1]
        def sp(u):
            a = [k for k in cur if k <= u]; b = [k for k in m if k <= u]
            return None if not a or not b or not y else (cur[max(a)] / y - 1) * 100 - m[max(b)]
        tq = T[q]; t5 = f"{(mn(tq) - 5) // 60:02d}:{(mn(tq) - 5) % 60:02d}"
        s0, s5 = sp(tq), sp(t5)
        return s0 is not None and s5 is not None and s0 - s5 <= IMP_NL_GAPTX[1]
    except Exception: return False
IMP_NL_TOPOC = (0.123, 0.0487)   # 2026-12-26 15:13 使用者「改」(究極檢討 第三輪 ②;11/27~12/24 實跑 不限額 +1,448、主導 +2,482 = 擋 12/03 長榮航 −159、12/21 佳能 −1,289(主導改進頎邦 +1,193),0 誤砍):新多開新倉,訊號前一根 Oc 斜((Oc28 − 5 根前 Oc28)÷ 前 30 根均量)≤ [0] 且 加權離今天最高 ≤ [1]%(大盤在今天高點、個股長線量能沒往上)→ 這筆不做;None = 關
def imp_nl_topoc(ix, tb, pb, t):
    """IMP_NL_TOPOC:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_NL_TOPOC is None or not ix or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1; j = len(pb or []) + q; c = [r[4] for r in R]; v = [r[5] for r in R]
        if q < 0 or j < 36: return False
        O = [0.0]
        for k in range(1, j + 1): O.append(O[-1] + (v[k] if c[k] > c[k - 1] else -v[k] if c[k] < c[k - 1] else 0))
        oc = lambda k: sum(O[k - 27:k + 1]) / 28
        a30 = sum(v[j - 30:j]) / 30 or 1
        m = ix[1]; vals = [m[k] for k in sorted(m) if k <= T[q]]
        if not vals: return False
        return (oc(j) - oc(j - 5)) / a30 <= IMP_NL_TOPOC[0] and max(vals) - vals[-1] <= IMP_NL_TOPOC[1]
    except Exception: return False
IMP_FS_NOSV = (0.238, -0.276)   # 2026-12-26 15:22 使用者「改」(究極檢討 第三輪 ③;11/27~12/24 實跑 不限額 +536、主導 +744 = 擋 12/02 華航 −444、12/09 台塑 −92,0 誤砍):速空開新倉,訊號前一根 K 振幅 ≤ [0]% 且 (OBV − Ob10)÷ 前 30 根均量 ≥ [1](K 小又沒賣壓)→ 這筆不做;None = 關
def imp_fs_nosv(tb, pb, t):
    """IMP_FS_NOSV:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_FS_NOSV is None or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        j = len(pb or []) + T.index(t) - 1; c = [r[4] for r in R]; v = [r[5] for r in R]
        if j < 31 or not c[j - 1]: return False
        O = [0.0]
        for k in range(1, j + 1): O.append(O[-1] + (v[k] if c[k] > c[k - 1] else -v[k] if c[k] < c[k - 1] else 0))
        a30 = sum(v[j - 30:j]) / 30 or 1
        amp = (R[j][2] - R[j][3]) / c[j - 1] * 100
        return amp <= IMP_FS_NOSV[0] and (O[j] - sum(O[j - 9:j + 1]) / 10) / a30 >= IMP_FS_NOSV[1]
    except Exception: return False
IMP_NS_BODY = (0.41, 1.0)   # 2026-12-26 17:41 使用者「加」(究極檢討 第四輪 ④;11/27~12/24 實跑 不限額 +1,118、主導 +3,665 = 擋 11/27 京元電子 −404、12/21 零壹 −357、12/22 台玻 −357(都平盤出),主導連帶 力積電 +2,184、華邦電 +767,0 誤砍):新空 前一根 前5 ≥ [0]%(5 根前到現在漲)且 實體比 ≥ [1](|收−開| ÷ (高−低),整根都是實體)→ 不做;None = 關
def imp_ns_body(tb, pb, t):
    """IMP_NS_BODY:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_NS_BODY is None or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1; j = len(pb or []) + q
        if q < 0 or j < 5 or not R[j - 5][4]: return False
        o, h, l, c = R[j][1:5]
        br = abs(c - o) / (h - l) if h > l else 0.0
        return c > o and (c / R[j - 5][4] - 1) * 100 >= IMP_NS_BODY[0] and br >= IMP_NS_BODY[1] - 1e-9   # 2026-12-27 00:00 使用者「照建議」:只擋紅 K(收 > 開);整根黑 K 對空單有利不擋(30 天主導 +1,869,消掉 11/25 台塑 誤砍)
    except Exception: return False
IMP_FS_KIX = (0.305, -0.272)   # 2026-12-26 19:32 使用者「改」(第四輪重做 同一天同進場+大環境 A;11/27~12/24 實跑 不限額 +2,912、主導 0 = 擋 12/18 世紀 5314 −2,090、12/14 緯創 3231 −822,0 誤砍):速空 前一根 K長度倍 ≤ [0](振幅 ÷ 今天前 20 根平均振幅,K 很短)且 加權(對昨收 %)≥ [1](大盤沒在跌)→ 不做;None = 關
def imp_fs_kix(ix, tb, pb, t):
    """IMP_FS_KIX:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_FS_KIX is None or not ix or not tb or not pb or not pb[-1][4]: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1
        if q < 5: return False
        amp = lambda i: (tb[i][2] - tb[i][3]) / (tb[i - 1][4] if i else pb[-1][4]) * 100
        pa = [amp(i) for i in range(max(0, q - 20), q)]
        if len(pa) < 5 or sum(pa) <= 0: return False
        if amp(q) / (sum(pa) / len(pa)) > IMP_FS_KIX[0]: return False
        m = ix[1]; a = [k for k in m if k <= T[q]]
        return bool(a) and m[max(a)] >= IMP_FS_KIX[1]
    except Exception: return False
IMP_NS_HIBW = None   # 2026-12-26 21:29 使用者「B 關」(11/13~11/26 沒看過的 10 天驗證:只誤砍 11/16 大成鋼 2027 新空 +2,844、沒擋到輸單;原值 (1.209, -4))。原註:2026-12-26 19:49 使用者「改」(第四輪重做 同一天同進場+大環境 B;11/27~12/24 實跑 不限額 +2,217、主導 +2,006 = 擋 12/21 力積電 6770 −914、12/10 元太 8069 −1,303,主導連帶 力積電做多 2→3 張 +1,092,0 誤砍):新空 前一根 離今高 ≤ [0]%(個股還在今天高點附近)且 寬度同向數 ≤ [1](寬度比開盤 / 60 / 30 / 10 分前都低 = 大盤一路弱)→ 不做(大盤跌個股撐住 = 個股強);None = 關
def imp_ns_hibw(BR, tb, t):
    """IMP_NS_HIBW:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_NS_HIBW is None or not BR or not tb: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1
        if q < 0 or not tb[q][4]: return False
        if (max(r[2] for r in tb[:q + 1]) / tb[q][4] - 1) * 100 > IMP_NS_HIBW[0]: return False
        vs = [(k, BR[k]) for k in sorted(BR) if k <= T[q]]
        if len(vs) < 2: return False
        o = vs[0][1]; now = vs[-1][1]; m = mn(T[q])
        ago = lambda n: ([z for k, z in vs if mn(k) <= m - n] or [o])[-1]
        same = sum(1 if now > p else -1 if now < p else 0 for p in (o, ago(60), ago(30), ago(10)))
        return same <= IMP_NS_HIBW[1]
    except Exception: return False
IMP_FL_KBIX = (1.592, 1.045)   # 2026-12-26 20:05 使用者「D 改」(第四輪重做 同一天同進場+大環境 D;11/27~12/24 實跑 不限額 +2,286、主導 −419 = 擋 12/08 台塑化 6505 −1,384 / −1,784、友達 2409 −16,規則本身 0 誤砍;主導連帶:友達 09:23 從加碼變新倉 −16 → −914、長榮航 −104、力積電 +567):速多 前一根 離 Kb ≥ [0]%(已離 28 根均線很遠)且 加權對10前 ≥ [1](加權對昨收 % 比 10 分前多 ≥ [1] 點,大盤急拉)→ 不做;None = 關
def imp_fl_kbix(ix, tb, pb, t):
    """IMP_FL_KBIX:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_FL_KBIX is None or not ix or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1; j = len(pb or []) + q
        if q < 0 or j < 27: return False
        kb = sum(r[4] for r in R[j - 27:j + 1]) / 28
        if not kb or (R[j][4] / kb - 1) * 100 < IMP_FL_KBIX[0]: return False
        m = ix[1]; vs = [(k, m[k]) for k in sorted(m) if k <= T[q] and m[k] is not None]
        if not vs: return False
        o = vs[0][1]; now = vs[-1][1]; mq = mn(T[q])
        a10 = ([z for k, z in vs if mn(k) <= mq - 10] or [o])[-1]
        return now - a10 >= IMP_FL_KBIX[1]
    except Exception: return False
IMP_NS_VOLHI = (0.319, 0.0)   # 2026-12-26 20:38 使用者「第4先加」(第五輪 跨天比+大環境 ④;11/27~12/24 實跑 不限額 +837、主導 +837 = 擋 12/24 聯電 2303 新空 −365,同檔之後做多 +472,0 誤砍):新空開新倉,訊號前一根 量倍5 ≤ [0](前 5 根平均量 ÷ 再前 30 根平均量,個股沒量)且 加權離今高 ≤ [1](加權正在今天最高點)→ 不做(大盤漲做空,個股量能要夠);None = 關
def imp_ns_volhi(ix, tb, pb, t):
    """IMP_NS_VOLHI:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_NS_VOLHI is None or not ix or not tb: return False
        R = (pb or []) + tb; T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1; j = len(pb or []) + q
        if q < 0 or j < 30: return False
        v = [r[5] for r in R]; a30 = sum(v[j - 30:j]) / 30
        if not a30 or sum(v[j - 4:j + 1]) / 5 / a30 > IMP_NS_VOLHI[0]: return False
        m = ix[1]; vals = [m[k] for k in sorted(m) if k <= T[q] and m[k] is not None]
        return bool(vals) and max(vals) - vals[-1] <= IMP_NS_VOLHI[1]
    except Exception: return False
IMP_NS_TXEND = (-0.1686, -0.4349)   # 2026-12-26 20:56 使用者「都改」(新多空 × 大環境 加強;11/27~12/24 實跑 不限額 +1,942、主導 0 = 擋 12/10 資通 2471 −1,942,0 誤砍):新空開新倉,訊號前一根 台指減加權斜15 ≤ [0] 且 台指對10前 ≤ [1](台指期已跌很多 = 追空在末端)→ 不做;None = 關
IMP_NL_TXEND = (-0.346, 1.839)   # 2026-12-26 20:56 使用者「都改」(新多空 × 大環境 加強;11/27~12/24 實跑 不限額 +1,208、主導 +737 = 擋 12/01 緯創 3231 −1,370、12/03 聯合再生 3576 −707,連帶 緯創做空 −869,0 誤砍):新多開新倉,訊號前一根 台指減加權斜5變化5 ≤ [0](期貨比現貨力道減弱)且 台指對開盤 ≥ [1](台指期從開盤已漲很多 = 追多在末端)→ 不做;None = 關
def _txe_tv(tx, u):
    y, cur = tx; a = [k for k in cur if k <= u]; return (cur[max(a)] / y - 1) * 100 if a and y else None
def _txe_sp(tx, ix, u):
    m = ix[1]; b = [k for k in m if k <= u]; v = _txe_tv(tx, u)
    return None if v is None or not b else v - m[max(b)]
def _txe_hm(t, n): return f"{(mn(t) - n) // 60:02d}:{(mn(t) - n) % 60:02d}"
def imp_ns_txend(tx, ix, tb, t):
    """新空:前一根 台指減加權斜15 ≤ [0](期貨比現貨 15 分內已跌很多)且 台指對10前 ≤ [1](台指期 10 分內已跌)→ 追空在末端"""
    try:
        if IMP_NS_TXEND is None or not tx or not ix or not tb: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1
        if q < 0: return False
        tq = T[q]; s0, s15 = _txe_sp(tx, ix, tq), _txe_sp(tx, ix, _txe_hm(tq, 15))
        if s0 is None or s15 is None or s0 - s15 > IMP_NS_TXEND[0]: return False
        G = [k for k in sorted(ix[1]) if k <= tq]
        vs = [(k, _txe_tv(tx, k)) for k in G]; vs = [(k, z) for k, z in vs if z is not None]
        if not vs: return False
        a10 = ([z for k, z in vs if mn(k) <= mn(tq) - 10] or [vs[0][1]])[-1]
        return vs[-1][1] - a10 <= IMP_NS_TXEND[1]
    except Exception: return False
def imp_nl_txend(tx, ix, tb, t):
    """新多:前一根 台指減加權斜5變化5 ≤ [0](期貨比現貨的力道在減弱)且 台指對開盤 ≥ [1](台指期從開盤已漲很多)→ 追多在末端"""
    try:
        if IMP_NL_TXEND is None or not tx or not ix or not tb: return False
        T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1
        if q < 0: return False
        tq = T[q]; s = [_txe_sp(tx, ix, _txe_hm(tq, n)) for n in (0, 5, 10)]
        if None in s or s[0] - 2 * s[1] + s[2] > IMP_NL_TXEND[0]: return False
        G = [k for k in sorted(ix[1]) if k <= tq]
        vs = [z for z in (_txe_tv(tx, k) for k in G) if z is not None]
        return bool(vs) and vs[-1] - vs[0] >= IMP_NL_TXEND[1]
    except Exception: return False
IMP_SSM_X2 = 2   # 2026-12-27 09:36 使用者「改」:改進版開新倉時,時時監控版 30 分內(含同一分)已先進同一檔、同方向 → 這筆張數 × 2(超額單不加倍;500 萬照算)。
#   30 天實跑(主導$):+1,305,426 → +1,402,515(+97,089;11/27~12/24 +76,518、11/13~11/26 +20,571);兩邊都進的單 20 天勝率 97%、時時監控版那邊 100%。
#   只做重複的單(兩個方向都測)都比較差;加倍後限制當天累計額度也比較差 → 不限。None = 關
_SSMX = {}
def imp_ssm_rows(day, live=False):
    """時時監控版當天的新進場 [(代碼, 方向, 時間, 進場價)]。
       live=True 或 day 是今天:讀引擎寫的 engine_data/ssm_log/<日>_notes.jsonl(每次重讀);過去的日子:用 ssm_live.compute(day) 重算(同一份程式,快取);
       研究:環境變數 SSM_X2_DIR 指到 ssm_full_<日>.json 資料夾就用它"""
    _r = lambda L: [(str(c.get("code")), int(c.get("sd") or 0), str(c.get("t") or "")[:5], float(c.get("e") or 0)) for c in L]
    if os.environ.get("SSM_X2_DIR"):
        if day not in _SSMX:
            fo = os.path.join(os.environ["SSM_X2_DIR"], f"ssm_full_{day}.json")
            _SSMX[day] = _r(json.load(open(fo, encoding="utf-8"))) if os.path.exists(fo) else []
        return _SSMX[day]
    if live or day == datetime.date.today().isoformat():
        return _r(_jl(HERE / "engine_data" / "ssm_log" / f"{day}_notes.jsonl"))
    if day not in _SSMX:
        import ssm_live
        _SSMX[day] = _r(ssm_live.compute(day, "13:31") or [])
    return _SSMX[day]


def imp_ssm_agree(day, code, sd, t, live=False, win=30):
    """時時監控版有沒有在 t 之前 win 分內(含同一分)進同一檔、同方向(資料來源見 imp_ssm_rows)"""
    try:
        m = _hm_m(t)
        return any(c == str(code) and s_ == sd and 0 <= m - _hm_m(t_) <= win for c, s_, t_, _e in imp_ssm_rows(day, live) if t_)
    except Exception: return False


IMP_SSM_ADD = 1.0   # 2026-12-27 13:52 使用者「改」(「如果進場之後才出現時時監控的訊號呢」「測看看 測完之後還要再測一個加碼價格進場價格有多遠」):
#   改進版開新倉後(進場那分之後、還沒出場),時時監控版才對同一檔、同方向出進場 → 用時時監控版進場價加碼一次(張數同原單;超額單 / 進場已 ×2 的不加;
#   每筆最多加碼一次,和其他加碼共用;出場照原單),但加碼價離改進版進場價往有利方向 > 1.0% 就不加(追太遠搶額度)。
#   30 天實跑(主導$):不限距離 17 筆 16 贏、自身 +47,416,整體 −657(7 好 2 壞,12/10 −7,173);≤ 0.5% +2,719(4 好 0 壞);≤ 1.0% +5,748(7 好 0 壞)。None = 關
#   照實盤「一筆只加碼一次」重跑(基準 = 現行 +1,409,660):+4,737(6 好 1 壞:12/02 旺宏 −400,後到加碼先用掉加碼機會、速單加一般加不進來);反方向只有 1 次(−0.35%)不設限。使用者「推」
IMP_OL_NORS = (0.16, 0.0996)   # 2026-12-26 15:37 使用者「改」(究極檢討 第三輪 ④;11/27~12/24 實跑 不限額 +994、主導 +9,907 = 擋 12/08 台塑化 −2,183、12/23 兆赫 −994 + 連鎖 12/08 環科停利 +6,506 等,0 誤砍):原多開新倉,訊號前一根 離 Ka ≥ [0]% 且 比加權今 比 5 根前只多 ≤ [1](站上 Ka 但近 5 根沒比大盤強)→ 這筆不做;None = 關
def imp_ol_nors(ix, tb, pb, t):
    """IMP_OL_NORS:用 t 的前一根;缺資料 → False"""
    try:
        if IMP_OL_NORS is None or not ix or not tb or not pb or not pb[-1][4]: return False
        R = pb + tb; T = [r[0] for r in tb]
        if t not in T: return False
        q = T.index(t) - 1; j = len(pb) + q; c = [r[4] for r in R]; y = pb[-1][4]
        if q < 5: return False
        m = ix[1]
        def rs(i):
            ks = [k for k in m if k <= T[i]]
            return None if not ks else (tb[i][4] / y - 1) * 100 - m[max(ks)]
        a, b5 = rs(q), rs(q - 5)
        if a is None or b5 is None: return False
        ka = sum(c[j - 9:j + 1]) / 10
        return (c[j] / ka - 1) * 100 >= IMP_OL_NORS[0] and a - b5 <= IMP_OL_NORS[1]
    except Exception: return False
def imp_nl_txw(tx, ix, pb, tb, t):
    """IMP_NL_TXW:台指期比加權弱 ≥ |th| 且 Ka 離 Kb < k% → True(不做這筆新多);缺資料 → False"""
    try:
        if not IMP_NL_TXW or not tx or not ix: return False
        y, cur = tx; ks = [k for k in cur if k <= t]; ts, m = ix; kk = [k for k in ts if k <= t]
        if not ks or not kk or not y: return False
        if (cur[max(ks)] / y - 1) * 100 - m[kk[-1]] > IMP_NL_TXW[0]: return False
        T = [r[0] for r in tb]; c = [r[4] for r in pb] + [r[4] for r in tb[:T.index(t) + 1]]
        if len(c) < 28: return False
        return (sum(c[-10:]) / 10 / (sum(c[-28:]) / 28) - 1) * 100 < IMP_NL_TXW[1]
    except Exception: return False
IMP_NL_OBIX = -1.5   # 2026-12-20 22:49 使用者「好 改」(第 2 組 突破開盤路新多 39 筆 22 贏 17 輸):進場那根加權漲跌 ≤ −1.5%(大盤已大跌、個股突破開盤是逆大盤做多)→ 不做;贏單加權最低 −1.15、輸單 −1.90,門檻 −1.2 ~ −1.8 結果相同;不限額 16 天 +13,465(只擋 12/15 台塑 1301、台玻 1802、華通 2313 ×2,0 誤擋);主導(Python 3.12)規則本身 +419、連鎖 −1,255(空出名額接到台塑化 6505 新空輸)= −836;None = 關
IMP_NL_OBVR = 4.0   # 2026-12-20 22:49 使用者「好 改」:進場那根量 ≥ 前 30 根均量 × 4(突破那根爆量 = 追在爆量高點)→ 不做;贏單最大 2.54 倍、輸單 6.34 / 7.14 倍,門檻 2.6 ~ 6.3 結果相同;不限額 16 天 +1,345(12/16 世紀 5314、合勤控 3704,0 誤擋);主導(Python 3.12)+3,327;None = 關
IMP_NL_OBGAP = 2.0   # 2026-12-21 01:01 使用者「改」(第 2 組重找):突破開盤路新多 開盤跳空 ≥ 2%(今天開盤 ÷ 昨收,已大幅跳空還追突破開盤價 = 追高)→ 不做;贏單最大 1.86%、輸單 2.81 / 3.45 / 3.83%,門檻 2.0~2.8 中間沒有單;不限額(Python 3.12)16 天 +7,945(11/27 燿華 2367、12/09 大眾控 3701、12/16 世紀 5314,0 誤砍)、主導 +1,075;None = 關
IMP_NL_OBBR = (28.0, 0.9, 0.45, 2.0)   # 21:22 使用者「改」加 [3]:放行還要 個股近 15 分比加權多漲 > 2.0%(自己也強;環科 09:36 +3.40 放行贏 +6,506、定穎 10:37 +0.51 / 10:41 +0.11 擋掉,門檻 1.0~3.0 結果一樣,不限額 12/08 再 +4,818、主導 0)。 2026-12-21 21:15 使用者「改」(「12/8那就是進場錯誤 比較這天 跟其他天相同進場 把進場正確跟錯誤分離出來 用參數」「10.00之後 輸單一樣有訊號 包含贏單環科也有」):突破開盤路新多 進場那刻 寬度近 15 分暴衝 ≥ 28 點 且 個股前 10 根已漲 ≥ 0.9%(追全市場急拉的 V 反彈)→ 不做;這檔之後的做多訊號(原多 / 新多)只有 加權近 15 分仍漲 > 0.45% 才放行(大盤還在推);12/08 09:23~09:25 寬度 +32.8~+37.1:輸單 前 10 根漲 1.02~2.81、同時間贏單 欣興 / 晶技 / 鈺創 只 0.29~0.76;被擋後再出現的訊號 環科 09:36 加權 15 分 +0.59(贏 +6,506)、華邦電 / 敬鵬 10:00 −0.06、定穎 10:16 −0.01、富喬 11:08 +0.13、華邦電 10:08 +0.32(輸);寬度 25~32 × 前 10 根 0.8~1.0、放行 0.33~0.58 結果都一樣;不限額 17 天 +16,997(全在 12/08;定穎 10:37 加權 +0.86 仍放行 −4,818 擋不住)、主導 +3,684;其他 16 天沒有寬度 15 分暴衝 ≥28;None = 關
# 2026-12-24 使用者「其他 再找」(14:53 究極檢討 IMP_NL_OBBR 今天誤擋中磊新多、累計主導為負):擋單再加「個股近 15 分比加權多漲 ≥ IMP_NL_OBBR_RS%」(自己已經比大盤衝得多 = 追高);
#   12/08 被擋 7 筆輸單 比加權15 +1.03~(全部 ≥ 1.0),12/24 中磊 09:46 −0.34(沒有比大盤衝)→ 放行(贏 +4,000 ×2);門檻 0~1.0 結果一樣。None = 不加這條
IMP_NL_OBBR_RS = 0.5
# 2026-12-25 00:24 使用者「改」(12/24 合勤控 −5,100:突破開盤路是「加權」翻上開盤才進,合勤控自己沒跟上):突破開盤路新多 進場那根
# 個股收盤 < 自己今天開盤價 且 Ka 斜(10 均比 5 根前)≤ [0] 且 近 5 根均量 ÷ 前 30 根均量 < [1] → 這筆不做(只跳過這筆;加碼不套)。
# 20 天突破開盤路 45 筆:在開盤下的 16 筆 贏 11(單用「站上開盤」會大量誤砍);三個一起只碰到 12/24 合勤控 −5,100、12/08 資通 0、華經 0,0 誤砍
# (12/08 長榮航 在開盤下、Ka −0.01 但量 1.13 倍 → 放行贏 +450;正崴 / 群創 / 緯創 在開盤下、沒量但 Ka 往上 → 放行都贏);None = 關
IMP_NL_OBSELF = (0.0, 0.5)
def imp_nl_obself(tb, pb, t):
    """IMP_NL_OBSELF:在自己開盤下 + Ka 斜 ≤ W[0] + 量倍5 < W[1] → True(不做)"""
    try:
        W = IMP_NL_OBSELF
        if not W or not tb or not pb or len(pb) < 30: return False
        T = [r[0] for r in tb]; q = T.index(t); R = list(pb) + list(tb); cl = [r[4] for r in R]; v = [r[5] for r in R]; j = len(pb) + q
        if not (tb[q][4] < tb[0][1]): return False
        ka = sum(cl[j - 9:j + 1]) / 10; ka5 = sum(cl[j - 14:j - 4]) / 10
        a30 = sum(v[j - 30:j]) / 30 or 1
        return (ka / ka5 - 1) * 100 <= W[0] and (sum(v[j - 4:j + 1]) / 5) / a30 < W[1]
    except Exception: return False
def imp_nl_obbr(BR, pb, tb, t, ix=None):
    """IMP_NL_OBBR:寬度近 15 分暴衝 ≥ W[0] 點 且 個股前 10 根漲 ≥ W[1]%(且 個股近 15 分比加權多漲 ≥ IMP_NL_OBBR_RS)→ True(不做)"""
    try:
        W = IMP_NL_OBBR
        if not W or not BR: return False
        ks = [k for k in BR if k <= t]; ks0 = [k for k in BR if k <= "%02d:%02d" % divmod(mn(t) - 15, 60)]
        if not ks or not ks0 or (BR[max(ks)] - BR[max(ks0)]) * 100 < W[0]: return False
        T = [r[0] for r in tb]; cl = [r[4] for r in (pb or [])] + [r[4] for r in tb]; j = len(pb or []) + T.index(t)
        if not (j >= 10 and (cl[j] / cl[j - 10] - 1) * 100 >= W[1]): return False
        if IMP_NL_OBBR_RS is not None and ix and j >= 15:
            t15 = "%02d:%02d" % divmod(mn(t) - 15, 60); k1 = [z for z in ix[0] if z <= t]; k0 = [z for z in ix[0] if z <= t15]
            if k1 and k0 and ((cl[j] / cl[j - 15] - 1) * 100 - (ix[1][max(k1)] - ix[1][max(k0)])) < IMP_NL_OBBR_RS: return False
        return True
    except Exception: return False
def imp_nl_obgo(ix, t, pb=None, tb=None):
    """IMP_NL_OBBR 擋過的股票:加權近 15 分仍漲 > W[2](大盤還在推)且 個股近 15 分比加權多漲 > W[3](自己也強)→ True(放行)"""
    try:
        W = IMP_NL_OBBR
        if not W or not ix: return True
        k1 = [x for x in ix[0] if x <= t]; k0 = [x for x in ix[0] if x <= "%02d:%02d" % divmod(mn(t) - 15, 60)]
        if not (k1 and k0): return False
        di = ix[1][k1[-1]] - ix[1][k0[-1]]
        if di <= W[2]: return False
        if len(W) < 4 or W[3] is None or tb is None: return True
        T = [r[0] for r in tb]; cl = [r[4] for r in (pb or [])] + [r[4] for r in tb]; j = len(pb or []) + T.index(t)
        return j >= 15 and (cl[j] / cl[j - 15] - 1) * 100 - di > W[3]
    except Exception: return False
def imp_nl_obk(ix, pb, tb, t):
    """突破開盤路新多 進場擋單(IMP_NL_OBGAP 開盤跳空 / IMP_NL_OBIX 加權大跌 / IMP_NL_OBVR 進場那根爆量):True = 不做這筆;缺資料 → False"""
    try:
        if IMP_NL_OBGAP is not None and pb and tb and pb[-1][4] and (tb[0][1] / pb[-1][4] - 1) * 100 >= IMP_NL_OBGAP: return True   # 2026-12-21 開盤跳空 ≥ 2% 不做
        if IMP_NL_OBIX is not None and ix:
            ts, m = ix; kk = [k for k in ts if k <= t]
            if kk and m[kk[-1]] <= IMP_NL_OBIX: return True
        if IMP_NL_OBVR is not None and pb and len(pb) >= 30:
            T = [r[0] for r in tb]; v = [r[5] for r in pb] + [r[5] for r in tb]; j0 = len(pb) + T.index(t)
            a30 = sum(v[j0 - 30:j0]) / 30
            if a30 > 0 and v[j0] / a30 >= IMP_NL_OBVR: return True
        return False
    except Exception: return False
IMP_NL_DLY = 15   # 2026-12-19 20:54 使用者「改」(旺宏 2337 12/17「kb向下不合做多邏輯」「Obv28 下一根也往下」「是二種同時成立」「沒創新高不進場做多」):新多訊號時 今高已在 ≥15 分前 且 Kb 比前一根低 → 先不做,看下一根:Kb 與 Oc(OBV 28 均)都比前一根低 → 不做;否則在下一根收盤做多;22 天 16 天 +13,894(只靠 12/17 旺宏 +14,444,11/30 −350、12/01 −200),前 6 天 11/23 +3,453、11/26 −13,338(11/26 加權缺 09:00、資料不全);None = 關
def imp_nl_dly(pb, tb, t, e):
    """新多延後(IMP_NL_DLY):回 (t, e) 照做 / (下一根時間, 收盤) 延後做 / None 不做(或下一根還沒出來)"""
    try:
        if not IMP_NL_DLY: return (t, e)
        T = [r[0] for r in tb]; q = T.index(t)
        if len(pb) < 30: return (t, e)
        hh = max(r[2] for r in tb[:q + 1]); ht = max(r[0] for r in tb[:q + 1] if r[2] == hh)
        R = list(pb) + list(tb); c = [r[4] for r in R]; j0 = len(pb) + q
        KB = lambda j: sum(c[j - 27:j + 1]) / 28
        if not (mn(t) - mn(ht) >= IMP_NL_DLY and KB(j0) < KB(j0 - 1) - 1e-9): return (t, e)
        if q + 1 >= len(tb) or tb[q + 1][0] >= IMP_END: return None
        O = [0.0]
        for i in range(1, len(R)): O.append(O[-1] + (R[i][5] if c[i] > c[i - 1] else -R[i][5] if c[i] < c[i - 1] else 0))
        OC = lambda j: sum(O[j - 27:j + 1]) / 28; j = j0 + 1
        if KB(j) < KB(j - 1) - 1e-9 and OC(j) < OC(j - 1) - 1e-9: return None
        return (tb[q + 1][0], tb[q + 1][4])
    except Exception: return (t, e)
IMP_NS_DLY = (4.0, 15, 10.0, 60)   # 2026-12-19 19:14 使用者「改」:新空 離今高 ≥4% 且 寬度近 15 分從最高掉 ≥10 點 → 等 60 分內收破訊號那根最低再空;22 天 16 天 +786,138 → +809,154(壞 1 天 11/27 −499),前 6 天 +5,781;None = 關
IMP_OS_KAUP = True   # 2026-12-19 15:28 使用者「改」(「這是合理的擋 Ka 向不利方向傾斜」):原空進場那根 Ka 斜率 > 0 → 不做(走平 = 0 照做);22 天 16 天 +779,544 → +786,138(11/30 +6,594),前 6 天 −1,366(11/24)
IMP_FAST_SKS, IMP_FAST_SM10 = True, 2.0   # 2026-12-19 14:23 使用者「改」(速空輸單):確認那根 Ka 斜率 ≥ 0 或近 10 分已跌 ≥ 2% → 不做速空;22 天完整回測 16 天 +749,243 → +779,544(11/27 +6,969、12/02 +5,545、12/14 +4,536、12/18 +13,251,沒有一天變差;前 6 天速空只 1 筆無法驗證)
IMP_GEN_FAST_ADD = True   # 2026-12-19 00:20 使用者「B 改」:一般單(原多 / 新多 / 原空 / 新空)抱著、同檔同方向速單訊號來了 → 合併加碼,出場改照速單規則
IMP_FAST_SVR = 2.0   # 2026-12-21 00:24 使用者「改」(第 6 組 速空 35 筆 28 贏 7 輸,用參數不用時間):速空要開新倉時,進場那根量 ≥ 前 30 根均量 × 2(空在爆量那根 = 殺在恐慌量,容易反彈)→ 不做;速空當加碼(加到同檔一般空單)不套;贏單最大 1.64 倍、輸單 2.47 / 3.20 / 6.21 倍,門檻 1.7~2.4 結果相同;不限額(Python 3.12)16 天 +9,581(11/27 長榮航 2618 −4,344、華航 2610 −1,490、12/18 事欣科 4916 −3,747,0 誤砍);主導 +747(規則本身 +4,344、連鎖 −3,597:空出名額接到 11/27 華邦電 2344 新空停損);None = 關
IMP_S_IXEND = (2.0, 0.8)   # 2026-12-28 17:18 使用者「改」(「南亞進場都已經大跌的末段了」「離今高 沒擋」):空單開新倉(速空 / 新空 / 原空,加碼不套)那根,
#   加權離今天最高已跌 ≥ 2.0 個百分點 且 近 30 分(含)從高點跌 ≥ 0.8 → 大盤殺盤末段,這筆不做。20 天只碰到 1 筆(+15,誤砍),12/28 擋南亞速空 −5,890(樣本少,觀察);None = 關


IMP_L_IXREB = (1.9, 0.3)   # 2026-12-28 23:21 使用者「改」:多單開新倉(新多 / 原多 / 速多,加碼不套)那根,加權離今低 ≥ 1.9%(從低點急拉一大段)且 離今高 ≥ 0.3%(還沒過今高)
#   = V 轉反彈末段 → 這筆不做(殺盤末段不追空的鏡像);完整回測 20 天不變(0 誤砍、1.75/0.2 ~ 1.9/0.3 一樣)、12/28 +2,976 → +14,212(擋 合勤控 / 所羅門 / 華通 / 國巨);None = 關
IMP_L_IXHI = 2.0   # 2026-12-29 00:18 使用者「改」:原多 / 新多開新倉(速多不套、加碼不套)那根,加權離今高 ≥ 2.0%(重挫日)→ 這筆不做(不逆勢做多);
#   安全區 1.59%(12/10 資通贏單)~ 2.36%(12/23 國巨 / 南亞輸單),速多排除(12/07 仁寶速多 2.13% 被擋會連鎖變輸);完整回測 20 天 +945,945 → +954,564、0 誤砍;None = 關
def imp_l_ixhi(ixd, t):
    """2026-12-29 IMP_L_IXHI:t 那分(含)之前 加權離今高 ≥ 門檻 → True(擋)"""
    if IMP_L_IXHI is None or not ixd or not t: return False
    m0 = mn(t); past = [v for k, v in ixd.items() if mn(k) <= m0]
    if not past: return False
    return max(past) - ixd[max((k for k in ixd if mn(k) <= m0), key=mn)] >= IMP_L_IXHI
IMP_L_PULLBACK = True   # 2026-12-29 11:08 使用者「改」:原多 / 新多開新倉(速多 / 加碼不套)那根 收盤在 Ka 下 + Ka 比 3 根前低 + OBV 在 Ob 下(回檔還在走)→ 這筆不做;
#   完整回測 20 天 +973,014 不變(0 誤砍)、12/29(到 10:55)−1,644 → +3,755(擋 4576 大銀微系統 −6,644);False = 關
IMP_NS_UPNOLOW = (1.0, 0, 1.5)   # 2026-12-29 19:27 使用者「改 主導是跟隨虛擬A邏輯」:新空開新倉(速空 / 加碼不套)時 加權 ≥ +1%、加權近 30 根創今日新低 ≤ 0 次(大盤一路往上沒回檔)、個股已比今天開盤跌 ≥ 1.5% → 這筆不做(強勢盤要等大盤開始回落才空);
#   究極檢討 12/21 台玻 1802(同型 22 筆裡唯一大盤 30 分沒破低);完整回測 22 天只動 12/21 +19,262 → +32,531、0 誤砍;加權 0.8~1.2% 一樣(0.5~0.7% 誤砍 12/18 −469);None = 關
def imp_ns_upnolow(day, code, TB, t):
    """2026-12-29 IMP_NS_UPNOLOW:t 那根 加權 ≥ a%、加權近 30 根(含 t)創今日新低次數 ≤ n、個股收盤比今天開盤 ≤ −o% → True(擋)"""
    if not IMP_NS_UPNOLOW: return False
    a, n, o = IMP_NS_UPNOLOW
    ix = imp_ix(day)
    if not ix: return False
    ts, m = ix; k = [x for x in ts if x <= t]
    if not k or m[k[-1]] < a: return False
    lo = None; cnt = 0; t0 = _hm_m(t) - 29
    for x in ts:
        if x > t: break
        v = m[x]
        if lo is not None and v < lo and _hm_m(x) >= t0: cnt += 1
        lo = v if lo is None else min(lo, v)
    if cnt > n: return False
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    if not rows or not rows[0][1]: return False
    return (rows[-1][4] / rows[0][1] - 1) * 100 <= -o
IMP_S_MKTLOW = (0.2, -0.25)   # 2026-12-30 09:59 使用者「改」(「跌不動 下面承接力大 不做空」;主導$ 實單 正文 4906 新空 09:26 → 09:37 新空大盤轉強出 −5,344):
#   空單開新倉(原空 / 新空 / 速空)時 加權離今低 ≤ [0] 個百分點 且 大盤 PT ≤ [1] 且 大盤 PT 比 3 分前回升 → 大盤賣壓用完、下面承接進來,這筆不做(今高壓力 IMP_L_HIPT 的鏡像)。
#   正文:加權 −0.93 剛做今低、大盤 PT −0.375(3 分前 −0.399),之後 15 分加權 +0.47;盟立 12/09 / 12/15 / 12/22 個股形狀一樣但大盤 PT −0.11 / +0.13 / −0.13 都賺。
#   22 天 A 170 筆、B 158 筆空單沒有一筆符合(最低大盤 PT −0.297),離今低 0.5 / PT −0.2 也一樣 → 22 天不變;保險。None = 關
def imp_s_mktlow(day, t):
    """2026-12-30 IMP_S_MKTLOW:加權在今低附近 + 大盤 PT 很深且回升 → True(空單不做)"""
    if not IMP_S_MKTLOW: return False
    ix = imp_ix(day)
    if not ix: return False
    ts, m = ix; k = [u for u in ts if "09:00" <= u <= t]
    if not k: return False
    if m[k[-1]] - min(m[u] for u in k) > IMP_S_MKTLOW[0]: return False
    p1, p0 = imp_mkt_pt(day, t), imp_mkt_pt(day, "%02d:%02d" % divmod(_hm_m(t) - 3, 60))
    return p1 is not None and p0 is not None and p1 <= IMP_S_MKTLOW[1] and p1 > p0
IMP_S_GRBR = (0.9, 4)   # 2026-12-30 16:20 使用者「驗證後 再改」(究極檢討 12/30 南亞 1303 新空 09:16 −6,415、實盤 2 張 −12,328;使用者「族群強 個股弱 是不是只是補跌吃貨」):
#   空單開新倉時 同族群(industry_map.IND,監控區至少 2 檔)近 15 分上漲比例 ≥ [0] 且 大盤寬度「同向數」≥ [1](寬度比 開盤 / 60 / 30 / 10 分前 都高 = 各時段都在轉強)
#   → 族群全漲、大盤全面轉強,這檔弱只是補跌,這筆不做,而且這檔今天不再開空(南亞 09:16 擋了 09:17、10:07 訊號又來)。
#   A 23 天完整連鎖回測只動 12/30 +6,415、0 誤砍;放寬到 0.75 / 3 結果一樣;12/09 零壹 新空(族群也全漲但寬度 15 分 −8.5、同向 2)不受影響。保險(單一樣本)。None = 關
def imp_s_grbr(day, code, TB, t, br=None):
    """2026-12-30 IMP_S_GRBR:族群近 15 分上漲比例 ≥ a 且 寬度同向數 ≥ b → True(擋);族群不足 2 檔 / 沒寬度不擋"""
    if not IMP_S_GRBR: return False
    try:
        from industry_map import IND
    except Exception: return False
    g = IND.get(code)
    if not g: return False
    def c15(cd):
        rows = [r for r in (TB.get(cd) or []) if r[0] <= t]
        if len(rows) < 16 or not rows[-16][4]: return None
        return (rows[-1][4] / rows[-16][4] - 1) * 100
    oth = [v for v in (c15(cd) for cd in TB if cd != code and IND.get(cd) == g) if v is not None]
    if len(oth) < 2 or sum(1 for v in oth if v > 0) / len(oth) < IMP_S_GRBR[0]: return False
    if br is None:
        try: br = imp_tri_ctx(day, TB)[4] or {}
        except Exception: br = {}
    vs = [(k, br[k]) for k in sorted(br) if k <= t and br[k] is not None]
    if len(vs) < 2: return False
    o = vs[0][1]; now = vs[-1][1]; m = _hm_m(t)
    def ago(n):
        c = [v for k, v in vs if _hm_m(k) <= m - n]; return c[-1] if c else o
    same = sum(1 if now - p > 0 else -1 if now - p < 0 else 0 for p in (o, ago(60), ago(30), ago(10)))
    return same >= IMP_S_GRBR[1]
IMP_OS_LOWDUMP = (0.2, -0.9)   # 2026-12-30 18:49 使用者「富喬 只加A」(究極檢討 12/30 富喬 1815 原空 10:19 −7,561;只用在改進版 = 主導$ + 虛擬A,虛擬B 不套 —「a 未必適合 b」):
#   原空開新倉時 個股在今天區間位置 ≤ [0](貼今低)且 比加權15 在 5 分內再掉 ≥ |[1]| 個百分點(剛相對大盤急殺)→ 追殺在低點,這筆不做(新空 / 速空不套)。
#   A 23 天完整連鎖只動 12/30 富喬 +7,561、12/23 台玻 −37 → 0(1,069,926 → 1,077,524)、0 誤砍;0.3 / −0.7 結果一樣。None = 關
def imp_os_lowdump(day, code, TB, t):
    """2026-12-30 IMP_OS_LOWDUMP:區間位置 ≤ a 且 (比加權15 − 5 根前的比加權15) ≤ b → True(擋);資料不足不擋"""
    if not IMP_OS_LOWDUMP: return False
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    if len(rows) < 21: return False
    hi = max(r[2] for r in rows); lo = min(r[3] for r in rows); c = rows[-1][4]
    if hi <= lo or not c: return False
    try: ts, m = imp_ix(day)
    except Exception: return False
    def ixat(tt):
        k = [u for u in ts if u <= tt]; return m[k[-1]] if k else None
    def rel(i):   # 第 i 根的 比加權15 = 個股近 15 分 % − 加權近 15 分變化
        r1, r0 = rows[i], rows[i - 15]
        a, b_ = ixat(r1[0]), ixat(r0[0])
        if a is None or b_ is None or not r0[4]: return None
        return (r1[4] / r0[4] - 1) * 100 - (a - b_)
    x1, x0 = rel(-1), rel(-6)
    if x1 is None or x0 is None: return False
    return (c - lo) / (hi - lo) <= IMP_OS_LOWDUMP[0] and x1 - x0 <= IMP_OS_LOWDUMP[1]
IMP_NS_DEEP = (-4.0, 0)   # 2026-12-30 19:29 使用者「改」(究極檢討 A 華通 2313 新空 10:08 −5,402,對 A 新空 96 筆贏單;只改進版 = 主導$ + 虛擬A):
#   新空開新倉時 個股今天已比加權弱 ≥ |[0]| 個百分點(對昨收 − 加權對昨收 ≤ [0])且 大盤寬度同向數 ≥ [1](寬度沒有在 開盤 / 60 / 30 / 10 分各時段轉弱)
#   → 已經跌深、大盤沒轉壞,再追空容易反彈,這筆不做(原空 / 速空 / 加碼不套)。A 23 天完整連鎖只動 12/30 +5,402(1,077,524 → 1,082,926)、0 誤砍;−3.5 / −1 一樣。保險(單一樣本)。None = 關
def imp_ns_deep(day, code, TB, t, br=None):
    """2026-12-30 IMP_NS_DEEP:比加權今 ≤ a 且 寬度同向數 ≥ b → True(擋);缺昨收 / 加權 / 寬度不擋"""
    if not IMP_NS_DEEP: return False
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    pb = _pbar(day, code) or []
    if not rows or not pb or not pb[-1][4]: return False
    try: ts, m = imp_ix(day)
    except Exception: return False
    k = [u for u in ts if u <= t]
    if not k: return False
    if (rows[-1][4] / pb[-1][4] - 1) * 100 - m[k[-1]] > IMP_NS_DEEP[0]: return False
    if br is None:
        try: br = imp_tri_ctx(day, TB)[4] or {}
        except Exception: br = {}
    vs = [(q, br[q]) for q in sorted(br) if q <= t and br[q] is not None]
    if len(vs) < 2: return False
    o = vs[0][1]; now = vs[-1][1]; mm = _hm_m(t)
    def ago(n):
        c = [v for q, v in vs if _hm_m(q) <= mm - n]; return c[-1] if c else o
    return sum(1 if now - p > 0 else -1 if now - p < 0 else 0 for p in (o, ago(60), ago(30), ago(10))) >= IMP_NS_DEEP[1]
IMP_NL_V5 = 3.0   # 2026-12-30 19:47 使用者「改」(究極檢討 A 力特 3051 新多 10:38 −2,883 停損,對 A 新多 62 筆贏單;只改進版 = 主導$ + 虛擬A):
#   新多開新倉時 近 5 根平均量 ≥ 前 30 根平均量(含昨天 K)× 3 → 近 5 分爆量急拉才追,容易買在末端,這筆不做(原多 / 速多 / 加碼不套)。
#   力特 4.45 倍、62 筆贏單最高 1.88 倍;A 23 天完整連鎖只動 12/30 +2,883(1,082,926 → 1,085,809)、0 誤砍;2.5 倍一樣。保險(單一樣本)。None = 關
def imp_nl_v5(day, code, TB, t):
    """2026-12-30 IMP_NL_V5:近 5 根均量 ÷ 前 30 根均量 ≥ IMP_NL_V5 → True(擋);不足 35 根不擋"""
    if not IMP_NL_V5: return False
    R = list(_pbar(day, code) or []) + [r for r in (TB.get(code) or []) if r[0] <= t]
    if len(R) < 36: return False
    a30 = sum((r[5] or 0) for r in R[-35:-5]) / 30
    return a30 > 0 and sum((r[5] or 0) for r in R[-5:]) / 5 / a30 >= IMP_NL_V5
IMP_NL_IXLOW = (5, -0.3)   # 2026-12-30 20:02 使用者「改」(究極檢討 A 正文 4906 新多 09:44 −2,648,對 A 新多 62 筆贏單;只改進版 = 主導$ + 虛擬A):
#   新多開新倉時 加權近 30 分創今天新低 ≥ [0] 次 且 台指期比加權弱(台指對昨收 − 加權對昨收 ≤ [1])→ 大盤正在破底、期貨帶頭跌,這筆不做(原多 / 速多 / 加碼不套)。
#   正文 5 次、62 筆贏單最多 4 次;A 23 天完整連鎖只動 12/30 +2,648(1,085,809 → 1,088,457)、0 誤砍;4 次 / −0.2 一樣。保險(單一樣本)。None = 關
#   2026-12-30 20:15 使用者「改」:原多也套(究極檢討 啟碁 6285 原多 09:46 −1,590,啟碁 5 次、20 筆原多贏單最多 2 次;A 23 天 1,088,457 → 1,089,451、0 誤砍)。
def imp_ol_vtop(day, t):
    """2026-12-31 IMP_OL_VTOP:加權近 30 分創今低次數 ≥ a 且 離今高 ≤ b → True(擋);缺資料不擋"""
    if not IMP_OL_VTOP: return False
    try: m = (imp_ix(day) or ((), {}))[1]
    except Exception: return False
    k = sorted(u for u in m if "09:00" <= u <= t)
    if len(k) < 2: return False
    lo = m[k[0]]; n = 0
    for u in k[1:]:
        if m[u] < lo:
            lo = m[u]
            if _hm_m(t) - _hm_m(u) < 30: n += 1
    return n >= IMP_OL_VTOP[0] and max(m[u] for u in k) - m[k[-1]] <= IMP_OL_VTOP[1]
def imp_s_narrow(day, code, e, t, nw, br):
    """2026-12-31 IMP_S_NARROW:加權 5 點連線斜率 ≥ a 且 今天到 t 寬度最高 ≤ b → True(擋);新空 個股對昨收 ≥ 0 不擋;缺資料不擋"""
    if not IMP_S_NARROW or not br: return False
    try:
        bk = [v for u, v in br.items() if u <= t and v is not None]
        m = (imp_ix(day) or ((), {}))[1]; ik = sorted(u for u in m if "09:00" <= u <= t)
        if not bk or len(ik) < 2: return False
        if nw:
            y = _prev_close(day, code)
            if y and (float(e) / y - 1) * 100 >= 0: return False
        M = _hm_m(t); o = m[ik[0]]; now = m[ik[-1]]
        ia = lambda n: (lambda kk: m[kk[-1]] if kk else o)([u for u in ik if _hm_m(u) <= M - n]) if M - n >= _hm_m(ik[0]) else o
        ys = [p - o for p in (o, ia(60), ia(30), ia(10), now)]; my = sum(ys) / 5
        sl = sum((i - 2) * (v - my) for i, v in enumerate(ys)) / 10
        return sl >= IMP_S_NARROW[0] and max(bk) <= IMP_S_NARROW[1]
    except Exception: return False
def imp_ol_gapreb(day, t, br, tx):
    """2026-12-31 IMP_OL_GAPREB:寬度近 30 分上升 ≥ a 且 台指對昨收 ≤ b → True(擋);缺資料不擋。br = imp_tri_ctx()[4],tx = imp_txf(day)"""
    if not IMP_OL_GAPREB or not br or not tx or not tx[0]: return False
    try:
        bk = sorted(u for u in br if u <= t and br[u] is not None)
        if not bk: return False
        b30 = [u for u in bk if _hm_m(u) <= _hm_m(t) - 30] or bk[:1]
        tk = [u for u in tx[1] if u <= t]
        if not tk: return False
        return br[bk[-1]] - br[b30[-1]] >= IMP_OL_GAPREB[0] and (tx[1][max(tk)] / tx[0] - 1) * 100 <= IMP_OL_GAPREB[1]
    except Exception: return False
def imp_bao_a(day, TB, code, sd, t, e, fast=False, nw=False, r_=None):
    """2027-01-01 19:28 虛擬A 全部保利一次套(回測 _abao 和實盤 中繼 imp_bao_tick 共用);回 (xt, xp, why) 或原本 r_"""
    x = dict(code=code, sd=sd, t=t, e=e, fast=fast, nw=nw)
    if (IMP_BAO_A3 or IMP_BAO_A4) and x["sd"] > 0: r_ = imp_bao(day, TB, x["code"], 1, x["t"], x["e"], r_, ("A3",) + (("A4",) if x.get("fast") else ()))   # 2026-12-31 保利(只虛擬 / 回測);A4 只速多
    if IMP_BAO_A6 and x["sd"] < 0: r_ = imp_bao(day, TB, x["code"], -1, x["t"], x["e"], r_, ("A6",))   # 2026-12-31 20:16 保利(只虛擬 / 回測)
    if IMP_BAO_A7 and x["sd"] > 0: r_ = imp_bao(day, TB, x["code"], 1, x["t"], x["e"], r_, ("A7",))   # 2026-12-31 21:44 孤軍爆量長上影 保利(只虛擬 / 回測)
    if (IMP_BAO_A8 or IMP_BAO_A9) and x["sd"] < 0: r_ = imp_bao(day, TB, x["code"], -1, x["t"], x["e"], r_, tuple(k for k, v_ in (("A8", IMP_BAO_A8), ("A9", IMP_BAO_A9)) if v_))   # 2026-12-31 22:17 空單 下影承接 / 跌深族群轉強 保利
    if IMP_BAO_A10 and x["sd"] > 0 and x.get("nw") and not x.get("fast"): r_ = imp_bao(day, TB, x["code"], 1, x["t"], x["e"], r_, ("A10",))   # 2026-12-31 23:18 新多 長上影創高被跌破 保利
    if IMP_BAO_A11 and x["sd"] < 0: r_ = imp_bao(day, TB, x["code"], -1, x["t"], x["e"], r_, ("A11",))   # 2027-01-01 00:54 空單 大盤續創低 個股相對轉強 保利
    if IMP_BAO_A12: r_ = imp_bao(day, TB, x["code"], 1 if x["sd"] > 0 else -1, x["t"], x["e"], r_, ("A12",))   # 2027-01-01 01:30 爆量 K 被收破 保利(同 B6)
    if IMP_BAO_A13 and x["sd"] > 0: r_ = imp_bao(day, TB, x["code"], 1, x["t"], x["e"], r_, ("A13",))   # 2027-01-01 08:21 大跌盤寬度假突破 保利(同 B4)
    if IMP_BAO_A14 and x["sd"] < 0: r_ = imp_bao(day, TB, x["code"], -1, x["t"], x["e"], r_, ("A14",))   # 2027-01-01 09:10 大跌日 GL 回升 空單保利
    if IMP_BAO_A15 and x["sd"] < 0 and x.get("fast"): r_ = imp_bao(day, TB, x["code"], -1, x["t"], x["e"], r_, ("A15",))   # 2027-01-01 09:54 速空 大盤反向停滯 保利
    if IMP_BAO_A16 and x["sd"] < 0: r_ = imp_bao(day, TB, x["code"], -1, x["t"], x["e"], r_, ("A16",))   # 2027-01-01 10:32 大跌盤 跌深離均價 GL 翻上 空單保利
    if IMP_BAO_A17 and x["sd"] > 0: r_ = imp_bao(day, TB, x["code"], 1, x["t"], x["e"], r_, ("A17",))   # 2027-01-01 10:59 大盤急拉 個股不跟 多單保利
    if IMP_BAO_A19 and x["sd"] > 0: r_ = imp_bao(day, TB, x["code"], 1, x["t"], x["e"], r_, ("A19",))   # 2027-01-01 13:35 大盤開口擴大 個股 OBV 轉弱 多單保利
    if IMP_BAO_A20 and x["sd"] < 0: r_ = imp_bao(day, TB, x["code"], -1, x["t"], x["e"], r_, ("A20",))   # 2027-01-01 13:35 大盤回高 個股已反彈 空單保利
    return r_


def imp_bao(day, TB, code, sd, t, e, ex, kinds):
    """2026-12-31 保利(只虛擬 / 回測):在原本出場 ex=(xt, xp, why) 之前,若保利條件先成立 → 回傳新的 (xt, xp, why);kinds 內:
       'A3' 反彈盤寬度停漲(IMP_BAO_A3);'B1' 反彈盤 GL 消退 + 量縮 → 掛前高下一檔(ssm_live.VIRT_BAO_B1);'B2' 族群散了 + 寬度退潮(VIRT_BAO_B2);'B3' 緩漲盤 空單 寬度假跌破(VIRT_BAO_B3)。B3 只空單,其他只多單"""
    if sd <= 0 and not ({"B3", "A6", "B6", "A8", "B8", "A9", "B9", "A11", "B10", "A12", "A14", "A15", "A16", "B11", "B12", "A20"} & set(kinds)): return ex
    try:
        rows = list(TB.get(code) or []); pb = list(_pbar(day, code) or []); R = pb + rows; n0 = len(pb)
        xt = ex[0] if ex else None
        idx = [i for i in range(n0, len(R)) if R[i][0] > t and (xt is None or R[i][0] <= xt)]
        if not idx: return ex
        if "A10" in kinds:   # 2026-12-31 23:18 A10 新多 長上影創新高 K 被跌破:浮盈曾 ≥[3]%、量 ≥[0] 倍、上影 ≥[1]、創新高的 K,[2] 根內 收破它的低點 且 當下 ≥[4]% → 保利
            P10 = IMP_BAO_A10
            if not P10 or sd <= 0: return ex
            pk = 0; ext = None; bv = None
            for i in idx:
                u, o_, h, l, c, v = R[i][0], R[i][1], R[i][2], R[i][3], R[i][4], (R[i][5] or 0)
                pk = max(pk, (h / e - 1) * 100); gn = (c / e - 1) * 100
                if bv is not None:
                    j, bh, bl = bv
                    if i - j > P10[2] or h > bh: bv = None
                    elif c < bl and gn >= P10[4]: return (u, c, "保利 長上影創高被跌破")
                newx = ext is None or h >= ext
                ext = h if ext is None else max(ext, h)
                if i >= 30 and h > l and newx and pk >= P10[3]:
                    vm = sum((R[k][5] or 0) for k in range(i - 30, i)) / 30
                    if vm > 0 and v / vm >= P10[0] and (h - c) / (h - l) >= P10[1]: bv = (i, h, l)
            return ex
        if "B6" in kinds or "A12" in kinds:   # 2027-01-01 A12 = 同一條給虛擬A;2026-12-31 21:32 B6 爆量 K 被收破(多空都套):順向爆量 ≥[0] 倍 K 後 [1] 根內 沒再創新高 / 新低 且 收破那根另一端 → 保利
            import ssm_live as _S6
            B6 = getattr(_S6, "VIRT_BAO_B6", None) if "B6" in kinds else IMP_BAO_A12
            if not B6: return ex
            pk = 0; bv = None
            for i in idx:
                u, o_, h, l, c, v = R[i][0], R[i][1], R[i][2], R[i][3], R[i][4], (R[i][5] or 0)
                pk = max(pk, ((h if sd > 0 else l) / e - 1) * 100 * sd); gn = (c / e - 1) * 100 * sd
                if bv is not None:
                    j, bh, bl = bv
                    if i - j > B6[1] or (h > bh if sd > 0 else l < bl): bv = None
                    elif (c < bl if sd > 0 else c > bh) and gn >= B6[3] and pk >= B6[2]: return (u, c, "保利 爆量K被收破")
                if i >= 30:
                    vm = sum((R[k][5] or 0) for k in range(i - 30, i)) / 30
                    if vm > 0 and v / vm >= B6[0] and sd * (c - o_) > 0 and pk >= B6[2]: bv = (i, h, l)
            return ex
        br = imp_tri_ctx(day, TB)[4] or {}; bk = sorted(u for u in br if br[u] is not None)
        ixm = (imp_ix(day) or ((), {}))[1]
        if not bk or not ixm: return ex
        def bago(u, n):
            c = [k for k in bk if _hm_m(k) <= _hm_m(u) - n]; return br[c[-1]] if c else br[bk[0]]
        def bnow(u):
            c = [k for k in bk if k <= u]; return br[c[-1]] if c else None
        def ixn(u):
            c = [k for k in ixm if k <= u]; return ixm[max(c)] if c else None
        CL = [r[4] for r in R]
        GL = [None] * len(R)
        for i in range(27, len(R)):
            ka = sum(CL[i-9:i+1]) / 10; kb = sum(CL[i-27:i+1]) / 28; GL[i] = (ka - kb) / kb * 100 if kb else None
        try:
            from industry_map import IND
            g = IND.get(code)
        except Exception: g = None
        def grp(u):
            if not g: return None, None
            def c15(cd):
                rr = [r for r in (TB.get(cd) or []) if r[0] <= u]
                if len(rr) < 16 or not rr[-16][4]: return None
                return (rr[-1][4] / rr[-16][4] - 1) * 100
            me = c15(code); oth = [v for v in (c15(cd) for cd in TB if cd != code and IND.get(cd) == g) if v is not None]
            if me is None or len(oth) < 2: return None, None
            return sum(1 for v in oth if v > 0) / len(oth), me - sum(oth) / len(oth)
        tk = lambda p: 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5
        if "B7" in kinds or "A7" in kinds:   # 2026-12-31 21:44 B7 / A7 孤軍爆量長上影(只多單):量 ≥[0] 倍、上影 ≥[1]、族群上漲比 ≤[2]、比族群 ≥[3]%、浮盈曾 ≥[4]%、當下 ≥[5]% → 保利
            import ssm_live as _S7
            P7 = getattr(_S7, "VIRT_BAO_B7", None) if "B7" in kinds else IMP_BAO_A7
            if not P7 or sd <= 0: return ex
            pk = 0
            for i in idx:
                u, o_, h, l, c, v = R[i][0], R[i][1], R[i][2], R[i][3], R[i][4], (R[i][5] or 0)
                pk = max(pk, (h / e - 1) * 100); gn = (c / e - 1) * 100
                if i < 30 or h <= l: continue
                vm = sum((R[k][5] or 0) for k in range(i - 30, i)) / 30
                if vm <= 0 or v / vm < P7[0] or (h - c) / (h - l) < P7[1] or pk < P7[4] or gn < P7[5]: continue
                gr, rel = grp(u)
                if gr is not None and rel is not None and gr <= P7[2] and rel >= P7[3]: return (u, c, "保利 孤軍爆量長上影")
            return ex
        if "B11" in kinds:   # 2027-01-01 11:48 B11 大盤從低點反彈 空單 GL 翻上穿 GT:浮盈曾 ≥[2]%、當下 ≥[3]% 時第一次 GL 由下往上穿 GT,那根 加權離今低 ≥[0] 個百分點 且 寬度今天最低 ≤[1]% 才出(不符 → 這筆不再看)
            import ssm_live as _S11b
            P = getattr(_S11b, "VIRT_BAO_B11", None)
            if not P or sd >= 0: return ex
            GT = [None] * len(R)
            for i in range(len(R)):
                w = GL[max(0, i - 9):i + 1]
                if GL[i] is not None and len(w) == 10 and None not in w: GT[i] = sum(w) / 10
            pk = 0; prv = None
            for i in idx:
                u, l, c = R[i][0], R[i][3], R[i][4]
                pk = max(pk, (1 - l / e) * 100); gn = (1 - c / e) * 100
                d1 = None if GL[i] is None or GT[i] is None else GT[i] - GL[i]
                if pk >= P[2] and gn >= P[3] and d1 is not None and prv is not None and d1 < 0 and prv >= 0:
                    ks = [k for k in ixm if k <= u]; ixu = ixn(u); bs = [br[k] for k in bk if k <= u]
                    if ks and ixu is not None and bs and ixu - min(ixm[k] for k in ks) >= P[0] and min(bs) * 100 <= P[1]: return (u, c, "保利 大盤反彈GL翻上")
                    return ex
                prv = d1
            return ex
        if "A19" in kinds or "A20" in kinds:   # 2027-01-01 13:35 一根一根全參數掃:A19 多單 大盤均線開口擴大 + 個股 OBV 長均往下;A20 空單 加權在今高附近 + 個股已從今低反彈一大段(浮盈曾 ≥[2]%、當下 ≥[3]% 的任一根成立就收盤出)
            P = IMP_BAO_A19 if "A19" in kinds else IMP_BAO_A20
            if not P or (sd <= 0 if "A19" in kinds else sd >= 0): return ex
            ik = sorted(ixm)
            def kakb(u, back=0):
                ser = [ixm[k] for k in ik if k <= u]
                if back: ser = ser[:-back] if len(ser) > back else []
                if len(ser) < 28: return None
                return sum(ser[-10:]) / 10 - sum(ser[-28:]) / 28
            VO = [(r[5] or 0) for r in R]; OB = [0.0]
            for k in range(1, len(R)): OB.append(OB[-1] + (VO[k] if CL[k] > CL[k - 1] else -VO[k] if CL[k] < CL[k - 1] else 0))
            pk = 0
            for i in idx:
                u, h, l, c = R[i][0], R[i][2], R[i][3], R[i][4]
                pk = max(pk, ((h / e - 1) if sd > 0 else (1 - l / e)) * 100); gn = (c / e - 1) * 100 * sd
                if pk < P[2] or gn < P[3]: continue
                if "A19" in kinds:
                    if i < 33: continue
                    a, b = kakb(u), kakb(u, 5); a30 = sum(VO[i - 30:i]) / 30
                    if a is None or b is None or a30 <= 0: continue
                    ocs = (sum(OB[i - 27:i + 1]) / 28 - sum(OB[i - 32:i - 4]) / 28) / a30
                    if a - b >= P[0] and ocs <= P[1]: return (u, c, "保利 大盤開口擴大個股OBV轉弱")
                else:
                    ks = [k for k in ik if k <= u]; ixu = ixn(u)
                    if not ks or ixu is None: continue
                    td = R[n0:i + 1]; il = min(range(len(td)), key=lambda j: td[j][3]); lo = td[il][3]; ha = max(r[2] for r in td[il:])
                    if max(ixm[k] for k in ks) - ixu <= P[0] and lo and (ha / lo - 1) * 100 >= P[1]: return (u, c, "保利 大盤回高個股已反彈")
            return ex
        if "A17" in kinds:   # 2027-01-01 10:59 A17 大盤急拉 個股不跟 多單 GL 翻下穿 GT:浮盈曾 ≥[1]%、當下 ≥[2]% 時第一次 GL 由上往下穿 GT,那根 寬度比 5 分前 ≥ +[0] 個百分點 才出(不符 → 這筆不再看)
            P17 = IMP_BAO_A17
            if not P17 or sd <= 0: return ex
            GT = [None] * len(R)
            for i in range(len(R)):
                w = GL[max(0, i - 9):i + 1]
                if GL[i] is not None and len(w) == 10 and None not in w: GT[i] = sum(w) / 10
            pk = 0; prv = None
            for i in idx:
                u, h, c = R[i][0], R[i][2], R[i][4]
                pk = max(pk, (h / e - 1) * 100); gn = (c / e - 1) * 100
                d1 = None if GL[i] is None or GT[i] is None else GL[i] - GT[i]
                if pk >= P17[1] and gn >= P17[2] and d1 is not None and prv is not None and d1 < 0 and prv >= 0:
                    b0 = bnow(u)
                    if b0 is not None and (b0 - bago(u, 5)) * 100 >= P17[0]: return (u, c, "保利 大盤急拉個股不跟")
                    return ex
                prv = d1
            return ex
        if "A16" in kinds:   # 2027-01-01 10:32 A16 大跌盤 跌深離均價 空單 GL 翻上穿 GT:浮盈曾 ≥[2]%、當下 ≥[3]% 時第一次 GL 由下往上穿 GT(GT = GL 10 根均),那根 加權(對昨收)≤ −[0]% 且 收盤比今天 VWAP 低 ≥[1]% 才出(不符 → 這筆不再看)
            P16 = IMP_BAO_A16
            if not P16 or sd >= 0: return ex
            GT = [None] * len(R)
            for i in range(len(R)):
                w = GL[max(0, i - 9):i + 1]
                if GL[i] is not None and len(w) == 10 and None not in w: GT[i] = sum(w) / 10
            pk = 0; prv = None; cv = 0.0; vv = 0.0
            for i in range(n0, len(R)):
                c, v = R[i][4], (R[i][5] or 0); cv += c * v; vv += v
                if i not in idx: continue
                u, l = R[i][0], R[i][3]
                pk = max(pk, (1 - l / e) * 100); gn = (1 - c / e) * 100
                d1 = None if GL[i] is None or GT[i] is None else GT[i] - GL[i]
                if pk >= P16[2] and gn >= P16[3] and d1 is not None and prv is not None and d1 < 0 and prv >= 0:
                    ixu = ixn(u); vw = cv / vv if vv else c
                    if ixu is not None and ixu <= -P16[0] and (c / vw - 1) * 100 <= -P16[1]: return (u, c, "保利 跌深GL翻上")
                    return ex
                prv = d1
            return ex
        if "A15" in kinds or "B12" in kinds:   # 2027-01-01 09:54 A15 速空 大盤反向 + 停滯:浮盈曾 ≥[2]%、加權從進場起反向漲 ≥[0]、[1] 根沒再創新低 且 當下 ≥[3]% → 收盤出;12:08 B12 = 同一條給虛擬B
            import ssm_live as _S12
            P15 = IMP_BAO_A15 if "A15" in kinds else getattr(_S12, "VIRT_BAO_B12", None)
            if not P15 or sd >= 0: return ex
            pk = 0; ext = None; last = 0; ix0 = None
            for n_, i in enumerate(idx):
                u, l, c = R[i][0], R[i][3], R[i][4]; ixu = ixn(u)
                if ix0 is None and ixu is not None: ix0 = ixu
                pk = max(pk, (1 - l / e) * 100); gn = (1 - c / e) * 100
                if ext is None or l < ext: ext = l; last = n_
                if ixu is None or ix0 is None: continue
                if pk >= P15[2] and gn >= P15[3] and ixu - ix0 >= P15[0] and n_ - last >= P15[1]: return (u, c, "保利 速空大盤反向停滯")
            return ex
        if "A14" in kinds:   # 2027-01-01 09:10 A14 大跌日 空單 GL 從低點回升:浮盈曾 ≥[3]%、GL 比最低回升 ≥[0] 且 當下 ≥[4]% 的第一根,那時 加權離今高 ≥[1]% 且 寬度方向性 ≥[2] 才出(不符 → 這筆不再看)
            P14 = IMP_BAO_A14
            if not P14 or sd >= 0: return ex
            pk = 0; gmin = None
            for i in idx:
                u, l, c = R[i][0], R[i][3], R[i][4]
                pk = max(pk, (1 - l / e) * 100); gn = (1 - c / e) * 100
                if GL[i] is None: continue
                gmin = GL[i] if gmin is None else min(gmin, GL[i])
                if pk >= P14[3] and gn >= P14[4] and GL[i] - gmin >= P14[0]:
                    ks = [k for k in ixm if k <= u]; hi = max(ixm[k] for k in ks) if ks else None; ixu = ixn(u)
                    bs = [k for k in bk if k <= u]; dr = None
                    if len(bs) >= 2:
                        path = sum(abs(br[bs[j]] - br[bs[j-1]]) for j in range(1, len(bs))); dr = (br[bs[-1]] - br[bs[0]]) / path if path else 0
                    if hi is not None and ixu is not None and dr is not None and hi - ixu >= P14[1] and dr >= P14[2]: return (u, c, "保利 大跌日GL回升")
                    return ex
            return ex
        if {"A11", "B10"} & set(kinds):   # 2027-01-01 00:54 空單 大盤續創低 個股相對轉強:浮盈曾 ≥[2]%、加權近 30 分創新低 ≥[1] 次、比族群15 連 [4] 根 ≥[0]、當下 ≥[3]% → 保利
            import ssm_live as _S11
            P11 = getattr(_S11, "VIRT_BAO_B10", None) if "B10" in kinds else IMP_BAO_A11
            if not P11 or sd >= 0: return ex
            ik = sorted(ixm); nlt = []; lo_ = None
            for k in ik:
                if lo_ is None or ixm[k] < lo_: lo_ = ixm[k]; nlt.append(_hm_m(k))
            pk = 0; RH = []
            for i in idx:
                u, l, c = R[i][0], R[i][3], R[i][4]
                pk = max(pk, (1 - l / e) * 100); gn = (1 - c / e) * 100
                if pk < P11[2]: RH = []; continue
                gr, rel = grp(u); RH.append(rel)
                nn = sum(1 for q in nlt if _hm_m(u) - 30 < q <= _hm_m(u))
                hh = RH[-P11[4]:]
                if gn >= P11[3] and nn >= P11[1] and len(hh) == P11[4] and None not in hh and min(hh) >= P11[0]: return (u, c, "保利 大盤續創低個股轉強")
            return ex
        if {"A8", "B8", "A9", "B9"} & set(kinds):   # 2026-12-31 22:17 空單 A8 / B8 下影承接(大盤平穩)、A9 / B9 跌深後族群轉強
            import ssm_live as _S8
            P8 = (getattr(_S8, "VIRT_BAO_B8", None) if "B8" in kinds else IMP_BAO_A8) if ({"A8", "B8"} & set(kinds)) else None
            P9 = (getattr(_S8, "VIRT_BAO_B9", None) if "B9" in kinds else IMP_BAO_A9) if ({"A9", "B9"} & set(kinds)) else None
            if sd >= 0 or not (P8 or P9): return ex
            pk = 0; ext = None; bv = None; GH = []
            for i in idx:
                u, o_, h, l, c, v = R[i][0], R[i][1], R[i][2], R[i][3], R[i][4], (R[i][5] or 0)
                pk = max(pk, (1 - l / e) * 100); gn = (1 - c / e) * 100
                if P8:
                    if bv is not None:
                        j, bh = bv
                        if i - j > P8[2] or l < R[j][3]: bv = None
                        elif c > bh and gn >= P8[4]:
                            b0 = bnow(u); ws = [br[k] for k in bk if _hm_m(u) - 30 <= _hm_m(k) <= _hm_m(u)]
                            i30 = [ixm[k] for k in ixm if _hm_m(k) <= _hm_m(u) - 30]; ixu = ixn(u)
                            if ws and ixu is not None and (max(ws) - min(ws)) * 100 <= P8[5] and (ixu - (i30[-1] if i30 else ixm[min(ixm)])) >= P8[6]: return (u, c, "保利 下影承接")
                            bv = None
                    newx = ext is None or l <= ext
                    ext = l if ext is None else min(ext, l)
                    if i >= 30 and h > l and newx and pk >= P8[3]:
                        vm = sum((R[k][5] or 0) for k in range(i - 30, i)) / 30
                        if vm > 0 and v / vm >= P8[0] and (c - l) / (h - l) >= P8[1]: bv = (i, h)
                if P9:   # 族群轉強 第一次出現時才判斷(跌深 + 不再比族群弱 才出;不符 → 這筆不再看)
                    gr, rel = grp(u); GH.append(gr)
                    if pk >= P9[3] and gr is not None and len(GH) >= 2:
                        hh = [x for x in GH[-P9[2]:] if x is not None]
                        b0 = bnow(u); b5 = bago(u, 5)
                        if gn >= P9[4] and gr >= P9[0] and hh and min(hh) <= P9[1] and b0 is not None and b0 - b5 >= 0:
                            if GL[i] is not None and GL[i] <= P9[5] and rel is not None and rel >= P9[6]: return (u, c, "保利 跌深族群轉強")
                            P9 = None
                            if not P8: return ex
            return ex
        import ssm_live as _SS
        B1 = getattr(_SS, "VIRT_BAO_B1", None) if "B1" in kinds else None
        B2 = getattr(_SS, "VIRT_BAO_B2", None) if "B2" in kinds else None
        A3 = IMP_BAO_A3 if "A3" in kinds else None
        A4 = IMP_BAO_A4 if "A4" in kinds else None
        B4 = getattr(_SS, "VIRT_BAO_B4", None) if "B4" in kinds else (IMP_BAO_A13 if "A13" in kinds else None)   # 2027-01-01 A13 = 同一條給虛擬A
        B5 = getattr(_SS, "VIRT_BAO_B5", None) if "B5" in kinds else None
        ix_e = ixn(t) if B5 else None
        _tx = imp_txf(day) if B4 else None
        def txp(u):
            if not _tx or not _tx[0]: return None
            c_ = [k for k in _tx[1] if k <= u]; return (_tx[1][max(c_)] / _tx[0] - 1) * 100 if c_ else None
        if sd < 0:   # 2026-12-31 16:37 B3 緩漲盤 空單 寬度假跌破保利
            A6 = IMP_BAO_A6 if "A6" in kinds else None
            if A6:   # 2026-12-31 20:16 A6 大漲盤回檔到平盤附近(支撐)+ 寬度仍高 → 空單保利
                ix_e = ixn(t)
                if ix_e is not None and ix_e >= A6[0]:
                    for i in idx:
                        u, c = R[i][0], R[i][4]; ixu = ixn(u); b0 = bnow(u)
                        if ixu is None or b0 is None: continue
                        if ixu <= A6[1] and (1 - c / e) * 100 >= A6[2]:
                            if b0 * 100 >= A6[3]: return (u, c, "保利 大漲盤回檔到平盤")
                            break
            B3 = getattr(_SS, "VIRT_BAO_B3", None) if "B3" in kinds else None
            if not B3: return ex
            pk = 0
            for i in idx:
                u, l, c = R[i][0], R[i][3], R[i][4]
                pk = max(pk, (1 - l / e) * 100)
                if pk < B3[0]: continue
                now = [k for k in bk if k <= u]
                if len(now) < B3[1] + B3[2] + 1: continue
                vs = [br[k] for k in now]; path = sum(abs(vs[j] - vs[j-1]) for j in range(1, len(vs)))
                drn = (vs[-1] - vs[0]) / path if path else 0
                ix = ixn(u); ix0 = ixm[min(ixm)] if ixm else None
                if ix is None or ix0 is None or drn < B3[3] or ix - ix0 < B3[4]: continue
                bn = br[now[-1]]
                for j in range(1, B3[2] + 1):
                    kj = now[-1-j]; prev = [br[k] for k in now if _hm_m(kj) - B3[1] <= _hm_m(k) < _hm_m(kj)]
                    if prev and br[kj] < min(prev) and bn >= min(prev) and (len(B3) < 6 or (1 - c / e) * 100 >= B3[5]): return (u, c, "保利 緩漲盤寬度假跌破")
            return ex
        P = None; VP = 0; GM = None; LIM = None
        for i in idx:
            u, o_, h, l, c, v = R[i][0], R[i][1], R[i][2], R[i][3], R[i][4], (R[i][5] or 0)
            if LIM is not None and h >= LIM: return (u, LIM, "保利 掛前高下一檔")
            if P is None or h > P: P, VP = h, v
            gl = GL[i]
            if gl is not None: GM = gl if GM is None else max(GM, gl)
            b0 = bnow(u); ix = ixn(u)
            if b0 is None or ix is None: continue
            if B5 and ix_e is not None and ix_e <= -B5[0] and ix >= B5[1] and (c / e - 1) * 100 >= B5[2] and b0 * 100 <= B5[3]:
                return (u, c, "保利 大跌反彈到平盤")
            if B4 and (P / e - 1) * 100 >= B4[0] and b0 * 100 <= B4[4]:
                tp = txp(u)
                if tp is not None and tp - ix >= B4[3]:
                    now = [k for k in bk if k <= u]
                    if len(now) >= B4[1] + B4[2] + 1:
                        for j in range(1, B4[2] + 1):
                            kj = now[-1-j]; prev = [br[k] for k in now if _hm_m(kj) - B4[1] <= _hm_m(k) < _hm_m(kj)]
                            if prev and br[kj] > max(prev) and b0 <= max(prev): return (u, c, "保利 大跌盤寬度假突破")
            if A4 and (P / e - 1) * 100 >= A4[1]:
                ih = [ixm[k] for k in ixm if k <= u and _hm_m(u) - _hm_m(k) <= 10]
                if ih and max(ih) >= A4[0] and max(ih) - ix >= A4[3]:
                    gr, rel = grp(u)
                    if rel is not None and rel <= A4[2]: return (u, c, "保利 大漲盤速多轉弱")
            if A3 and ix < 0 and (b0 - bago(u, 30)) * 100 >= A3[1] and (b0 - bago(u, 5)) * 100 <= A3[2] and (c / e - 1) * 100 >= A3[0]:
                return (u, c, "保利 反彈盤寬度停漲")
            pk = (P / e - 1) * 100
            if B1 and LIM is None and pk >= B1[0] and ix < 0 and (b0 - bago(u, 15)) * 100 >= B1[5] and (P - h) / P * 100 <= B1[1] and v <= B1[4] * max(VP, 1):
                K = B1[2]; gs = GL[i-K:i+1]
                if len(gs) == K + 1 and None not in gs and all(gs[j+1] < gs[j] for j in range(K)) and gs[0] - gs[-1] >= B1[3]:
                    gr, rel = grp(u)
                    if rel is not None and rel <= B1[6]:
                        LIM = P - tk(P)
                        if h >= LIM and c < LIM: return (u, LIM, "保利 掛前高下一檔")
            if B2 and (len(B2) < 6 or b0 * 100 >= B2[5]) and pk >= B2[0] and gl is not None and GM is not None and (P - h) / P * 100 <= B2[1] and GM - gl >= B2[2] and (b0 - bago(u, 15)) * 100 <= B2[4]:
                gr, rel = grp(u)
                if gr is not None and gr <= B2[3]: return (u, c, "保利 族群散了寬度退潮")
        return ex
    except Exception: return ex
def imp_nl_ixlow(day, t):
    """2026-12-30 IMP_NL_IXLOW:加權近 30 分創今低次數 ≥ a 且 台指減加權 ≤ b → True(擋);缺資料不擋"""
    if not IMP_NL_IXLOW: return False
    try: ts, m = imp_ix(day)
    except Exception: return False
    k = [u for u in ts if "09:00" <= u <= t]
    if len(k) < 2: return False
    lo = m[k[0]]; n = 0
    for u in k[1:]:
        if m[u] < lo:
            lo = m[u]
            if _hm_m(t) - _hm_m(u) < 30: n += 1
    if n < IMP_NL_IXLOW[0]: return False
    try:
        tx = imp_txf(day); kt = [u for u in tx[1] if u <= t]
        if not kt or not tx[0]: return False
        return (tx[1][max(kt)] / tx[0] - 1) * 100 - m[k[-1]] <= IMP_NL_IXLOW[1]
    except Exception: return False
IMP_OL_VTOP = (5, 0.07)   # 2026-12-31 00:13 使用者「改」(擋啟碁 6285 新多 09:48 −596;同虛擬B VIRT_OL_VTOP,A 自己驗證):
#   原多 / 新多(非速)開新倉時 加權近 30 分創今天新低 ≥ [0] 次 且 加權離今天高點 ≤ [1](% 點)= 先破底又 V 轉急拉到頂 → 不追。
#   和 IMP_S_NARROW 一起:A 23 天完整連鎖 1,089,451 → 1,090,047(+596;12/30 +2,841 → +3,437)、0 誤砍。保險(只今天)。None = 關
# 2026-12-31 11:52 使用者「改」IMP_S_NARROW 0.42 → 0.45(12/30 補進新股票後寬度最高 42.857%,0.42 太緊)
IMP_S_NARROW = (0.0, 0.45)   # 2026-12-31 00:13 使用者「改」(擋啟碁後補進來的 景碩 3189 新空 10:06 −12,347、再補進來的 華星光 4979 原空 10:15 −2,191;同虛擬B VIRT_OS_NARROW + 新空例外):
#   原空 / 新空(非速)開新倉時 加權過程往上(開盤 / 60 / 30 / 10 分前 / 現在 5 點連線斜率 ≥ [0])且 今天到現在寬度最高 ≤ [1](權值撐指數、全市場沒轉強)→ 不做;
#   新空例外:個股今天對昨收 ≥ 0(漲的股票從高點回落)照做。23 天第一筆進場只碰到景碩 / 華星光,放寬 45% / −0.02 一樣。保險(只今天)。None = 關
IMP_OL_GAPREB = (0.40, -0.7)   # 2026-12-31 13:17 使用者「改」(究極檢討 立端 6245 / 合勤控 3704 / 凌群 2453 原多 09:26~09:29 共 −9,566;只改進版):
#   原多(非速、非新)開新倉時 大盤寬度近 30 分上升 ≥ [0](0~1;不足 30 分用 09:00)且 台指期對昨收 ≤ [1](%)= 開盤大跌後急拉反彈、期貨還在平盤下 → 不做,這檔今天不再開原多。
#   A 24 天 1,090,152 → 1,099,718(+9,566,只動 12/31)、0 誤砍;12/08 寬度 +34 / 台指 −0.54 贏單不受影響。保險(單一樣本)。None = 關
IMP_BAO_LIVE = True   # 2027-01-01 19:28 使用者「實盤也要保利」:中繼 imp_bao_tick 對改進版實盤部位套虛擬A 全部保利(imp_bao_a);False = 實盤不套
IMP_BAO_A3 = None   # 2026-12-31 19:13 使用者「改」關掉:收盤完整資料 24 天全跑只觸發 2 次 合計 −3,501(定穎投控 12/09 誤砍;零壹 12/31 +1,497 但空出名額進 瑞祺電通 空 −1,995)。原值 (0.8, 20, 0)。
# 2026-12-31 15:08 使用者「改好的先上 虛擬ABC」(保利 究極檢討:立端 / 合勤控 / 凌群 12/31 先賺 +1% 後輸;只虛擬A / 回測,實盤出場不動):
#   多單 加權 < 0(還在平盤下)且 寬度比 30 分前升 ≥ [1] 點(反彈盤)且 寬度近 5 分 ≤ [2](寬度停漲)且 收盤浮盈 ≥ [0]% → 那根收盤出(保利)。
#   A 24 天 +11,700(救 合勤控 +4,800、立端 +5,000、凌群 +3,400、零壹 +1,500;砍 12/09 定穎 −3,000);BR 15~30 都正。None = 關
IMP_BAO_A8 = (4, 0.7, 8, 1.5, 1.0, 13, -0.45)   # 2026-12-31 22:17 使用者「先改 再找」保利(虛擬A 空單;同 ssm_live.VIRT_BAO_B8 下影承接;A 3 筆 +2,200)。None = 關
IMP_BAO_A9 = None   # 2026-12-31 22:40 實跑誤砍先關(原 (0.4, 0.15, 5, 1.5, 0.5, -0.54, -0.14));2026-12-31 22:17 同上(虛擬A 空單;同 VIRT_BAO_B9 跌深族群轉強;A 8 筆 +4,500 救 華邦電 12/15 ×2)。None = 關
IMP_NS_CRASHREB = (10, -2.0)   # 2027-01-01 03:59 使用者「改」(進場錯誤 特例漏洞究極檢討 12/28 國巨 / 華通 / 所羅門 / 楠梓電):新空 今天寬度曾 ≤ [0]%(幾乎全跌)且 進場時加權已反彈回 ≥ [1]% → 不做(只 A 新空)。
#   無帳面平倉下 A 新空 擋 4 筆 −17,113、0 誤砍;寬度 8.5~12 / 加權 −1.4~−2.8 都一樣;12/07、12/11 寬度 1.2~1.6 但加權還在 −3.8~−5.2 不擋。只有 12/28 一天樣本。None = 關
IMP_BAO_NOREV = True   # 2027-01-01 09:05 使用者「改」:被個股保利出場的股票 當天不開反方向新倉(同 IMP_ZP_NOREV 對帳面平倉的做法)。A 24 天 +13,986(12/10 旺宏 / 聯電 反手多不進 → 台玻 +7,977 → +15,954、11:11 再 +5,118)。False = 關
IMP_BAO_A19 = (0.125, -0.87, 1.5, 1.0)   # 2027-01-01 16:10 使用者「改」(重測:正式程式 24 天 +1,198、只觸發群創 12/01 508 → 1,706、0 誤砍;門檻 0.12 以下會誤砍 = 懸崖,使用者知情)。13:35 原規劃 (0.15, -0.9) 救不到群創自己
#   且 個股 Oc斜(OBV 28 均 5 分變化 ÷ 前 30 根均量)≤[1](錢在流出)→ 收盤出。研究 A 7 筆 +8,900 0 誤砍 3 天(0.13~0.17 都 0 誤砍)。None = 關
IMP_BAO_A20 = None   # 2027-01-01 13:35 正式程式 24 天 −1,304(定穎投控 12/24 6,321 → 3,320 誤砍),不上;原規劃 (0.45, 3.8, 1.5, 1.0)
#   且 個股 今低之後最高 比今低 ≥[1]%(已反彈一大段)→ 收盤出。研究 A 5 筆 +4,400 0 誤砍 5 天(加權 0.29~0.6 都 0 誤砍;反彈門檻往下會砍 1 筆)。None = 關
IMP_BAO_A17 = (3.5, 1.5, 1.0)   # 2027-01-01 10:59 使用者「改」(正式程式寬度用自己的股票池,12/29 瑞祺電通 3.01 誤砍 → 門檻 3.0 → 3.5;保住的最小 4.12)保利(只虛擬A 多單;台玻 12/03、群創 / 力積電 / 友達 12/08):浮盈曾 ≥[1]%、當下 ≥[2]% 時第一次 GL 翻下穿 GT,
#   那根 寬度比 5 分前急拉 ≥[0] 個百分點(大盤急漲個股不跟)→ 收盤出。研究 A 7 筆 +9,550 0 誤砍(只 2 天);門檻 2.7~4.1 一樣,2.6 砍定穎投控 12/17。None = 關
IMP_BAO_A16 = (1.5, 2.8, 1.5, 1.0)   # 2027-01-01 10:32 使用者「改」保利(只虛擬A 空單;華邦電 12/15):浮盈曾 ≥[2]%、當下 ≥[3]% 時第一次 GL 翻上穿 GT,那根 加權 ≤ −[0]%(大跌盤)
#   且 收盤比今天 VWAP 低 ≥[1]%(跌深離均價)→ 收盤出。研究 A 8 筆 +26,600 0 誤砍 5 天;加權 −1.25~−2.5 都 0 誤砍,離 VWAP 只 2.6~3.0 安全(2.5 砍南亞 12/15)。None = 關
IMP_BAO_A15 = (0.3, 45, 2.5, 0.5)   # 2027-01-01 09:54 使用者「那就只套 速空」保利(只虛擬A 速空;敬鵬 11/27):浮盈曾 ≥[2]%、加權從進場起反向漲 ≥[0]%、連 [1] 根沒再創新低、當下 ≥[3]% → 收盤出。
#   研究 24 天 速空只中敬鵬 1 筆 +3,000 0 誤砍(樣本 1 筆,觀察);套全部空單誤砍 3~15 筆不採。None = 關
IMP_BAO_A14 = (0.3, 2.2, -0.07, 1.5, 1.0)   # 2027-01-01 15:11 使用者「恢復」(15:00 依 11/25 關掉,但 11/27 前資料不齊全,不能當依據)。2027-01-01 09:10
#   加權離今高 ≥[1]%(大跌日)且 寬度方向性 ≥[2](寬度不再單邊下殺)→ 收盤出。無帳面平倉下 A 8 筆 +19,400 0 誤砍 3 天。None = 關
IMP_BAO_A13 = (1.0, 30, 5, 0.5, 20)   # 2027-01-01 08:21 使用者「改」保利(虛擬A 多單;同 ssm_live.VIRT_BAO_B4 大跌盤期貨領先 寬度假突破;無帳面平倉下 A 6 筆 +9,550 全 12/07,0 誤砍)。None = 關
IMP_BAO_A12 = (15, 3, 1.5, 0.5)   # 2027-01-01 01:30 使用者「改」保利(虛擬A 多空;同 ssm_live.VIRT_BAO_B6 爆量 K 被收破;無帳面平倉下 A 只有 定穎投控 12/24 +6,000,0 誤砍)。None = 關
IMP_BAO_A11 = (0.5, 15, 1.5, 1.0, 3)   # 2027-01-01 00:54 使用者「改」保利(虛擬A 空單;同 ssm_live.VIRT_BAO_B10;取代帳面類平倉的準備:12/28 中磊 / 力積電)。None = 關
IMP_BAO_A10 = (2, 0.7, 8, 2.5, 1.0)   # 2026-12-31 23:18 使用者「改」保利(只虛擬A 新多;依進場類型找:華邦電 12/03 ×2、合勤控 12/08):
#   新多 浮盈曾 ≥ [3]% 後 出現 量 ≥ 前 30 根均量 × [0]、上影 ≥ K 棒 [1]、創新高的 K,[2] 根內 收破它的低點 且 當下 ≥ [4]% → 收盤出。
#   A 新多 5 筆 +8,150 0 誤砍;量 2~2.5 / 浮盈曾 2.4~3% / 上影 0.7~0.9 / 3~8 根 都 0 誤砍。None = 關
IMP_BAO_A7 = (2, 0.3, 0.3, 3, 1.5, 0.5)   # 2026-12-31 21:44 使用者「改」保利(虛擬A 多單;同 ssm_live.VIRT_BAO_B7 孤軍爆量長上影;A 24 天 定穎投控 12/09 +500)。None = 關
IMP_BAO_A6 = (0.8, 0.6, 1.0, 60)   # 2026-12-31 20:16 使用者「改」保利(只虛擬A 空單;究極檢討 國巨 / 旺宏 12/10 新空 先賺後吐,B5 鏡像):
#   進場時加權 ≥ [0]%(大漲盤回檔空)、之後加權回落到 ≤ [1]%(平盤附近 = 支撐)且 浮盈 ≥ [2]% 時,寬度 ≥ [3]%(多數股票沒跟跌)→ 收盤出;寬度不夠 → 這筆不再看。
#   A 24 天 7 筆 +8,050(全 12/10:國巨 +4,000、聯電 +1,600、旺宏 +1,400、力特 +1,050、富喬 +1,000;誤砍 華邦電 −1,000),門檻 0.5~1.5 / 0.4~0.6 / 50~80 都正;單日樣本。B 同條件負 → 只 A。None = 關
IMP_BAO_A6N = 30   # 2026-12-31 21:13 使用者「改」:A6 大漲盤回檔到平盤 保利出場後 N 分內不開新空(平盤有撐 不追空;12/10 元太 / 燿華 不進 → 500 萬額度留給 台玻)。30 / 60 / 當天 結果一樣。None / 0 = 關
IMP_BAO_A4 = (2.0, 2.0, 0.0, 0.3)   # 2026-12-31 16:55 使用者「改」保利(只虛擬A 速多;究極檢討 定穎投控 3715 12/17 速多 曾 +3.57% → +0.6%):
#   速多 大漲盤(加權 10 分內最高 ≥ [0]%)、浮盈曾 ≥ [1]%、個股比族群15 ≤ [2](不再比族群強)、加權從 10 分內高點回落 ≥ [3] → 收盤出。A 24 天 +5,000(只定穎)、0 誤砍。None = 關
IMP_NL_VSPIKE = 10.0   # 2026-12-30 03:30 (使用者 02:07 交代合邏輯沒問題直接改;究極檢討 12/17 緯創 3231 新多 10:55 −319,對 58 筆新多贏單):
#   新多開新倉(原多 / 速多 / 加碼不套)時 那根量 ≥ 前 30 根均量(含前一天 K)× 10 → 爆量單根追高,這筆不做。緯創 11.8 倍、贏單差 6.7 個四分位距;
#   完整回測 22 天(和 IMP_NL_PTHI 一起)只動 12/17;8 / 9 / 10 / 11 倍一樣(6 倍誤砍 12/17)。None = 關
IMP_NL_PTHI = 0.65   # 2026-12-30 03:30 同上(究極檢討 12/17 仁寶 2324 新多 11:03 −355):新多開新倉 個股 PT ≥ 0.65 → 壓力太大(不管乖離),這筆不做;
#   仁寶 0.74、贏單最高 0.534(華通);0.6 / 0.65 / 0.72 一樣;兩條合計 12/17 +48,103 → +49,602,其他 21 天不變。None = 關
def imp_nl_vspt(day, code, TB, t):
    """2026-12-30 IMP_NL_VSPIKE / IMP_NL_PTHI:新多開新倉 → 擋的原因字串,不擋回 ''"""
    if IMP_NL_VSPIKE is None and IMP_NL_PTHI is None: return ''
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    if not rows: return ''
    if (day, code) not in _NLPB:
        try: _NLPB[(day, code)] = prev_bars(prev_day(day, {}), [code]).get(code) or []
        except Exception: _NLPB[(day, code)] = []
    pb = _NLPB[(day, code)]; R = list(pb) + rows
    if IMP_NL_VSPIKE is not None and len(R) >= 31:
        a30 = sum((r[5] or 0) for r in R[-31:-1]) / 30
        if a30 and (R[-1][5] or 0) / a30 >= IMP_NL_VSPIKE: return f"爆量單根(量 {(R[-1][5] or 0) / a30:.1f} 倍 ≥ {IMP_NL_VSPIKE:g})"
    if IMP_NL_PTHI is not None:
        gl, pt = _glpt(R, len(pb))
        if pt is not None and pt >= IMP_NL_PTHI: return f"個股壓力 PT {pt:.2f} ≥ {IMP_NL_PTHI:g}"
    return ''
IMP_NS_OBDUMP = -8.5   # 2026-12-30 02:40 使用者交代「找到特例 合邏輯沒問題直接改」(究極檢討 12/22 台玻 1802 新空 10:29 −357,對 93 筆新空贏單):
#   新空開新倉(原空 / 速空 / 加碼不套)時 個股 Ob減Oc ≤ −8.5(OBV 10 均 − 28 均,÷ 前 30 根均量;含前一天 K)→ OBV 已崩很深、賣壓早出完,這筆不做。
#   台玻 −9.08,贏單差 1.64 個四分位距;完整回測 22 天只動 12/22 +39,697 → +43,837;−7 ~ −8.5 一樣、0 誤砍。None = 關
IMP_NS_GTUP = 1.35   # 2026-12-30 02:40 同上(究極檢討 12/10 燿華 2367 新空 09:21 −536):新空開新倉 個股 GT ≥ 1.35(App 乖離圖 GT = GL 10 均,GL = (Ka10 − Kb28) ÷ Kb28 %)→ 還在上升趨勢,這筆不做;
#   燿華 1.527;完整回測 22 天只動 12/10 +31,468 → +33,491;1.2 / 1.35 一樣(1.0 誤砍 12/09 盟立 GT 1.17)。None = 關
def imp_ns_obgt(day, code, TB, t):
    """2026-12-30 IMP_NS_OBDUMP / IMP_NS_GTUP:新空開新倉 → 擋的原因字串,不擋回 ''"""
    if IMP_NS_OBDUMP is None and IMP_NS_GTUP is None: return ''
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    if not rows: return ''
    if (day, code) not in _NLPB:
        try: _NLPB[(day, code)] = prev_bars(prev_day(day, {}), [code]).get(code) or []
        except Exception: _NLPB[(day, code)] = []
    pb = _NLPB[(day, code)]; R = list(pb) + rows
    if IMP_NS_OBDUMP is not None and len(pb) >= 30 and len(R) >= 31:
        cl = [r[4] for r in R]; v = [r[5] or 0 for r in R]; O = [0.0]
        for k in range(1, len(R)): O.append(O[-1] + (v[k] if cl[k] > cl[k - 1] else -v[k] if cl[k] < cl[k - 1] else 0))
        j = len(R) - 1; a30 = sum(v[j - 30:j]) / 30 or 1
        obc = (sum(O[j - 9:j + 1]) / 10 - sum(O[j - 27:j + 1]) / 28) / a30
        if obc <= IMP_NS_OBDUMP: return f"OBV 已崩(Ob − Oc = {obc:.1f} ≤ {IMP_NS_OBDUMP:g})"
    if IMP_NS_GTUP is not None and len(R) >= 37:
        cl = [r[4] for r in R]; n = len(cl)
        gl = [((sum(cl[i - 9:i + 1]) / 10) / (sum(cl[i - 27:i + 1]) / 28) - 1) * 100 for i in range(n - 10, n)]
        gt = sum(gl) / 10
        if gt >= IMP_NS_GTUP: return f"個股乖離趨勢 GT {gt:.2f} ≥ {IMP_NS_GTUP:g}(還在上升)"
    return ''
IMP_FA_LOWVOL = 0.65   # 2026-12-30 02:07 使用者「改」(究極檢討 11/27 臻鼎 4958 速空加新空 09:39 −2,267,只跟 12 筆速單加一般空單贏單比):
#   速空抱著、新空 / 原空來加碼(速單加一般)時 大盤累量比 ≤ 0.65(今天到這分鐘累計量 ÷ 前 5 個交易日同一時間累計平均)→ 量縮日、賣壓沒延續,不加碼。
#   11/27(美國感恩節隔天)整天 0.49~0.55,贏單 0.776~1.261;完整回測 22 天只動 11/27 +19,727 → +21,400;0.53~0.77 結果一樣(0.8 會碰 12/28 力積電 / 中磊)。None = 關
_MCV = {}
def _mkt_cumvol(day, t):
    """大盤量(engine_data/kline_index/MKTVOL 或 kline_mktvol)從 09:00 累計到 t;沒資料 None"""
    if day not in _MCV or (day == max(_MCV) and t > _MCV[day][0]):
        vol = {}
        for f in (HERE / "engine_data" / "kline_index" / "MKTVOL" / f"{day}.csv", HERE / "kline_mktvol" / f"{day}.csv"):
            try:
                v = {r["time"][:5]: float(r.get("vol") or 0) for r in csv.DictReader(open(f, encoding="utf-8"))}
                if len(v) > len(vol): vol = v
            except Exception: pass
        _MCV[day] = (max(vol) if vol else "", vol)
    vol = _MCV[day][1]
    if not vol: return None
    return sum(v for k, v in vol.items() if "09:00" <= k <= t)
def imp_mkt_cumr(day, t):
    """大盤累量比:今天到 t 累計量 ÷ 前 5 個交易日同一時間累計平均;算不出來 None"""
    ds = set()
    for dd in (HERE / "engine_data" / "kline_index" / "MKTVOL", HERE / "kline_mktvol"):
        try: ds |= {f.stem for f in dd.glob("20??-??-??.csv") if f.stem < day}
        except Exception: pass
    prev = [c for c in (_mkt_cumvol(d, t) for d in sorted(ds)[-5:]) if c]
    cur = _mkt_cumvol(day, t)
    if not prev or not cur: return None
    return cur / (sum(prev) / len(prev))
def imp_fa_lowvol(day, t):
    """2026-12-30 IMP_FA_LOWVOL:大盤累量比 ≤ 門檻 → True(速單加一般的空單不加碼)"""
    if not IMP_FA_LOWVOL: return False
    r = imp_mkt_cumr(day, t)
    return r is not None and r <= IMP_FA_LOWVOL
IMP_NL_PTGL = (0.45, 0.5)   # 2026-12-30 00:52 使用者「改」(當保險;究極檢討 12/29 佳能 2374 新多 11:23 64.1 → 63.7 −1,623「價不漲、壓力暴增」):
#   新多開新倉(原多 / 速多 / 加碼不套)時 個股 PT ≥ [0] 且 GL ≤ [1] → 上面賣壓重、價推不上去,這筆不做。GL / PT = App 乖離圖 / 壓力圖算法(含前一天 K,Ka 10、Kb 28;
#   壓力 = 量倍 ÷ (價變跳動 + 1),上限 8,依 10 根漲跌給正負;PL = 10 均 − 28 均,PT = PL 10 均)。完整回測 22 天只動 12/29 +55,352 → +56,975、0 誤砍;
#   PT 0.4 → 12/03 −2,367、0.5 → 12/17 −898(只有 0.45 乾淨,單一樣本,使用者「改」當保險)。None = 關
_NLPB = {}
def _glpt(R, n0):
    """App 乖離 / 壓力圖:回傳 (GL, PT) 最後一根"""
    tk = lambda p: 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5
    def ma(a, k, mn):
        o = [None] * len(a); q = []
        for i, x in enumerate(a):
            if x is None: continue
            q.append(x); q = q[-k:]
            if len(q) >= mn: o[i] = sum(q) / len(q)
        return o
    CL = [r[4] for r in R]; VO = [r[5] or 0 for r in R]; n = len(R)
    if n < 28: return None, None
    ka = sum(CL[-10:]) / 10; kb = sum(CL[-28:]) / 28; gl = (ka - kb) / kb * 100 if kb else None
    PR = [None] * n
    for i in range(max(30, n0 + 10), n):
        if R[i][0] >= '13:25': continue
        vm = sum(VO[i-30:i]) / 30; vx = VO[i] / vm if vm > 0 else 0
        sc = min(8, vx / (abs(CL[i] - CL[i-1]) / tk(CL[i]) + 1)); pre = CL[i] - CL[i-10]; PR[i] = sc if pre > 0 else -sc if pre < 0 else 0
    A_, B_ = ma(PR, 10, 5), ma(PR, 28, 10); PL = [x - y if x is not None and y is not None else None for x, y in zip(A_, B_)]; PT = ma(PL, 10, 5)
    return gl, PT[-1]
def imp_nl_ptgl(day, code, TB, t):
    """2026-12-30 IMP_NL_PTGL:t 那根 個股 PT ≥ a 且 GL ≤ b → True(擋);缺資料不擋"""
    if not IMP_NL_PTGL: return False
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    if not rows: return False
    if (day, code) not in _NLPB:
        try: _NLPB[(day, code)] = prev_bars(prev_day(day, {}), [code]).get(code) or []
        except Exception: _NLPB[(day, code)] = []
    pb = _NLPB[(day, code)]
    gl, pt = _glpt(list(pb) + rows, len(pb))
    return gl is not None and pt is not None and pt >= IMP_NL_PTGL[0] and gl <= IMP_NL_PTGL[1]
IMP_FL_SOLO = (0.0, 1.0)   # 2026-12-30 00:01 使用者「改」(「不同進場 應該是不同特例方式」;究極檢討 12/29 能率亞洲 7777 速多 09:33 −1,415,對 23 筆速多贏單):
#   速多開新倉時 族群上漲比15 ≤ [0](同產業其他股票近 15 分在漲的比例,監控區至少 2 檔)且 比族群15 ≥ [1]%(這檔近 15 分 − 族群平均)→ 自己一檔獨衝、族群沒跟,這筆不做;
#   完整回測 22 天只動 12/29 +53,937 → +55,352,其他天不變、0 誤砍;上漲比門檻 0 / 0.2 一樣。族群 = industry_map.IND。None = 關
def imp_fl_solo(code, TB, t):
    """2026-12-30 IMP_FL_SOLO:t 那根 族群上漲比15 ≤ a 且 比族群15 ≥ b% → True(擋);族群不足 2 檔不擋"""
    if not IMP_FL_SOLO: return False
    try:
        from industry_map import IND
    except Exception: return False
    g = IND.get(code)
    if not g: return False
    def c15(cd):
        rows = [r for r in (TB.get(cd) or []) if r[0] <= t]
        if len(rows) < 16 or not rows[-16][4]: return None
        return (rows[-1][4] / rows[-16][4] - 1) * 100
    me = c15(code)
    if me is None: return False
    oth = [v for v in (c15(cd) for cd in TB if cd != code and IND.get(cd) == g) if v is not None]
    if len(oth) < 2: return False
    return sum(1 for v in oth if v > 0) / len(oth) <= IMP_FL_SOLO[0] and me - sum(oth) / len(oth) >= IMP_FL_SOLO[1]
IMP_OS_VWAP = 0.2   # 2026-12-29 23:21 使用者「好 改」(究極檢討 12/29 力積電 6770 原空 10:11 47.55 → 48.05 −3,632):原空開新倉(速空 / 新空不套)時
#   個股收盤 ≥ 今天 VWAP × (1 + 0.2%) → 還站在均價上、沒轉弱,這筆不做。VWAP = 今天到這根 (高+低+收)/3 以量加權。A 12 筆原空 11 筆贏單都在 VWAP 下(−0.3~−3.8%),
#   只有力積電在上 +0.37%;完整回測 22 天只動 12/29 +46,310 → +53,937,其他天不變、0 誤砍;0.1~0.3% 一樣(0% 會誤砍 12/22 漢翔 +0.02%,0.5% 抓不到)。None = 關
def imp_os_vwap(code, TB, t):
    """2026-12-29 IMP_OS_VWAP:t 那根 收盤 ≥ VWAP × (1 + IMP_OS_VWAP%) → True(擋);缺資料不擋"""
    if IMP_OS_VWAP is None: return False
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    pv = sum((r[2] + r[3] + r[4]) / 3 * (r[5] or 0) for r in rows); vv = sum(r[5] or 0 for r in rows)
    if not rows or not vv or not rows[-1][4]: return False
    return (rows[-1][4] / (pv / vv) - 1) * 100 >= IMP_OS_VWAP
IMP_OL_RSNEG = 0.0   # 2026-12-29 19:48 使用者「改」:原多開新倉(速多 / 新多 / 加碼不套)時 比大盤(個股對昨收 − 加權對昨收)≤ 0% → 這筆不做(原多只買比大盤強的);
#   究極檢討 12/07 力積電 6770(比大盤 −2.12%,A 原多 24 筆裡唯一比大盤弱,其他贏單最少 +1.01%);完整回測 22 天只動 12/07 +4,783 → +6,612、0 誤砍;門檻 −2.0~+0.8% 結果一樣;None = 關
def imp_ol_rsneg(day, code, TB, t):
    """2026-12-29 IMP_OL_RSNEG:t 那根 個股對昨收 − 加權對昨收 ≤ IMP_OL_RSNEG → True(擋);缺資料不擋"""
    if IMP_OL_RSNEG is None: return False
    ix = imp_ix(day)
    if not ix: return False
    ts, m = ix; k = [x for x in ts if x <= t]
    if not k: return False
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    try: pb = prev_bars(prev_day(day, {}), [code]).get(code) or []
    except Exception: pb = []
    if not rows or not pb or not pb[-1][4]: return False
    return (rows[-1][4] / pb[-1][4] - 1) * 100 - m[k[-1]] <= IMP_OL_RSNEG
IMP_NS_WEAKVOL = (3.0, 0.38)   # 2026-12-29 20:06 使用者「改」:新空開新倉(速空 / 加碼不套)時 比大盤 ≤ −3%(已經比大盤弱很多)而且 量倍5(近 5 根均量 ÷ 再前 30 根均量,接前一天)≤ 0.38(沒量 = 賣盤已出完)→ 這筆不做;
#   究極檢討 12/21 敬鵬 2355(比大盤 −3.16%、量倍5 0.31);完整回測 22 天只動 12/21 +32,531 → +36,472、0 誤砍;比大盤 2.5~3.0% × 量倍5 0.35~0.40 一樣(量倍5 0.45 誤砍 12/18、0.30 抓不到);None = 關
def imp_ns_weakvol(day, code, TB, t):
    """2026-12-29 IMP_NS_WEAKVOL:t 那根 比大盤 ≤ −a% 且 量倍5 ≤ v → True(擋);缺資料不擋"""
    if not IMP_NS_WEAKVOL: return False
    a, v = IMP_NS_WEAKVOL
    ix = imp_ix(day)
    if not ix: return False
    ts, m = ix; k = [x for x in ts if x <= t]
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    try: pb = prev_bars(prev_day(day, {}), [code]).get(code) or []
    except Exception: pb = []
    if not k or not rows or not pb or not pb[-1][4]: return False
    R = list(pb) + rows
    if len(R) < 35: return False
    a30 = sum(r[5] for r in R[-35:-5]) / 30 or 1; v5 = sum(r[5] for r in R[-5:]) / 5 / a30
    return (rows[-1][4] / pb[-1][4] - 1) * 100 - m[k[-1]] <= -a and v5 <= v
IMP_L_HIPT = (0.1, 0.08, 0.8, 0.2)   # 2026-12-29 21:29 使用者「改」(「有一道很難跨越的壓力擋在前面 再怎麼衝也衝不破 乾脆不要做」「此類股票不再做」):
#   多單開新倉(原多 / 新多 / 速多都算)時 個股追在今天最高點(離今高 ≤ 0.1%)而且 大盤 PT 比 3 根前上升 ≥ 0.08(上面壓力變大)→ 這筆不做,這檔今天不再做多;
#   究極檢討 12/29 力積電 6770 / 富喬 1815(擋一次會換訊號更高追進去 → 改成當天不再做);完整回測 22 天只動 12/29 +24,166 → +37,175、0 誤砍;
#   離今高 0.05~0.15% × PT 升 0.05~0.10 一樣(0.3% / 0.03 太寬誤砍 12/03)。
#   2026-12-29 22:11 使用者「改 當買保險」加第二段 (0.8, 0.2):大盤 PT 3 根內暴增 ≥ 0.2 時,離今高 0.8% 內也擋(12/29 09:16~09:24 壓力暴增,臻鼎 / 啟碁 / 聯電…追高都輸);
#   22 天只有 12/29 觸發:+37,175 → +46,310(0.6% +41,235;0.5% 以下 −6,093,所以取 0.8)。格式 (離今高%, PT升, 離今高%, PT升 …) 任一段成立就擋。大盤 PT = App 壓力圖算法套在加權指數(價 = ix_live 每分鐘點數,量 = kline_index/MKTVOL,跨前一天,跳動 5 點)。None = 關
IMP_L_EXH = (1.0, 1.5, 1.2, 40)   # 2026-12-29 22:49 使用者「改」(究極檢討 12/24 全球傳動 4540 新多+速多 09:46 −1,800;「特例就是漏洞」):
#   多單開新倉(原多 / 新多 / 速多)時 個股「拉抬衰竭」→ 這筆不做,這檔今天不再做多。拉抬衰竭 = 近 40 分內出現過 10 根漲 ≥ 1% 且 10 根量倍 ≥ 1.5(放量急拉),
#   現在 10 根量倍 ≤ 1.2 且 現在 10 根漲幅 < 那時的一半(力氣用完)。10 根量倍 = 近 10 根量 ÷ (今天到 10 根前每 10 根平均)。
#   A 104 筆多單只有全球傳動有、76 筆贏單 0 筆;完整回測 22 天只動 12/24 +36,221 → +47,895,其他 21 天不變;量倍 1.4~1.6 一樣(2.0 抓不到);
#   只擋一筆 12/29 會換單 −396,所以當天不再做。(X%, 量倍, 現在量倍上限, 回看分鐘);None = 關
def imp_l_exh(code, TB, t):
    """2026-12-29 IMP_L_EXH:t 那根 個股拉抬衰竭 → True(擋)"""
    if not IMP_L_EXH: return False
    X, P, Q, LOOK = IMP_L_EXH
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    if len(rows) < 21: return False
    cs = [r[4] for r in rows]; vs = [r[5] or 0 for r in rows]
    def ser(i):
        if i < 20: return None, None
        base = sum(vs[:i - 9]) / max(1, i - 9) * 10
        return ((cs[i] / cs[i - 10] - 1) * 100 if cs[i] and cs[i - 10] else None), (sum(vs[i - 9:i + 1]) / base if base else None)
    n = len(rows) - 1; ch, vr = ser(n)
    if ch is None or vr is None or vr > Q: return False
    pk = None
    for j in range(max(0, n - LOOK), n):
        if _hm_m(rows[n][0]) - _hm_m(rows[j][0]) > LOOK: continue
        c2, v2 = ser(j)
        if c2 is not None and v2 is not None and c2 >= X and v2 >= P and (pk is None or c2 > pk): pk = c2
    return bool(pk) and ch < pk * 0.5
_MPT = {"d": None, "last": None, "pt": {}}
def _mkt_bars(day):
    """加權指數每分鐘 (時間, 點數, 大盤量):點數 engine_data/ix_live/<日>.json 的 m,量 engine_data/kline_index/MKTVOL/<日>.csv(沒有就 kline_mktvol/<日>.csv)"""
    try: m = json.loads((HERE / "engine_data" / "ix_live" / f"{day}.json").read_text(encoding="utf-8")).get("m") or {}
    except Exception: m = {}
    vol = {}
    for f in (HERE / "engine_data" / "kline_index" / "MKTVOL" / f"{day}.csv", HERE / "kline_mktvol" / f"{day}.csv"):
        try:
            v = {r["time"][:5]: float(r.get("vol") or 0) for r in csv.DictReader(open(f, encoding="utf-8"))}
            if len(v) > len(vol): vol = v
        except Exception: pass
    return [(t, float(m[t]), vol.get(t, 0.0)) for t in sorted(m) if "09:00" <= t <= "13:30"]
def imp_mkt_pt(day, t):
    """加權指數 PT(App 壓力圖:PR = min(8, 量 ÷ 前 30 根均量 ÷ (|收 − 前收| ÷ 5 + 1)) 依前 10 根漲跌給正負,PL = PR 10 根均 − 28 根均,PT = PL 10 根均)在 t 的值;算不出來 None"""
    if _MPT["d"] != day or not _MPT["last"] or _MPT["last"] < t:
        try: pd = prev_day(day, {})
        except Exception: pd = ""
        P = _mkt_bars(pd) if pd else []; B = [("p",) + b for b in P] + [("d",) + b for b in _mkt_bars(day)]
        n = len(B); CL = [b[2] for b in B]; PR = [None] * n
        for i in range(30, n):
            if B[i - 10][0] != B[i][0] or B[i][1] >= "13:25": continue
            vm = sum(b[3] for b in B[i - 30:i]) / 30; vx = B[i][3] / vm if vm > 0 else 0
            sc = min(8, vx / (abs(CL[i] - CL[i - 1]) / 5 + 1)); pre = CL[i] - CL[i - 10]; PR[i] = sc if pre > 0 else -sc if pre < 0 else 0
        def _ma(a, k, mn_):
            o = [None] * len(a); q = []
            for i, x in enumerate(a):
                if x is None: continue
                q.append(x); q = q[-k:]
                if len(q) >= mn_: o[i] = sum(q) / len(q)
            return o
        A_, B_ = _ma(PR, 10, 5), _ma(PR, 28, 10); PL = [a - b if a is not None and b is not None else None for a, b in zip(A_, B_)]; PT = _ma(PL, 10, 5)
        _MPT.update(d=day, last=max([b[1] for b in B if b[0] == "d"] or [""]), pt={B[i][1]: PT[i] for i in range(n) if B[i][0] == "d"})
    return _MPT["pt"].get(t)
def imp_l_hipt(day, code, TB, t):
    """2026-12-29 IMP_L_HIPT:t 那根 任一段 (a, b) 成立:個股離今高 ≤ a% 且 大盤 PT − 3 根前 ≥ b → True(擋)"""
    if not IMP_L_HIPT: return False
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    if not rows or not rows[-1][4]: return False
    off = (max(r[2] for r in rows) / rows[-1][4] - 1) * 100
    if off > max(IMP_L_HIPT[0::2]): return False
    p1, p0 = imp_mkt_pt(day, t), imp_mkt_pt(day, "%02d:%02d" % divmod(_hm_m(t) - 3, 60))
    if p1 is None or p0 is None: return False
    return any(off <= a and p1 - p0 >= b for a, b in zip(IMP_L_HIPT[0::2], IMP_L_HIPT[1::2]))
def imp_l_pullback(day, code, TB, t):
    """2026-12-29 IMP_L_PULLBACK:t 那根(含昨天 K 算 Ka / OBV)收在 Ka 下、Ka 比 3 根前低、OBV 在 Ob(10)下 → True(擋)"""
    if not IMP_L_PULLBACK: return False
    rows = [r for r in (TB.get(code) or []) if r[0] <= t]
    if not rows or rows[-1][0] != t: return False
    try: pb = prev_bars(prev_day(day, {}), [code]).get(code) or []
    except Exception: pb = []
    cl = [r[4] for r in pb] + [r[4] for r in rows]; vv = [r[5] for r in pb] + [r[5] for r in rows]
    n = len(cl) - 1
    if n < 40: return False
    O = [0.0]
    for j in range(1, n + 1): O.append(O[-1] + (vv[j] if cl[j] > cl[j - 1] else -vv[j] if cl[j] < cl[j - 1] else 0))
    ka = lambda j: sum(cl[j - 9:j + 1]) / 10
    return cl[n] < ka(n) and ka(n) < ka(n - 3) and O[n] < sum(O[n - 9:n + 1]) / 10
IMP_OV_BRL = (0.80, 5)   # 2026-12-29 12:27 使用者「改」:做多 寬度 ≥ 80% → 超額單的持有檔數限制從 < 4 放寬到 ≤ 4(< 5);完整回測 20 天 +973,014 不變、12/29 +16,611 → +24,166(4576 10:20 新多);None = 關
IMP_OV_BRS = None   # 做空鏡像(寬度 ≤ 20% → 放寬)測試用,目前關
def imp_ov_lim(sd, brd_now):
    """2026-12-29 超額單持有檔數上限(< 這個數才可以做):預設 4;做多寬度 ≥ IMP_OV_BRL[0] → IMP_OV_BRL[1]"""
    if brd_now is None: return 4
    if IMP_OV_BRL and sd > 0 and brd_now >= IMP_OV_BRL[0]: return IMP_OV_BRL[1]
    if IMP_OV_BRS and sd < 0 and brd_now <= IMP_OV_BRS[0]: return IMP_OV_BRS[1]
    return 4
def imp_l_ixreb(ixd, t):
    """2026-12-28 IMP_L_IXREB:t 那分(含)之前 → True(擋)"""
    if IMP_L_IXREB is None or not ixd or not t: return False
    m0 = mn(t); past = [v for k, v in ixd.items() if mn(k) <= m0]
    if not past: return False
    now = ixd[max((k for k in ixd if mn(k) <= m0), key=mn)]
    return now - min(past) >= IMP_L_IXREB[0] and max(past) - now >= IMP_L_IXREB[1]
def imp_s_ixend(ixd, t):
    """2026-12-28 IMP_S_IXEND:ixd = {分: 加權對昨收 %};t 那分(含)之前 → True(擋)"""
    if IMP_S_IXEND is None or not ixd or not t: return False
    m0 = mn(t); past = [v for k, v in ixd.items() if mn(k) <= m0]
    if not past: return False
    now = ixd.get(max(k for k in ixd if mn(k) <= m0))
    p30 = [v for k, v in ixd.items() if m0 - 30 <= mn(k) <= m0]
    return max(past) - now >= IMP_S_IXEND[0] and (now - max(p30)) <= -IMP_S_IXEND[1]


def imp_svr(tb, pb, t):
    """進場那根量 ÷ 前 30 根均量(含昨天的 K);資料不夠回 None"""
    try:
        T = [r[0] for r in tb]
        if t not in T or not pb or len(pb) + T.index(t) < 30: return None
        v = [r[5] for r in pb] + [r[5] for r in tb]; j = len(pb) + T.index(t); a = sum(v[j - 30:j]) / 30
        return v[j] / a if a > 0 else None
    except Exception: return None
IMP_FAST_CAP = 5      # 加速單同時最多 5 檔(12/07 名額被加速塞滿,原多啟碁 +8,550 進不去)


def imp_fast_day(day, cfg, upto="13:31", codes=None, TB=None):
    """2026-12-18 19:57 使用者「解鎖改」:改進版「加速」進場(比原多 / 新空早,自己一組,同一檔同方向一天一次;出場後原多 / 新多 / 原空 / 新空還能再進一次)。
       加速多:前 30 名、09:15~11:17、Ka 轉上且收在 Ka 上、離今低 < 4%、對昨收 < 5%、原多大盤條件(imp_long_ok)、台指期強過加權 > IMP_FAST_TX、寬度 < IMP_FAST_LBR
       加速空:前 30 名、09:15~11:30 前、Ka 轉下且收在 Ka 下、離今高 < 5%、對昨收 > −5%、加權近 60 分跌 > 0.2% 且個股弱過加權 ≥ 1%、
              加權還沒突破 09:00~09:04 高點、寬度 > IMP_FAST_BR;再等收 Kb 下、Ka < Kb、OBV < Ob 才空(IMP_FAST_SW 分內)
       每檔每個方向只取第一根全部成立的 K。16 天(11/27~12/18)主導$ 12 檔、加速同時 ≤ 5 檔:+555,573 → +594,706,天天贏(門檻看完這 16 天才挑,觀察)
       回傳 [{code, sd, t, e, fast: True, nw: False, sig}](只用 < upto 的 K)"""
    pday = prev_day(day, cfg)
    if not pday: return []
    tb_all = TB if TB is not None else read_bars(day, cfg, upto)   # 2027-01-01 20:51 加速:時時監控版已讀好的 K 直接給,不重讀
    if codes is None:
        try: codes = json.load(open(HERE / "engine_data" / f"codes_{day}.json", encoding="utf-8"))["codes"]
        except Exception: codes = sorted(tb_all)
    ix = imp_ix(day); tx = imp_txf(day)
    if not ix: return []
    ts, m = ix
    pb_all = prev_bars(pday, codes)
    try: _pba = prev_bars(pday, list(tb_all)); BR = imp_brd(tb_all, {c: (_pba.get(c) or [[0] * 5])[-1][4] for c in tb_all})
    except Exception: BR = {}
    CV = {}
    for cd in codes:
        s_ = 0.0
        for r in tb_all.get(cd) or []: s_ += r[5]; CV[(cd, r[0])] = s_
    RK = {}
    _byt = {}   # 2026-12-27 使用者「進場速度,做 C」:先照時間分組(原本每個時間點掃一遍全部 CV,平方級);排序結果完全一樣
    for (c_, tt), v in CV.items(): _byt.setdefault(tt, []).append((v, c_))
    for t in sorted(_byt):
        vs = sorted(_byt[t], reverse=True)[:30]; RK[t] = {c: j + 1 for j, (_, c) in enumerate(vs)}
    h5 = [m[x] for x in ts if x <= "09:04"]; h5 = max(h5) if h5 else None
    def ixat(t):
        k = [x for x in ts if x <= t]
        return k
    def txsp(t):
        if not tx: return None
        y, cur = tx; ks = [k for k in cur if k <= t]; kk = ixat(t)
        if not ks or not kk: return None
        if mn(t) - mn(max(ks)) > IMP_IXSTALE or mn(t) - mn(kk[-1]) > IMP_IXSTALE: return None   # 2026-12-19 02:16 使用者「改」(隔壁找漏洞 3):台指期 / 加權斷 > 3 分 → 不判(不做速多)
        return (cur[max(ks)] / y - 1) * 100 - m[kk[-1]]
    out = []
    for cd in codes:
        tb = tb_all.get(cd) or []; pb = pb_all.get(cd) or []
        if len(tb) < 2 or len(pb) < 30: continue
        y = pb[-1][4]
        if not y > 0: continue
        R = pb + tb; c = [r[4] for r in R]; d0 = len(pb); KA = _ma(c, 10); KB = _ma(c, 28)
        O = [0.0]
        for k_ in range(1, len(R)): O.append(O[-1] + (R[k_][5] if c[k_] > c[k_ - 1] else -R[k_][5] if c[k_] < c[k_ - 1] else 0))
        OB = _ma(O, 28)
        lo, hi = 1e18, 0.0; got = set()
        for q in range(len(tb)):
            t = tb[q][0]; lo = min(lo, tb[q][3]); hi = max(hi, tb[q][2])
            if t < "09:15" or len(got) == 2: continue
            if t >= IMP_END: break
            if not (1 <= RK.get(t, {}).get(cd, 0) <= 30): continue
            j = d0 + q; ka, ka0, e = KA[j], KA[j - 1], tb[q][4]
            if not (ka and ka0): continue
            pc = (e / y - 1) * 100
            # 每檔每方向:第一根「基本條件」成立的 K 就是這檔的加速點;那一刻盤勢門檻(台指期 / 開高走低 + 寬度)沒過 → 這檔這方向今天就不加速(回測就是這樣算的)
            if 1 not in got and t <= IMP_LONG_END and ka > ka0 and e > ka and (e / lo - 1) * 100 < IMP_LFL and IMP_LLOW <= pc < IMP_FAST_LHI and imp_long_ok(ix, pb, t, e, tb)[0]:   # 2026-12-19 速多也最低 −7.5%
                sp = txsp(t)
                if sp is not None: got.add(1)   # 2026-12-19 資料斷的那根不算「第一根」(資料回來再看)
                bk_ = [x for x in BR if x <= t]; brn = BR[max(bk_)] if bk_ else None
                _bv = [BR[x] for x in sorted(BR) if x <= t][-16:]; _b15 = (_bv[-1] - _bv[0]) * 100 if len(_bv) > 1 else 0   # 2026-12-20 18:19 寬度近 15 分變化
                if sp is not None and sp > IMP_FAST_TX and (brn is None or brn < IMP_FAST_LBR) and not (IMP_FAST_BR15 and _b15 <= -IMP_FAST_BR15): out.append(dict(code=cd, sd=1, t=t, e=e, fast=True, nw=False, sig=t))
            if -1 not in got and ka < ka0 and e < ka and (1 - e / hi) * 100 < IMP_SHI and -5 < pc <= IMP_SHORT_MAX:   # 2026-12-19 速空也最高 +6.5%
                k = ixat(t)
                if len(k) >= 2 and mn(t) - mn(k[-1]) <= IMP_IXSTALE:   # 2026-12-19 02:16 使用者「改」(隔壁找漏洞 3):加權斷 > 3 分 → 不做速空
                    now = m[k[-1]]; ch = now - m[k[max(0, len(k) - 61)]]
                    if ch < -0.2 and pc - now <= -1.0:
                        got.add(-1); bk = [x for x in BR if x <= t]
                        if h5 is not None and max(m[x] for x in k) <= h5 + 0.01 and bk and BR[max(bk)] > IMP_FAST_BR:
                            for q2 in range(q, len(tb)):   # 等確認:收在 Kb 下、Ka < Kb、OBV < Ob(這根就成立 = 馬上空)
                                t2 = tb[q2][0]; j2 = d0 + q2
                                if t2 >= IMP_END or mn(t2) - mn(t) > IMP_FAST_SW: break
                                if KA[j2] and KB[j2] and OB[j2] is not None and c[j2] < KB[j2] and KA[j2] < KB[j2] and O[j2] < OB[j2]:
                                    if IMP_FAST_SKS and (imp_ka_slope(pb, tb, t2) >= 0 or imp_mv(pb, tb, t2, 10) <= -IMP_FAST_SM10): break   # 2026-12-19 14:23 使用者「改」:Ka 斜率已不往下 / 近 10 分已跌 ≥ 2% → 這檔今天不做速空
                                    out.append(dict(code=cd, sd=-1, t=t2, e=c[j2], fast=True, nw=False, sig=t, rk0=RK[t][cd])); break
    return out


IMP_VIRT_STOP, IMP_VIRT_ALL = 28000, 40000   # 2026-12-18 12:54 使用者「虛擬照主導的規則走 2.8萬停進 4萬全平 全部都一樣」
IMP_BT_ZP, IMP_BT_ZP_FADE, IMP_BT_ZP_BLOCK, IMP_BT_TS_S = 20000, 0.25, True, (2.5, 1.5)   # 2026-12-28 14:14 使用者「改」(虛擬A 也套主導$ 今天上的四條,和 trader 同一套):
IMP_ZP_CONF = (0.10, 2.0, 30)   # 2026-12-28 20:35 使用者「改」:浮贏回落平最賺 / 浮贏消退 / 浮平 平倉前先看大盤 —— 空單要寬度 30 分內從低點回升 ≥ 10%、多單要寬度從高點下降 ≥ 10% 才平;
#   但加權已離今高(空)/ 離今低(多)≥ 2%(殺盤 / 急拉末段)→ 不等馬上平;沒資料 = 照平。完整回測 20 天 +828,496 → +866,161、輸天 0、最差 +2,124 → +219(12/07)、12/28 不變;None = 關
IMP_ZP_FADE_BLK2 = True   # 2026-12-28 22:44 使用者「先改」:浮平條件成立(有賺 2 檔以上的部位)就擋同方向新倉,不管個股 PT 有沒有讓它平;完整回測 20 天不變、12/28 +2,139 → +2,976;False = 關
IMP_ZP_PT = 3   # 2026-12-28 22:19 使用者「加」:回落類平倉(浮贏回落平最賺 / 浮贏消退 / 浮平)只平「個股壓力圖 PT(紫線)比 3 根前往不利方向斜」的那幾檔,PT 還沒轉向的繼續抱(沒資料 = 照平);
#   完整回測 20 天 +866,161 → +945,945、輸天 0、最差 +219 → +519、12/18 +33,202 → +85,172,但 12/28(V 轉)+10,068 → +2,139;None = 關
_PRC = {}
def imp_press(day, code, TB):
    """App 壓力圖同一套(個股):PR = min(8, 量 ÷ 前 30 根均量 ÷ (|收 − 前收| ÷ 跳動 + 1)),前 10 根(同一天)漲 = +、跌 = −,13:25 後不算;
       PL = PR 10 根均(至少 5)− 28 根均(至少 10)、PT = PL 10 根均(至少 5);昨天 K 接在前面。回 {hm: (PL, PT)}"""
    rows = TB.get(code) or []; k = (day, code, len(rows), rows[-1][0] if rows else "")
    if k in _PRC: return _PRC[k]
    try: pb = prev_bars(prev_day(day, {}), [code]).get(code) or []
    except Exception: pb = []
    B = [("P" + r[0], r[4], r[5]) for r in pb] + [(r[0], r[4], r[5]) for r in rows]
    n = len(B); PR = [None] * n; vs = 0.0
    for i in range(n):
        if i >= 1: vs += B[i - 1][2] or 0
        if i >= 31: vs -= B[i - 31][2] or 0
        if i < 30 or (B[i - 10][0][0] == "P") != (B[i][0][0] == "P") or B[i][0][-5:] >= "13:25": continue
        vm = vs / 30; vmul = (B[i][2] or 0) / vm if vm > 0 else 0
        tk = abs(B[i][1] - B[i - 1][1]) / tick(B[i][1]); pre = (B[i][1] - B[i - 10][1]) / B[i - 10][1]
        sc = min(8, vmul / (tk + 1)); PR[i] = sc if pre > 0 else -sc if pre < 0 else 0
    def ma(arr, kk, m_):
        o = [None] * n; q = []; sm = 0.0
        for i in range(n):
            if arr[i] is None: continue
            q.append(arr[i]); sm += arr[i]
            if len(q) > kk: sm -= q.pop(0)
            if len(q) >= m_: o[i] = sm / len(q)
        return o
    PA = ma(PR, 10, 5); PB_ = ma(PR, 28, 10); PL = [a_ - b_ if a_ is not None and b_ is not None else None for a_, b_ in zip(PA, PB_)]
    PT = ma(PL, 10, 5)
    r = {B[i][0]: (PL[i], PT[i]) for i in range(n) if B[i][0][0] != "P"}
    if len(_PRC) > 3000: _PRC.clear()
    _PRC[k] = r; return r
def imp_press_ok(day, code, TB, m, sd):
    """2026-12-28 IMP_ZP_PT:回落類平倉,這檔壓力圖 PT 已經往對部位不利的方向斜了嗎?(做多:PT 比 N 根前低;做空:高)沒資料 = 照平"""
    if not IMP_ZP_PT: return True
    P = imp_press(day, code, TB); ks = sorted(k for k in P if k <= m)
    if len(ks) < IMP_ZP_PT + 1: return True
    pt = P[ks[-1]][1]; pt0 = P[ks[-1 - IMP_ZP_PT]][1]
    if pt is None or pt0 is None: return True
    return (pt - pt0) * sd < 0
IMP_ZP_LOWB = 0.06   # 2026-12-29 01:37 使用者「改」:最近 30 分寬度都 ≤ 6%(多單;空單 = 都 ≥ 94%)→ 回落類平倉不看寬度確認、也不看個股 PT,有賺 2 檔的照原設計全平(12/07 寬度整天貼地,浮贏消退被卡);None = 關
IMP_ZP_NOREV = True   # 2026-12-29 01:37 使用者「改」:被回落類平倉(浮贏回落平最賺 / 浮贏消退 / 浮平)收掉的股票,當天不開反方向新倉(同方向照常);False = 關
#   兩條一起:完整回測 20 天 +954,564 → +973,014、輸天 0、最差 +519 → +4,783(12/07)、12/10 +17,282 → +31,468、門檻 6% / 10% 一樣
def imp_zp_lowb(brd, t, sd_sum):
    """2026-12-29 IMP_ZP_LOWB:t 那分(含)之前 30 分寬度一面倒(多單:都 ≤ L;空單:都 ≥ 1 − L)→ True"""
    if not IMP_ZP_LOWB or not sd_sum or not t or not brd: return False
    m0 = mn(t); ks = [k for k in brd if m0 - 30 <= mn(k) <= m0]
    if not ks: return False
    v = [brd[k] for k in ks]
    return max(v) <= IMP_ZP_LOWB if sd_sum > 0 else min(v) >= 1 - IMP_ZP_LOWB
def imp_zp_conf(ixd, brd, t, sd_sum):
    """2026-12-28 IMP_ZP_CONF:t 那分(含)之前,回落類平倉可以平了嗎?sd_sum < 0 = 空單為主(要看大盤有沒有反彈)"""
    if not IMP_ZP_CONF or not sd_sum or not t: return True
    th, H, W = IMP_ZP_CONF; m0 = mn(t); up = sd_sum < 0
    if imp_zp_lowb(brd, t, sd_sum): return True   # 2026-12-29 寬度一面倒 → 不看寬度確認
    if ixd:
        p_ = [v for k, v in ixd.items() if mn(k) <= m0]
        if p_:
            now = ixd[max((k for k in ixd if mn(k) <= m0), key=mn)]
            if (max(p_) - now if up else now - min(p_)) >= H: return True
    ks = [k for k in (brd or {}) if m0 - W <= mn(k) <= m0]
    if not ks: return True
    v = [brd[k] for k in ks]; now = brd[max(ks, key=mn)]
    return (now - min(v) if up else max(v) - now) >= th
IMP_ZP_NOZP = False   # 2027-01-02 22:03 使用者「暫時把這些先加回去」:賺平 / 浮平恢復(虛擬A;虛擬C 的 A 單跟著)。原 True 2027-01-01 12:38 使用者「改」虛擬A 拿掉帳面平倉(賺平 / 浮平);A 24 天 1,179,610 → 1,351,989(+172,379,變差 2 天 12/28 −3,000、12/09 −296);實盤 trader.py 自己一套不受影響。原:測試中 True = 拿掉 賺平(浮平 要先有賺平才會啟動 → 一起拿掉)
IMP_ZP_MIDR = None   # 測試中:浮贏回落平最賺 改看回吐比例(帳面 ≤ 帳面最高 × 這個數 才觸發);None = 舊的固定金額 IMP_ZP_MID[1]
IMP_ZP_PKX = True   # 2026-12-31 23:57 使用者「改」:任何一檔被其他規則出場時,把它出場時的帳面從帳面最高點扣掉(回落類只看手上持倉真的回吐)。A 24 天 +11,545(12/30 +7,402、12/16 +4,392、12/01 +1,148、11/30 +849;12/03 −1,796、12/10 −450)。False = 舊算法
IMP_ZP_MID = (15000, 12000)   # 2027-01-02 22:03 使用者「暫時把這些先加回去」:恢復。原 None 2027-01-01 12:38 使用者「改」虛擬A 拿掉(浮贏回落平最賺);原 (15000, 12000) 2026-12-28 19:06 使用者「改」(「1.5萬也加一個」→ 測「只平最賺那檔」→「改」):開著部位帳面今天曾 ≥ 1.5 萬、回到 ≤ 1.2 萬 → 只平帳面最賺那一檔(一天一次、不看大盤);
#   2026-12-28 19:39 使用者「改」:平最賺後,浮贏消退的最高點從剩下部位重算(剩下的要重新到 1 萬再回 7 千才全平),完整回測 20 天 +828,496
#   近似回測 20 天 +16,232、輸的天數 / 最差一天 / 12/28 不變;None = 關
IMP_ZP_SMALL = (10000, 7000)   # 2027-01-02 22:03 使用者「暫時把這些先加回去」:恢復。原 None 2027-01-01 12:38 使用者「改」虛擬A 拿掉(浮贏消退);原 (10000, 7000) 2026-12-28 18:51 使用者「改」(「浮贏超1萬 又消退回7000 就啟動贏單平倉」):開著部位帳面(同檔合併)今天曾 ≥ 1 萬、之後回到 ≤ 7 千 → 帳面賺 ≥ 2 檔的全平(一天一次;不看大盤);
#   賺平平掉的那檔帳面從最高扣掉。近似回測 20 天 +1,033,649 → +797,639、輸的天數 1 → 0(12/07 −80 → +5,260);None = 關
IMP_ZP_GATE = (2.0, 0.20)   # 2026-12-28 18:16 使用者「改」:賺平 / 浮平只在大盤極端時啟動 —— 開著部位以空單為主:加權離今天最高已跌 ≥ 2.0 個百分點 且 寬度 ≤ 20%;
#   以多單為主:加權離今天最低已漲 ≥ 2.0 且 寬度 ≥ 80%;不成立時只記最高、不平(趨勢日讓獲利跑)。中繼 trader.zp_check 同一套(中繼每分鐘給 zp_mkt)。
#   近似回測 20 天 +746,635 → +1,033,649、12/28 照樣 −2,757(保護還在);None = 一直開(舊)


def imp_zp_gate(ixd, brd, t, sd_sum):
    """2026-12-28 IMP_ZP_GATE:t 那分(含)之前 加權離今高 / 今低、寬度 → 賺平 / 浮平可以啟動?sd_sum < 0 = 空單為主"""
    if IMP_ZP_GATE is None: return True
    if not ixd or not brd or not t: return False
    m0 = mn(t); past = [v for k, v in ixd.items() if mn(k) <= m0]
    kb = [k for k in brd if mn(k) <= m0]
    if not past or not kb: return False
    now = ixd[max(k for k in ixd if mn(k) <= m0)]; b = brd[max(kb)]
    if sd_sum < 0: return max(past) - now >= IMP_ZP_GATE[0] and b <= IMP_ZP_GATE[1]
    return now - min(past) >= IMP_ZP_GATE[0] and b >= 1 - IMP_ZP_GATE[1]
#   賺平 —— 開著部位(同檔合併)帳面合計 ≥ IMP_BT_ZP → 那分鐘收盤平帳面最多那檔,反覆;浮平 —— 賺平後帳面從最高(平掉那檔從最高扣掉)回落 IMP_BT_ZP_FADE → 賺 ≥ 2 檔的全平、最高從剩下的重算;
#   浮平後當時部位方向的新倉當天不進(IMP_BT_ZP_BLOCK,加碼不擋);做空曾賺 2.5% → 停損縮到成本 +1.5%(IMP_BT_TS_S)。None / 0 = 關(回到舊虛擬)
PUSH = None   # engine.py 啟動時設成 lambda q, data: http(worker_url(q), data, key=True)
_VIMP = {"d": "", "sig": ""}


IMP_FA_WK = (0.3, 0.15, 0.3, 3)   # 2026-12-22 08:09 使用者「剛剛這二個都改」(究極檢討 出場 ⑦):速多抱著、原多訊號加碼進來後(一般訊號加碼到速單,整筆改照一般單出場),從加碼那根起 連續 3 根 同時:收盤在 Kb 下 > 0.3%、Ka 比 5 根前跌 > 0.15%、個股從加碼起比加權弱 > 0.3% → 那根收盤整筆出(「加碼原多轉弱出」);不限額加碼份 11 筆 7 贏 4 輸:救 12/08 友達 2409 +900、台塑化 6505 +400(9 項不利參數網格 0 誤砍、鄰近 6/8 也 0 誤砍);⚠ 只 12/08 同一天;None = 關
IMP_PBA_WK = (0.3, 0.3, 0.1, 5)   # 2026-12-22 08:09 使用者「剛剛這二個都改」(究極檢討 出場 ⑧):突破開盤路新多回本加碼後,從加碼那根起 連續 5 根 同時:Ka 比 5 根前跌 > 0.3%、個股從加碼起比加權弱 > 0.3%、台指期從加碼起跌 > 0.1% → 註記,之後回到進場價(= 加碼價)就整筆出(「回本加碼轉弱回本出」);不限額加碼份 21 筆 18 贏 3 輸:救 12/08 華經 2468 +4,400、資通 2471 +3,000(0 誤砍、鄰近 3/5 也 0 誤砍);⚠ 只 12/08 同一天;None = 關
def imp_add_wk(tb, pb, ix, tx, t0, e, q, W, kind):
    """加碼後第 q 根是否轉弱:kind='fa' 用 (離 Kb 下 > W[0]、Ka 跌 > W[1]、比加權弱 > W[2]);kind='pba' 用 (Ka 跌 > W[0]、比加權弱 > W[1]、台指期跌 > W[2])"""
    try:
        if not W or not ix: return False
        T = [r[0] for r in tb]; i = T.index(t0)
        if q <= i or q >= len(tb): return False
        c = [r[4] for r in (pb or [])] + [r[4] for r in tb]; j = len(pb or []) + q
        if j < 28: return False
        KA = sum(c[j - 9:j + 1]) / 10; KA5 = sum(c[j - 14:j - 4]) / 10; KB = sum(c[j - 27:j + 1]) / 28
        a = [x for x in ix[0] if x <= T[i]]; b = [x for x in ix[0] if x <= T[q]]
        if not (a and b): return False
        rs = (c[j] / e - 1) * 100 - (ix[1][b[-1]] - ix[1][a[-1]]); kas = (KA / KA5 - 1) * 100
        if kind == 'fa': return (c[j] / KB - 1) * 100 < -W[0] and kas < -W[1] and rs < -W[2]
        if not tx: return False
        xa = [x for x in tx[1] if x <= T[i]]; xb = [x for x in tx[1] if x <= T[q]]
        if not (xa and xb): return False
        dx = (tx[1][max(xb)] - tx[1][max(xa)]) / tx[0] * 100
        return kas < -W[0] and rs < -W[1] and dx < -W[2]
    except Exception: return False
def imp_add_wk_exit(day, code, tb, t0, e, xt0, kind):
    """加碼後轉弱(回測):回 (出場時間, 價, 原因) / None;kind='fa' 連 W[3] 根那根收盤整筆出;kind='pba' 連 W[3] 根後回到 e 才整筆出;xt0 = 原本出場時間(之前沒觸發就不動)"""
    W = IMP_FA_WK if kind == 'fa' else IMP_PBA_WK
    if not W or not day: return None
    try:
        T = [r[0] for r in tb]; i = T.index(t0); pb = _pbar(day, code); ix = imp_ix(day); tx = imp_txf(day) if kind == 'pba' else None
        run = 0; n = None
        for q in range(i + 1, len(tb)):
            if T[q] >= (xt0 or IMP_EXIT_HM) or T[q] >= IMP_EXIT_HM: return None
            run = run + 1 if imp_add_wk(tb, pb, ix, tx, t0, e, q, W, kind) else 0
            if run >= W[3]: n = q; break
        if n is None: return None
        if kind == 'fa': return T[n], tb[n][4], "加碼原多轉弱出"
        up = tb[n][4] > e
        for q in range(n + 1, len(tb)):
            if T[q] >= (xt0 or IMP_EXIT_HM) or T[q] >= IMP_EXIT_HM: return None
            if up and tb[q][3] <= e: return T[q], min(e, tb[q][1]), "回本加碼轉弱回本出"
            if not up and tb[q][2] >= e: return T[q], max(e, tb[q][1]), "回本加碼轉弱回本出"
        return None
    except Exception: return None

def _imp_exit0(day, TB, x):
    """一筆改進版的出場(用 TB 裡有的 K;還沒碰到出場條件 = None)"""
    tb = TB.get(x["code"]) or []; T = [r[0] for r in tb]
    if x["t"] not in T: return None
    i = T.index(x["t"])
    y = _prev_close(day, x["code"])   # 2026-12-19 最終停損 ±9% 要昨收(也讓無量延後的 4% 硬停照 trader 收到跌停 + 3 檔)
    xt, xp, why = imp_sim_fix(tb, i, 1, x["e"], y, day, bool(x.get("ob")), zb=not x.get("norev"), pb=_pbar(day, x["code"])) if (x["sd"] > 0 and x.get("nw")) else imp_sim(tb, i, x["sd"], x["e"], day, y, ns=bool(x["sd"] < 0 and x.get("nw") and not x.get("fast")), dl=bool(x["sd"] < 0 and x.get("nw") and x.get("dly") and not x.get("fast")), pbr=_pbar(day, x["code"]) if ((IMP_NS_REV and x["sd"] < 0 and x.get("nw") and not x.get("dly") and not x.get("fast") and not x.get("norev")) or (IMP_OS_REV and x["sd"] < 0 and not x.get("nw") and not x.get("fast") and not x.get("norev"))) else None, osr=bool(IMP_OS_REV and x["sd"] < 0 and not x.get("nw") and not x.get("fast") and not x.get("norev")))
    return (xt, xp, why) if (why != "收盤" or xt >= IMP_EXIT_HM) else None


IMP_FAST_WK = (0.1, 3, 0.0, 0.0)   # 2026-12-21 20:22 使用者「改」:速多(開新倉;加碼併成的不套)進場後 連續 3 根 同時:收盤跌到 Kb 下、OBV 在 Oc 下、台指期從進場跌 > 0.1% → 註記,之後回到進場價就出(反彈失敗 + 大盤轉弱);17 天 不限額 +3,744(全在 12/07:旺宏 −1,096→−297、群創 −671→−221、緯創 −1,848→−351、台塑化 −1,380→−382、友達 −163 不變)、主導 0、0 誤砍;台指 0.3 / 連 2 / 連 5 也 0 誤砍;只有 12/07 一天觸發(使用者知道,仍要上);None = 關
def imp_fast_wk(tb, pb, tx, t0, q):
    """IMP_FAST_WK 第 q 根速多轉弱:True / False"""
    try:
        W = IMP_FAST_WK
        if not W or not tx or not pb: return False
        T = [z[0] for z in tb]; i = T.index(t0)
        R = list(pb) + list(tb); cl = [z[4] for z in R]; v = [z[5] for z in R]; n0 = len(pb); j0 = n0 + i; j = n0 + q
        if j < 28 or j0 < 30: return False
        O = [0.0]
        for k in range(1, j + 1): O.append(O[-1] + (v[k] if cl[k] > cl[k - 1] else -v[k] if cl[k] < cl[k - 1] else 0))
        a30 = sum(v[j0 - 30:j0]) / 30 or 1; KB = sum(cl[j - 27:j + 1]) / 28; OC = sum(O[j - 27:j + 1]) / 28
        txv = lambda t: (lambda k: (tx[1][max(k)] / tx[0] - 1) * 100 if k else None)([z for z in tx[1] if z <= t])
        x0, x1 = txv(T[i]), txv(T[q])
        return (KB - cl[j]) / KB * 100 > W[2] and (OC - O[j]) / a30 > W[3] and x0 is not None and x1 is not None and (x0 - x1) > W[0]
    except Exception: return False
# 2026-12-24 23:43 使用者「改 邏輯合理」、23:48「大盤台指期寬度在上漲 大環境合理 族群也在上漲 小環境也合理」、23:53「這個邏輯應該可以套用在很多進場之後 變盤的股票上」
# =「三層不利出」:改進版開新倉的部位(多空都套,做多鏡像;加碼份不另算)抱著時 連 IMP_TRI[2] 根同時:
#  ① 大環境:加權近15、台指期近15、寬度近15 三個都往不利方向走(做空 = 都在漲)② 大盤近 15 分量 ÷ 再前 15 分 ≥ [1](放量)
#  ③ 小環境:族群近15(監控區同產業其他股票 ≥ 2 檔平均)往不利走 ④ 個股近 15 根 − 族群平均 往不利 ≥ [0]%(比族群更兇)→ 那根收盤整筆出(「三層不利出」)
# 兩版 20 天全部 598 筆(多空)只碰到 4 筆、0 誤砍:改進版只有 12/24 定穎(新空 09:17 154 → 10:52 153.5,原 12:23 停損 −3%);
# 量 1.5~1.7 × 比族群 0.8 × 連 2~3 根都 0 誤砍,比族群放到 0.5 或量放到 1.3 就誤砍(12/01 華經、12/24 兆赫…);None = 關
IMP_TRI = (0.8, 1.7, 2)
_NGV = {}
def _mv_rows(day):
    best = {}
    for f in (HERE / 'kline_mktvol' / f'{day}.csv', HERE / 'engine_data' / 'kline_index' / 'MKTVOL' / f'{day}.csv'):
        try:
            R = {}
            with open(f, encoding='utf-8') as fh:
                for ln in fh.read().splitlines()[1:]:
                    q = ln.split(',')
                    if len(q) > 1 and q[0][:2].isdigit():
                        try: R[q[0][:5]] = float(q[1])
                        except ValueError: pass
            if len(R) > len(best): best = R
        except OSError: pass
    return best
def _ago(D, keys, t, n):
    """D 在 t 前 n 分(沒有那分鐘就取之前最後一根)"""
    k = [z for z in keys if z <= "%02d:%02d" % divmod(mn(t) - n, 60)]
    return D[k[-1]] if k else None
def imp_tri_ctx(day, TB):
    """三層不利出用:{(代碼, 時間): (個股近15, 族群近15)}、大盤量近15倍、加權 / 台指 / 寬度 序列;依 TB 最後一根時間快取"""
    key = (day, max((tb[-1][0] for tb in TB.values() if tb), default=''), len(TB))
    if key in _NGV: return _NGV[key]
    try:
        from industry_map import IND
    except Exception: IND = {}
    C15 = {}; G = {}
    for cd, tb in TB.items():
        g = IND.get(cd)
        for i, r in enumerate(tb):
            v = (r[4] / tb[i - 15][4] - 1) * 100 if i >= 15 and tb[i - 15][4] else None
            C15[(cd, r[0])] = v
            if g: G.setdefault((g, r[0]), []).append((cd, v))
    GP = {}
    for (cd, t), v in C15.items():
        g = IND.get(cd)
        if not g or v is None: continue
        oth = [z for c2, z in G.get((g, t), []) if c2 != cd and z is not None]
        if len(oth) >= 2: GP[(cd, t)] = (v, sum(oth) / len(oth))
    MV = _mv_rows(day); ks = sorted(MV); MV15 = {}
    for j, t in enumerate(ks):
        if j >= 29:
            a = sum(MV[k] for k in ks[j - 14:j + 1]); b = sum(MV[k] for k in ks[j - 29:j - 14])
            if b > 0: MV15[t] = a / b
    try: BR = imp_brd(TB, {c: (_prev_close(day, c) or 0) for c in TB})
    except Exception: BR = {}
    _NGV.clear(); _NGV[key] = (GP, MV15, imp_ix(day), imp_txf(day), BR); return _NGV[key]
def imp_tri(ctx, code, t, sd):
    """IMP_TRI 這根成立?(sd = 部位方向)"""
    W = IMP_TRI
    if not W or not ctx: return False
    try:
        GP, MV15, ix, tx, BR = ctx
        z = GP.get((code, t)); mk = [k for k in MV15 if k <= t]; v = MV15[max(mk)] if mk else None
        if not z or v is None or v < W[1] or not ix or not tx or not BR: return False
        own, grp = z
        if -(own - grp) * sd < W[0] or -grp * sd <= 0: return False
        def d15(D, keys):
            k1 = [q for q in keys if q <= t]; a = D[k1[-1]] if k1 else None; b = _ago(D, keys, t, 15)
            return None if a is None or b is None else a - b
        di = d15(ix[1], ix[0]); txk = sorted(tx[1]); dt = d15(tx[1], txk); brk = sorted(BR); db = d15(BR, brk)
        return all(q is not None and -q * sd > 0 for q in (di, dt, db))
    except Exception: return False
def _imp_exit(day, TB, x):
    """_imp_exit0 + IMP_FAST_WK(速多轉弱回本出)"""
    r = _imp_exit0(day, TB, x)
    if IMP_TRI and not x.get("add"):   # 2026-12-24 23:53 三層不利出(多空都套)
        try:
            tb = TB.get(x["code"]) or []; T = [z[0] for z in tb]; i = T.index(x["t"]); ctx = imp_tri_ctx(day, TB); xt = r[0] if r else "99:99"; run = 0
            for q in range(i + 1, len(tb)):
                if T[q] >= xt: break
                run = run + 1 if imp_tri(ctx, x["code"], T[q], x["sd"]) else 0
                if run >= int(IMP_TRI[2]): r = (T[q], tb[q][4], "三層不利出"); break
        except Exception: pass
    if not IMP_FAST_WK or not x.get("fast") or x["sd"] < 0 or x.get("add") or x.get("nofwk"): return r
    try:
        tb = TB.get(x["code"]) or []; T = [z[0] for z in tb]; i = T.index(x["t"]); e = x["e"]; pb = _pbar(day, x["code"]); tx = imp_txf(day)
        if not pb or not tx: return r
        xt = r[0] if r else "99:99"; run = 0; m = None
        for q in range(i + 1, len(tb)):
            if T[q] >= xt: break
            run = run + 1 if imp_fast_wk(tb, pb, tx, x["t"], q) else 0
            if run >= IMP_FAST_WK[1]: m = q; break
        if m is None: return r
        bad = tb[m][4] < e
        for q in range(m + 1, len(tb)):
            if T[q] >= xt: break
            if bad and tb[q][2] >= e: return T[q], max(e, tb[q][1]), "速多轉弱回本出"
            if not bad and tb[q][3] <= e: return T[q], min(e, tb[q][1]), "速多轉弱回本出"
        return r
    except Exception: return r
def _imp_ts(tb, t, e, r_):
    """2026-12-28 做空曾賺到 IMP_BT_TS_S[0]% → 停損縮到成本 +IMP_BT_TS_S[1]%(往上取到升降單位);碰到就用那個價出(在原出場之前才換)"""
    g, k = IMP_BT_TS_S; v = e * (1 + k / 100); tk = tick(v); st_ = round(math.ceil(v / tk - 1e-6) * tk, 2); on = False
    for r in tb:
        if r[0] <= t: continue
        if r[0] >= r_[0]: break
        if on and r[2] >= st_ and st_ < (r_[1] if str(r_[2]).startswith("停損") else 1e18): return (r[0], st_, "停損縮小")
        if r[3] <= e * (1 - g / 100): on = True
    return r_


def _imp_pick(day, cand, TB, names):
    """主導$ 照時間一筆一筆選(和中繼自動進場同一套):每檔每方向每組(一般 / 加速)只處理第一則,被擋也算處理過;
       同檔不同時持有、12 檔(有超額扣 1)、分級張數、超額 ≤40 萬且 <4 檔且同時 1 筆、500 萬、加速同時 ≤ IMP_FAST_CAP;
       已平倉 + 帳面 ≤ −28,000 不再進場、≤ −40,000 全平。回傳 {d, log, bt, stop_new, close_all}"""
    _lblk = set()   # IMP_L_P30 當天不再做多的股票
    _sblk = set(); _dix = None; _txk = None; _brk = None   # IMP_NS_LOW / IMP_NS_DLB 當天不再做空的股票;加權(等破低假跌破用,用到才讀)
    _olw = set()   # IMP_OL_WEAK 當天不再開原多的股票
    _hpb = set()   # 2026-12-29 IMP_L_HIPT 當天不再做多的股票
    _exb = set()   # 2026-12-29 IMP_L_EXH 拉抬衰竭 當天不再做多的股票
    _a6t = None   # 2026-12-31 IMP_BAO_A6N:A6 大漲盤回檔到平盤 保利出場的最早時間(之後一段時間不開新空)
    cand = sorted(cand, key=lambda x: (x["t"], not NEW(x["e"]), x["code"]))
    if IMP_L_PULLBACK: cand = [x for x in cand if not (x["sd"] > 0 and not x.get("fast") and imp_l_pullback(day, x["code"], TB, x["t"]))]   # 2026-12-29 11:08 回檔還在走不做原多 / 新多
    if IMP_NS_UPNOLOW: cand = [x for x in cand if not (x["sd"] < 0 and not x.get("fast") and x.get("nw") and imp_ns_upnolow(day, x["code"], TB, x["t"]))]   # 2026-12-29 19:27 強勢盤大盤沒回檔不做新空
    if IMP_S_MKTLOW: cand = [x for x in cand if not (x["sd"] < 0 and imp_s_mktlow(day, x["t"]))]
    if IMP_NL_IXLOW: cand = [x for x in cand if not (x["sd"] > 0 and not x.get("fast") and imp_nl_ixlow(day, x["t"]))]
    if IMP_OL_VTOP: cand = [x for x in cand if not (x["sd"] > 0 and not x.get("fast") and imp_ol_vtop(day, x["t"]))]   # 2026-12-31 00:13 先破底又 V 轉到頂 原多 / 新多不追
    if IMP_S_NARROW:   # 2026-12-31 00:13 指數往上但寬度一直低 原空 / 新空不做(新空 個股今天漲的照做)
        try: _nbr = imp_tri_ctx(day, TB)[4] or {}
        except Exception: _nbr = {}
        cand = [x for x in cand if not (x["sd"] < 0 and not x.get("fast") and imp_s_narrow(day, x["code"], x["e"], x["t"], bool(x.get("nw")), _nbr))]   # 2026-12-30 20:02 新多 大盤破底 + 期貨領跌不做(只改進版);20:15 使用者「改」原多也套(啟碁 6285 原多 09:46 −1,590)
    if IMP_NS_CRASHREB:   # 2027-01-01 03:59 大跌後反彈中 不開新空(今天寬度曾 ≤ [0]% 且 進場時加權已回到 ≥ [1]%)
        try: _cbr = imp_tri_ctx(day, TB)[4] or {}; _cix = (imp_ix(day) or ((), {}))[1]
        except Exception: _cbr, _cix = {}, {}
        def _crash_reb(t):
            bs = [v for k, v in _cbr.items() if k <= t and v is not None]; ks = [k for k in _cix if k <= t]
            return bool(bs and ks) and min(bs) * 100 <= IMP_NS_CRASHREB[0] and _cix[max(ks)] >= IMP_NS_CRASHREB[1]
        cand = [x for x in cand if not (x["sd"] < 0 and x.get("nw") and not x.get("fast") and _crash_reb(x["t"]))]
    if IMP_OL_GAPREB:   # 2026-12-31 13:17 開盤大跌後急拉反彈 原多不做、這檔今天不再開原多
        try: _gbr2 = imp_tri_ctx(day, TB)[4] or {}
        except Exception: _gbr2 = {}
        try: _gtx = imp_txf(day)
        except Exception: _gtx = None
        _gbl = set(); _gk = []
        for x in sorted(cand, key=lambda x: x["t"]):
            if x["sd"] > 0 and not x.get("fast") and not x.get("nw"):
                if x["code"] in _gbl: continue
                if imp_ol_gapreb(day, x["t"], _gbr2, _gtx): _gbl.add(x["code"]); continue
            _gk.append(x)
        cand = _gk
    if IMP_NL_V5: cand = [x for x in cand if not (x["sd"] > 0 and not x.get("fast") and x.get("nw") and imp_nl_v5(day, x["code"], TB, x["t"]))]   # 2026-12-30 19:47 新多 近 5 根爆量 ≥3 倍不追(只改進版)
    if IMP_NS_DEEP:   # 2026-12-30 19:29 新空 已跌深(比加權弱 ≥4)+ 寬度沒轉弱 不做(只改進版)
        _dbr = None; _nsd = []
        for x in cand:
            if x["sd"] < 0 and not x.get("fast") and x.get("nw"):
                if _dbr is None:
                    try: _dbr = imp_tri_ctx(day, TB)[4] or {}
                    except Exception: _dbr = {}
                if imp_ns_deep(day, x["code"], TB, x["t"], _dbr): continue
            _nsd.append(x)
        cand = _nsd
    if IMP_OS_LOWDUMP: cand = [x for x in cand if not (x["sd"] < 0 and not x.get("fast") and not x.get("nw") and imp_os_lowdump(day, x["code"], TB, x["t"]))]   # 2026-12-30 18:49 原空追殺在低點不做(只改進版)
    if IMP_S_GRBR:   # 2026-12-30 16:20 族群全漲 + 大盤寬度各時段都轉強 → 不開空,這檔今天不再開空
        _gbk = {}; _gbr = None
        for x in [x for x in cand if x["sd"] < 0]:
            if x["code"] in _gbk: continue
            if _gbr is None:
                try: _gbr = imp_tri_ctx(day, TB)[4] or {}
                except Exception: _gbr = {}
            if imp_s_grbr(day, x["code"], TB, x["t"], _gbr): _gbk[x["code"]] = x["t"]
        cand = [x for x in cand if not (x["sd"] < 0 and x["code"] in _gbk and x["t"] >= _gbk[x["code"]])]   # 2026-12-30 09:59 大盤在今低、賣壓用完承接進來 不做空
    if IMP_NL_VSPIKE is not None or IMP_NL_PTHI is not None: cand = [x for x in cand if not (x["sd"] > 0 and x.get("nw") and not x.get("fast") and imp_nl_vspt(day, x["code"], TB, x["t"]))]   # 2026-12-30 03:30 新多爆量單根 / 壓力太大 不做
    if IMP_NS_OBDUMP is not None or IMP_NS_GTUP is not None: cand = [x for x in cand if not (x["sd"] < 0 and x.get("nw") and not x.get("fast") and imp_ns_obgt(day, x["code"], TB, x["t"]))]   # 2026-12-30 02:40 新空 OBV 已崩 / GT 還在升 不做
    if IMP_NL_PTGL: cand = [x for x in cand if not (x["sd"] > 0 and x.get("nw") and not x.get("fast") and imp_nl_ptgl(day, x["code"], TB, x["t"]))]   # 2026-12-30 00:52 新多價不漲壓力暴增不做
    if IMP_FL_SOLO: cand = [x for x in cand if not (x["sd"] > 0 and x.get("fast") and imp_fl_solo(x["code"], TB, x["t"]))]   # 2026-12-30 00:01 速多族群沒跟獨衝不做
    if IMP_OS_VWAP is not None: cand = [x for x in cand if not (x["sd"] < 0 and not x.get("fast") and not x.get("nw") and imp_os_vwap(x["code"], TB, x["t"]))]   # 2026-12-29 23:21 原空在 VWAP 上不做
    if IMP_OL_RSNEG is not None: cand = [x for x in cand if not (x["sd"] > 0 and not x.get("fast") and not x.get("nw") and imp_ol_rsneg(day, x["code"], TB, x["t"]))]   # 2026-12-29 19:48 原多比大盤弱不做
    if IMP_NS_WEAKVOL: cand = [x for x in cand if not (x["sd"] < 0 and not x.get("fast") and x.get("nw") and imp_ns_weakvol(day, x["code"], TB, x["t"]))]   # 2026-12-29 20:06 新空比大盤弱又沒量不做
    px = lambda c, m: ([r for r in (TB.get(c) or []) if r[0] <= m] or [[0, 0, 0, 0, 0]])[-1][4]
    xt_ = lambda x: x["xt"] or "99:99"
    sel, seen, stop_new, close_all, ci = [], set(), None, None, 0
    ggs = set()   # 2026-12-20 IMP_GG_ADD:原空加碼新空每檔只試一次
    _LU = {}
    def _lu(c, e):   # 2026-12-20 19:13 漲停價(鐵律 ⑤ 持倉 / 新單預留)
        if c not in _LU:
            y = _prev_close(day, c) or 0
            if y:
                v = y * 1.1; tk = tick(v); _LU[c] = round(math.floor(v / tk + 1e-9) * tk, 2)
            else: _LU[c] = round(e * 1.1, 2)
        return _LU[c]
    def _pxok(c, e, sd, k):   # 2026-12-20 19:49 使用者「改」:照實盤 trader.force_block —— 現價在改進版範圍內、指定價(現價 ± 追價 2 檔)在範圍 ± 0.5% 內;k = 新 / 速 / 原
        if not IMP_BT_PX: return True
        y = _prev_close(day, c) or 0
        if not y: return True
        lp = e
        for _ in range(2): lp = round(lp + tick(lp) * sd, 2)
        r0, r1 = (e / y - 1) * 100, (lp / y - 1) * 100
        if sd > 0:
            hi = 7.0 if k == "新" else IMP_FAST_LHI if k == "速" else IMP_LHI
            return IMP_LLOW <= r0 < hi and IMP_LLOW - 0.5 <= r1 <= hi + 0.5
        return -7.0 <= r0 <= IMP_SHORT_MAX and -7.5 <= r1 <= IMP_SHORT_MAX + 0.5
    def _fit(c, e, lots, m):   # 2026-12-20 19:13 使用者「改」(「買賣合計不超過500萬 買250賣也是250」):照實盤鐵律 ⑤ —— 今天買賣成交合計 + 持倉漲停預留 + 新單 (進場價 + 漲停) × 張數 ≤ 500 萬,不夠減張數
        u = 0.0
        for q in sel:
            if q["t"] > m: continue
            u += q["e"] * q["lots"] * 1000 + ((q["xp"] if (q["xt"] and q["xt"] <= m) else _lu(q["code"], q["e"])) * q["lots"] * 1000)
        return min(lots, int((IMP_BT_AMT - u) // ((e + _lu(c, e)) * 1000)))
    mins = sorted({r[0] for rows in TB.values() for r in rows if "09:15" <= r[0] <= IMP_EXIT_HM} | {x["t"] for x in cand})
    _zp = {"on": False, "pk": 0.0, "spk": 0.0, "sdone": False, "tpk": 0.0, "tdone": False}; _zpb = set(); _zrev = set(); _obrd = None   # 2026-12-28 賺平 / 浮平狀態、浮平後不進的方向
    _zg = None   # 2026-12-28 IMP_ZP_GATE 用的 (加權, 寬度)
    _pkx = set()   # 2026-12-31 IMP_ZP_PKX 已扣過帳面最高點的部位
    _brev = {}   # 2027-01-01 IMP_BAO_NOREV (股票, 方向) → 最早可封鎖時間
    def _abao(x, r_):   # 2027-01-01 個股保利(虛擬 / 回測 / 19:28 起實盤也用 imp_bao_a);一般進場與加碼後重算出場都要套
        return imp_bao_a(day, TB, x["code"], x["sd"], x["t"], x["e"], x.get("fast"), x.get("nw"), r_)
    _ssa = {}
    if IMP_SSM_ADD is not None:   # 2026-12-27 13:52 使用者「改」IMP_SSM_ADD:進場後才出現的時時監控版同向訊號 → 加碼一次
        try:
            for c_, s_, t_, e_ in imp_ssm_rows(day):
                if e_ > 0 and t_: _ssa.setdefault(t_, []).append((c_, s_, e_))
        except Exception: _ssa = {}
    for m in mins:
        for sc, ssd, se in _ssa.get(m, ()):
            if (stop_new and stop_new <= m) or close_all: break
            for o in sel:
                if o["code"] == sc and o["sd"] == ssd and not o.get("add") and not o.get("ov") and not o.get("sx") and not o.get("added") and o["t"] < m and xt_(o) > m:
                    _l = o["lots"]
                    if (se / o["e"] - 1) * 100 * ssd > IMP_SSM_ADD: _l = 0   # 追太遠不加
                    if _l and IMP_BT_AMT: _l = _fit(sc, se, _l, m)
                    if _l and not _pxok(sc, se, ssd, "速" if o.get("fast") else ("新" if (o.get("nw") and ssd > 0) else "原")): _l = 0
                    if _l >= 1 and not IMP_BT_AMT and sum(q["e"] * q["lots"] * 1000 for q in sel if xt_(q) > m and q["t"] <= m) + se * _l * 1000 > 5e6: _l = 0
                    if _l >= 1:
                        o["added"] = True
                        sel.append(dict(o, t=m, e=se, lots=_l, add=True, sx_add=True, sx=False))
                    break
        while ci < len(cand) and cand[ci]["t"] <= m:
            x = cand[ci]; ci += 1; k = (x["code"], x["sd"], bool(x.get("fast")))
            if IMP_GG_ADD and x["sd"] < 0 and not x.get("fast") and not x.get("nw") and k in seen and k not in ggs:   # 2026-12-20 15:21 使用者「改」:新空抱著、同檔原空訊號來 → 加碼(出場照新空)
                ggs.add(k)
                _op = [o for o in sel if xt_(o) > x["t"]]
                _sm = [o for o in _op if o["code"] == x["code"] and o["sd"] == x["sd"] and o.get("nw") and not o.get("fast") and not o.get("add") and not o.get("added")]
                if _sm and not stop_new and not close_all and x["code"] in TB:
                    o = _sm[0]; lots = NEW(x["e"]) or 1
                    if IMP_BT_AMT: lots = _fit(x["code"], x["e"], lots, x["t"])
                    if not _pxok(x["code"], x["e"], x["sd"], "原"): lots = 0
                    if x.get("ggx"): lots = 0   # 2026-12-24 IMP_GG_RED:加碼那根長黑 + 寬度近 30 分已崩 → 不加碼
                    if (lots >= 1) if IMP_BT_AMT else (lots >= 1 and sum(q["e"] * q["lots"] * 1000 for q in _op) + x["e"] * lots * 1000 <= 5e6):
                        o["added"] = True; sel.append(dict(x, lots=lots, ov=False, add=True, gg_add=True, xt=o["xt"], xp=o["xp"], why=o["why"]))
                continue
            if k in seen: continue
            seen.add(k)
            if stop_new or close_all or x["code"] not in TB: continue
            op = [o for o in sel if xt_(o) > x["t"]]
            same = [o for o in op if o["code"] == x["code"]]
            if same:
                o = same[0]
                # 2026-12-18 21:35 使用者「原多直接加碼進場」「加碼不能算超過 12 單」:速單還抱著、同檔同方向一般訊號來了 → 合併加碼(同一筆、均價、
                #   出場改照這筆一般單的規則、從加碼那根起算;不另佔名額,500 萬照算);22 天 +73,512
                gen = IMP_GEN_FAST_ADD and not o.get("fast") and not o.get("add") and x.get("fast")   # 2026-12-19 00:20 使用者「B 改」:一般單抱著、速單來了也加碼(出場改照速單、不佔名額);22 天 16 天 +29,758
                if ((IMP_FAST_ADD and o.get("fast") and not x.get("fast")) or gen) and not o.get("added") and o["sd"] == x["sd"] and not stop_new and not close_all:   # 2026-12-19 02:34 使用者「超額可以加碼」(02:16 超額不加碼撤回)
                    lots = NEW(x["e"]) or 1
                    if IMP_BT_AMT: lots = _fit(x["code"], x["e"], lots, x["t"])
                    if not _pxok(x["code"], x["e"], x["sd"], "速" if x.get("fast") else ("新" if (x.get("nw") and x["sd"] > 0) else "原")): lots = 0
                    if IMP_FA_LOWVOL and x["sd"] < 0 and o.get("fast") and not x.get("fast") and imp_fa_lowvol(day, x["t"]): lots = 0   # 2026-12-30 02:07 量縮日速空不加一般空單
                    if (lots >= 1) if IMP_BT_AMT else (lots >= 1 and sum(q["e"] * q["lots"] * 1000 for q in op) + x["e"] * lots * 1000 <= 5e6):
                        avg = (o["e"] * o["lots"] + x["e"] * lots) / (o["lots"] + lots); r_ = _imp_exit(day, TB, dict(x, e=avg, ob=False, dly=None, norev=True, nofwk=True))   # 2026-12-27 15:31 使用者「照順序一個一個做」(隔壁實盤模擬 12/24 4540):加碼併成的不套速多轉弱(IMP_FAST_WK「加碼併成的不套」,中繼 imp_fast_wk_tick 有 not add_tag);30 天主導$ −1,198(只 12/24 4540 −301 → −900),回測和實盤一致
                        r_ = _abao(dict(o, e=avg), r_)   # 2027-01-01 加碼後重算出場也套個股保利(12/28 中磊 09:19 加碼後保利不見)
                        if IMP_BAO_NOREV and r_ and "保利" in str(r_[2]): _brev[(o["code"], -o["sd"])] = min(_brev.get((o["code"], -o["sd"]), "99"), r_[0])
                        o.update(added=True, xt=r_[0] if r_ else None, xp=r_[1] if r_ else None, why=r_[2] if r_ else None)
                        if IMP_FA_WK and o.get("fast") and not x.get("fast") and not x.get("nw") and x["sd"] > 0:   # 2026-12-22 08:09 使用者「改」:速多加碼原多後 連 3 根 跌破 Kb + Ka 往下 + 比加權弱 → 整筆出
                            _w = imp_add_wk_exit(day, x["code"], TB[x["code"]], x["t"], x["e"], o["xt"], 'fa')
                            if _w: o.update(xt=_w[0], xp=_w[1], why=_w[2])
                        sel.append(dict(x, lots=lots, ov=False, add=True, fast_add=True, xt=o["xt"], xp=o["xp"], why=o["why"]))
                continue
            if x.get("fast") and sum(1 for o in op if o.get("fast")) >= IMP_FAST_CAP: continue
            if IMP_BAO_A6N and x["sd"] < 0 and _a6t is not None and _hm_m(_a6t) <= _hm_m(x["t"]) < _hm_m(_a6t) + IMP_BAO_A6N: continue   # 2026-12-31 A6 平盤有撐 → 一段時間不開新空
            if IMP_FL_KBIX is not None and x["sd"] > 0 and x.get("fast"):   # 2026-12-26 使用者「D 改」IMP_FL_KBIX
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_fl_kbix(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_FL_WIDE is not None and x["sd"] > 0 and x.get("fast") and imp_fl_wide(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue   # 2026-12-26 使用者「改」IMP_FL_WIDE
            if IMP_FS_KIX is not None and x["sd"] < 0 and x.get("fast"):   # 2026-12-26 使用者「改」IMP_FS_KIX
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_fs_kix(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_FS_NOSV is not None and x["sd"] < 0 and x.get("fast") and imp_fs_nosv(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue   # 2026-12-26 使用者「改」IMP_FS_NOSV
            if IMP_FAST_SVR and x["sd"] < 0 and x.get("fast"):   # 2026-12-21 00:24 使用者「改」:速空開新倉那根爆量 ≥ 2 倍 → 不做(當加碼不套)
                _sv = imp_svr(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"])
                if _sv is not None and _sv >= IMP_FAST_SVR: continue
            if IMP_S_IXEND is not None and x["sd"] < 0:   # 2026-12-28 17:18 使用者「改」IMP_S_IXEND:大盤殺盤末段不追空
                if _dix is None: _dix = imp_ix(day) or ()
                if _dix and imp_s_ixend(_dix[1] if isinstance(_dix, (tuple, list)) and len(_dix) > 1 else {}, x["t"]): continue
            if IMP_L_IXREB is not None and x["sd"] > 0:   # 2026-12-28 23:21 使用者「改」IMP_L_IXREB:急拉反彈還沒過今高不追多
                if _dix is None: _dix = imp_ix(day) or ()
                if _dix and imp_l_ixreb(_dix[1] if isinstance(_dix, (tuple, list)) and len(_dix) > 1 else {}, x["t"]): continue
            if IMP_BAO_NOREV and (x["code"], x["sd"]) in _brev and x["t"] >= _brev[(x["code"], x["sd"])]: continue   # 2027-01-01 保利出場的股票 當天不開反方向新倉
            if IMP_ZP_NOREV and (x["code"], x["sd"]) in _zrev: continue   # 2026-12-29 01:37 回落類平倉收掉的股票,當天不開反方向新倉
            if IMP_L_IXHI is not None and x["sd"] > 0 and not x.get("fast"):   # 2026-12-29 00:18 使用者「改」IMP_L_IXHI:重挫日不開原多 / 新多
                if _dix is None: _dix = imp_ix(day) or ()
                if _dix and imp_l_ixhi(_dix[1] if isinstance(_dix, (tuple, list)) and len(_dix) > 1 else {}, x["t"]): continue
            if IMP_L_P30 is not None and x["sd"] > 0:   # 2026-12-21 16:30 / 16:45 使用者「改」:開高走低 前 30 根跌 ≥ 1.2% 的原多 / 新多 → 這檔當天不再開新的做多倉(抱著速多來的新多照常加碼,上面已處理)
                if x["code"] in _lblk: continue
                if not x.get("fast") and imp_l_p30x(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): _lblk.add(x["code"]); continue
            if (IMP_NS_LOW is not None or IMP_NS_DLB is not None) and x["sd"] < 0 and not x.get("fast"):   # 2026-12-21 23:15 使用者「改」:馬上空新空 對昨收已跌 > 2% 但近 10 根跌不到 0.6%(空在低點)/ 23:40 等破低新空 大盤漲 + 跌破沒量(假跌破)→ 這檔當天不再開新的做空倉
                if x["code"] in _sblk: continue
                if IMP_NS_LOW is not None and x.get("nw") and not x.get("dly") and imp_ns_low(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"], x["e"]): _sblk.add(x["code"]); continue
                if IMP_NS_DLB is not None and x.get("nw") and x.get("dly"):   # 2026-12-23 19:14 使用者「現在修」:12/22 加 IMP_NS_STRONG 時這段被包進「不是等破低」的區塊,永遠不觸發 → 放回這裡
                    if _dix is None: _dix = imp_ix(day) or ()
                    if imp_ns_dlb(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): _sblk.add(x["code"]); continue
            if IMP_OS_HIKB is not None and x["sd"] < 0 and not x.get("nw") and not x.get("fast") and imp_os_hikb(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue   # 2026-12-26 使用者「改」IMP_OS_HIKB
            if IMP_OS_LOWOB is not None and x["sd"] < 0 and not x.get("nw") and not x.get("fast") and imp_os_lowob(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue   # 2026-12-26 使用者「改」IMP_OS_LOWOB
            if IMP_NL_FUTK is not None and x["sd"] > 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「改」IMP_NL_FUTK
                if _txk is None: _txk = imp_txf(day) or ()
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_nl_futk(_txk, _dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_NL_TOPOC is not None and x["sd"] > 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「改」IMP_NL_TOPOC
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_nl_topoc(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_NL_OBVW is not None and x["sd"] > 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「改」IMP_NL_OBVW
                if imp_nl_obvw(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_NL_TXEND is not None and x["sd"] > 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「都改」
                if _dix is None: _dix = imp_ix(day) or ()
                if _txk is None: _txk = imp_txf(day) or ()
                if imp_nl_txend(_txk, _dix, TB.get(x["code"]) or [], x["t"]): continue
            if IMP_NL_GAPTX is not None and x["sd"] > 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「改」IMP_NL_GAPTX
                if _dix is None: _dix = imp_ix(day) or ()
                if _txk is None: _txk = imp_txf(day) or ()
                if imp_nl_gaptx(_txk, _dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_NL_OCTX is not None and x["sd"] > 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「改」IMP_NL_OCTX
                if _dix is None: _dix = imp_ix(day) or ()
                if _txk is None: _txk = imp_txf(day) or ()
                if imp_nl_octx(_txk, _dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_NS_TXEND is not None and x["sd"] < 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「都改」
                if _dix is None: _dix = imp_ix(day) or ()
                if _txk is None: _txk = imp_txf(day) or ()
                if imp_ns_txend(_txk, _dix, TB.get(x["code"]) or [], x["t"]): continue
            if IMP_NS_VOLHI is not None and x["sd"] < 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「第4先加」IMP_NS_VOLHI
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_ns_volhi(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_NS_HIBW is not None and x["sd"] < 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「改」IMP_NS_HIBW
                if _brk is None:
                    try: _brk = imp_tri_ctx(day, TB)[4] or {}
                    except Exception: _brk = {}
                if imp_ns_hibw(_brk, TB.get(x["code"]) or [], x["t"]): continue
            if IMP_NS_BODY is not None and x["sd"] < 0 and x.get("nw") and not x.get("fast") and imp_ns_body(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue   # 2026-12-26 使用者「加」IMP_NS_BODY
            if IMP_NS_OBLO is not None and x["sd"] < 0 and x.get("nw") and not x.get("fast"):   # 2026-12-26 使用者「1 改」IMP_NS_OBLO
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_ns_oblo(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_NS_KAUP is not None and x["sd"] < 0 and x.get("nw") and not x.get("fast") and imp_ns_kaup(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue   # 2026-12-26 使用者「改」IMP_NS_KAUP
            if IMP_NS_STRONG is not None and x["sd"] < 0 and x.get("nw") and not x.get("dly") and not x.get("fast"):   # 2026-12-22 14:58 使用者「改」:馬上空新空 比加權強 > 3% 且 站在 VWAP 上(強勢股)→ 這筆不做
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_ns_strong(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_NS_HIGH is not None and x["sd"] < 0 and x.get("nw") and not x.get("dly") and not x.get("fast"):   # 2026-12-23 使用者「改」:強勢股高檔小回不空 → 這筆不做
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_ns_high(_dix, TB.get(x["code"]) or [], x["t"], _pbar(day, x["code"])):
                    if len(IMP_NS_HIGH) > 3 and IMP_NS_HIGH[3]: _sblk.add(x["code"])
                    continue
            if IMP_OL_NORS is not None and x["sd"] > 0 and not x.get("fast") and not x.get("nw"):   # 2026-12-26 使用者「改」IMP_OL_NORS
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_ol_nors(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue
            if IMP_OL_VWUP is not None and x["sd"] > 0 and not x.get("fast") and not x.get("nw") and imp_ol_vwup(TB.get(x["code"]) or [], x["t"]): continue   # 2026-12-26 使用者「改」IMP_OL_VWUP
            if x.get("brup") and x["sd"] > 0 and not x.get("fast") and not x.get("nw"): continue   # 2026-12-26 使用者「改」IMP_OL_BRUP:原多開新倉不做(加碼在上面已處理)
            if IMP_OL_WEAK is not None and x["sd"] > 0 and not x.get("fast") and not x.get("nw"):   # 2026-12-22 00:01 使用者「改」:原多 前 30 根漲 < 1.3% 且 近 15 分比加權 < 0.62%(沒力道)→ 這檔當天不再開新的原多倉
                if x["code"] in _olw: continue
                if _dix is None: _dix = imp_ix(day) or ()
                if imp_ol_weak(_dix, _pbar(day, x["code"]), TB.get(x["code"]) or [], x["t"]): _olw.add(x["code"]); continue
            if IMP_L_HIPT and x["sd"] > 0:   # 2026-12-29 21:29 追在今高 + 大盤壓力變大 → 這檔今天不再做多(原多 / 新多 / 速多)
                if x["code"] in _hpb: continue
                if imp_l_hipt(day, x["code"], TB, x["t"]): _hpb.add(x["code"]); continue
            if IMP_L_EXH and x["sd"] > 0:   # 2026-12-29 22:49 個股拉抬衰竭(放量急拉後量縮、漲勢不到一半)→ 這檔今天不再做多
                if x["code"] in _exb: continue
                if imp_l_exh(x["code"], TB, x["t"]): _exb.add(x["code"]); continue
            lots = NEW(x["e"]); ov = False
            if not lots:
                _ovn = 4
                if IMP_OV_BRL or IMP_OV_BRS:   # 2026-12-29 12:27 寬度一面倒時超額單放寬一檔
                    if _obrd is None:
                        try: _obrd = imp_tri_ctx(day, TB)[4] or {}
                        except Exception: _obrd = {}
                    _bk = [k for k in _obrd if mn(k) <= mn(x["t"])]
                    _ovn = imp_ov_lim(x["sd"], _obrd[max(_bk, key=mn)] if _bk else None)
                if x["e"] * 1000 <= 400000 and len({q["code"] for q in op}) < _ovn and not any(o["ov"] for o in op): lots, ov = 1, True
                else: continue
            _sx = bool(IMP_SSM_X2 and not ov and imp_ssm_agree(day, x["code"], x["sd"], x["t"]))
            if _sx: lots = int(lots * IMP_SSM_X2)   # 2026-12-27 使用者「改」:時時監控版也進 → 加倍
            if len({q["code"] for q in op}) >= IMP_BT_SLOTS - (1 if any(o["ov"] for o in op) else 0): continue   # 加碼同一檔不另佔名額(數檔數)
            if not _pxok(x["code"], x["e"], x["sd"], "速" if x.get("fast") else ("新" if x.get("nw") else "原")): continue
            if IMP_BT_AMT:
                lots = _fit(x["code"], x["e"], lots, x["t"])
                if lots < 1: continue
            elif sum(o["e"] * o["lots"] * 1000 for o in op) + x["e"] * lots * 1000 > 5e6: continue
            if IMP_BT_ZP_BLOCK and IMP_BT_ZP and x["sd"] in _zpb: continue   # 2026-12-28 浮平後同方向不進
            r_ = _imp_exit(day, TB, x)
            if r_ and IMP_BT_TS_S and x["sd"] < 0: r_ = _imp_ts(TB.get(x["code"]) or [], x["t"], x["e"], r_)
            r_ = _abao(x, r_)
            if IMP_BAO_NOREV and r_ and "保利" in str(r_[2]): _brev[(x["code"], -x["sd"])] = min(_brev.get((x["code"], -x["sd"]), "99"), r_[0])   # 2027-01-01 保利出場後 當天不開反方向
            if IMP_BAO_A6N and r_ and "大漲盤回檔到平盤" in str(r_[2]): _a6t = r_[0] if _a6t is None or r_[0] < _a6t else _a6t
            sel.append(dict(x, lots=lots, ov=ov, sx=_sx, xt=r_[0] if r_ else None, xp=r_[1] if r_ else None, why=r_[2] if r_ else None))
        if IMP_BT_ZP and not close_all:   # 2026-12-28 賺平 / 浮平(同 trader.zp_check;同檔的單合併成一個部位)
            if IMP_ZP_PKX:   # 2026-12-31 23:42 任何一檔被其他規則出場(保利 / 停損 / 停利…)時,把它出場時的帳面從帳面最高點扣掉(賺平 / 回落類自己平的原本就有扣)
                for o in sel:
                    if id(o) in _pkx or not o.get("xt") or not (o["t"] < xt_(o) <= m): continue
                    _pkx.add(id(o))
                    if o.get("why") in ("賺平", "浮贏回落平最賺", "浮贏消退", "浮平"): continue
                    d_ = vnet(o["sd"], o["e"], o["xp"] if o.get("xp") else px(o["code"], xt_(o)), o["lots"])
                    _zp["pk"] -= d_; _zp["spk"] -= d_; _zp["tpk"] -= d_
            while True:
                grp = {}
                for o in sel:
                    if o["t"] < m < xt_(o): grp.setdefault(o["code"], []).append(o)
                if not grp: break
                u = {c: sum(vnet(o["sd"], o["e"], px(c, m), o["lots"]) for o in L) for c, L in grp.items()}
                tot = sum(u.values()); top = max(u, key=u.get)
                if IMP_ZP_GATE is not None:   # 2026-12-28 賺平 / 浮平只在大盤極端時啟動
                    if _zg is None:
                        _di = imp_ix(day) or ((), {})
                        try: _bk = imp_tri_ctx(day, TB)[4] or {}
                        except Exception: _bk = {}
                        _zg = (_di[1] if len(_di) > 1 else {}, _bk)
                    _gt = imp_zp_gate(_zg[0], _zg[1], m, sum(L[0]["sd"] for L in grp.values()))
                else: _gt = True
                _ck = imp_zp_conf(_zg[0], _zg[1], m, sum(L[0]["sd"] for L in grp.values())) if _zg else True   # 2026-12-28 20:35 回落類平倉先看大盤
                _lb = imp_zp_lowb(_zg[1], m, sum(L[0]["sd"] for L in grp.values())) if _zg else False   # 2026-12-29 寬度一面倒 → 也不看個股 PT
                if not IMP_ZP_NOZP and _gt and tot >= IMP_BT_ZP and u[top] > 0:   # 2026-01-01 IMP_ZP_NOZP = True → 不做 賺平(浮平 跟著不會啟動)
                    for o in grp[top]: o.update(xt=m, xp=px(top, m), why="賺平")
                    _zp["on"] = True; _zp["pk"] = max(_zp["pk"], tot) - u[top]; _zp["spk"] = max(_zp["spk"], tot) - u[top]; _zp["tpk"] = max(_zp["tpk"], tot) - u[top]; continue
                _zp["pk"] = max(_zp["pk"], tot); _zp["spk"] = max(_zp["spk"], tot); _zp["tpk"] = max(_zp["tpk"], tot)
                if IMP_ZP_MID and _ck and not _zp["tdone"] and _zp["tpk"] >= IMP_ZP_MID[0] and tot <= (_zp["tpk"] * IMP_ZP_MIDR if IMP_ZP_MIDR else IMP_ZP_MID[1]) and u[top] > 0 and (_lb or imp_press_ok(day, top, TB, m, grp[top][0]["sd"])):   # 2026-12-28 22:19 個股 PT 轉向才平   # 2026-12-28 19:06 1.5 萬回到 1.2 萬 → 平最賺那檔
                    for o in grp[top]: o.update(xt=m, xp=px(top, m), why="浮贏回落平最賺"); _zrev.add((top, -o["sd"]))
                    _zp["tdone"] = True; _zp["tpk"] = tot - u[top]; _zp["spk"] = tot - u[top]; continue   # 2026-12-28 19:39 浮贏消退的最高點從剩下部位重算
                if IMP_ZP_SMALL and _ck and not _zp["sdone"] and _zp["spk"] >= IMP_ZP_SMALL[0] and tot <= IMP_ZP_SMALL[1]:   # 2026-12-28 浮贏消退:曾 ≥ 1 萬回到 ≤ 7 千 → 賺 2 檔以上的全平
                    w = []
                    for c, L in grp.items():
                        lt = sum(o["lots"] for o in L); avg = sum(o["e"] * o["lots"] for o in L) / lt
                        if (px(c, m) - avg) * L[0]["sd"] >= 2 * tick(avg) - 1e-9 and (_lb or imp_press_ok(day, c, TB, m, L[0]["sd"])): w.append(c)   # 2026-12-28 22:19 個股 PT 轉向才平
                    if w:
                        for c in w:
                            for o in grp[c]: o.update(xt=m, xp=px(c, m), why="浮贏消退"); _zrev.add((c, -o["sd"]))
                        _zp["sdone"] = True; _zp["spk"] = sum(v for c, v in u.items() if c not in w); continue
                if _gt and _ck and IMP_BT_ZP_FADE and _zp["on"] and _zp["pk"] > 0 and tot <= _zp["pk"] * (1 - IMP_BT_ZP_FADE):
                    w = []; w0 = False
                    for c, L in grp.items():
                        lt = sum(o["lots"] for o in L); avg = sum(o["e"] * o["lots"] for o in L) / lt; sd_ = L[0]["sd"]
                        if (px(c, m) - avg) * sd_ >= 2 * tick(avg) - 1e-9:
                            w0 = True
                            if _lb or imp_press_ok(day, c, TB, m, sd_): w.append(c)   # 2026-12-28 22:19 個股 PT 轉向才平
                    if IMP_ZP_FADE_BLK2 and w0: _zpb.update(L[0]["sd"] for L in grp.values())   # 2026-12-28 22:44 浮平條件成立就擋同方向新倉
                    if w:
                        _zpb.update(L[0]["sd"] for L in grp.values())
                        for c in w:
                            for o in grp[c]: o.update(xt=m, xp=px(c, m), why="浮平"); _zrev.add((c, -o["sd"]))
                        _zp["pk"] = sum(v for c, v in u.items() if c not in w); _zp["on"] = False; continue
                break
        if close_all: break
        s = sum(vnet(o["sd"], o["e"], o["xp"] if (o["xt"] and o["xt"] <= m) else px(o["code"], m), o["lots"]) for o in sel if o["t"] <= m)
        if s <= -IMP_VIRT_ALL:
            close_all = m
            for o in sel:
                if xt_(o) > m: o.update(xt=m, xp=px(o["code"], m), why="4萬全平")
        elif s <= -IMP_VIRT_STOP and not stop_new: stop_new = m
    if IMP_NL_PBA:   # 2026-12-20 13:32 使用者「改」:新多曾漲 ≥ 0.8% 後回到進場價 → 用進場價加碼同張數(不另佔名額、500 萬照算、每筆最多加碼一次、停進後 / 13:10 後不加;出場照原單)
        adds = []
        for o in sel:
            if o["sd"] < 0 or not o.get("nw") or o.get("fast") or o.get("add") or o.get("added") or not o["xt"]: continue
            tb = TB.get(o["code"]) or []; T = [r[0] for r in tb]
            if o["t"] not in T: continue
            i = T.index(o["t"]); hi = o["e"]; ta = None
            for q in range(i + 1, len(tb)):
                if tb[q][0] >= o["xt"] or tb[q][0] >= IMP_PBA_END: break
                if hi >= o["e"] * (1 + IMP_NL_PBA / 100) and tb[q][3] <= o["e"]: ta = tb[q][0]; break
                hi = max(hi, tb[q][2])
            if ta and IMP_PBA_OBV and o.get("ob"):   # 2026-12-20 17:40 使用者「改」:突破開盤路新多 回本加碼那根量價背離 → 不加碼、原單回本出
                _ov = imp_pba_obv(tb, _pbar(day, o["code"]), o["t"], ta)
                if _ov is not None and _ov >= IMP_PBA_OBV:   # 2026-12-21 15:49 改成只不加碼(IMP_PBA_OBV_X = False),原單照抱
                    if IMP_PBA_OBV_X: o.update(xt=ta, xp=o["e"], why="量價背離回本出")
                    ta = None
            if ta: adds.append((ta, o))
        for ta, o in sorted(adds, key=lambda z: z[0]):
            opn = [q for q in sel if q["t"] <= ta and xt_(q) > ta]
            _la = o["lots"]
            if not _pxok(o["code"], o["e"], 1, "新"): continue
            if IMP_BT_AMT:
                _la = _fit(o["code"], o["e"], o["lots"], ta)
                if _la < 1: continue
            elif sum(q["e"] * q["lots"] * 1000 for q in opn) + o["e"] * o["lots"] * 1000 > 5e6: continue
            if stop_new and stop_new <= ta: continue
            o["added"] = True
            if IMP_PBA_WK and o.get("ob"):   # 2026-12-22 08:09 使用者「改」:突破開盤路回本加碼後 連 5 根 Ka 往下 + 比加權弱 + 台指轉弱 → 回到進場價整筆出
                _w = imp_add_wk_exit(day, o["code"], TB.get(o["code"]) or [], ta, o["e"], o["xt"], 'pba')
                if _w: o.update(xt=_w[0], xp=_w[1], why=_w[2])
            sel.append(dict(o, t=ta, add=True, pb_add=True, lots=_la))
    ent, ex = [], []
    for o in sel:
        nm = str(names.get(o["code"], o["code"])).rstrip("*"); side = "做多" if o["sd"] > 0 else "做空"
        typ = ("速" if o.get("fast") else "新" if o.get("nw") else "原") + ("多" if o["sd"] > 0 else "空")   # 2026-12-18 21:11 使用者「以後改 速多 跟 速空」
        _ak = ("時時監控版後到" if o.get("sx_add") else "回本" if o.get("pb_add") else "原空加新空" if o.get("gg_add") else ("一般加速單" if o.get("fast") else "速單加一般") if o.get("fast_add") else "") if o.get("add") else ""   # 2026-12-27 15:44 使用者「照順序一個一個做」④ 顯示:標出加碼種類、時時監控版也進 ×2
        tag = f"{'超額單 · ' if o['ov'] else ''}{'時時監控版也進 ×2 · ' if (o.get('sx') and not o.get('add')) else ''}{('加碼 · ' + (_ak + ' · ' if _ak else '')) if o.get('add') else ''}{typ} · 改進版"
        ent.append({"t": o["t"], "title": f"{nm} {o['code']} {side}進場 {o['e']:g}", "body": f"{o['t']} {'多' if o['sd'] > 0 else '空'} · {o['lots']}張 · {tag}", "kind": "long" if o["sd"] > 0 else "short", "bt": 1})
        if not o["xt"]: continue
        net = vnet(o["sd"], o["e"], o["xp"], o["lots"]); pct = (o["xp"] / o["e"] - 1) * 100 * o["sd"]; why = str(o["why"])
        w = "停利" if why.startswith("停利") else "停損" if why.startswith("停損") else "出場"
        ex.append({"t": o["xt"], "title": f"{'✅' if net >= 0 else '⚠⚠'} {nm} {o['code']} {w} {pct:+.1f}%" + ("" if net >= 0 else " 立即平倉"),
                   "body": f"{o['xt']} {side} {o['t']} 進 {o['e']:g} → 現價 {o['xp']:g} · {o['lots']}張 · 改進版", "kind": "profit" if net >= 0 else "loss", "bt": 1, "vnet": net, "why": why, "typ": typ})
    return {"d": day, "log": sorted(ent + ex, key=lambda r: (r["t"], r["kind"] in ("profit", "loss")), reverse=True),
            "bt": sorted(ex, key=lambda r: r["t"], reverse=True), "stop_new": stop_new, "close_all": close_all, "total": sum(r["vnet"] for r in ex)}


def _names(day):
    try: return json.load(open(HERE / "engine_data" / f"codes_{day}.json", encoding="utf-8")).get("names", {})
    except Exception: return {}


def imp_virt(day, now_hm, cfg, upto=None):
    """2026-12-18 使用者「以後盤中 虛擬都是改進版」:今天的改進版虛擬 —— 進場 = 改進版通知(<日>_notes.jsonl,含加速),選法 / 出場同 _imp_pick,
       出場用到目前為止的 1 分 K 算。卡片格式同 app/log_backfill.json / bt_fill.json;還沒出場的只有進場卡"""
    upto = upto or now_hm; cand = []
    for n in _jl(HERE / "engine_data" / "imp_log" / f"{day}_notes.jsonl"):
        try: code, sd, t, e = str(n["code"]), int(n["sd"]), str(n["t"])[:5], float(n["e"])
        except Exception: continue
        if sd not in (1, -1) or e <= 0 or t >= upto: continue
        cand.append(dict(code=code, sd=sd, t=t, e=e, nw=bool(n.get("nw")), fast=bool(n.get("fast"))))
    return _imp_pick(day, cand, read_bars(day, cfg, upto), _names(day))


def imp_bt_day(day, cfg=None, upto="13:31"):
    """2026-12-18 收盤後回測(每日 13:47 寫虛擬用):改進版訊號(imp_day)+ 加速(imp_fast_day),當下成交量前 30 名,用 _imp_pick 選"""
    cfg = cfg or {}
    try: codes = json.load(open(HERE / "engine_data" / f"codes_{day}.json", encoding="utf-8"))["codes"]
    except Exception: return None
    TB = read_bars(day, cfg, upto); CV = {}   # 2027-01-02 upto:虛擬F 盤中算到現在(預設 13:31 = 照舊)
    for cd in codes:
        s_ = 0.0
        for r in TB.get(cd) or []: s_ += r[5]; CV[(cd, r[0])] = s_
    rk = lambda c, t: 0 if CV.get((c, t)) is None else 1 + sum(1 for c2 in codes if c2 != c and CV.get((c2, t), 0) > CV[(c, t)])
    cand = [dict(code=x["code"], sd=x["sd"], t=x["t"], e=x["e"], nw=bool(x.get("nw")), **({"ob": True} if x.get("ob") else {}), **({"dly": x["dly"]} if x.get("dly") else {}), **({"ggx": True} if x.get("ggx") else {}), **({"brup": True} if x.get("brup") else {})) for x in imp_day(day, cfg, upto=upto) if 1 <= rk(x["code"], x["t"]) <= 30]
    if str(cfg.get("ENGINE_IMP_FAST", "1")) == "1": cand += imp_fast_day(day, cfg, upto=upto, codes=codes)
    return _imp_pick(day, cand, TB, _names(day))


LIVE_LOCK = True   # 2027-01-02 11:20 使用者「改」即時成績:收盤(13:31)後第一份虛擬 A / B / C 鎖起來(engine_data/live_log/<日>_<A|B|C>.json),之後重開程式、換新規則重算都不再蓋掉、也不再推雲端。只管虛擬成績紀錄,不碰下單


def live_lock(day, kind, v, now=None):
    """回 (v, 已鎖過):今天 13:31 以後才動作;13:45 以前第一次 → 存檔鎖住、照常推;已經有鎖檔 → 回鎖檔內容、不用再推;太晚才第一次算(收盤時沒開機)→ 不鎖"""
    try:
        n = now or datetime.datetime.now(); hm = n.strftime("%H:%M")
        if not LIVE_LOCK or v is None or n.strftime("%Y-%m-%d") != day or hm <= "13:31": return v, False
        fn = HERE / "engine_data" / "live_log" / f"{day}_{kind}.json"
        if fn.exists(): return json.loads(fn.read_text(encoding="utf-8")), True
        if hm < "13:45":
            fn.parent.mkdir(parents=True, exist_ok=True); tmp = fn.with_suffix(".tmp")
            tmp.write_text(json.dumps(v, ensure_ascii=False, sort_keys=True), encoding="utf-8"); tmp.replace(fn)
    except Exception: pass
    return v, False


def imp_virt_push(day, now_hm, cfg, log):
    """每分鐘算一次今天的改進版虛擬,內容有變才推雲端(?vimp=push);本機也存 engine_data/imp_log/<日>_virt.json"""
    if str(cfg.get("ENGINE_IMP_VIRT", "1")) != "1": return
    try:
        v, lk = live_lock(day, "A", imp_virt(day, now_hm, cfg))   # 2027-01-02 即時成績鎖
        if lk: return v
        sig = json.dumps(v, ensure_ascii=False, sort_keys=True)
        if _VIMP["d"] == day and _VIMP["sig"] == sig: return v   # 2026-12-30 回傳 v 給虛擬C 合成(mix_live)
        try: (HERE / "engine_data" / "imp_log" / f"{day}_virt.json").write_text(sig, encoding="utf-8")
        except Exception: pass
        if PUSH:
            r = PUSH("vimp=push", v)
            if not (r or {}).get("ok"): log("[改進版虛擬] 推雲端被拒", r); return v
        _VIMP.update(d=day, sig=sig)
        return v
    except Exception as e: log("[改進版虛擬] 這輪出錯", repr(e))


def bars_ready(day, cfg, hm):
    """2026-12-17 19:xx 使用者「改 加快改進版進場速度 1~3」①:中繼已寫好上一分鐘(hm−1)的 1 分 K → True。
       中繼換分鐘時整檔重寫 bars_yuanta/<日>.csv(依分鐘排序),只讀檔尾看最後一行的時間;讀不到 → False(照舊等到最晚秒數)"""
    try:
        m = mn(hm) - 1; want = f"{m // 60:02d}:{m % 60:02d}"
        with open(_bars_dir(cfg) / f"{day}.csv", "rb") as fh:
            fh.seek(0, 2); n = fh.tell(); fh.seek(max(0, n - 4096)); tail = fh.read().decode("utf-8", "ignore")
        ln = [l for l in tail.splitlines() if l.count(",") >= 7]
        return bool(ln) and ln[-1].split(",")[2][:5] >= want
    except Exception: return False


VF_LIVE = True   # 2027-01-02 13:49 使用者「好 改」:虛擬F(virt_f.py)盤中。None / False 或 bridge.env ENGINE_VF=0 = 關
VF_FROM = "13:26"   # 2027-01-02 13:52 使用者「除了主導$ 其他虛擬盡量不要影響電腦」:盤中完全不算,13:24 全部出場之後才算一次(收工前推雲端 + 鎖住)
VF_KINDS = (("F", "virt_f.py", "_virt_f", "vmxf"), ("G", "virt_g.py", "_virt_g", "vmxg"))   # 2027-01-02 16:07 加虛擬G;一個算完才開下一個
_VF = {"p": None, "t0": 0.0, "k": None, "done": {}, "sec": {}, "sig": {}}


def vf_tick(day, hm, cfg, log, final=False, popen=None, push=None, now=None):
    """虛擬F / 虛擬G:13:26 以後另開最低優先權的行程各算一次(盤中不算、不和實盤共用設定),算完寫 mix_log/<日>_virt_f|g.json,這裡只負責開行程和推雲端(?vmxf / ?vmxg)。任何錯誤都不影響引擎"""
    try:
        if not VF_LIVE or str(cfg.get("ENGINE_VF", "1")) != "1": return None
        import subprocess, sys
        now = now or time.time; V = _VF
        def start():
            """下一個今天還沒算的"""
            for k, py, _, _ in VF_KINDS:
                if V["done"].get(k) == day: continue
                kw = {"cwd": str(HERE), "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
                if os.name == "nt": kw["creationflags"] = 0x00000040 | 0x08000000   # IDLE_PRIORITY_CLASS | CREATE_NO_WINDOW
                V["done"][k] = day; V["k"] = k; V["t0"] = now()
                V["p"] = (popen or subprocess.Popen)([sys.executable, "-W", "ignore", str(Path(__file__).resolve().parent / py), day, hm], **kw); return True
            return False
        def reap():
            p = V["p"]
            if p is None: return
            if p.poll() is not None:
                V["sec"][V["k"]] = round(now() - V["t0"], 1); V["p"] = None
                log(f"[虛擬{V['k']}] " + (f"這次沒算成(結束碼 {p.returncode})" if p.returncode else f"算完 {V['sec'][V['k']]} 秒"))
            elif now() - V["t0"] > 600: p.kill(); V["p"] = None; log(f"[虛擬{V['k']}] 算超過 10 分鐘 → 關掉這次")
        reap()
        if hm >= VF_FROM and V["p"] is None: start()
        if final:   # 收工:還在算的最多再等 80 秒(中繼等引擎 120 秒)
            t_end = now() + 80
            while V["p"] is not None and now() < t_end:
                try: V["p"].wait(timeout=max(1, t_end - now()))
                except Exception: pass
                reap()
                if V["p"] is None: start()
        for k, _, tag, q in VF_KINDS:
            fn = HERE / "engine_data" / "mix_log" / f"{day}{tag}.json"
            if not fn.exists(): continue
            v = json.loads(fn.read_text(encoding="utf-8")); key = json.dumps([v.get("log"), v.get("bt")], ensure_ascii=False)
            v, lk = live_lock(day, k, v); pu = push or PUSH
            if not lk and key != V["sig"].get(k) and v.get("d") == day and pu:
                r = pu(q + "=push", v)
                if (r or {}).get("ok"): V["sig"][k] = key
                else: log(f"[虛擬{k}] 推雲端被拒", r)
    except Exception as e:
        try: log("[虛擬F/G] 出錯(不影響其他)", repr(e)[:200])
        except Exception: pass
    return _VF


def timing_note(day, rec):
    """2026-12-17 ① 每輪第幾秒開算、算幾秒 → engine_data/imp_log/<日>_timing.jsonl(看加速效果)"""
    try:
        d = HERE / "engine_data" / "imp_log"; d.mkdir(parents=True, exist_ok=True)
        with open(d / f"{day}_timing.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(rec) + "\n")
    except Exception: pass


def run(eng, cfg, log, now_fn=None):
    """引擎背景執行緒:09:01~13:31 每分鐘第 1 秒起 K 到齊就算(最晚第 8 秒;2026-12-17 前固定第 8 秒)(等中繼寫好上一分鐘的 K / 加權 / 台指期)"""
    if all(str(cfg.get(k, "0" if k != "ENGINE_IMP" else "1")) != "1" for k in ("ENGINE_ZK", "ENGINE_V1", "ENGINE_IMP")): log("[扎空/v1/改進版] 全部關掉,不跑"); return
    z = ZKLive(eng, cfg, log); now_fn = now_fn or datetime.datetime.now; done = ""
    st_sec = int(cfg.get("ENGINE_IMP_START_SEC", 1) or 1); mx_sec = int(cfg.get("ENGINE_IMP_MAX_SEC", 8) or 8)   # 2026-12-17 ①:第 st_sec 秒起、中繼寫好上一分鐘的 K 就開算;最晚第 mx_sec 秒(= 原本固定第 8 秒)
    log("[扎空/v1] 盤中通知開始(只通知、不下單)")
    while True:
        try:
            n = now_fn(); hm = n.strftime("%H:%M"); day = n.strftime("%Y-%m-%d")
            if hm > "13:31":
                _vA = imp_virt_push(day, "13:31", cfg, log)   # 2026-12-18 收工前補推最後一份(13:24 全部出場)
                _vB = None
                if str(cfg.get("ENGINE_SSM", "1")) == "1":   # 2026-12-23 虛擬A(時時監控版虛擬)收工前補推最後一份
                    try:
                        import ssm_live; _vB = ssm_live.ssm_virt_push(day, "13:31", cfg, log)
                    except Exception as e: log("[虛擬A] 收工那份出錯", repr(e)[:200])
                if _vA is not None and _vB is not None:   # 2026-12-30 14:54 使用者「改」:虛擬C(A/B 互補版)盤中即時(?vmix)
                    try:
                        import mix_live; mix_live.mix_virt_push(day, "13:31", _vA, _vB, log)
                    except Exception as e: log("[虛擬C] 收工那份出錯", repr(e)[:200])
                vf_tick(day, "13:31", cfg, log, final=True)   # 2027-01-02 虛擬F 收工(推 13:26 那份 + 鎖住)
                log("[扎空] 收工"); return
            if "09:01" <= hm and hm != done and n.second >= st_sec and (n.second >= mx_sec or bars_ready(day, cfg, hm)):   # 2026-12-17 ① K 到齊就開算(最晚照舊第 8 秒)
                done = hm; t0 = time.time(); s0 = n.second + n.microsecond / 1e6
                _ssC = None
                if str(cfg.get("ENGINE_SSM", "1")) == "1":   # 2026-12-22 20:00 使用者「明天上線的是時時監控版」:時時監控版先算(中繼 ssm_auto_tick 自動下單),再算改進版通知
                    try:
                        import ssm_live; _ssC = ssm_live.ssm_round(day, hm, cfg, log, names=_names(day))
                    except Exception as e: log("[時時監控版] 這輪出錯(下一分鐘再試)", repr(e)[:200])
                z.round(day, hm)
                if time.time() - t0 > 20: log(f"[扎空] 這輪算了 {time.time() - t0:.1f} 秒")
                timing_note(day, {"hm": hm, "start": round(s0, 2), "sec": round(time.time() - t0, 2)})
                _vA = imp_virt_push(day, hm, cfg, log)   # 2026-12-18 盤中虛擬 = 改進版(進場下單之後才算,不拖慢自動進場)
                _vB = None
                if _ssC is not None:   # 2026-12-23 18:57 使用者「改」:虛擬A = 時時監控版虛擬(用這輪 ssm_round 算好的候選,不重算)
                    try:
                        import ssm_live; _vB = ssm_live.ssm_virt_push(day, hm, cfg, log, C=_ssC)
                    except Exception as e: log("[虛擬A] 這輪出錯", repr(e)[:200])
                if _vA is not None and _vB is not None:   # 2026-12-30 14:54 使用者「改」:虛擬C(A/B 互補版)盤中即時(?vmix)
                    try:
                        import mix_live; mix_live.mix_virt_push(day, hm, _vA, _vB, log)
                    except Exception as e: log("[虛擬C] 這輪出錯", repr(e)[:200])
                vf_tick(day, hm, cfg, log)   # 2027-01-02 虛擬F(另開最低優先權行程,全部算完才輪到它)
        except Exception as e:
            log("[扎空] 這輪出錯(下一分鐘再試)", repr(e))
        time.sleep(0.2)   # 2026-12-17 ① 1 → 0.2 秒(K 一到齊就能開算)


if __name__ == "__main__":   # 回放:python v1zk_live.py 2026-12-10 [到幾點] [zk|v1|imp]
    import sys
    d = sys.argv[1]; up = sys.argv[2] if len(sys.argv) > 2 else "13:31"; mode = sys.argv[3] if len(sys.argv) > 3 else "zk"
    if mode == "review":   # 2026-12-12 改進版做 / 沒做對照:python v1zk_live.py 2026-12-15 13:31 review
        rows, txt = imp_review(d, {})
        for r in rows:
            s_ = r["sim"] or {}; rl = r["real"] or {}
            print(r["sent"], r["code"], r.get("name", ""), "多" if r["sd"] > 0 else "空", r["e"], "做" if r["did"] else "沒做", "實際", rl.get("net", "—"), "模擬", s_.get("xt"), s_.get("x"), s_.get("why"), s_.get("net"))
        print(txt or "今天沒有改進版通知")
    elif mode == "imp":   # 改進版進場點(還沒套前 15 檔 / 鐵律 / 一檔 2 次)
        S = imp_day(d, {}, upto=up)
        for r in sorted(S, key=lambda r: r["t"]): print(r["t"], r["code"], "多" if r["sd"] > 0 else "空", r["e"])
        print(d, "改進版進場點", len(S), "個")
    elif mode == "v1":
        T = v1_day(d, {}, upto=up, OF=OFReader().update(d))
        for r in T: print(r["t"], r["code"], "多" if r["sd"] > 0 else "空", r["e"], "→", r["xt"], r["x"], r["lots"], "張", "超額" if r["ov"] else "", r["why"], f"{vnet(r['sd'], r['e'], r['x'], r['lots']) if r['x'] else 0:+,}")
        print(d, "v1 做", len(T), "筆 淨", f"{sum(vnet(r['sd'], r['e'], r['x'], r['lots']) for r in T if r['x']):+,}")
    else:
        T = zk_day(d, {}, upto=up)
        for r in T: print(r["t"], r["code"], r["e"], "→", r["xt"], r["x"], r["lots"], "張", "超額" if r["ov"] else "", r["why"], f"{vnet_short(r['e'], r['x'], r['lots']) if r['x'] else 0:+,}")
        print(d, "做", len(T), "筆 淨", f"{sum(vnet_short(r['e'], r['x'], r['lots']) for r in T if r['x']):+,}")
