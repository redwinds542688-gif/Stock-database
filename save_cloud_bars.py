# -*- coding: utf-8 -*-
"""
存當天的雲端 1 分K(2026-10-20 使用者:「好 那只能針對用雲 K」)

盤中判別式只能用雲端快照 K(Worker 每分鐘向證交所抓的,沒有分鐘內高低、偶爾併根),
Yahoo 的精確 K 盤中慢 20 分鐘拿不到。回測若用 Yahoo K,算出來的就不是盤中那套系統的表現
(10/20 同一天同一套規則:判二 雲端 K −5,423 / Yahoo K +13,600)。
所以每天收盤後把雲端 K 存一份到 kline_cloud/,回測用 KSRC=cloud 讀它,和盤中看同一份 K。

  kline_cloud/<代號>/<YYYY-Www>.csv   欄位同 kline/:date,time,open,high,low,close,volume(股)
  kline_cloud/pools/<YYYY-MM-DD>.json  當天交易的名單 + 昨收(模擬器的 POOL 用)

  · 同一個時間標籤出現兩次(開盤撮合 + 09:01 快照都標 09:00)併成一根
  · 沒成交的分鐘不補平 K(和 Worker 一樣);模擬器讀的時候照 App 的 fillFlat 補
  · 已經存過的那天再跑一次 = 覆寫(收盤後 KV 不會再變,覆寫結果一樣)
  · 用法:python save_cloud_bars.py [YYYY-MM-DD](不給 = 台灣今天)
"""
import json, os, sys, csv, datetime, glob, urllib.request

WORKER = "https://twse-proxy.redwinds542688.workers.dev"
ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "kline_cloud")

def tw_today():
    return (datetime.datetime.utcnow() + datetime.timedelta(hours=8)).strftime("%Y-%m-%d")

def week_key(d):
    y, w, _ = datetime.date.fromisoformat(d).isocalendar()
    return f"{y}-W{w:02d}"

def prev_close_from_kline(code, d):
    """kline/(Yahoo)裡這檔在 d 之前最後一根的收盤"""
    best = None
    for f in sorted(glob.glob(os.path.join(ROOT, "kline", code, "*.csv"))):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["date"] < d and (best is None or (r["date"], r["time"]) > best[0]):
                    best = ((r["date"], r["time"]), float(r["close"]))
    return best[1] if best else None

def prev_trade_day(d):
    """d 之前最近一個交易日(看加權 1 分 K 有資料的日子)"""
    best = None
    for f in glob.glob(os.path.join(ROOT, "kline_index", "TAIEX", "*.csv")):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["date"] < d and (best is None or r["date"] > best): best = r["date"]
    return best

