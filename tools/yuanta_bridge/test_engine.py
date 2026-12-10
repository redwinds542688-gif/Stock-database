"""python3 test_engine.py:電腦引擎(engine.py)E5~E12 + 寬度自己算的測試(不連雲端、不跑真的模擬器)
2026-11-22 使用者「全部做」(E5~E12、寬度整份名單)"""
import os, sys, json, time, tempfile, threading
from pathlib import Path
from multiprocessing import Pool

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp())
os.environ["ENGINE_DIR"] = str(TMP / "data")
os.environ["BRIDGE_ENV"] = str(TMP / "none.env")   # 不讀真的 bridge.env
os.environ["LOG_DIR"] = str(TMP / "log")
import engine as E
E.CFG["ENGINE_ARCHIVE"] = ""   # 2026-12-10 判一~十封存:舊測試照未封存測,封存行為在 E13 測

E.DATA = TMP / "data"; E.DATA.mkdir(parents=True, exist_ok=True)
E.SIMD = TMP / "sim"; E.SIMD.mkdir(parents=True, exist_ok=True)
E.CFG.clear(); E.CFG.update({"LOG_DIR": str(TMP / "log"), "WORKER_URL": "http://127.0.0.1:9", "ENGINE_GROUP": "0"})
DAY = "2026-11-20"


def ok(cond, *msg):
    assert cond, msg


def mk(**kw):
    """不跑 __init__(不開工作行程、不讀私人庫):對帳 / 算工作清單要用到的欄位自己填"""
    e = object.__new__(E.Engine)
    e.day, e.dry = DAY, True
    e.pos = {}; e.emitted = set(); e.cloud_in = {}; e.cloud_out = set(); e.fclosed = set()
    e.j12 = set(); e.j63 = set(); e.j9 = set(); e.j8 = set(); e.j5 = set(); e.j4 = set()
    e._cq = []; e._cq_lock = threading.Lock(); e._cq_th = None
    e.closed = []; e.lat = []; e.rounds = []; e.drag = set(); e.no_bar_note = set()
    e.sent = []; e.px = {}; e.last_hm = {}; e.held_note = set(); e.last_done = {}
    e.state_f = None; e.cap = 250000; e.upto_hm = ""
    e.codes = ["2330", "2317"]; e.names = {"2330": "台積電", "2317": "鴻海"}; e.prev = {"2330": 100.0, "2317": 100.0}
    e.mkts = {}; e.canshort = {"2330": True, "2317": True}; e.no_new = set(); e.uni = {}
    e.rs_pri = None; e.tx_req = (); e.envs = {}; e._env_last = {}
    e.br_rs = set()
    e.__dict__.update(kw)
    return e


class FakePool:
    def map(self, fn, jobs, chunksize=1): return [(j[0], j[2], "", "") for j in jobs]
    def imap(self, fn, jobs, chunksize=1): return iter(self.map(fn, jobs))


# ── E5:工作行程規則檔換了 → 丟掉舊的 rs_env(sim_day.py 的快取本來就照修改時間 / 大小)──
RSF = E.SIMD / "rs_env.py"
RSF.write_text("VAL = 1\n", encoding="utf-8")


def _worker_val(_):
    E._simd_fresh(); sys.path.insert(0, str(E.SIMD))
    import rs_env
    return rs_env.VAL


