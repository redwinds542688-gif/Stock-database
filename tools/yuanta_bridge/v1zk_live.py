# -*- coding: utf-8 -*-
"""2026-12-10 21:42 使用者「判一~判十封存 … 現在通知 該 v1+扎空」「只通知 不真實進場」:
扎空(最後掙扎做空)盤中通知。引擎開工時開一條背景執行緒(run),每分鐘讀中繼本機檔:
  bars_yuanta/<日>.csv(今天 + 前一個交易日 1 分 K)、engine_data/ix/<日>.csv(加權)、kline_futures/TXF/<日>.csv(台指期)、engine_data/codes_<日>.json(名單)
照研究版(PC 桌面 unique_v1/lastfight:lf29.py → zk_day.py,判別式任務.md「扎空 / 扎多」段)逐分鐘重算到「已收完的最後一根」,
新的進場 / 出場推雲端通知(只推 Worker,不寫本機通知檔 → 中繼不會下單;不等中繼結果 → 不會被標未進場)。
狀態存 engine_data/zk_<日>.json(重開不重推)。v1 之後再接。ENGINE_ZK=0 關掉。
"""
import csv, json, math, os, re, threading, time, datetime
from pathlib import Path

HERE = Path(os.environ.get("ZK_HERE") or Path(__file__).resolve().parent)
LABEL = "扎空"


def _ma(X, n):
    """和研究版同一種算法(每根重加,不用滾動和:平盤時 Ka 是否往下要和研究版一樣,滾動和的小數誤差會翻掉)"""
    return [sum(X[i - n + 1:i + 1]) / n if i >= n - 1 and None not in X[i - n + 1:i + 1] else None for i in range(len(X))]


def tick(p): return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5
def ceil_tick(p):
    t = tick(p); return round(math.ceil(p / t - 1e-9) * t, 2)
def mn(t): return int(t[:2]) * 60 + int(t[3:5])
def NEW(e): return 0 if e * 1000 > 200000 else 3 if e * 3000 <= 200000 else 2 if e * 2000 <= 200000 else 1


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
    st = 0; busy = ""; prevsig = False; okd = False; out = []; sig = None
    for i in range(len(R)):
        if K[i][0] != "t" or i < 30: continue
        t = K[i][1]; hh, ll, cl, vv = h_[i], l_[i], c[i], v[i]
        if None in (ka[i], kb[i], ka[i - 1], kb[i - 1], O10[i], O28[i]): prevsig = False; continue
        sigcond = x(ka[i], kb[i]) > 0 and x(ka[i], ka[i - 1]) > 0 and x(kb[i], kb[i - 1]) > 0 and x(cl, ka[i]) > 0 and x(O[i], O10[i]) > 0 and x(O[i], O28[i]) > 0
        newsig = sigcond and not prevsig; prevsig = sigcond
        if t < busy: continue
        if st > 0 and mn(t) - mn(sig[0]) > 60: st = 0
        ok = t >= "09:05"
        if abs(gap) >= 1:
            hi = max(h_[d0:i + 1]); lo = min(l_[d0:i + 1])
            if lo <= kb[i] <= hi and lo <= ka[i] <= hi: okd = True
            ok = ok and okd
        if st == 0 and newsig and not ok: continue
        if st == 0 and newsig: st = 1; sig = (t, cl); ska, skb = ka[i], kb[i]; continue
        if st == 1 and x(hh, ka[i]) < 0: st = 2; fz = t; continue
        press = x(hh, ka[i]) <= 0 and x(cl, ka[i]) > 0; betw = min(ka[i], kb[i]) < cl < max(ka[i], kb[i])
        if st == 2 and (press or betw) and x(ka[i], ska) > 0 and x(kb[i], skb) > 0 and "09:05" <= t <= "13:00":
            e = cl; av = sum(v[i - 20:i]) / 20; ext = ll; xp = None; xt = None
            for q in range(i + 1, len(R)):
                tq = K[q][1]; hq, lq, cq, vq = h_[q], l_[q], c[q], v[q]
                if (hq / e - 1) * 100 >= 1: xp = round(e * 1.01, 2); xt = tq; break
                if q - i >= 2 and vq >= 3 * av and lq >= ext: xp = cq; xt = tq; break
                if O[q] - O28[q] > 0: xp = cq; xt = tq; break
                if tq >= "13:20": xp = cq; xt = tq; break
                ext = min(ext, lq)
            out.append(dict(i=i, t=t, sig=sig[0], sigp=sig[1], fz=fz, e=e, xt0=xt))
            st = 0; busy = xt or "99:99"
            if xt is None: break
    arr = dict(R=R, K=K, c=c, v=v, h=h_, l=l_, ka=ka, kb=kb, O=O, O28=O28, d0=d0, gap=gap)
    return out, arr


