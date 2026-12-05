"""元大逐筆成交 → 每檔最新報價(給手機即時價用,格式和證交所 MIS getStockInfo 一樣,手機不用改)

2026-10-22 使用者:「手機即時價也要改用元大」。
欄位(手機 liveTick 用到的):c 代碼、z 成交價、v 累計量(張)、y 昨收、o 開、h 高、l 低、b / a 最佳買 / 賣價("價_" 字串)、
t 最後成交時間 HH:MM:SS、d 交易日 YYYYMMDD、n 名稱、ex tse / otc。
中繼程式盤中才啟動(例如當掉重開)的話,累計量只從啟動那刻算起(價格不受影響)。
"""
import threading, time


class QuoteBook:
    def __init__(self, vol_mult=1000):
        self.vol_mult = vol_mult          # 逐筆量單位是張時 = 1000;累計量回傳「張」
        self.lock = threading.Lock()
        self.q = {}                       # code -> dict
        self.meta = {}                    # code -> {n, ex, y}
        self.last_ts = 0.0

    def set_meta(self, code, name="", ex="tse", prev_close=None, pdate=None, pprev=None):
        # 2026-12-05 15:12 使用者(星期六監控區漲跌全是 0.00%):週末 / 收盤後重開中繼,元大清盤參考價是「下一個交易日」的(= 星期五收盤)→ 星期五的漲跌變 0。
        #   名單那天(pd)的昨收(pp)也記著:報價的交易日 = 名單那天時,昨收改用 pp(星期五的漲跌照常顯示)
        self.meta[code] = {"n": name, "ex": ex, "y": prev_close, "pd": str(pdate or "").replace("-", ""), "pp": pprev}

    def on_ref(self, code, ref_price):
        """序號 −1(清盤)那筆:成交價欄位 = 開盤參考價(= 昨收)"""
        if ref_price and ref_price > 0:
            with self.lock:
                m = self.meta.setdefault(code, {"n": "", "ex": "tse", "y": None}); m["y"] = ref_price; m["yref"] = ref_price   # 2026-11-10 yref = 元大清盤給的參考價(除權息已扣),電腦引擎昨收第一優先

    def on_tick(self, code, day, hh, mm, ss, price, vol, bid=None, ask=None):
        if not (price > 0):
            return
        with self.lock:
            r = self.q.get(code)
            if r is None:
                r = self.q[code] = {"o": price, "h": price, "l": price, "v": 0.0}
            r["z"] = price; r["h"] = max(r["h"], price); r["l"] = min(r["l"], price)
            r["v"] += vol * self.vol_mult / 1000.0
            if bid and bid > 0 and bid < 999999: r["b"] = bid
            if ask and ask > 0 and ask < 999999: r["a"] = ask
            r["t"] = f"{int(hh):02d}:{int(mm):02d}:{int(ss):02d}"; r["d"] = day
            self.last_ts = time.time()

    def seed(self, code, rows):
        """2026-11-26 11:16 使用者「張數不對」(鴻海名單外手動成交 11:04 才訂閱逐筆 → 今天累計量只從那刻算起,監控區 0.06 萬、元大 3.11 萬):
           臨時訂閱的股票用元大今天的 1 分 K(rows: (date, time, o, h, l, c, 股數))補今天到目前的開 / 高 / 低 / 累計量;之後的逐筆照樣往上加"""
        try:
            rows = [r for r in (rows or []) if float(r[5]) > 0]
            if not rows: return
            lots = sum(float(r[6]) for r in rows) / 1000.0
            with self.lock:
                r = self.q.get(code)
                if r is None:
                    r = self.q[code] = {"o": float(rows[0][2]), "h": float(rows[0][3]), "l": float(rows[0][4]), "v": 0.0, "z": float(rows[-1][5]), "t": str(rows[-1][1])[:5] + ":00", "d": str(rows[-1][0]).replace("-", "")}
                r["o"] = float(rows[0][2]); r["h"] = max(r["h"], max(float(x[3]) for x in rows)); r["l"] = min(r["l"], min(float(x[4]) for x in rows))
                r["v"] = max(r["v"], lots)
        except Exception:
            pass

    def mis(self, codes):
        """回傳 {"msgArray": [...], "src": "yuanta", "missing": [...], "age": 秒}"""
        out, missing = [], []
        import datetime as _dt
        _n = _dt.datetime.utcnow() + _dt.timedelta(hours=8); _hm = _n.strftime("%H:%M")
        off = _n.weekday() >= 5 or not ("08:59" <= _hm <= "13:31")
        with self.lock:
            for c in codes:
                r = self.q.get(c); m = self.meta.get(c, {})
                if not r or (off and not (r.get("v") or 0) > 0):   # 2026-12-05 盤外重開沒有累計量(晶技「—萬」)→ 當成缺,Worker 改問證交所(整天的量)
                    missing.append(c); continue
                y0 = m.get("pp") if (m.get("pd") and r.get("d") == m.get("pd") and m.get("pp")) else m.get("y")
                fmt = lambda x: f"{x:.2f}" if x is not None else "-"
                out.append({"c": c, "n": m.get("n", ""), "ex": m.get("ex", "tse"), "z": fmt(r["z"]), "v": str(int(round(r["v"]))),
                            "y": fmt(y0), "o": fmt(r["o"]), "h": fmt(r["h"]), "l": fmt(r["l"]),
                            "b": (fmt(r["b"]) + "_") if r.get("b") else "-", "a": (fmt(r["a"]) + "_") if r.get("a") else "-",
                            "t": r["t"], "d": r["d"], "src": "yuanta"})
            age = time.time() - self.last_ts if self.last_ts else None
        return {"msgArray": out, "src": "yuanta", "missing": missing, "age": age,
                "queryTime": {"sysTime": time.strftime("%H:%M:%S")}}