if __name__ == "__main__":
    sys.path.insert(0, str(E.SIMD))
    import rs_env as _r0
    ok(_r0.VAL == 1)
    with Pool(1) as pool:   # Linux fork:工作行程一開始就帶著主程式已 import 的 rs_env
        ok(pool.map(_worker_val, [0]) == [1])
        time.sleep(0.01); RSF.write_text("VAL = 22\n", encoding="utf-8")   # 盤中重抓規則(fetch_rules 用 os.replace 換檔)
        ok(pool.map(_worker_val, [0]) == [22], "工作行程還在用舊的 rs_env")
    E._simd_fresh(); ok("rs_env" not in sys.modules)   # 主程式也一樣(reload_envs 沒有模組時會重新 import)
    ok(E._simd_fresh() is False)   # 沒變不再丟
    # sim_day.py 的快取(_sim_code / _ss_split)照修改時間 / 大小重做
    SD = E.SIMD / "sim_day.py"
    SD.write_text("import os\nX = 1\nif os.environ.get('MODE','one') == 'rf':\n    pass\nprint(X)\n", encoding="utf-8")
    c1 = E._sim_code(); k1 = E._ss_split()["key"]
    time.sleep(0.01); SD.write_text("import os\nX = 22\nif os.environ.get('MODE','one') == 'rf':\n    pass\nprint(X)\n", encoding="utf-8")
    ok(E._sim_code() is not c1 and E._ss_split()["key"] != k1)
    print("E5 工作行程重載 rs_env OK")

    # ── E6:有 KZONE 時最後進場時間 = 訊號最後時間 + 等待(不超過 ENTRYTO)──
    J1 = {"NOENTRYAFTER": "12:00", "ENTRYTO": "12:30", "ENTRYFROM": "09:30", "KZONE": "15"}
    J3 = {"NOENTRYAFTER": "12:30", "ENTRYTO": "12:30", "ENTRYFROM": "09:30"}
    J2 = {"NOENTRYAFTER": "12:30", "ENTRYTO": "12:30", "ENTRYFROM": "09:30", "KZONE": "15", "ENTRYDELAY": "2"}
    e = mk(envs={"一": J1, "三": J3, "二": J2}); e.pool = FakePool()
    def jobs_at(e, hm):
        e.upto_hm = hm; res, _, _ = e.compute(); return {(r[1], r[0]) for r in res}
    ok(("一", "2330") in jobs_at(e, "12:20"), "判一 12:00 + KZONE 15 → 12:15 還能進,12:20 要照算")   # 原本 12:11 就不算
    ok(("一", "2330") in jobs_at(e, "12:26") and ("一", "2330") not in jobs_at(e, "12:27"))
    ok(("三", "2330") in jobs_at(e, "12:41") and ("三", "2330") not in jobs_at(e, "12:42"))   # 沒有等待:和原本一樣 12:30 + 11
    ok(("二", "2330") in jobs_at(e, "12:43") and ("二", "2330") not in jobs_at(e, "12:44"))   # ENTRYDELAY 2:12:32 + 11
    e.pos[("一", "2317")] = {"side": -1, "t": "11:00", "px": 100.0, "lots": 1, "text": "空"}
    ok(("一", "2317") in jobs_at(e, "13:00") and ("一", "2330") not in jobs_at(e, "13:00"))   # 過了時段只算開著的
    print("E6 KZONE 延長最後進場時間 OK")

    # ── E7:規則重載後判別式不見了 → 還開著的部位照舊參數算到平倉,不發新進場 ──
    e = mk(envs={"一": J1}, _env_last={"一": J1, "三": J3}); e.pool = FakePool()
    e.pos[("三", "2317")] = {"side": -1, "t": "10:00", "px": 100.0, "lots": 1, "text": "空"}
    js = jobs_at(e, "11:00")
    ok(("三", "2317") in js and ("三", "2330") not in js and ("一", "2330") in js, js)
    del e.pos[("三", "2317")]
    ok(not any(r == "三" for r, _ in jobs_at(e, "11:01")))   # 部位平了就不再算
    out_new = "10:30 空 價 99.00 xx → 進場 99.00 ×2張\n"
    n0 = len(e.sent); e.apply_one(("2330", "三", out_new, ""), "10:32", "10:22", True, True, {})
    ok(len(e.sent) == n0 and ("三", "2330", "10:30") in e.emitted, e.sent)
    print("E7 被拿掉的判別式照算到平倉 OK")

    # ── E8:「訊號消失」要這檔最後一根收完的 K 到 upto-1(形成中那根不算)──
    e = mk(envs={"三": J3})
    e.pos[("三", "2330")] = {"side": -1, "t": "10:00", "px": 100.0, "lots": 1, "text": "空"}
    e.last_hm = {"2330": "10:30"}; e.last_done = {"2330": "10:20", "2317": "10:29"}   # 2330 的 Worker K 卡在 10:20,形成中那根把 last_hm 推到 10:30
    e.apply_one(("2330", "三", "", ""), "10:30", "10:20", True, True, {})
    ok(("三", "2330") in e.pos and not e.sent, "K 卡住不能判定訊號消失")
    e.last_done["2330"] = "10:29"
    e.apply_one(("2330", "三", "", ""), "10:30", "10:20", True, True, {})
    ok(("三", "2330") not in e.pos and e.sent and "訊號重算消失" in e.sent[-1]["title"], e.sent)
    print("E8 訊號消失看收完的 K OK")

    # ── E9:推完馬上存狀態;開工讀本機通知檔(進場 → 接回不重發、平倉 → 部位結束)──
    e = mk(envs={"三": J3}, state_f=E.DATA / f"engine_state_{DAY}.json")
    e.apply_one(("2330", "三", out_new, ""), "10:32", "10:22", True, True, {})
    st = json.loads(e.state_f.read_text(encoding="utf-8"))
    ok(["三", "2330", "10:30"] in st["emitted"] and "三|2330" in st["pos"], st)   # 這輪還沒結束就已經存了
    lf = E.DATA / f"live_{DAY}.jsonl"
    items = [{"d": DAY, "t": "10:32", "title": "台積電 2330 做空進場 99.00", "body": "10:30 空 · 停利 96.00 停損 101.00 · 2張 · 判三", "kind": "short", "key": "k1"},
             {"d": DAY, "t": "11:05", "title": "鴻海 2317 出場 +1.0%:超時", "body": "11:05 做空 10:00 進 100.00 → 現價 99.00 · 1張 · 判三", "kind": "exit", "key": "k2", "pos": "判三|2317|10:00"},
             {"d": DAY, "t": "10:40", "title": "鴻海 2317 做空進場 50.00", "body": "10:39 空 · 停利 48.00 停損 51.00 · 4張 · 判五", "kind": "short", "key": "k3"}]
    lf.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items), encoding="utf-8")
    e = mk(envs={"三": J3})
    e.pos[("三", "2317")] = {"side": -1, "t": "10:00", "px": 100.0, "lots": 1, "text": "空"}   # 當機前推了平倉、還沒存檔
    e.load_local_sent()
    ok(("三", "2330", "10:30") in e.cloud_in and ("三", "2317", "10:00") in e.cloud_out and "2317" in e.j5, (e.cloud_in, e.cloud_out))
    e.apply_one(("2330", "三", out_new, ""), "10:33", "10:23", True, True, {})
    ok(not e.sent and e.pos.get(("三", "2330"), {}).get("px") == 99.0, "本機已發的進場要接回、不重發")
    e.apply_one(("2317", "三", "", ""), "11:06", "10:56", True, True, {})
    ok(("三", "2317") not in e.pos and not e.sent, "本機已發的平倉不重推")
    lf.unlink()
    print("E9 推完即存 / 開工讀本機通知檔 OK")

    # ── E10 + E12:本機通知檔兩條執行緒一起寫不交錯;進場結果背景一起等、照順序推雲端 ──
    E.CFG["ENGINE_ARCHIVE"] = ""
    E.CFG["ENGINE_VERDICT_WAIT"] = "1"
    e = mk(envs={"三": J3}); e.dry = False
    sent_cloud = []; e._cloud_send = lambda it, kk: (sent_cloud.append((time.time(), it["title"], kk)), True)[1]
    vf = E.DATA / f"verdict_{DAY}.jsonl"
    big = "x" * 3000
    def spam(tag):
        for i in range(150): e.push({"d": DAY, "t": "10:00", "title": f"{tag}{i}", "body": big, "kind": "lv2", "key": f"{tag}{i}"})
    ths = [threading.Thread(target=spam, args=(t,)) for t in ("A", "B")]
    for t in ths: t.start()
    for t in ths: t.join()
    rows = [json.loads(x) for x in lf.read_text(encoding="utf-8").splitlines()]
    ok(len(rows) == 300 and all(r["body"] == big for r in rows))
    sent_cloud.clear(); t0 = time.time()
    for i in range(3): e.push({"d": DAY, "t": "10:31", "title": f"股{i} 233{i} 做空進場 99.00", "body": "10:30 空 · 停利 96.00 停損 101.00 · 2張 · 判三", "kind": "short", "key": f"v{i}"})
    t_main = time.time() - t0
    k1 = "10:31:v1"
    vf.write_text(json.dumps({"_k": k1, "ok": False, "why": "額度滿"}, ensure_ascii=False) + "\n", encoding="utf-8")
    e.vq_join(10); t_all = time.time() - t0
    ok(t_main < 0.5, f"主程式不能被等待卡住 {t_main:.2f}s")
    ok([x[1] for x in sent_cloud] == ["股0 2330 做空進場 99.00", "股1 2331 做空未進場 99.00", "股2 2332 做空進場 99.00"], sent_cloud)
    ok(t_all < 2.0, f"三則一起等,總共約 1 秒(原本一則一則等 3 秒):{t_all:.2f}s")
    E.CFG["ENGINE_VERDICT_ASYNC"] = "0"; sent_cloud.clear(); t0 = time.time()
    e.push({"d": DAY, "t": "10:32", "title": "股9 2339 做空進場 99.00", "body": "10:31 空 · 判三", "kind": "short", "key": "v9"})
    ok(time.time() - t0 >= 0.9 and len(sent_cloud) == 1)   # 關掉 → 照舊在主程式等
    E.CFG.pop("ENGINE_VERDICT_ASYNC"); E.CFG.pop("ENGINE_VERDICT_WAIT")
    print("E10 本機通知檔加鎖 / E12 進場結果背景一起等 OK")

    # ── E13:2026-12-10 21:42 判一~判十封存 → 進場推「未進場:封存」(不等中繼)、之後平倉也標未進場;不在名單的照舊 ──
    E.CFG["ENGINE_ARCHIVE"] = "一,二,三,四,五,六,七,八,九,十"
    e = mk(envs={"三": J3}); e.dry = False
    sc = []; e._cloud_send = lambda it, kk: (sc.append(it), True)[1]
    e.push({"d": DAY, "t": "11:01", "title": "股A 2401 做空進場 50.00", "body": "11:00 空 · 停利 48.00 停損 51.00 · 3張 · 判三", "kind": "short", "key": "a1"})
    ok(len(sc) == 1 and sc[0]["title"] == "股A 2401 做空未進場 50.00" and sc[0]["body"].endswith("· 未進場:封存 · 判三"), sc)
    ok(("判三", "2401", "11:00") in getattr(e, "noent", set()), getattr(e, "noent", None))
    ok(not e.archived({"body": "11:00 空 · v1"}) and not e.archived({"body": "11:00 空 · 扎空"}))
    E.CFG["ENGINE_ARCHIVE"] = "七"; ok(not e.archived({"body": "11:00 空 · 判三"}) and e.archived({"body": "11:00 空 · 判七"}))
    E.CFG["ENGINE_ARCHIVE"] = ""
    print("E13 判一~判十封存(未進場:封存、不響)OK")

    # ── E11:每分鐘增量 K 短逾時、整天重抓長一點 ──
    seen = []
    _http0 = E.http
    E.http = lambda url, data=None, key=False, timeout=20: (seen.append((url, timeout)), {"bars": {}, "last": "10:00"})[1]
    try:
        E.today_bars(DAY, since="09:57"); E.today_bars(DAY)
        E._TB.update(d="", rows={}, last="", full_at=0.0); E.today_bars_fast(DAY)
        E.today_bars_fast(DAY)
    finally: E.http = _http0
    ok([t for _, t in seen] == [7, 40, 20, 7], seen)
    print("E11 K 逾時 OK")

    # ── 寬度 / 名單平均電腦自己算:整份名單(和雲端同一批股票)──
    E._TB.update(d=DAY, rows={"1111": {"09:00": ["09:00", 0, 0, 0, 11.0, 1]}, "2222": {"09:00": ["09:00", 0, 0, 0, 9.0, 1]},
                              "3333": {"09:00": ["09:00", 0, 0, 0, 11.0, 1]}, "9999": {"09:00": ["09:00", 0, 0, 0, 1.0, 1]}}, last="09:00")
    pj = {"date": "2026-11-19", "pool": [{"code": "1111", "close": 10.0}, {"code": "2222", "close": 10.0}, {"code": "3333", "close": 10.0, "date": DAY, "prev": 12.0}]}
    E._BR_POOL = E.br_pool_prev(pj, DAY); E._BR_PREV = {"1111": 10.0, "9999": 2.0}   # 9999 = 名單外(監控)股票:雲端不算
    ok(E._BR_POOL == {"1111": 10.0, "2222": 10.0, "3333": 12.0})
    ok(E.br_local(DAY) == {"09:00": round(1 / 3, 3)} and E.av_local(DAY) == {"09:00": round((10 - 10 + (11 / 12 - 1) * 100) / 3, 3)}, E.br_local(DAY))
    E.CFG["ENGINE_BR_POOL"] = "0"
    ok(E.br_local(DAY) == {"09:00": 0.5})   # 照舊:只用監控股
    E.CFG.pop("ENGINE_BR_POOL"); E._BR_POOL = {}
    ok(E.br_local(DAY) == {"09:00": 0.5})   # 名單讀不到 → 照舊
    print("寬度自己算整份名單 OK")