def trail_exit(A, i, TRP=0.4, BUFP=0.1):
    """扎空出場:停損 1%、量大價不破、OBV 穿回 OBV28、13:20、0.4% 移動停利(跌過成本 + 0.5% 啟動)。還沒出場回 None"""
    R, K, c, v, O, O28 = A["R"], A["K"], A["c"], A["v"], A["O"], A["O28"]
    e = c[i]; av = sum(v[i - 20:i]) / 20 or 1; ext = A["l"][i]; be = e * (1 - 0.00221); low = e; act = False
    for q in range(i + 1, len(R)):
        tq = K[q][1]; o, h, l, cq = R[q][1], R[q][2], R[q][3], R[q][4]; vq = R[q][5]; stop = ceil_tick(low * (1 + TRP / 100))
        if act and h >= stop: return tq, stop, "移動停利"
        if (h / e - 1) * 100 >= 1: return tq, round(e * 1.01, 2), "停損"
        if q - i >= 2 and vq >= 3 * av and l >= ext: return tq, cq, "量大價不破"
        if O[q] - O28[q] > 0: return tq, cq, "OBV 穿回 OBV28"
        if tq >= "13:20": return tq, cq, "13:20"
        ext = min(ext, l); low = min(low, l)
        if not act and low * (1 + (TRP + BUFP) / 100) <= be: act = True
        stop = ceil_tick(low * (1 + TRP / 100))
        if act and cq >= stop: return tq, stop, "移動停利"
    return None


def zk_day(day, cfg, upto="13:31", codes=None):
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
        for r in trs:
            t = r["t"]; i = r["i"]
            if mn(t) > 780 or not (weak(IX, t) and weak(TX, t)): continue
            if mn(t) < 570 and abs(A["gap"]) >= 1: continue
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


def vnet_short(e, x, lots):
    return round((e - x) * 1000 * lots - ((e + x) * 1000 * lots * 0.001425 * 0.25 + e * 1000 * lots * 0.0015))


