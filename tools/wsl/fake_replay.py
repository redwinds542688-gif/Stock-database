"""2026-11-29 使用者「假盤跑一次 看目前上線所有判別式 是否正常」:電腦引擎假盤回放(不下單、不推雲端)+ 和回測總表對帳。
  引擎(tools/yuanta_bridge/engine.py)照真的盤中流程一分鐘一分鐘跑整天(engine.replay,dry);資料:
    名單 = 那天 08:45 以前最後一版 pool.json(git 歷史)、規則 = 本機 Stock-logic(ENGINE_SIM_SRC)、前幾週 K = 本機 Stock-database、
    當天 1 分 K = Worker ?ybars(公開)、台指期 = 本機 kline_futures/TXF、寬度 = 引擎自己用元大 K 算(ENGINE_BR_SRC=yuanta)
  對帳:引擎發的進場 vs alloc(Stock-logic 總表)那天的成交(代碼 + 訊號時間);alloc 有、引擎沒有 = 要查。引擎多的通常是額度(alloc 500 萬)用完
用法(WSL):python3 ~/bt/Stock-database/tools/wsl/fake_replay.py 2026-11-26 [2026-11-27 ...]   環境變數 FAKE_SL = Stock-logic 路徑(預設 ~/bt/stock-logic)"""
import os, sys, json, csv, glob, shutil, subprocess, tempfile, re, collections, datetime as dt
from pathlib import Path
SD = Path(__file__).resolve().parents[2]; SL = Path(os.environ.get("FAKE_SL", os.path.expanduser("~/bt/stock-logic")))


def pool_of(day, _again=True):
    j, h = _pool_of(day)
    if not j and _again and subprocess.run(["git", "-C", str(SD), "rev-parse", "--is-shallow-repository"], capture_output=True, text=True).stdout.strip() == "true":
        # 2026-11-29 電腦 11/26、11/23 找不到:電腦的 Stock-database 是淺層 clone(只有最近幾筆紀錄)→ 補抓完整紀錄再找
        subprocess.run(["git", "-C", str(SD), "fetch", "-q", "--unshallow", "origin"], capture_output=True, text=True)
        j, h = _pool_of(day)
    return j, h


def _pool_of(day):
    # 2026-11-29 名單 date 欄 = 資料日(收盤後算、給「下一個交易日」用)→ 那天盤中引擎用的是「當天 08:45 以前最後一版」
    #   (原本找 date == 那天的 → 拿到收盤後才算好的下一天名單,11/27 用錯名單:134 檔,欣銓 3264、昇陽半導體 8028 被篩掉 → 判一2 對不上)
    h = subprocess.run(["git", "-C", str(SD), "log", "-1", "--format=%h", f"--before={day}T08:45:00+08:00", "--", "pool.json"], capture_output=True, text=True).stdout.strip()
    if not h: return None, None
    try: return json.loads(subprocess.run(["git", "-C", str(SD), "show", f"{h}:pool.json"], capture_output=True, text=True).stdout), h
    except Exception: return None, None