# 2026-11-22 計算迴圈股票順序固定照名單張數大到小(同張數照代碼),在手 / 今天通知過不排前面,名單外手動成交排最後
def _st(c, lots, close=100): return {"code": c, "name": c, "market": "twse", "close": close, "prev": close, "amp": 9, "lots": lots, "daytrade": 1, "short_first": 1, "date": DAY}
_pool = [_st("2330", 5000), _st("2303", 9000), _st("2317", 5000), _st("1301", 100), _st("3008", 7000)]
_sv = (E.pool_rules, E.stock_ok, E.extra_codes)
try:
    E.pool_rules = lambda j, cap: {"lo": 0, "hi": 1e9, "amp": 0, "size": 99, "cnt": 99, "tick": 0, "excl": [], "lots": 0, "bars": 0, "days": 1}
    E.stock_ok = lambda s, j, R: ""
    E.extra_codes = lambda d: [{"code": "6789", "name": "x", "close": 50, "prev": 50, "extra": 1}]
    u = E.build_universe({"pool": _pool}, DAY, 250000, held={"1301", "2317"}, noted={"3008"})
    ok(u["codes"] == ["2303", "3008", "2317", "2330", "1301", "6789"], u["codes"])
    u2 = E.build_universe({"pool": _pool}, DAY, 250000)
    ok(u2["codes"] == ["2303", "3008", "2317", "2330", "1301", "6789"], u2["codes"])
finally:
    E.pool_rules, E.stock_ok, E.extra_codes = _sv
print("計算順序照張數 OK")
print("test_engine 全部 OK")
# 2026-11-25 七3(判七第三套「大跌日順勢空」):解析進場行、內文「空 大跌」、自訂出場、雲端對回 七3
_ev73 = E.parse_events("  10:09 判七3(大跌日) 加權 -2.80%、股 -3.00%、離今高 −4.00% → 進場空 97.00 ×2張\n  10:30 停利 出 93.10", "七3")
assert _ev73[0][1] == "entry" and _ev73[0][2]["text"] == "空 大跌" and _ev73[0][2]["px"] == 97.0 and "大跌日" in _ev73[0][2]["note"], _ev73
assert "七3" in E.RS_ALL and E.JUDGE["七3"] == "判七" and "七3" in E.CUSTOM_EXIT_RS and E.RS_OF["判七"] == "七"
assert not E.parse_events("  10:09 判七2(極端日) 加權 +5.4% → 進場空 18.80 ×13張", "七3")[0][2]["text"].endswith("大跌")
print("七3 解析 OK")
# 2026-11-25 六4(判六第四套「恐慌反轉翻紅做多」)
_ev64 = E.parse_events("  09:34 判六4(恐慌翻紅) 加權今低 -8.99%、反彈 1.74%、股今低 -10.00%、現 +1.48% → 進場多 23.95 ×10張\n  13:20 13:20 強制平倉 出 25.95", "六4")
assert _ev64[0][1] == "entry" and _ev64[0][2]["side"] == 1 and _ev64[0][2]["text"] == "多 恐慌翻紅" and _ev64[0][2]["px"] == 23.95, _ev64
assert "六4" in E.RS_ALL and E.JUDGE["六4"] == "判六" and "六4" in E.CUSTOM_EXIT_RS and E.RS_OF["判六"] == "六"
print("六4 解析 OK")
# 2026-11-28 #36 六5(判六第五套「強勢股回檔做多」,模擬器 MODE=pullv)
_ev65 = E.parse_events("  10:31 強回 漲 +2.85%、回 VWAP 88.12 後站回、量能夠 → 進場多 88.50 ×2張,停損 87.17 停利 91.16\n  11:02 停利 3% 出 91.16", "六5")
assert _ev65[0][1] == "entry" and _ev65[0][2]["text"] == "多 強回" and _ev65[0][2]["px"] == 88.5 and _ev65[0][2]["lots"] == 2 and _ev65[0][2]["sl"] == 87.17 and _ev65[0][2]["tp"] == 91.16, _ev65
assert _ev65[1][1] == "exit" and _ev65[1][2]["px"] == 91.16 and _ev65[1][2]["custom"], _ev65
assert "六5" in E.RS_ALL and E.JUDGE["六5"] == "判六" and "六5" in E.CUSTOM_EXIT_RS and E.RS_OF["判六"] == "六"
print("六5 解析 OK")
# 2026-11-29 #45 六6(判六第六套「強勢股做多・補空檔」,模擬器 MODE=rsx)
_ev66 = E.parse_events("  10:31 強勢多 個股 +4.20% 加權 +1.10% 強度 3.10 → 進場多 88.50 ×2張,停損 87.17 停利 92.93\n  11:02 停利 5% 出 92.93", "六6")
assert _ev66[0][1] == "entry" and _ev66[0][2]["text"] == "多 強勢" and _ev66[0][2]["px"] == 88.5 and _ev66[0][2]["lots"] == 2 and _ev66[0][2]["sl"] == 87.17 and _ev66[0][2]["tp"] == 92.93, _ev66
assert _ev66[1][1] == "exit" and _ev66[1][2]["custom"], _ev66
assert "六6" in E.RS_ALL and E.JUDGE["六6"] == "判六" and "六6" in E.CUSTOM_EXIT_RS and E.RS_OF["判六"] == "六"
print("六6 解析 OK")