def prev_close_from_bars(code, d, pd):
    """2026-12-05 使用者「所有回測該準備好的資料 都有了嗎」:程式聊天室查到 pool.json 沒有的股票昨收拿過期的 Yahoo K(例 12/04 6282 寫 29.6、官方 12/03 36.90)
       → 先用自己存的前一個交易日(pd)最後一根 ≤13:30 收盤(= 官方收盤);只認 pd 那天,沒有才照舊"""
    if not pd: return None
    last = None
    for sub in ("kline_yuanta", "kline_cloud"):
        for f in glob.glob(os.path.join(ROOT, sub, code, "*.csv")):
            with open(f, encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r["date"] == pd and "09:00" <= r["time"] <= "13:30" and r.get("close") and (last is None or r["time"] >= last[0]): last = (r["time"], float(r["close"]))
        if last: return last[1]
    return None

def save_yuanta(d):
    """2026-10-24 使用者「把元大資料作為使用第一首選」:桌機中繼程式推到 Worker 的元大 1 分 K(?ybars=日期)也存一份到 kline_yuanta/<代號>/<週>.csv,
    回測(sim_day.py KSRC 預設 yuanta)就有每天的元大 K。Worker 沒有元大 K(桌機沒開 / 還沒設推送金鑰)就不寫。一天只多 1 次 Worker 請求"""
    try:
        req = urllib.request.Request(f"{WORKER}/?ybars={d}&_={int(datetime.datetime.now().timestamp())}", headers={"User-Agent": "mysh-save-cloud"})
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.load(r)
    except Exception as e:
        print(f"{d} 讀元大 1 分K 失敗:{e}"); return
    bars = j.get("bars") or {}
    if not bars:
        print(f"{d} Worker 沒有元大 1 分K,不寫"); return
    out = os.path.join(ROOT, "kline_yuanta"); n = 0
    for code, rows in sorted(bars.items()):
        rows = [r for r in rows if "09:00" <= r[0] <= "13:30"]
        if not rows:
            continue
        folder = os.path.join(out, code); os.makedirs(folder, exist_ok=True)
        f = os.path.join(folder, f"{week_key(d)}.csv"); keep = []
        if os.path.exists(f):
            with open(f, encoding="utf-8") as fh:
                keep = [r for r in csv.DictReader(fh) if r["date"] != d]
        with open(f, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(["date", "time", "open", "high", "low", "close", "volume"])
            for r in keep:
                w.writerow([r["date"], r["time"], r["open"], r["high"], r["low"], r["close"], r["volume"]])
            for t, o, h, l, c, v in rows:
                w.writerow([d, t, o, h, l, c, int(v)])
        n += 1
    print(f"{d} 元大 1 分K 存了 {n} 檔")

def save_yref(d):
    """2026-11-12 22:06 使用者「那就改用元大參考價來算」:元大清盤參考價(除權息已扣,中繼推到 Worker ?yref)存成 kline_yuanta/_ref/<日期>.json,回測昨收第一優先用它"""
    try:
        req = urllib.request.Request(f"{WORKER}/?yref={d}&_={int(datetime.datetime.now().timestamp())}", headers={"User-Agent": "mysh-save-cloud"})
        ref = (json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8")) or {}).get("ref") or {}
    except Exception as e:
        print("參考價抓不到", e); return 0
    if not ref: print(f"{d} 沒有元大參考價"); return 0
    out = os.path.join(ROOT, "kline_yuanta", "_ref"); os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f"{d}.json"), "w", encoding="utf-8") as f: json.dump(dict(sorted(ref.items())), f, ensure_ascii=False)
    print(f"{d} 元大參考價 {len(ref)} 檔"); return len(ref)

def save_fbars(d):
    """2026-11-13 台指期近月 1 分 K(中繼收工推到 Worker ?fbars)存成 kline_futures/TXF/<週>.csv(只收資料,判別式不看)"""
    try:
        req = urllib.request.Request(f"{WORKER}/?fbars={d}&_={int(datetime.datetime.now().timestamp())}", headers={"User-Agent": "mysh-save-cloud"})
        j = json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8")) or {}
    except Exception as e:
        print("台指期 K 抓不到", e); return 0
    rows = j.get("bars") or []
    if not rows: print(f"{d} 沒有台指期 1 分K"); return 0
    folder = os.path.join(ROOT, "kline_futures", "TXF"); os.makedirs(folder, exist_ok=True)
    f = os.path.join(folder, f"{week_key(d)}.csv"); keep = []; mine = {}
    if os.path.exists(f):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["date"] != d: keep.append(r)
                else: mine[r["time"]] = [r["open"], r["high"], r["low"], r["close"], r["volume"]]
    # 2026-11-16 16:00 使用者「事後還是可以拿到完整的台指期分k」:檔案裡已經有的(期交所逐筆合成的完整一天,taiex-1m.yml)優先、不被雲端那份蓋掉;
    #   雲端(中繼推的,盤中重開可能只剩一部分)只補檔案裡沒有的分鐘(11/16 雲端只剩 12:33 起,原本整天被換成 73 根)
    add = 0
    for r in rows:
        if r[0] not in mine: mine[r[0]] = list(r[1:6]); add += 1
    with open(f, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["date", "time", "open", "high", "low", "close", "volume"])
        for r in keep: w.writerow([r["date"], r["time"], r["open"], r["high"], r["low"], r["close"], r["volume"]])
        for hm in sorted(mine): w.writerow([d, hm] + list(mine[hm]))
    print(f"{d} 台指期 {j.get('code', '')} 1 分K 雲端 {len(rows)} 根、補進 {add} 根,這天共 {len(mine)} 根"); return add

def save_iobars(d):
    """2026-11-28 使用者「回測要的資料趁早準備」:每檔每分鐘內外盤量(中繼推到 Worker ?iobars)存成 kline_inout/<代號>/<週>.csv
       欄位 date,time,v0,v1,v2,v3,ticks(v0~v3 = 元大逐筆 InOutFlag 0~3 的成交量合計,單位同逐筆 DealVol;ticks = 筆數)。已經存過的那天覆寫"""
    try:
        req = urllib.request.Request(f"{WORKER}/?iobars={d}&_={int(datetime.datetime.now().timestamp())}", headers={"User-Agent": "mysh-save-cloud"})
        j = json.loads(urllib.request.urlopen(req, timeout=120).read().decode("utf-8")) or {}
    except Exception as e:
        print(f"{d} 內外盤抓不到", e); return 0
    B = j.get("bars") or {}
    if not B: print(f"{d} 沒有內外盤資料"); return 0
    wk = week_key(d)
    for c, rows in B.items():
        folder = os.path.join(ROOT, "kline_inout", c); os.makedirs(folder, exist_ok=True); f = os.path.join(folder, f"{wk}.csv"); keep = []
        if os.path.exists(f):
            with open(f, encoding="utf-8") as fh: keep = [r for r in csv.DictReader(fh) if r["date"] != d]
        with open(f, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(["date", "time", "v0", "v1", "v2", "v3", "ticks"])
            for r in keep: w.writerow([r["date"], r["time"], r["v0"], r["v1"], r["v2"], r["v3"], r["ticks"]])
            for r in rows: w.writerow([d] + list(r))
    print(f"{d} 內外盤 {len(B)} 檔"); return len(B)

def iobars_backfill(d):
    """Worker 有、本機 kline_inout 還沒有的舊日子(中繼補推的 10/30 起逐筆)一起存"""
    try:
        req = urllib.request.Request(f"{WORKER}/?iobars=days&_={int(datetime.datetime.now().timestamp())}", headers={"User-Agent": "mysh-save-cloud"})
        days = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8")).get("days") or []
    except Exception as e:
        print("內外盤日子清單抓不到", e); return
    have = set()
    for f in glob.glob(os.path.join(ROOT, "kline_inout", "*", "*.csv"))[:400]:
        try:
            with open(f, encoding="utf-8") as fh: have |= {r["date"] for r in csv.DictReader(fh)}
        except Exception: pass
    for x in days:
        if x < d and x not in have: save_iobars(x)

def back_days(d):
    """2026-10-25 使用者「新進榜的股票 要回溯五天抓k」:桌機補抓的前幾天也推到 Worker 了,這裡把今天以前 8 天內 Worker 有的日子一起存(多 1 次請求 + 每天 1 次)"""
    try:
        req = urllib.request.Request(f"{WORKER}/?ybars=days&_={int(datetime.datetime.now().timestamp())}", headers={"User-Agent": "mysh-save-cloud"})
        with urllib.request.urlopen(req, timeout=30) as r:
            days = json.load(r).get("days") or []
    except Exception as e:
        print(f"讀元大日子清單失敗:{e}"); return []
    lo = (datetime.date.fromisoformat(d) - datetime.timedelta(days=8)).isoformat()
    return [x for x in days if lo <= x < d]

def main():
    d = sys.argv[1] if len(sys.argv) > 1 else tw_today()
    for b in back_days(d):
        save_yuanta(b)
    save_yuanta(d)
    save_yref(d)   # 2026-11-12 元大參考價(回測昨收)
    save_fbars(d)   # 2026-11-13 台指期 1 分 K(只收資料)
    try: save_iobars(d); iobars_backfill(d)   # 2026-11-28 每分鐘內外盤量
    except Exception as e: print("內外盤存檔失敗", e)
    url = f"{WORKER}/?bars={d}&_={int(datetime.datetime.now().timestamp())}"
    req = urllib.request.Request(url, headers={"User-Agent": "mysh-save-cloud"})
    with urllib.request.urlopen(req, timeout=60) as r:
        j = json.load(r)
    bars = j.get("bars") or {}
    if not bars:
        print(f"{d} 雲端沒有 1 分K(休市或 Worker 沒存),不寫")
        return
    # 名單 + 昨收:pool.json 若還是今天交易用的(date < d)→ 昨收 = close;已換成明天的(date == d)→ 昨收 = prev;都沒有就看 kline/
    pool = json.load(open(os.path.join(ROOT, "pool.json"), encoding="utf-8"))
    P = {s["code"]: s for s in (pool if isinstance(pool, list) else pool.get("pool", []))}
    # 同一天第二次以後跑(16:30 / 20:30 備援):pool.json 已換成明天的名單,今天的名字 / 昨收用第一次存的那份
    old = os.path.join(OUT, "pools", f"{d}.json")
    OLD = {s["code"]: s for s in json.load(open(old, encoding="utf-8"))["pool"]} if os.path.exists(old) else {}
    out_pool = []
    n = 0
    PD = prev_trade_day(d)
    for code, rows in sorted(bars.items()):
        merged = []
        for t, o, h, l, c, v in rows:
            if not ("09:00" <= t <= "13:30"):
                continue
            if merged and merged[-1][0] == t:
                m = merged[-1]; m[2] = max(m[2], h); m[3] = min(m[3], l); m[4] = c; m[5] += v
            else:
                merged.append([t, o, h, l, c, v])
        if not merged:
            continue
        s = P.get(code, {})
        prev = prev_close_from_bars(code, d, PD)
        if prev: pass
        elif code in OLD:
            prev = OLD[code]["prev"]; s = s or OLD[code]
        elif s:
            prev = s.get("close") if s.get("date", "") < d else s.get("prev")
        if not prev:
            prev = prev_close_from_kline(code, d)
        if not prev:
            print(f"  {code} 找不到昨收,略過")
            continue
        nm = s.get("name") or (OLD.get(code) or {}).get("name") or code
        out_pool.append({"code": code, "name": nm, "market": s.get("market", "") or (OLD.get(code) or {}).get("market", ""),
                         "close": float(prev), "prev": float(prev), "date": ""})
        folder = os.path.join(OUT, code); os.makedirs(folder, exist_ok=True)
        f = os.path.join(folder, f"{week_key(d)}.csv")
        keep = []
        if os.path.exists(f):
            with open(f, encoding="utf-8") as fh:
                keep = [r for r in csv.DictReader(fh) if r["date"] != d]
        with open(f, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(["date", "time", "open", "high", "low", "close", "volume"])
            for r in keep:
                w.writerow([r["date"], r["time"], r["open"], r["high"], r["low"], r["close"], r["volume"]])
            for t, o, h, l, c, v in merged:
                w.writerow([d, t, o, h, l, c, int(v)])
        n += 1
    os.makedirs(os.path.join(OUT, "pools"), exist_ok=True)
    json.dump({"date": d, "src": "save_cloud_bars.py", "pool": out_pool},
              open(os.path.join(OUT, "pools", f"{d}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"{d} 雲端 1 分K 存了 {n} 檔(快照 {j.get('n')} 個,最後 {j.get('last')})")

if __name__ == "__main__":
    main()