def run_day(day, only=None):
    tmp = Path(tempfile.mkdtemp(prefix=f"fake_{day}_")); os.environ["ENGINE_DIR"] = str(tmp / "engine_data")
    sys.path.insert(0, str(SD / "tools" / "yuanta_bridge"))
    import engine as E
    E.HERE = tmp; E.CFG.pop("PUSH_KEY", None); E.CFG["ENGINE_SIM_SRC"] = str(SL)
    # 2026-11-29 監控設定(張數 / 檔數 …)用主導機的那組(和總表 mk_universe.py SETS 同一份):沒設 → 引擎用預設只監控 87 檔(11/27),總表 106 檔
    import ast
    _S = ast.literal_eval(re.search(r"SETS = (\{[^}]*\})", open(SL / "backtest" / "tools" / "mk_universe.py", encoding="utf-8").read()).group(1))
    E.CLOUD_SET.clear(); E.CLOUD_SET.update(_S)
    # 2026-11-30 張數 / 多空上限照主導機現在的設定(預設 分級縮 lot_mode 3、15 萬;FAKE_LOTMODE / FAKE_CAP 可改):通知張數、超額(> 150 元)和中繼一樣
    E.CLOUD_SET["lot_mode"] = os.environ.get("FAKE_LOTMODE", "3"); E.CFG["ENGINE_CAP"] = os.environ.get("FAKE_CAP", "150000")
    j, h = pool_of(day)
    if not j: print(day, "找不到那天的 pool.json"); return None
    (tmp / f"pool_{day}.json").write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
    # 2026-11-29 昨收(參考價):引擎會問 Worker ?codes 的證交所昨收 —— 回放時拿到的是「現在」的,不是那天的(11/26 定穎 132 → 143.5、邁達特 44.3 → 43.4 → 判八開高不做)。
    #   寫那天的 ref 檔(引擎當成元大參考價、就不問證交所),值用名單昨收 = 總表 alloc / bt29.pool_of 同一份
    E.DATA.mkdir(parents=True, exist_ok=True)
    (E.DATA / f"ref_{day}.json").write_text(json.dumps({str(s["code"]): (s.get("close") if s.get("date") and str(s.get("date")) < day else s.get("prev")) for s in j.get("pool", []) if (s.get("close") if s.get("date") and str(s.get("date")) < day else s.get("prev"))}), encoding="utf-8")
    def fetch_raw(path, dest, retry=2, repo=""):
        src = (tmp / f"pool_{day}.json") if path == "pool.json" else (SL / path if repo == "logic" else SD / path)
        if not src.exists(): return False
        dest.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, dest); return True
    E.fetch_raw = fetch_raw
    y, w, _ = dt.date.fromisoformat(day).isocalendar(); tx = tmp / "kline_futures" / "TXF"; tx.mkdir(parents=True, exist_ok=True)
    # 2026-11-29 當天 + 前面 25 天的台指期都寫(⑨ 量能看今天之前 10 個交易日的量;原本只寫當天 → 引擎從雲端只補到 7 天 → 11/27 ⑨ 10:40 觸發,總表 10:46)
    _by = collections.defaultdict(list)
    for _f in glob.glob(str(SD / "kline_futures" / "TXF" / "*-W*.csv")):
        for r in csv.DictReader(open(_f, encoding="utf-8")):
            if (dt.date.fromisoformat(day) - dt.timedelta(days=40)).isoformat() <= r["date"] <= day: _by[r["date"]].append(r)
    for _d, rows in _by.items():
        with open(tx / f"{_d}.csv", "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
    # 寬度 / 名單平均:用總表同一份(盤中雲端存檔;沒有才用 Stock-logic breadth_src 元大版)。
    #   假盤手上只有監控名單的 K,引擎自己算的寬度會不一樣(11/27 09:00 0.681 vs 0.773)→ 判一2 等看寬度的訊號時間會錯開,不是判別式的問題
    _B = json.load(open(SL / "backtest" / "tools" / "breadth_src" / "breadth_yuanta.json")).get(day) or {}
    _A = json.load(open(SL / "backtest" / "tools" / "breadth_src" / "mktavg_yuanta.json")).get(day) or {}
    # 2026-12-17 使用者「改」(假盤 12/16 七3 英業達 引擎 10:20 / 總表 10:42):總表 12/05 起用盤中寬度(bt29._br_live:worker_archive/breadth/<日>.json,
    #   盤中引擎算好推雲端、引擎 / 手機實際用的那份);假盤也改用同一份,沒存檔(或不到 200 分鐘)才用收盤後重算的元大版
    try:
        _wj = json.load(open(SD / "worker_archive" / "breadth" / f"{day}.json"))
        if len(_wj.get("br") or {}) >= 200: _B = _wj["br"]; _A = _wj.get("av") or _A
    except Exception: pass
    E.CFG["ENGINE_BR_SRC"] = "cloud"; E.breadth_fetch = lambda d: {"br": _B, "av": _A}
    # 2026-11-29 加權指數 1 分 K:總表用本機 kline_index/TAIEX(證交所官方);引擎盤中用 Worker ixbars(即時,每分鐘差幾十點)→ 判三2 相似度等看加權的結果會不同。
    #   假盤測的是判別式邏輯 → 改用總表同一份(今天 + 前一個交易日都寫進 engine_data/ix)
    _IX = {}
    for _f in sorted(glob.glob(str(SD / "kline_index" / "TAIEX" / "*.csv"))):
        for r in csv.DictReader(open(_f, encoding="utf-8")): _IX.setdefault(r["date"], {})[r["time"]] = float(r["close"])
    _ixd = tmp / "engine_data" / "ix"; _ixd.mkdir(parents=True, exist_ok=True)
    for _d in [x for x in sorted(_IX) if x <= day][-2:]:
        (_ixd / f"{_d}.csv").write_text("date,time,open,high,low,close,volume\n" + "".join(f"{_d},{k},{v},{v},{v},{v},0\n" for k, v in sorted(_IX[_d].items())), encoding="utf-8")
    _cls = [v for v in vars(E).values() if isinstance(v, type) and hasattr(v, "ix_map")][0]
    _cls.ix_map = lambda self: dict(_IX.get(self.day, {})); _cls.ix_live = lambda self, day=None: {}
    E.CFG.setdefault("WORKER_URL", "https://twse-proxy.redwinds542688.workers.dev")   # 公開讀(加權 / 寬度備援);不推
    bd = tmp / "bars_yuanta"; bd.mkdir(exist_ok=True); nb = 0   # 當天 1 分 K:本機 Stock-database kline_yuanta(雲端讀不到時引擎讀這份)
    with open(bd / f"{day}.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f); wr.writerow(["code", "date", "time", "open", "high", "low", "close", "volume"])
        for s in j.get("pool", []):
            c = str(s.get("code")); p_ = SD / "kline_yuanta" / c / f"{y}-W{w:02d}.csv"
            if not p_.exists(): continue
            for r in csv.DictReader(open(p_, encoding="utf-8")):
                if r["date"] == day: wr.writerow([c, day, r["time"], r["open"], r["high"], r["low"], r["close"], r["volume"]]); nb += 1
    E.CFG["BARS_DIR"] = str(bd)
    print(f"== 假盤 {day}:名單 {len(j.get('pool', []))} 檔(pool.json @ {h}),規則 Stock-logic {subprocess.run(['git', '-C', str(SL), 'log', '-1', '--format=%h'], capture_output=True, text=True).stdout.strip()}", flush=True)
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): E.replay(day, only, dry=True)
    out = buf.getvalue(); sent = [l for l in out.splitlines() if re.match(r"^\d\d:\d\d (long|short|exit|profit|loss)\b", l)]
    print("\n".join(l for l in out.splitlines() if l.startswith("共發")), flush=True)
    return sent


def alloc_of(day):
    sys.path.insert(0, str(SL / "backtest" / "tools")); cwd = os.getcwd(); os.chdir(SL / "backtest" / "tools")
    import alloc
    T = []
    for rs in alloc.RSL:
        if os.path.exists(f"table/{rs}.json"): T += [t for t in alloc.trades(rs) if t["day"] == day]
    A = alloc.alloc(alloc.capped(T)); os.chdir(cwd); return A


def main(days):
    for day in days:
        sent = run_day(day)
        if sent is None: continue
        ent = {}
        for l in sent:
            m = re.match(r"^(\d\d:\d\d) (long|short)\s+(.*?) \| (\d\d:\d\d) ", l)
            if m:
                c = re.search(r"\b(\d{4,6})\b", m.group(3)); jd = re.search(r"判[一二三四五六七八九十]", l)
                if c: ent[(c.group(1), m.group(4))] = (m.group(2), jd.group(0) if jd else "?", "超額" in l, l[:140])
        xs = {}   # 出場:(代碼, 進場訊號時間) → (出場時間, 出場價)
        for l in sent:
            m = re.match(r"^\d\d:\d\d (exit|profit|loss)\s+(.*?) \| (\d\d:\d\d) 做[多空] (\d\d:\d\d) 進 [\d.]+ → 現價 ([\d.]+)", l)
            if m:
                c = re.search(r"\b(\d{4,6})\b", m.group(2))
                if c: xs.setdefault((c.group(1), m.group(4)), (m.group(3), float(m.group(5))))
        A = alloc_of(day); miss = []
        for r in A:
            if (str(r["code"]), r["t"]) not in ent: miss.append(r)
        jc = collections.Counter(v[1] for v in ent.values())
        print(f"引擎進場 {len(ent)} 則(各判別式 {dict(jc)});總表 alloc 成交 {len(A)} 筆({dict(collections.Counter(r['rs'] for r in A))})")
        print(f"總表有、引擎沒發:{len(miss)} 筆" + ("" if not miss else ""))
        for r in miss: print(f"   !! {r['rs']} {r['code']} {r['name']} {r['t']} {'多' if r['side'] > 0 else '空'}")
        xd = []
        for r in A:
            k = (str(r["code"]), r["t"]); x = xs.get(k)
            if k in ent and (not x or x[0] != r["xt"] or abs(x[1] - float(r["x"])) > 1e-6): xd.append((r, x))
        print(f"出場時間 / 價錢和總表不同:{len(xd)} 筆(對得上的進場 {sum(1 for r in A if (str(r['code']), r['t']) in ent)} 筆)")
        for r, x in xd: print(f"   !! {r['rs']} {r['code']} {r['name']} 進 {r['t']}:總表 {r['xt']} {r['x']} / 引擎 {x[0] + ' ' + str(x[1]) if x else '沒出場'}")
        extra = [v for k, v in ent.items() if k not in {(str(r['code']), r['t']) for r in A}]
        print(f"引擎有、總表沒有(多為 500 萬額度 / 同檔已有部位 / 超額):{len(extra)} 則")
        for v in extra[:30]: print("   ", v[3])
        print(flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or ["2026-11-27"])