# ── 2026-11-26 缺資料改擋:缺資料 → 不發新進場(不記 emitted,資料回來 10 分鐘內照判),原因記 blocked_<日期>.jsonl「缺資料:X」──
_J3m = {"NOENTRYAFTER": "12:30", "ENTRYTO": "12:30", "ENTRYFROM": "09:30"}
_out = "10:30 空 價 99.00 xx → 進場 99.00 ×2張\n"
def _blk_miss():
    f = E.DATA / f"blocked_{DAY}.jsonl"
    return [json.loads(x).get("miss") for x in f.read_text(encoding="utf-8").splitlines() if x.strip()] if f.exists() else []
# 2026-11-26 缺資料改擋:沒有昨收 → 不發(原本照發、通知停損不收 ±6.5%)
e = mk(envs={"三": dict(_J3m)}, prev={"2330": 0, "2317": 100.0})
e.apply_one(("2330", "三", _out, ""), "10:32", "10:22", True, True, {})
ok(not e.sent and ("三", "2330", "10:30") not in e.emitted and "缺資料:昨收" in _blk_miss(), (e.sent, _blk_miss()))
e.prev["2330"] = 100.0; e.apply_one(("2330", "三", _out, ""), "10:32", "10:22", True, True, {})
ok(len(e.sent) == 1 and ("三", "2330", "10:30") in e.emitted, "昨收回來照發")
print("缺資料改擋:引擎沒昨收不發 OK")
# 2026-11-26 缺資料改擋:⑧ 強弱前一天收盤 / 今天台指期加權缺 → 不發(私人庫 rs_env.txrel 資料不全會「先不看」放行)
def _txrel_rsenv(sd, tm, txf, ix, tp, ip, th):   # 和私人庫 rs_env.txrel 一樣:資料不全 → (True, 先不看)
    if not txf or not ix or not tp or not ip: return True, "⑧ 強弱資料不全,先不看"
    return True, "⑧ 台指期比加權 +0.00%"
_TXF = {f"10:{m:02d}": 17000.0 - m for m in range(0, 31)}; _IX = {f"10:{m:02d}": 22000.0 - m for m in range(0, 31)}
def _mk_tx(env, txf=_TXF, ix=_IX, tp=17100.0, ip=22100.0):
    e_ = mk(envs={"三": dict(_J3m, **env)})
    e_.txsync_fn = lambda sd, tm, st, txf_, n, r, *a, **k: (True, "⑧ ok"); e_.txrel_fn = _txrel_rsenv; e_.txcover_fn = None
    e_.txbounce_fn = lambda sd, tm, m, th: (True, ""); e_.txdrop_fn = lambda sd, tm, m, th: (True, "")
    e_._txf_c = (time.time() + 999, DAY, dict(txf)); e_._txfl_c = (time.time() + 999, DAY, dict(txf)); e_._ix_c = (time.time() + 999, DAY, dict(ix))
    e_._txrel_p = (DAY, tp, ip, time.time(), True)
    return e_