class ZKLive:
    def __init__(self, eng, cfg, log):
        self.eng = eng; self.cfg = cfg; self.log = log; self.day = ""; self.st = {"in": {}, "out": {}}

    def _sf(self): return HERE / "engine_data" / f"zk_{self.day}.json"

    def _load(self):
        try: self.st = json.load(open(self._sf(), encoding="utf-8"))
        except Exception: self.st = {"in": {}, "out": {}}

    def _save(self):
        try:
            p = self._sf(); tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(self.st, ensure_ascii=False), encoding="utf-8"); os.replace(tmp, p)
        except Exception as e: self.log("[扎空] 狀態存檔失敗", repr(e))

    def _send(self, it):
        try: return bool(self.eng._cloud_send(it, None))
        except Exception as e: self.log("[扎空] 推通知失敗", repr(e)); return False

    def round(self, day, now_hm):
        """now_hm = 現在這分鐘(還在形成;只用 < now_hm 的 K)"""
        if day != self.day: self.day = day; self._load()
        taken = zk_day(day, self.cfg, upto=now_hm)
        last = max((r["t"] for r in taken), default="")
        names = getattr(self.eng, "names", {}) or {}
        for r in taken:
            k = f"{r['code']}|{r['t']}"; nm = names.get(r["code"], r["code"])
            if k not in self.st["in"]:
                if mn(now_hm) - mn(r["t"]) > 3: self.st["in"][k] = {"late": 1}; self._save(); self.log(f"[扎空] {k} 太晚才算到(現在 {now_hm}),不推"); continue
                it = {"d": day, "t": now_hm, "title": f"{nm} {r['code']} 做空進場 {r['e']:.2f}", "kind": "short", "key": f"{LABEL}|{k}",
                      "body": f"{r['t']} 空 · 停損 {r['sl']:.2f} · {'超額' if r['ov'] else str(r['lots']) + '張'} · {LABEL}"}
                if self._send(it): self.st["in"][k] = {"lots": r["lots"], "ov": r["ov"], "e": r["e"]}; self._save(); self.log(f"[扎空] 進場 {nm} {r['code']} {r['t']} {r['e']}")
            if r.get("xt") and k in self.st["in"] and not self.st["in"][k].get("late") and k not in self.st["out"]:
                pl = (r["e"] - r["x"]) / r["e"] * 100; why = r["why"]; net = vnet_short(r["e"], r["x"], r["lots"])
                title = (f"⚠⚠ {nm} {r['code']} {why} {pl:+.1f}% 立即平倉" if net <= 0 else f"✅ {nm} {r['code']} {why} {pl:+.1f}%")
                kind = "loss" if net <= 0 else "profit"
                it = {"d": day, "t": now_hm, "title": title, "kind": kind, "key": f"{LABEL}|{k}|出", "pos": f"{LABEL}|{r['code']}|{r['t']}",
                      "body": f"{r['xt']} 做空 {r['t']} 進 {r['e']:.2f} → 現價 {r['x']:.2f} · {'超額' if r['ov'] else str(r['lots']) + '張'} · {LABEL}"}
                if self._send(it):
                    self.st["out"][k] = {"x": r["x"], "xt": r["xt"], "net": vnet_short(r["e"], r["x"], r["lots"])}; self._save()
                    self.log(f"[扎空] 出場 {nm} {r['code']} {r['xt']} {r['x']} {why}")
        return taken


def run(eng, cfg, log, now_fn=None):
    """引擎背景執行緒:09:01~13:31 每分鐘第 8 秒算一次(等中繼寫好上一分鐘的 K / 加權 / 台指期)"""
    if str(cfg.get("ENGINE_ZK", "1")) != "1": log("[扎空] ENGINE_ZK=0,不跑"); return
    z = ZKLive(eng, cfg, log); now_fn = now_fn or datetime.datetime.now; done = ""
    log("[扎空] 盤中通知開始(只通知、不下單)")
    while True:
        try:
            n = now_fn(); hm = n.strftime("%H:%M"); day = n.strftime("%Y-%m-%d")
            if hm > "13:31": log("[扎空] 收工"); return
            if "09:01" <= hm and hm != done and n.second >= 8:
                done = hm; t0 = time.time(); z.round(day, hm)
                if time.time() - t0 > 20: log(f"[扎空] 這輪算了 {time.time() - t0:.1f} 秒")
        except Exception as e:
            log("[扎空] 這輪出錯(下一分鐘再試)", repr(e))
        time.sleep(1)


if __name__ == "__main__":   # 回放:python v1zk_live.py 2026-12-10 [到幾點]
    import sys
    d = sys.argv[1]; up = sys.argv[2] if len(sys.argv) > 2 else "13:31"
    T = zk_day(d, {}, upto=up)
    for r in T: print(r["t"], r["code"], r["e"], "→", r["xt"], r["x"], r["lots"], "張", "超額" if r["ov"] else "", r["why"], f"{vnet_short(r['e'], r['x'], r['lots']) if r['x'] else 0:+,}")
    print(d, "做", len(T), "筆 淨", f"{sum(vnet_short(r['e'], r['x'], r['lots']) for r in T if r['x']):+,}")