e = _mk_tx({"TXSYNC": "60", "TXREL": "0.7"}, tp=None)
e.apply_one(("2330", "三", _out, ""), "10:32", "10:22", True, True, {})
ok(not e.sent and ("三", "2330", "10:30") not in e.emitted and any(str(x).startswith("缺資料:⑧ 強弱(前一天台指期收盤") for x in _blk_miss()), _blk_miss())
e._txrel_p = (DAY, 17100.0, 22100.0, time.time(), True); e.apply_one(("2330", "三", _out, ""), "10:32", "10:22", True, True, {})
ok(len(e.sent) == 1, "前一天收盤補到照發")
e = _mk_tx({"TXSYNC": "60", "TXREL": "0.7"}, ix={k: v for k, v in _IX.items() if k <= "10:20"})   # 加權停在 10:20(斷了 10 分鐘)
ok(not e.tx_ok("三", "2330", "10:30", -1) and "加權" in e._tx_miss, e._tx_miss)
e = _mk_tx({"TXSYNC": "60", "TXREL": "0.7"}); e.txrel_fn = None
ok(not e.tx_ok("三", "2330", "10:30", -1), "⑧ 強弱程式沒載入 → 不發(原本放行)")
# 急彈 / 急殺:判斷程式沒載入、或台指期 / 加權到訊號那根都斷了 → 不發(原本放行 / rs_env 沒資料「不看」)
e = _mk_tx({"TXBOUNCE": "0.8"}); e.txbounce_fn = None
ok(not e.tx_ok("三", "2330", "10:30", -1), "沒有 TXSYNC 的急彈程式沒載入 → 不發")
e = _mk_tx({"TXDROP": "0.8"}, txf={k: v for k, v in _TXF.items() if k <= "10:10"}, ix={})
ok(not e.tx_ok("三", "2330", "10:30", 1) and e._tx_miss.startswith("缺資料:⑧ 急殺"), e._tx_miss)
e = _mk_tx({"TXDROP": "0.8"}, txf={k: v for k, v in _TXF.items() if k <= "10:10"})
ok(e.tx_ok("三", "2330", "10:30", 1), "台指期斷了但加權有 → 用加權照判")
e = _mk_tx({"TXSYNC": "60", "TXBOUNCE": "0.8"}, txf={k: v for k, v in _TXF.items() if k <= "10:10"}, ix={k: v for k, v in _IX.items() if k <= "10:10"})
ok(not e.tx_ok("三", "2330", "10:30", -1) and ("急彈" in e._tx_miss or "都斷了" in e._tx_miss), e._tx_miss)   # 2026-11-26 情境回放 1:兩份都斷 → ⑧ 方向那步就先當缺資料
e = _mk_tx({"TXSYNC": "60", "TXFROMLO": "2.5"}, txf={k: v for k, v in _TXF.items() if k <= "10:10"}); e.txfromlo_fn = lambda sd, tm, m, th, lo=None: (True, "")
ok(not e.tx_ok("三", "2330", "10:30", -1) and "空單離今低" in e._tx_miss, e._tx_miss)   # 有 TXSYNC 的只看台指期(模擬器同一套)
ok(e.tx_fresh({"10:28": 1.0}, "10:30") and not e.tx_fresh({"10:26": 1.0}, "10:30") and not e.tx_fresh({}, "10:30") and not e.tx_fresh({"10:31": 1.0}, "10:30"))
print("缺資料改擋:引擎 ⑧ 缺台指期 / 加權 / 前一天收盤 / 判斷程式 → 不發 OK")
# 2026-11-26 情境回放:G3(11/23 台指期 + 加權 10:20~10:40 都斷)10:29 原本台指期缺一段改用加權沒看新不新 → 用 10:19 的舊加權判 ⑧「不合」記 emitted,資料回來也不再判
_TXg = {k: v for k, v in _TXF.items() if k <= "10:19"}; _IXg = {k: v for k, v in _IX.items() if k <= "10:19"}
e = _mk_tx({"TXSYNC": "60"}, txf=_TXg, ix=_IXg); e.txcover_fn = lambda m, tm, n: False
e.txsync_fn = lambda sd, tm, st, txf_, n, r, *a, **k: (False, "⑧ 台指期 60 分往上 → 不合")
e.apply_one(("2330", "三", _out, ""), "10:32", "10:22", True, True, {})
ok(not e.sent and ("三", "2330", "10:30") not in e.emitted and any("台指期 / 加權指數(到 10:30 都斷了)" in str(x) for x in _blk_miss()), (e.emitted, _blk_miss()))
e = _mk_tx({"TXSYNC": "60"}, txf=_TXg, ix=_IX); e.txcover_fn = None; _seen = []
e.txsync_fn = lambda sd, tm, st, txf_, n, r, *a, **k: (_seen.append((max(txf_), a)) or True, "⑧ ok")
ok(e.tx_ok("三", "2330", "10:30", -1) and _seen[-1][0] == "10:30" and _seen[-1][1][:1] == ("09:00",), _seen)   # 台指期斷了、加權新鮮 → 用加權照判
e = _mk_tx({"TXSYNC": "60"}, txf=_TXF, ix=_IXg); e.txcover_fn = lambda m, tm, n: False; _seen = []
e.txsync_fn = lambda sd, tm, st, txf_, n, r, *a, **k: (_seen.append((max(txf_), a)) or True, "⑧ ok")
ok(e.tx_ok("三", "2330", "10:30", -1) and _seen[-1] == ("10:30", ()), _seen)   # 台指期中間缺一段但到 10:30 新鮮、加權斷了 → 照舊用台指期
print("情境回放 1:⑧ 台指期 / 加權都不新鮮 → 缺資料不記 emitted OK")
# 2026-11-26 情境回放:心跳旗標 — 09:00~13:25 台指期 / 加權斷了要看得到(和 ⚠寬度 / ⚠規則缺一樣)
e = _mk_tx({}, txf=_TXg, ix=_IX); ok(e.tx_flags("10:30") == ["⚠台指期缺"], e.tx_flags("10:30"))
e = _mk_tx({}, txf=_TXg, ix=_IXg); ok(e.tx_flags("10:30") == ["⚠台指期缺", "⚠加權缺"] and e.tx_flags("10:21") == [] and e.tx_flags("13:30") == [], e.tx_flags("10:30"))
e = _mk_tx({}); ok(e.tx_flags("10:30") == [], "都新鮮 → 沒旗標")
print("情境回放 2:心跳 ⚠台指期缺 / ⚠加權缺 OK")
# 2026-11-26 缺資料改擋:規則抓不到最新的、本機那份不是今天抓的 → 全部判別式不發新進場(rs_block)
_R0 = dict(E.RULES)
for f_, _ in E.RULE_FILES: (E.SIMD / Path(f_).name).write_text("x", encoding="utf-8")
E.RULES.update(stale=False); ok(E.rules_miss(DAY) == "")
E.RULES.update(stale=True, why="抓不到"); ok(E.rules_miss("2099-01-01").startswith("缺資料:規則") and E.rules_miss("2000-01-01") == "", E.rules_miss("2099-01-01"))
E.RULES.clear(); E.RULES.update(_R0)
e = mk(envs={"三": dict(_J3m)}); e.apply_one(("2330", "三", _out, ""), "10:32", "10:22", True, True, {"三": "缺資料:規則(測試)"})
ok(not e.sent and ("三", "2330", "10:30") not in e.emitted and "缺資料:規則(測試)" in _blk_miss(), _blk_miss())
print("缺資料改擋:規則缺 → 不發 OK")

# 2026-11-29 停損加量能:無量續抱 → 不照第一行停損出場,出場看交易結果行
_sv = """  11:02 強回 漲 +6.92%、回 VWAP 64.63 後站回、量能夠 → 進場多 64.80 ×3張,停損 63.83 停利 67.39
  11:23 停損 1.5% 出 63.80
  11:23 停損 1.5% → 台指期近 15 分量不到前 10 天平均 1 倍,無量反彈先不停(硬停 4%)
做多 11:02 進 64.80 ×3張 → 13:20 出 64.80 [停損 1.5%(無量續抱)→ 13:20]  價差 +0  手續費 187  稅 291  淨 -478"""
_e = E.parse_events(_sv, "六5"); assert [(x[0], x[1]) for x in _e] == [("11:02", "entry"), ("13:20", "exit")], _e
assert E.exit_text(_e[1][2]["why"]) == "出"
_tr, _cur = E.sim_trades(_e, "11:30"); assert _cur == "11:02" and _tr["11:02"][1] is None, _tr   # 11:30 還抱著
_tr, _cur = E.sim_trades(_e, "13:21"); assert _tr["11:02"][1][0] == "13:20" and _cur is None
_sv2 = _sv.rsplit("\n", 1)[0] + "\n做多 11:02 進 64.80 ×3張 → 11:24 出 63.70 [停損 1.5%(無量續抱)→ 收盤]  價差 -3,300  手續費 187  稅 287  淨 -3,773"
_e2 = E.parse_events(_sv2, "六5"); assert [(x[0], x[1]) for x in _e2] == [("11:02", "entry")], _e2   # 資料最後一根還抱著 → 沒有出場
_e3 = E.parse_events(_sv.rsplit("\n", 1)[0] + "\n做多 11:02 進 64.80 ×3張 → 11:23 出 63.80 [停損 1.5%]  淨 -3,474", "六5"); assert [(x[0], x[1]) for x in _e3] == [("11:02", "entry")]   # 停損那根就是最後一根
_e4 = E.parse_events(_sv.rsplit("\n", 1)[0] + "\n做多 11:02 進 64.80 ×3張 → 11:41 出 62.10 [硬停 4%(無量續抱中)]  淨 -1", "六5"); assert _e4[1][0] == "11:41" and E.exit_text(_e4[1][2]["why"]) == "硬停"
_e5 = E.parse_events("  11:02 強回 漲 +6.92%、回 VWAP 64.63 後站回、量能夠 → 進場多 64.80 ×3張,停損 63.83 停利 67.39\n  11:23 停損 1.5% 出 63.80\n做多 11:02 進 64.80 ×3張 → 11:23 出 63.80 [停損 1.5%]  淨 -3,474", "六5"); assert [(x[0], x[1]) for x in _e5] == [("11:02", "entry"), ("11:23", "exit")]   # 量夠:照舊停損
print("停損加量能續抱 OK")

# 2026-11-30 鐵律 ⑤ 15 萬分級:通知張數照主導機張數按鈕
E.CLOUD_SET.clear(); E.CLOUD_SET["lot_mode"] = "3"
assert E.lots_mode(11.25, 150000) == (3, False) and E.lots_mode(60, 150000) == (2, False) and E.lots_mode(120, 150000) == (1, False) and E.lots_mode(160, 250000)[1] is False and E.lots_mode(160, 150000)[1] is True and E.lots_mode(210, 250000)[1] is False and E.lots_mode(251, 250000)[1] is True and E.lots_mode(90, 200000) == (2, False)
E.CLOUD_SET["lot_mode"] = "1"; assert E.lots_mode(11.25, 150000) == (13, False) and E.lots_mode(160, 150000)[1] is True
E.CLOUD_SET.clear(); assert E.lots_mode(11.25, 250000) == (22, False)
print("15 萬分級通知張數 OK")

# 2026-11-30 七2 浮平 / 創高平:模擬器出場行 → 平倉通知(標題「浮平 保本」「創高平」,中繼不會當成停利停損不理)
_ev72 = E.parse_events("  09:31 判七2(極端日) 加權 +3.10% → 進場空 11.25 ×3張\n  10:05 浮平 出 11.25", "七2")
assert [(x[0], x[1]) for x in _ev72] == [("09:31", "entry"), ("10:05", "exit")] and E.exit_text(_ev72[1][2]["why"]) == "浮平 保本"
_ev72b = E.parse_events("  09:31 判七2(極端日) 加權 +3.10% → 進場空 11.25 ×3張\n  10:12 創高平 出 11.30", "七2")
assert _ev72b[1][0] == "10:12" and E.exit_text(_ev72b[1][2]["why"]) == "創高平"
print("七2 浮平 / 創高平 出場通知 OK")

# 2026-11-30 虛擬寫死:500 萬 / 每筆 25 萬能買幾張 / 虧 3.5 萬停進(12/03 由 2.5 萬改)/ 虧 5 萬全平(不看主導機)
_ve = object.__new__(E.Engine); _ve.cap = 150000; _ve.prev = {"A": 50.0, "B": 50.0, "C": 50.0}; _ve.closed = []; _ve.pos = {}; _ve.px = {}; _ve.names = {}; _ve.upto_hm = "10:00"
E.CLOUD_SET.clear(); E.CLOUD_SET["lot_mode"] = "3"; E.CLOUD_SET["amt"] = "100萬"   # 主導機設定不影響虛擬
assert _ve.vfund_lots("A", -1, 50.0) == 5, _ve.vfund_lots("A", -1, 50.0)   # 25 萬 ÷ 50 元 = 5 張(不是分級縮 3 張)
assert _ve.vfund_lots("A", -1, 260.0) == 0   # 一張 > 25 萬不算
_ve.closed = [{"side": 1, "e": 600.0, "x": 600.0, "lots": 4}]   # 累計成交 480 萬 → 剩 20 萬 → 1 張(每張 49.9 + 55)
assert _ve.vfund_lots("B", -1, 50.0) == 1, _ve.vfund_lots("B", -1, 50.0)
_ve.pos = {("七2", "C"): {"side": -1, "t": "09:30", "px": 50.0, "lots": 3, "vlots": 3}}; _ve.px = {"C": 50.0}
assert _ve.vfund_lots("B", -1, 50.0) == 0   # 再開著 3 張 → 放不下
_ve.closed = [{"side": 1, "e": 100.0, "x": 91.0, "lots": 3}]; _ve.pos = {}   # 已虧 2.7 萬 → 還沒到停進(2026-12-03 改 3.5 萬)
assert _ve.vpnl() < -25000 and _ve.vfund_lots("A", -1, 50.0) == 5
_ve.closed = [{"side": 1, "e": 100.0, "x": 88.0, "lots": 3}]; _ve.pos = {}   # 已虧 3.6 萬 → 停止新進場(3.5 萬)
assert _ve.vpnl() < -35000 and _ve.vfund_lots("A", -1, 50.0) == 0
_ve.closed = [{"side": 1, "e": 100.0, "x": 88.0, "lots": 3}]; _ve._vstop_noted = False
_ve.pos = {("七2", "C"): {"side": -1, "t": "09:30", "px": 50.0, "lots": 5, "vlots": 5}}; _ve.px = {"C": 56.0}   # 帳面再虧 3 萬 → 合計 > 5 萬 → 全平
_ve.push_vdone = lambda fin=False: None
_ve.vkill_check(); assert _ve.vkilled and _ve.pos[("七2", "C")]["vlots"] == 0 and _ve.closed[-1]["why"] == "虛擬全平" and _ve.closed[-1]["x"] == 56.0
E.CLOUD_SET.clear()
print("虛擬寫死 500 萬 / 25 萬 / 3.5 萬停進 / 5 萬全平 OK")

# 2026-11-30 中環 2323:中繼記手動接管(real_ent man)→ 原判別式的平倉通知標「· 已強平 ·」(永久版 App 不顯示、中繼不理)
_me = object.__new__(E.Engine); _me.names = {}; _me.prev = {}; _me.day = "2026-11-30"; _me.closed = []; _me.dry = True; _me.sent_items = []
_me.real_ent = lambda: {"2323": [{"d": -1, "e": 11.26, "t": "09:31", "man": 1}]}
_me.push = lambda it: (_me.sent_items.append(it), True)[1]; _me.key_of = lambda c, t, r: "k"; _me.push_vdone = lambda fin=False: None
_pp = {"side": -1, "t": "09:31", "px": 11.25, "lots": 22, "vlots": 3}
_me.push_exit("七2", "2323", _pp, "10:24", 11.5, "停損 2%", "10:24")
assert "· 已強平 ·" in _me.sent_items[-1]["body"] + " ", _me.sent_items[-1]
_me.real_ent = lambda: {}; _pp2 = {"side": -1, "t": "09:31", "px": 11.25, "lots": 22, "vlots": 3}
_me.push_exit("七2", "2324", _pp2, "10:24", 11.5, "停損 2%", "10:24"); assert "已強平" not in _me.sent_items[-1]["body"]
print("手動接管 → 原判別式平倉通知只給看盤版 OK")
# 2026-12-02 資通 2471:判一 10:01 中繼沒進場(今天已虧到上限)→ 13:20 平倉通知標「· 未進場」(自己的 App 不跳、Worker 給看盤版時拿掉)
_me.noent_add({"title": "資通 2471 做空未進場 73.60", "body": "10:01 空 · 停利 69.10 停損 75.10 · 2張 · 急彈空 · 未進場:今天已虧到 30 · 判一"})
_me.push_exit("一2", "2471", {"side": -1, "t": "10:01", "px": 73.6, "lots": 2, "vlots": 2}, "13:20", 72.9, "13:20", "13:21")
assert _me.sent_items[-1]["body"].endswith("· 2張 · 未進場 · 判一"), _me.sent_items[-1]
_me.push_exit("一2", "2471", {"side": -1, "t": "09:30", "px": 72.6, "lots": 2, "vlots": 2}, "09:40", 75.3, "硬停", "09:40")
assert "未進場" not in _me.sent_items[-1]["body"], _me.sent_items[-1]
_ie = object.__new__(E.Engine); _ie.fclosed = set(); _ie.cloud_in = {}; _ie.cloud_out = {}; _ie.j4 = set(); _ie.j5 = set()
try: _ie._ingest([{"kind": "short", "title": "資通 2471 做空未進場 73.60", "body": "10:01 空 · 2張 · 未進場:今天已虧到 30 · 判一"}])
except Exception: pass
assert ("判一", "2471", "10:01") in getattr(_ie, "noent", set()), getattr(_ie, "noent", None)
_me.noent_add({"title": "聯茂 6213 做多未進場 437.00", "body": "10:37 多 強回 · 超額 · 未進場:超額 · 判六"})
_me.push_exit("六5", "6213", {"side": 1, "t": "10:37", "px": 437.0, "lots": 0, "vlots": 1, "over": 1}, "13:20", 446.5, "13:20", "13:20")
assert _me.sent_items[-1]["body"].endswith("· 超額 · 未進場 · 判六"), _me.sent_items[-1]
print("沒進場那筆的平倉通知標未進場(重開從雲端接回)OK")

# 2026-11-30 18:28 六4 創低平:模擬器「創低平 出」→ 平倉通知「創低平」
_ev64n = E.parse_events("  09:34 判六4(恐慌翻紅) 加權今低 -8.99%、反彈 1.74%、股今低 -10.00%、現 +1.48% → 進場多 23.95 ×10張\n  10:02 創低平 出 23.80", "六4")
assert _ev64n[1][0] == "10:02" and E.exit_text(_ev64n[1][2]["why"]) == "創低平"
print("六4 創低平 出場通知 OK")

# 2026-12-01 六7「強者恆強」:模擬器 MODE=mom 進場行 → 通知內文「多 強者」(中繼 sub 六7、手機帳本鍵 六7|代碼)
_ev67 = E.parse_events("  10:00 強者恆強 個股 +4.10% 加權 +1.20% 強度 2.90 量 1.80 倍 → 進場多 52.30 ×2張,停損 51.52 停利 54.92\n  13:20 13:20 強制平倉 出 53.10", "六7")
assert _ev67[0][1] == "entry" and _ev67[0][2]["text"] == "多 強者" and _ev67[0][2]["px"] == 52.3 and _ev67[0][2]["sl"] == 51.52 and _ev67[0][2]["tp"] == 54.92 and _ev67[1][0] == "13:20"
assert "六7" in E.RS_ALL and E.JUDGE["六7"] == "判六" and "六7" in E.CUSTOM_EXIT_RS and E.RS_OF["判六"] == "六"
print("六7 強者恆強 解析 OK")

# 2026-12-01 六7 不套 ⑧ 進場(rs_env J67 M8=0):引擎 tx_ok 直接放行
_t8 = object.__new__(E.Engine); _t8.envs = {"六7": {"MODE": "mom", "M8": "0", "TXSYNC": "60"}}
assert _t8.tx_ok("六7", "3691", "10:00", 1) is True
print("六7 M8=0 不套 ⑧ 進場 OK")

# 2026-12-01 ⑧ 強弱的台指期昨收:env 有 TXRELPT(13:30)→ 前一交易日 ≤ 13:30 最後一根;沒有 → 照舊 13:45
import tempfile as _tf12, pathlib as _pl12
_H12 = _pl12.Path(_tf12.mkdtemp()); (_H12 / "kline_futures" / "TXF").mkdir(parents=True)
(_H12 / "kline_futures" / "TXF" / "2026-11-30.csv").write_text("date,time,open,high,low,close,volume\n2026-11-30,13:29,1,1,1,41000,1\n2026-11-30,13:30,1,1,1,41085,1\n2026-11-30,13:44,1,1,1,41282,1\n", encoding="utf-8")
_HERE0 = E.HERE; E.HERE = _H12
_tr = object.__new__(E.Engine); _tr.day = "2026-12-01"; _tr.ix_live = lambda day=None: {"y": 41119.55}
_tr.envs = {"六6": {"TXRELPT": "13:30"}}; assert _tr.txrel_prev() == (41085.0, 41119.55), _tr.txrel_prev()
_tr2 = object.__new__(E.Engine); _tr2.day = "2026-12-01"; _tr2.ix_live = lambda day=None: {"y": 41119.55}; _tr2.envs = {"六6": {}}
assert _tr2.txrel_prev() == (41282.0, 41119.55)
E.HERE = _HERE0
print("⑧ 強弱 台指期昨收 TXRELPT 13:30 OK")

# 2026-12-07 使用者「所有的平倉 … 當條件觸發 到 真正執行時 都要再檢查條件是否全部成立」:回頭判到的 ⑨ 反轉平 → 用現在那根再算
import tempfile as _tf, pathlib as _pl, sys as _sys
_vd = _pl.Path(_tf.mkdtemp()); (_vd / "kline_futures" / "TXF").mkdir(parents=True); (_vd / "engine_data" / "ix").mkdir(parents=True)
_ser = {"09:00": 99.0, "09:30": 100.0, "10:00": 100.0, "10:10": 99.7, "10:20": 99.4, "10:30": 99.6, "10:40": 99.8, "10:50": 99.6, "11:00": 99.5}
def _wr(f, sc):
    with open(f, "w", encoding="utf-8") as h:
        h.write("date,time,open,high,low,close,volume\n")
        for t, v in _ser.items(): h.write(f"2026-12-07,{t},{v*sc},{v*sc},{v*sc},{v*sc},100\n")
_wr(_vd / "kline_futures" / "TXF" / "2026-12-07.csv", 230); _wr(_vd / "engine_data" / "ix" / "2026-12-07.csv", 400)
_H0 = E.HERE; E.HERE = _vd
_ve9 = object.__new__(E.Engine); _ve9.day = "2026-12-07"; _ve9.envs = {"二": {"VRV": "0.6:0.5"}}
_p9 = {"t": "10:00", "side": -1, "px": 100.0}
_r = _ve9.vrv_recheck("二", _p9, "10:41"); assert _r[0], _r          # 10:40 反彈 67% → 成立
_r = _ve9.vrv_recheck("二", _p9, "11:01"); assert not _r[0], _r      # 11:00 已跌回(反彈 17%)→ 不成立
_r = _ve9.vrv_recheck("二", _p9, "10:21"); assert not _r[0], _r      # 還在破低
import recheck as _rc; _vo0 = _rc.vol_ok; _rc.vol_ok = lambda f, d, tm, r, w=15: r <= 1.2
_ve9.envs["二"]["VRVVOL"] = "1.5:15"; _r = _ve9.vrv_recheck("二", _p9, "10:41"); assert not _r[0] and "1.5 倍" in _r[1], _r   # 量不夠 → 不成立
_ve9.envs["二"]["VRVVOL"] = "1.2:15"; _r = _ve9.vrv_recheck("二", _p9, "10:41"); assert _r[0], _r
_rc.vol_ok = _vo0
(_vd / "engine_data" / "ix" / "2026-12-07.csv").unlink(); _r = _ve9.vrv_recheck("二", _p9, "10:41"); assert not _r[0] and "缺" in _r[1], _r
E.HERE = _H0
print("⑨ 回頭判到 → 執行前再檢查 OK")
_le = object.__new__(E.Engine); _le.day = "2026-12-07"; _le.envs = {}; _le.px = {"A": 50.0}
_pl_ = {"t": "10:00", "side": -1, "px": 51.0, "tp": 49.5, "sl": 52.0}
assert _le.late_recheck("二", "A", _pl_, "13:20 強制平倉", 50.5, "13:25")[0]
assert not _le.late_recheck("二", "A", _pl_, "停利", 49.5, "11:00")[0]            # 現價 50 沒到停利 49.5
_le.px["A"] = 49.4; assert _le.late_recheck("二", "A", _pl_, "停利", 49.5, "11:00")[0]
_le.px["A"] = 51.5; assert not _le.late_recheck("二", "A", _pl_, "停損", 52.0, "11:00")[0]
_le.px["A"] = 50.0; assert not _le.late_recheck("二", "A", _pl_, "OBV 反轉", 50.6, "11:00")[0]   # 判別式自己的出場:現價比出場 50.6 有利 → 不平
_le.px["A"] = 50.8; assert _le.late_recheck("二", "A", _pl_, "OBV 反轉", 50.6, "11:00")[0]
print("回頭判到的平倉 各種再檢查 OK")

# 補齊即時數值:④ 總平 / ⑥ 移平 / 浮平 / 創高平 用 recheck 重算
_vd2 = _pl.Path(_tf.mkdtemp()); _D0 = E.DATA; E.DATA = _vd2; E.HERE = _vd2; (_vd2 / "engine_data" / "ix").mkdir(parents=True); (_vd2 / "kline_yuanta" / "B").mkdir(parents=True)
(_vd2 / "breadth.json").write_text('{"2026-12-07": {"10:00": 0.40, "10:30": 0.42, "11:00": 0.60}}', encoding="utf-8")
with open(_vd2 / "kline_yuanta" / "B" / f"{E.iso_week('2026-12-07')}.csv", "w", encoding="utf-8") as _h:
    _h.write("date,time,open,high,low,close,volume\n")
    for _t, _hi, _lo in (("10:00", 100, 99), ("10:05", 100, 96.0), ("10:10", 98, 97), ("10:20", 99.5, 98.5)): _h.write(f"2026-12-07,{_t},{_hi},{_hi},{_lo},{_lo},10\n")
_le2 = object.__new__(E.Engine); _le2.day = "2026-12-07"; _le2.envs = {"二": {"BRX": "1.5:0.15", "MTSL": "3"}, "七2": {"EXFP": "1:100", "EXNH": "0"}}; _le2.px = {"B": 101.6}
_pb = {"t": "10:00", "side": -1, "px": 100.0}
assert not _le2.late_recheck("二", "B", _pb, "總停損(④)", 101.6, "10:31")[0]   # 寬度只變 0.02
assert _le2.late_recheck("二", "B", _pb, "總停損(④)", 101.6, "11:01")[0]       # 寬度 +0.20
_le2.px["B"] = 98.0; assert not _le2.late_recheck("二", "B", _pb, "移動停損利", 99.0, "10:21")[0]   # 最低 96 → 98.88 才平;98 不平
_le2.px["B"] = 99.0; assert _le2.late_recheck("二", "B", _pb, "移動停損利", 99.0, "10:21")[0]
_le2.px["B"] = 98.0; assert not _le2.late_recheck("七2", "B", _pb, "浮平", 99.9, "10:21")[0]   # 浮贏 4% 後還沒回到進場價
_le2.px["B"] = 100.0; assert _le2.late_recheck("七2", "B", _pb, "浮平", 99.9, "10:21")[0]
(_vd2 / "engine_data" / "ix" / "2026-12-07.csv").write_text("date,time,open,high,low,close,volume\n2026-12-07,09:30,1,1,1,100,0\n2026-12-07,10:00,1,1,1,99,0\n2026-12-07,10:20,1,1,1,100.5,0\n2026-12-07,10:40,1,1,1,99.8,0\n", encoding="utf-8")
_pl2 = {"t": "10:00", "side": 1, "px": 100.0}
assert _le2.late_recheck("七2", "B", _pl2, "創高平", 100, "10:21")[0] and not _le2.late_recheck("七2", "B", _pl2, "創高平", 100, "10:41")[0]
E.DATA = _D0; E.HERE = _H0
print("補齊即時數值:總平 / 移平 / 浮平 / 創高平 再檢查 OK")

# 2026-12-07 使用者「進場前 有沒有再次確認 是否完全符合進場條件」→「解鎖 改」:回頭判到的進場送出前用現在的資料再檢查
_en = object.__new__(E.Engine); _en.day = "2026-12-07"; _en.envs = {"二": {}}; _en.px = {"A": 100.2}; _en._tx_miss = ""
_d_ = {"side": -1, "px": 100.0}
_en.tx_ok = lambda rs, c, tm, sd: True
_r = _en.entry_recheck("二", "A", _d_, "10:21"); assert _r[0], _r
_en.px["A"] = 99.4; _r = _en.entry_recheck("二", "A", _d_, "10:21"); assert not _r[0] and "0.60%" in _r[1], _r   # 價格跑掉 > 0.5%
_en.px["A"] = 100.1; _en.vrv_at = "10:15"; _en.vrv_noshort = True
_r = _en.entry_recheck("二", "A", _d_, "10:21"); assert not _r[0] and _r[1].startswith("⑨"), _r                 # 訊號 10:10、⑨ 10:15 → 現在 10:20 不做空
assert _en.entry_recheck("二", "A", {"side": 1, "px": 100.0}, "10:21")[0]                                          # 多單不受 ⑨ 鎖
_en.vrv_at = None
def _blk(rs, c, tm, sd): E.log(f"判二 {c} {tm} ⑧ 台指期近 15 分鐘從最低急彈 0.62%(> 0.5%),不做空 → 不發"); return False
_en.tx_ok = _blk; _r = _en.entry_recheck("二", "A", _d_, "10:21"); assert not _r[0] and "急彈" in _r[1] and "現在不成立" in _r[1], _r
def _ms(rs, c, tm, sd): return _en._miss(rs, c, tm, "缺資料:⑧ 急彈(台指期 / 加權指數)")
_en.tx_ok = _ms; _r = _en.entry_recheck("二", "A", _d_, "10:21"); assert not _r[0] and _r[1].startswith("缺資料"), _r
_seen = []; _en.tx_ok = lambda rs, c, tm, sd: (_seen.append(tm), True)[1]; _en.entry_recheck("二", "A", _d_, "10:21"); assert _seen == ["10:20"], _seen   # ⑧ 用現在這分鐘重算
_en.px = {}; _r = _en.entry_recheck("二", "A", _d_, "10:21"); assert not _r[0] and _r[1] == "缺資料:現價", _r
print("回頭判到的進場 送出前再檢查 OK")
# 2026-12-07 13:26 使用者「硬停 也要再平倉前再次驗證」:引擎回頭判到的硬停 / 超過 N% → 現價還在線外才平
_lh = object.__new__(E.Engine); _lh.day = "2026-12-07"; _lh.envs = {"二": {"SLVOL": "1:15:4"}}; _lh.prev = {"A": 100.0}; _lh.px = {"A": 103.0}
_ph = {"t": "10:00", "side": -1, "px": 100.0, "sl": 103.0}
_r = _lh.late_recheck("二", "A", _ph, "硬停 -4.0%", 104.0, "11:00"); assert not _r[0] and "104.00" in _r[1], _r
_lh.px["A"] = 104.1; assert _lh.late_recheck("二", "A", _ph, "硬停 -4.0%", 104.0, "11:00")[0]
_lh.px["A"] = 106.0; assert not _lh.late_recheck("二", "A", _ph, "超過 6.5%", 106.6, "11:00")[0]
_lh.px["A"] = 106.6; assert _lh.late_recheck("二", "A", _ph, "超過 6.5%", 106.6, "11:00")[0]
assert _lh.late_recheck("二", "A", _ph, "13:20 強制平倉", 104.0, "13:25")[0]
print("回頭判到的硬停 / 超過 N% 再檢查 OK")
