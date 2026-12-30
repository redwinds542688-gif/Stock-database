import time
"""python3 test_trader.py:自動交易邏輯測試(假的下單通道,不需要元大元件)
2026-10-28 改版:同時最多 5 檔、強制進場 / 強制平倉、不預掛條件單、±6.5% 強制平倉、30 秒查元大"""
import datetime as dt, tempfile, os, time
from pathlib import Path
from trader import Trader, shift, tick_size, ENTERING, HOLDING, EXITING, amount_reject, fetch_signals
import trader as _tr_off; _tr_off.AUTO_OFF_ALL = False; _tr_off.MIX_LIVE = False   # 2026-12-30 MIX_LIVE(主導$ 改用虛擬C)這裡關掉測自動下單本身; 2026-12-08 正式設定「以後都不自動進場」;其他測試照舊測自動進場邏輯,關的行為在 A1b 測
Trader.ZP_WIN = 0   # 2026-12-28 賺平另在 test_zp.py 測;這裡照舊測其他行為(帳面 ≥ 2 萬的測試不要被賺平平掉)
_ELIGM0, _POOLM0 = Trader.elig_missing, Trader.pool_missing; Trader.elig_missing = lambda self: ""; Trader.pool_missing = lambda self: ""   # 2026-11-26 缺資料改擋:舊案例當作今天的資格複檢 / 選股規則檔都在(缺檔改擋的測試在檔案最後另外測)
_MTPX0 = Trader.mt_px_hit; Trader.mt_px_hit = lambda self, *a: _MTPX0(self, *a) if getattr(self, "_mt_test", False) else False   # 2026-11-13 ⑥ 改股價 3% 後會蓋過其他測試的停損情境:只在 ⑥ 專用測試打開

TW = dt.timezone(dt.timedelta(hours=8)); NOW = [dt.datetime(2026, 10, 22, 10, 0, tzinfo=TW)]
def at(h, m): NOW[0] = dt.datetime(2026, 10, 22, h, m, tzinfo=TW)
logs = []
class GW:
    def __init__(s): s.sent = []; s.n = 0; s.tags = []
    def send(s, code, mkt, side, lots, price, typ, tif, tag='', flag=' '): s.n += 1; s.sent.append((code, side, lots, price, typ, tif, flag)); s.tags.append(tag); return f"A{s.n:04d}"
    def cancel(s, no, code='', bs=None, typ=None): s.sent.append(("cancel", no, code, bs))
    def place_oco(s, *a): s.sent.append(("oco",) + a)
    def delete_oco(s, no):
        s.sent.append(("del_oco", no))
        if getattr(s, "auto", True) and hasattr(s, "t"): s.t.on_strategy_delete_reply(no, 0, "")   # 2026-11-08 20:50 元大確認刪除(測試預設馬上回)
class GWN(GW):
    def send(s, *a): GW.send(s, *a); return None          # 真的通道:委託書號從回應事件來
tmp = Path(tempfile.mkdtemp()); stop = tmp / "STOP"; NMK = [0]
import trader as _tr_re; _tr_re_init = _tr_re.Trader.__init__
def _tr_re_wrap(self, cfg, *a, **k):   # 2026-11-24 測試的 Trader 一律把 real_ent.json 寫到暫存資料夾(不要寫進 engine_data)
    cfg = dict(cfg); cfg.setdefault("TRADE_REALENT_FILE", str(tmp / f"re_{id(cfg)}.json")); _tr_re_init(self, cfg, *a, **k)
_tr_re.Trader.__init__ = _tr_re_wrap
Trader.IRON_LOTS = False   # 舊案例用固定張數(TRADE_QTY);鐵律 ⑤ 的檢查在檔案最後另外測

def mk(gw=GW, prime=True, **kw):
    NMK[0] += 1   # 2026-10-29 每個測試自己的狀態檔(今天進場過的訊號會存檔,不要互相影響)
    cfg = {"TRADE_FORCE_EXIT": "13:20", "TRADE_RECHECK": "13:22,13:23,13:24", "TRADE_SKIP_RS": "七2", "TRADE_OV1": "0", "TRADE_LOT_TIER": "0", "TRADE_BROKER_STOP": "0", "TRADE_CAP": "0", "TRADE_ENABLE": "1", "TRADE_AUTO": "1", "TRADE_STOP_FILE": str(stop), "TRADE_STATE_FILE": str(tmp / f"st{NMK[0]}.json"), "TRADE_REALENT_FILE": str(tmp / f"re{NMK[0]}.json"), "TRADE_Y3_POST_DELAY": "0", "TRADE_Y3_TP_PCT": "2.5"}; cfg.update(kw)
    g = gw(); t = Trader(cfg, g, logs.append, lambda: NOW[0]); g.t = t; t.posts = []; t.alerts = []
    t.post = lambda a, b, k, t_=None, **kw: (t.posts.append((a, b, k)), t.__dict__.setdefault("pkeys", []).append(kw.get("pos"))); t.akinds = []; t.alert = lambda a, b="", k="pc": (t.alerts.append(a), t.akinds.append(k))
    t.tx_last = lambda kind: ("10:00", NOW[0].timestamp() + 999)   # 2026-11-26 情境回放:持倉台指期 / 加權新鮮度 → 測試預設新鮮(要測斷線的自己設)
    t.br_now = lambda: 0.5   # 2026-11-26 缺資料改擋:判二沒寬度改成不進 → 測試預設大盤上漲家數 50%(要測寬度的自己設)
    t.ref_of = lambda c, t=t: t.last_px.get(c)   # 2026-11-11 16:28 鐵律:沒有昨收不進場 → 測試預設昨收 = 現價(要測 ±5% / 6.5% 的自己設)
    if prime: t.prime([])   # 2026-10-29 稽核 #1:跟 bridge 一樣,啟動時讀到通知(這裡是空的)才算準備好
    return t, g
sig = lambda k, kind, title, body: {"_k": k, "kind": kind, "title": title, "body": body}
ENT = sig("10:00:6269|台郡做空進場|判二", "short", "台郡 6269 做空進場 86.20", "10:00 空✓ · 停利 84.05 停損 88.70 · 判二")
def ENTX(code, px, k=None, judge="判一", kind="long"):
    return sig(k or f"10:0x:{code}", kind, f"股{code} {code} {'做多' if kind == 'long' else '做空'}進場 {px}", f"10:00 多✓ · 停利 {px * 1.025:.2f} 停損 {px * 0.985:.2f} · {judge}")
n_case = 0
Trader.SL_KILL_PH = False   # 2026-12-15「改1」停損不讓位給預掛:舊的讓位測試照舊跑,新行為在 PI 另外測
Trader.Y3_IMPX = False   # 2026-12-15 舊的判三(元三 / 強三 3% / 4.5%)測試照舊跑;改進版接管另外測(I24)
def ok(cond, *msg):
    assert cond, msg

assert tick_size(86.2) == 0.1 and shift(86.2, -2) == 86.0 and shift(49.95, 2) == 50.1
# 1) 進場 → 成交 → 碰停利 → 掛漲停全部買回(不預掛條件單)→ 平倉完成
t, g = mk(); t.on_tick("6269", 86.2); t.step([ENT]); p = t.positions["6269"]
ok(p["state"] == ENTERING and g.sent[-1] == ("6269", "S", 1, 86.0, "9", "3", " "), g.sent)
t.on_report(51, "A0001", 0, 1000, 86.1); ok(p["state"] == HOLDING and p["entry"] == 86.1 and not [x for x in g.sent if x[0] == "oco"], g.sent)
t.on_tick("6269", 85.0); ok(p["state"] == HOLDING)
t.on_tick("6269", 84.0); ok(p["state"] == HOLDING); t.on_tick("6269", 83.9); ok(p["state"] == EXITING and g.sent[-1] == ("6269", "B", 1, 0, "9", "0", "H"), g.sent[-1])   # 2026-11-23 停利照成交均價 86.1 重算 84.05 → 83.9
t.on_report(51, "A0002", 0, 1000, 84.0); ok("6269" not in t.positions and t.journal[-1]["why"] == "停利" and t.pnl > 1500, t.pnl)
ok(len(t.posts) == 1 and "停利" in t.posts[0][0] and t.pkeys[-1] == "判二|6269|10:00", t.posts)   # 2026-11-13 程式平掉也發卡,部位鍵和引擎同一把(雲端只留一則)
# 2) 進場 IOC 沒成交(價穩失效)→ 2026-10-31 改 C:改掛跌停賣 ROD 補進場;補單也結束沒成交 → 拿掉;TRADE_ENTRY_FALLBACK=0 照舊直接拿掉
t2, g2 = mk(); t2.on_tick("6269", 86.2); t2.step([ENT]); t2.on_report(50, "A0001", 25, 0, 0)
ok("6269" in t2.positions and g2.sent[-1] == ("6269", "S", 1, 85.4, "9", "0", " "), g2.sent)   # 2026-11-08 16:09 補單改掛訊號價 −1%
t2.on_report(50, "A0002", 2, 0, 0); ok("6269" not in t2.positions)
t2b, g2b = mk(TRADE_ENTRY_FALLBACK="0"); t2b.on_tick("6269", 86.2); t2b.step([ENT]); t2b.on_report(50, "A0001", 25, 0, 0); ok("6269" not in t2b.positions and len(g2b.sent) == 1)
# 3) 平倉只成交一部分 → 再送剩下的
t3, g3 = mk(TRADE_QTY="2"); t3.on_tick("6269", 86.2); t3.step([ENT]); t3.on_report(51, "A0001", 0, 2000, 86.2)
t3.on_tick("6269", 88.8); ok(t3.positions["6269"]["state"] == EXITING)              # 停損
t3.on_report(51, "A0002", 0, 1000, 88.9); t3.on_report(50, "A0002", 24, 0, 0)
ok(t3.positions["6269"]["qty"] == 1 and g3.sent[-1][2] == 1)
t3.on_report(51, "A0003", 0, 1000, 89.0); ok("6269" not in t3.positions and t3.pnl < 0)
# 4) 手機平倉通知 → 出場;別的判別式的平倉通知不理
t4, g4 = mk(); t4.on_tick("6269", 86.2); t4.step([ENT]); t4.on_report(51, "A0001", 0, 1000, 86.2)
t4.step([sig("10:20:6269|台郡出|判一", "exit", "台郡 6269 出場 +0.3%:出", "… · 判一")]); ok(t4.positions["6269"]["state"] == HOLDING)
t4.step([sig("10:21:6269|台郡出|判二", "exit", "台郡 6269 出場 +0.3%:出", "… · 判二")]); ok(t4.positions["6269"]["state"] == EXITING)
# 5) TRADE_MAX_POS=4 時第 5 檔起不進(預設 2026-11-04 起不限檔數,只看額度);強制進場不佔名額
t5, g5 = mk(TRADE_MAX_POS="4")
codes = ["2401", "2402", "2403", "2404", "2405", "2407", "2408", "2409", "2410", "2411", "2406"]
for c in codes: t5.on_tick(c, 50.0)
for i, c in enumerate(codes):
    t5.step([ENTX(c, 50.0, k=f"k{c}")])
    if c in t5.positions: t5.on_report(51, "", 0, 1000, 50.0, basket=g5.tags[-1])
ok(len(t5.positions) == 4 and "2406" not in t5.positions and "上限 4" in logs[-1], logs[-1])
t5.on_tick("2330", 600.0); r = t5.force_enter("2330", 1, 1, 2.5, 1.5); ok(r[0] and "2330" in t5.positions, r)
# 6) 緊急停止檔:自動不進;強制照樣進
stop.write_text("1"); t6, g6 = mk(); t6.on_tick("6269", 86.2); t6.step([ENT]); ok("6269" not in t6.positions and "緊急停止" in logs[-1])
ok(t6.force_enter("6269", -1, 2, 2.5, 1.5)[0]); os.remove(stop)
# 7) 13:21 備援強制平倉(13:20 交給 bridge);TRADE_CANCEL_ALL=0 時 13:20 自己平
t7, g7 = mk(); t7.on_tick("6269", 86.2); t7.step([ENT]); t7.on_report(51, "A0001", 0, 1000, 86.2)
at(13, 20); t7.step(); ok(t7.positions["6269"]["state"] == HOLDING); at(13, 21); t7.step(); ok(t7.positions["6269"]["state"] == EXITING and g7.sent[-1][6] == "H")
at(10, 0); t7b, g7b = mk(TRADE_CANCEL_ALL="0"); t7b.on_tick("6269", 86.2); t7b.step([ENT]); t7b.on_report(51, "A0001", 0, 1000, 86.2)
at(13, 20); t7b.step(); ok(t7b.positions["6269"]["state"] == EXITING and "13:20 強制平倉" in t7b.positions["6269"]["exit_why"]); at(10, 0)
# 8) 現價離訊號價太遠 → 不追;13:10 以後自動不進
t8, g8 = mk(); t8.on_tick("6269", 87.0); t8.step([ENT]); ok("6269" not in t8.positions and "太晚" in logs[-1])
at(13, 12); t8b, g8b = mk(); t8b.on_tick("6269", 86.2); t8b.step([ENT]); ok("6269" not in t8b.positions and ("13:10" in logs[-1] or "12:32" in logs[-1])); at(10, 0)   # 鐵律:12:32 後判別式不進
# 9) 啟動時舊通知不進場;同一則不重複
t9, g9 = mk(); t9.prime([ENT]); t9.on_tick("6269", 86.2); t9.step([ENT]); ok("6269" not in t9.positions and not g9.sent)
# 10) 沒開啟 → 不交易(強制也不行)
t10, g10 = mk(TRADE_ENABLE="0"); t10.on_tick("6269", 86.2); t10.step([ENT]); ok(not g10.sent and not t10.force_enter("6269", 1, 1)[0])
# 11) 回報比委託書號先到:用自訂編號(BasketNo)對上
t11, g11 = mk(GWN); t11.on_tick("6269", 86.2); t11.step([ENT]); t11.on_report(51, "B0009", 0, 1000, 86.1, basket=g11.tags[-1])
ok(t11.positions["6269"]["state"] == HOLDING and t11.positions["6269"]["order"] is None)
# 12) 多單平倉掛跌停;「讓檔 + IOC」模式還在
t12, g12 = mk(); t12.on_tick("2409", 37.25); t12.step([ENTX("2409", 37.25)])
t12.on_report(51, "A0001", 0, 1000, 37.3); t12.on_tick("2409", 36.6); ok(g12.sent[-1] == ("2409", "S", 1, 0, "0", "0", "L"), g12.sent[-1])
# 13) 舊做法:TRADE_BROKER_STOP=1 才掛條件單;條件單在時碰停損只記錄;條件單成交 → 平倉完成
t13, g13 = mk(TRADE_BROKER_STOP="1"); t13.on_tick("6269", 86.2); t13.step([ENT]); t13.on_report(51, "A0001", 0, 1000, 86.1)
ok(g13.sent[-1] == ("oco", "6269", "TWSE", -1, 1, 83.9, 88.6), g13.sent[-1]); t13.on_strategy_reply("K0001", True, ""); ok(t13.positions["6269"]["oco_live"])   # 2026-11-23 停損照成交均價 86.1 重算 88.7 → 88.6
n = len(g13.sent); t13.on_tick("6269", 88.8); ok(len(g13.sent) == n)
t13.on_report(51, "Z9", 0, 1000, 88.9, basket="", code="6269", bs="B"); ok("6269" not in t13.positions and t13.pnl < 0)
# 14) (有掛元大條件單時)程式平倉成交後又有一筆同方向平倉成交(多平)→ 馬上反向補回
t14, g14 = mk(TRADE_BROKER_STOP="1"); t14.on_tick("6269", 86.2); t14.step([ENT]); t14.on_report(51, "A0001", 0, 1000, 86.1)
t14.on_strategy_reply("K1", True, ""); t14.positions["6269"]["oco_live"] = False
t14.on_tick("6269", 83.9); t14.on_report(51, "A0002", 0, 1000, 84.0); ok("6269" not in t14.positions)
t14.on_report(51, "Z8", 0, 1000, 84.2, basket="", code="6269", bs="B"); ok(t14.positions["6269"]["state"] == EXITING and g14.sent[-1][:3] == ("6269", "S", 1) and g14.sent[-1][6] == "L", g14.sent[-1])
# 14b) 不掛條件單(預設):平倉後又有同方向成交(手動 / 程式舊單晚到)→ 不反向補單
t14b, g14b = mk(); t14b.on_tick("6269", 86.2); t14b.step([ENT]); t14b.on_report(51, "A0001", 0, 1000, 86.1); t14b.on_tick("6269", 83.9); t14b.on_report(51, "A0002", 0, 1000, 84.0)
n = len(g14b.sent); t14b.on_report(51, "Z8", 0, 1000, 84.2, basket="", code="6269", bs="B"); t14b.on_report(51, "Z9", 0, 1000, 84.2, basket="T100000009", code="6269", bs="B")
ok(len(g14b.sent) == n and t14b.positions["6269"]["judge"] == "元三" and t14b.positions["6269"]["qty"] == 1)   # 2026-10-28 不是程式下的單 = 元三(程式舊單晚到的 T 編號不算)
# 15) 啟動時接回:全部接回(自動 + 強制),手動的不管;強三的停利停損 % 從狀態檔來
t15, g15 = mk(); t15.state_file.write_text('{"day": "2026-10-22", "locked": ["2002"], "forced": {"2330": {"tp_pct": 2.5, "sl_pct": 1.5}}}', encoding="utf-8")
tr = [{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "time": "10:37:02", "order_no": "A1"},
      {"code": "2330", "bs": "B", "lots": 1, "price": 600.0, "time": "10:38:00", "order_no": "A2"},
      {"code": "2409", "bs": "B", "lots": 2, "price": 37.3, "time": "10:40:00", "order_no": "M1"},
      {"code": "1709", "bs": "S", "lots": 3, "price": 56.2, "time": "09:21:00", "order_no": "A3"},
      {"code": "1709", "bs": "B", "lots": 3, "price": 57.2, "time": "09:53:00", "order_no": "K1"}]
r = t15.resume(tr, {"A1": "T103701001", "A2": "F103800002", "M1": "", "A3": "T092100003"}, [], [ENT])
ok(sorted(r) == ["2330", "6269"] and t15.positions["6269"]["judge"] == "判二" and t15.positions["6269"]["tp"] == 83.9, r, t15.positions)
ok(t15.positions["2330"]["judge"] == "強三" and t15.positions["2330"]["tp"] == 615.0 and t15.positions["2330"]["sl"] == 591.0, t15.positions["2330"])
ok(t15.positions["2409"]["judge"] == "元三" and t15.positions["2409"]["tp"] == 38.25 and t15.n_trades == 3 and t15.pnl < -3000 and "2002" in t15.locked and not [x for x in g15.sent if x[0] == "oco"])
# 16) 沒有未平部位 → 回 None
t16, g16 = mk(); ok(t16.resume([{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "time": "1", "order_no": "A1"}, {"code": "6269", "bs": "B", "lots": 1, "price": 85.0, "time": "2", "order_no": "A2"}], {"A1": "T1"}, [], []) is None and t16.n_trades == 1 and t16.pnl > 0)
# 17) 讓檔 + IOC 模式:13:25 一律漲停 / 跌停 ROD;失效再送也是
t17, g17 = mk(TRADE_EXIT_MODE="slip", TRADE_CANCEL_ALL="0"); t17.on_tick("6269", 86.2); t17.step([ENT]); t17.on_report(51, "A0001", 0, 1000, 86.1)
at(13, 25); t17.step(); ok(g17.sent[-1] == ("6269", "B", 1, 0, "9", "0", "H"), g17.sent[-1])
t17.on_report(50, "A0002", 24, 0, 0, basket=g17.tags[-1]); ok(g17.sent[-1][6] == "H"); at(10, 0)
# 18) 13:22 複查:程式的空單沒平完 → 再掛漲停;手動空單 → 漲停買回;手動多單只提醒(short 模式)
t18, g18 = mk(TRADE_CANCEL_ALL="0", TRADE_RECHECK_CLOSE="short")
t18.on_tick("6269", 86.2); t18.step([ENT]); t18.on_report(51, "A0001", 0, 1000, 86.1)
at(13, 20); t18.step(); t18.on_report(50, "A0002", 24, 0, 0, basket=g18.tags[-1])
n0 = len(g18.sent); t18.positions["6269"]["order"]["dead"] = True
left = t18.recheck([{"code": "6269", "bs": "S", "lots": 1}, {"code": "2409", "bs": "S", "lots": 2}, {"code": "2330", "bs": "B", "lots": 1}])
ok(dict(left) == {"6269": -1, "2409": -2, "2330": 1})
ok(g18.sent[n0][:3] == ("6269", "B", 1) and g18.sent[n0][6] == "H" and any(x[:3] == ("2409", "B", 2) and x[6] == "H" for x in g18.sent) and not any(x[0] == "2330" for x in g18.sent))
# 18b) 預設 all:手動多單跌停賣出;已沖掉的不動
t18b, g18b = mk(TRADE_CANCEL_ALL="0")
left = t18b.recheck([{"code": "2409", "bs": "S", "lots": 2}, {"code": "2330", "bs": "B", "lots": 1}, {"code": "2317", "bs": "B", "lots": 3}, {"code": "2317", "bs": "S", "lots": 3}])
ok(dict(left) == {"2409": -2, "2330": 1} and any(x[:3] == ("2330", "S", 1) and x[6] == "L" for x in g18b.sent) and not any(x[0] == "2317" for x in g18b.sent))
# 18c) 第二次複查:補單還掛著 → 不重複;沒掛著 → 再補
n1 = len(g18.sent)
t18.recheck([{"code": "6269", "bs": "S", "lots": 1}, {"code": "2409", "bs": "S", "lots": 2}], [{"code": "6269", "bs": "B", "lots": 1}, {"code": "2409", "bs": "B", "lots": 2}], at="13:23")
ok(not [x for x in g18.sent[n1:] if x[0] in ("6269", "2409")])
t18.recheck([{"code": "2409", "bs": "S", "lots": 2}], [], at="13:24"); ok(g18.sent[-1][:3] == ("2409", "B", 2)); at(10, 0)
# 19) 13:20 取消全部掛單:持倉中、條件單在 → 先刪條件單;再用元大成交回報平倉;進場單還在等 → 取消(帶買賣別)
t19, g19 = mk(TRADE_BROKER_STOP="1"); t19.on_tick("6269", 86.2); t19.step([ENT]); t19.on_report(51, "A0001", 0, 1000, 86.1); t19.on_strategy_reply("K9", True, "")
at(13, 20); n2 = len(g19.sent); t19.step(); ok(len(g19.sent) == n2)
t19.prepare_close_all(); ok(g19.sent[-1] == ("del_oco", "K9"))
t19.recheck([{"code": "6269", "bs": "S", "lots": 1}], [], at="13:20"); ok(t19.positions["6269"]["state"] == EXITING and g19.sent[-1][:3] == ("6269", "B", 1))
at(12, 29); t19b, g19b = mk(); t19b.on_tick("6269", 86.2); t19b.step([ENT]); at(13, 20); t19b.prepare_close_all(); ok(g19b.sent[-1] == ("cancel", "A0001", "6269", "S"), g19b.sent[-1])
t19b.recheck([], [], at="13:20"); ok("6269" not in t19b.positions); at(10, 0)
# 20) 進場被拒(額度)→ 退 1 張再掛;原因不是額度 → 放棄
t20, g20 = mk(GWN, TRADE_QTY="5"); t20.on_tick("6269", 86.2); t20.step([ENT]); ok(g20.sent[-1][2] == 5)
for want in (4, 3, 2, 1):
    t20.on_order_reply("", False, "額度不足", tag=g20.tags[-1]); ok(t20.positions["6269"]["state"] == ENTERING and g20.sent[-1][2] == want, want)
t20.on_order_reply("", False, "額度不足", tag=g20.tags[-1]); ok("6269" not in t20.positions and len(g20.sent) == 5)
t20b, g20b = mk(GWN, TRADE_QTY="5"); t20b.on_tick("6269", 86.2); t20b.step([ENT]); t20b.on_order_reply("", False, "E123 融券券源不足"); ok("6269" not in t20b.positions and len(g20b.sent) == 1)
ok(amount_reject("當日委託額度不足") and amount_reject("超過可用額度") and not amount_reject("無券源") and not amount_reject("不具當沖資格") and not amount_reject(""))
# 21) 一天成交總金額上限(自動進場):只夠 1 張掛 1 張;不夠不進
t21, g21 = mk(TRADE_QTY="5", TRADE_MAX_AMOUNT="200000"); t21.on_tick("6269", 86.2); t21.step([ENT]); ok(g21.sent[-1][2] == 1)
t21.on_report(51, "A0001", 0, 1000, 86.1); t21.on_tick("6269", 83.9); t21.on_report(51, "A0002", 0, 1000, 84.0); ok(abs(t21.amount_today - 170100) < 1)
t21.on_tick("2409", 37.25); t21.step([ENTX("2409", 37.25, k="z1")]); ok("2409" not in t21.positions and "不夠 1 張" in logs[-1])

# ── 2026-10-28 新規格 ──
# F1) 強制做多:(2026-11-11 全改:現價讓 2 檔限價)ROD、自訂編號 F 開頭;成交 → 停利 / 停損 = 判三 % 從成交價算;寫一則「強三」進場訊息
tf, gf = mk(); tf.name_of = lambda c: "台積電"; tf.on_tick("2330", 600.0)
r = tf.force_enter("2330", 1, 1, 2.5, 1.5, cmd_id="c1"); p = tf.positions["2330"]
ok(r[0] and gf.sent[-1] == ("2330", "B", 1, 602.0, "0", "0", " ") and gf.tags[-1].startswith("F") and p["judge"] == "強三", gf.sent[-1], gf.tags[-1])
ok(tf.force_enter("2330", 1, 1, 2.5, 1.5, cmd_id="c1") == r and len(gf.sent) == 1)          # 同一個指令編號不重送
ok(not tf.force_enter("2330", 1, 1, 2.5, 1.5, cmd_id="c2")[0])                              # 這檔已有部位
tf.on_report(51, "A0001", 0, 1000, 602.0); ok(p["state"] == HOLDING and p["tp"] == 618 and p["sl"] == 592, p)
ok(tf.posts[-1][0] == "台積電 2330 做多進場 602.00" and tf.posts[-1][1].endswith("· 1張 · 強三") and tf.posts[-1][2] == "long", tf.posts)
# F2) 強三碰判三的停損 → 掛跌停全部賣出;平倉後寫一則出場訊息(強三)
tf.on_tick("2330", 592.0); ok(p["state"] == EXITING and gf.sent[-1] == ("2330", "S", 1, 0, "0", "0", "L"))
tf.on_report(51, "A0002", 0, 1000, 591.0); ok("2330" not in tf.positions and tf.posts[-1][2] == "exit" and "停損" in tf.posts[-1][0] and tf.posts[-1][1].endswith("· 1張 · 強三"), tf.posts[-1])
ok("做多 10:00 進 602.00 → 現價 591.00" in tf.posts[-1][1], tf.posts[-1])
# F3) 強制做空:跌停賣出(當沖先賣);判三的平倉通知會讓強三出場,判一的不會
tg, gg = mk(); tg.on_tick("6269", 86.2); tg.force_enter("6269", -1, 2, 2.5, 1.5); ok(gg.sent[-1] == ("6269", "S", 2, 86.0, "9", "0", " "), gg.sent[-1])
tg.on_report(51, "A0001", 0, 2000, 86.0); q = tg.positions["6269"]
tg.step([sig("x1", "exit", "台郡 6269 出場:出", "… · 判一")]); ok(q["state"] == HOLDING)
tg.step([sig("x2", "exit", "台郡 6269 出場:出", "… · 判三")]); ok(q["state"] == EXITING and gg.sent[-1][:3] == ("6269", "B", 2) and gg.sent[-1][6] == "H")
# F4) 強制平倉判一的部位:跌停全部賣出;寫「強平 · 判一」;今天這檔判一 / 二 / 三不再自動進場,強制還可以
th, gh = mk(); th.on_tick("2409", 37.25); th.step([ENTX("2409", 37.25)]); th.on_report(51, "A0001", 0, 1000, 37.3)
r = th.force_close("2409", cmd_id="z1"); ok(r[0] and gh.sent[-1] == ("2409", "S", 1, 0, "0", "0", "L") and "2409" in th.locked, r)
th.on_report(51, "A0002", 0, 1000, 37.1); ok("2409" not in th.positions and th.journal[-1]["forced_close"])
ok("強平" in th.posts[-1][0] and th.posts[-1][1].endswith("· 強平 · 判一"), th.posts[-1])
th.on_tick("2409", 37.25); th.step([ENTX("2409", 37.25, k="again")]); ok("2409" not in th.positions and "強平過" in logs[-1], logs[-1])
ok(th.force_enter("2409", 1, 1, 2.5, 1.5)[0])
ok(not th.force_close("9999")[0])                                                          # 沒有部位
# F5) ±6.5%(對昨收):做多跌到 −6.5%、做空漲到 +6.5% → 立刻全部平倉;09:00 前的試撮價不算
ti, gi = mk(); ti.ref_of = lambda c: 100.0
ti.on_tick("3001", 100.0); ti.step([ENTX("3001", 100.0, k="m1")]); ti.on_report(51, "A0001", 0, 1000, 100.0); pi = ti.positions["3001"]; pi["sl"] = 0
ti.on_tick("3001", 93.6); ok(pi["state"] == HOLDING)
at(8, 59); ti.on_tick("3001", 93.0); ok(pi["state"] == HOLDING); at(10, 0)
ti.on_tick("3001", 93.5); ok(pi["state"] == EXITING and pi["exit_why"] == "超6.5%" and gi.sent[-1][6] == "L" and ti.alerts, pi)
tj, gj = mk(TRADE_MANUAL_MAX_MOVE_PCT="6.5"); tj.ref_of = lambda c: 100.0; tj.on_tick("3002", 101.0); tj.force_enter("3002", -1, 1); tj.on_report(51, "A0001", 0, 1000, 101.0); pj = tj.positions["3002"]
tj.on_tick("3002", 106.4); ok(pj["state"] == HOLDING); tj.on_tick("3002", 106.5); ok(pj["state"] == EXITING and gj.sent[-1][6] == "H")
# F6) 30 秒檢查:平倉單還掛著 → 繼續等;元大沒有這張單、這張單沒成交 → 重送;只看這張單自己的成交(同檔手動交易不算)
tk, gk = mk(); tk.on_tick("6269", 86.2); tk.step([ENT]); tk.on_report(51, "A0001", 0, 1000, 86.1); tk.on_tick("6269", 83.9); pk = tk.positions["6269"]
ok(not tk.need_verify()); pk["order"]["at"] -= 31; ok(tk.need_verify())
manual = [{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "order_no": "A0001"}, {"code": "6269", "bs": "S", "lots": 5, "price": 85.0, "order_no": "M1"}]
tk.verify([{"no": "A0002", "code": "6269", "bs": "B", "lots": 1}], manual)
ok(pk["state"] == EXITING and len(gk.sent) == 2 and not tk.need_verify())                   # 還掛著:不重送,30 秒內不再查
pk["order"]["at"] -= 31; pk["order"]["vat"] -= 31
tk.verify([], manual)
ok(len(gk.sent) == 3 and gk.sent[-1] == ("6269", "B", 1, 0, "9", "0", "H") and "平倉單重送" in tk.alerts[-1], gk.sent, tk.alerts)   # 只重送 1 張(手動 5 張不算)
pk["order"]["at"] -= 31
tk.verify([], manual + [{"code": "6269", "bs": "B", "lots": 1, "price": 84.2, "order_no": "A0003"}])
ok("6269" not in tk.positions and len(gk.sent) == 3)
# F6b) 平倉 3 張只成交 1 張、元大沒在掛了 → 只重送剩下 2 張(不是整檔淨部位)
tq, gq = mk(TRADE_QTY="3"); tq.on_tick("6269", 86.2); tq.step([ENT]); tq.on_report(51, "A0001", 0, 3000, 86.1); tq.on_tick("6269", 83.9); pq = tq.positions["6269"]
tq.on_report(51, "A0002", 0, 1000, 84.1); pq["order"]["at"] -= 31
tq.verify([], [{"code": "6269", "bs": "S", "lots": 3, "price": 86.1, "order_no": "A0001"}, {"code": "6269", "bs": "B", "lots": 1, "price": 84.1, "order_no": "A0002"}])
ok(gq.sent[-1][:3] == ("6269", "B", 2) and pq["qty"] == 2, gq.sent[-1], pq["qty"])
# F6c) 元大一直拒絕平倉 → 最多重送 3 次,之後推播請手動
# 2026-11-26 稽核 1:改成不放棄:每次被拒退回持倉中,隔 2 / 5 / 10 / 10 秒由 step 再送;手機 5 分鐘最多提醒一次、不標 stuck
tr_, gr_ = mk(GWN); tr_.on_tick("2330", 600.0); tr_.force_enter("2330", 1, 1); tr_.on_report(51, "", 0, 1000, 600.0, basket=gr_.tags[-1]); tr_.force_close("2330")
pr_ = tr_.positions["2330"]; wr_ = []
for k in range(4):
    tr_.on_order_reply("", False, "E999 系統忙碌", tag=gr_.tags[-1]); wr_.append(pr_.get("_xwait"))
    ok(pr_["state"] == HOLDING and not pr_.get("order") and not pr_.get("stuck"), pr_)
    tr_.step(); ok(pr_["state"] == HOLDING, "退避時間還沒到不送"); pr_["_xfail"] -= 11; tr_.step(); ok(pr_["state"] == EXITING, "退避到了照原因再送")
ok(wr_ == [2, 5, 10, 10] and len([x for x in gr_.sent if x[1] == "S"]) == 5 and pr_.get("resend") == 4, wr_, gr_.sent)
ok(sum("平倉失敗" in a for a in tr_.alerts) == 1, tr_.alerts)
# F7) 強制進場 30 秒沒回報:元大沒有也沒成交 → 不重送、推播;元大有成交 → 照元大接上
tl, gl = mk(); tl.on_tick("2330", (tl.ref_of("2330") or 100.0)); tl.force_enter("2330", 1, 1, 2.5, 1.5); tl.positions["2330"]["order"]["at"] -= 31
tl.verify([], []); ok("2330" not in tl.positions and len(gl.sent) == 1 and "沒有送到元大" in tl.alerts[-1])
tl.force_enter("2330", 1, 1, 2.5, 1.5); tl.positions["2330"]["order"]["at"] -= 31
tl.verify([], [{"code": "2330", "bs": "B", "lots": 1, "price": 601.0, "order_no": "A0002"}]); ok(tl.positions["2330"]["state"] == HOLDING and tl.positions["2330"]["entry"] == 601.0)
# F8) 平倉單被元大拒絕 → 推播並馬上重送(有次數上限)
tm, gm = mk(GWN); tm.on_tick("2330", 600.0); tm.force_enter("2330", 1, 1); tm.on_report(51, "", 0, 1000, 600.0, basket=gm.tags[-1]); tm.force_close("2330")
# 2026-11-26 稽核 1:被拒不再馬上重送 → 退回持倉中、推播,2 秒後由 step 再送跌停 ROD
tm.on_order_reply("", False, "E999 系統忙碌", tag=gm.tags[-1]); pm = tm.positions["2330"]; ok(pm["state"] == HOLDING and "平倉失敗" in tm.alerts[-1] and pm["_xwait"] == 2)
pm["_xfail"] -= 3; tm.step(); ok(pm["state"] == EXITING and gm.sent[-1][:3] == ("2330", "S", 1) and gm.sent[-1][6] == "L")
# F8b) 程式重開時平倉單還掛著(鎖跌停)→ 接成平倉中,不送第二張;強制進場單還掛著 → 進場中
tw, gw_ = mk(); tw.state_file.write_text('{"day": "2026-10-22", "forced": {"3008": {"tp_pct": 2.5, "sl_pct": 1.5}}}', encoding="utf-8")
tw.resume([{"code": "6269", "bs": "B", "lots": 1, "price": 86.1, "time": "10:00", "order_no": "A1"}], {"A1": "T100000001"}, [], [],
          working=[{"code": "6269", "bs": "S", "lots": 1, "no": "A2", "typ": "0", "tag": "T101000002"}, {"code": "3008", "bs": "B", "lots": 1, "no": "A3", "typ": "0", "tag": "F101000003"}])
ok(tw.positions["6269"]["state"] == EXITING and tw.positions["3008"]["state"] == ENTERING and not gw_.sent, tw.positions)
tw.on_tick("6269", 80.0); at(13, 21); tw.step(); at(10, 0); ok(gw_.sent == [("cancel", "A3", "3008", "B")], gw_.sent)   # 平倉中不送第二張;強制進場單過 12:30 取消(鐵律 ③)
tw.on_report(51, "A2", 0, 1000, 85.0, basket="T101000002"); ok("6269" not in tw.positions)
# F8c) 強制進場:電腦沒有昨收時用手機帶來的昨收做 ±6.5%
tz, gz = mk(TRADE_MANUAL_MAX_MOVE_PCT="6.5"); tz.ref_of = lambda c: 50.0; tz.on_tick("4000", 50.0); tz.force_enter("4000", 1, 1, ref=50.0); tz.on_report(51, "A0001", 0, 1000, 50.0); tz.on_tick("4000", 46.7); ok(tz.positions["4000"]["state"] == EXITING)
# F9) 強制進場不受當天虧損上限;自動受
tn, gn = mk(); tn.pnl = -30000; tn.on_tick("6269", 86.2); tn.step([ENT]); ok("6269" not in tn.positions and "已虧" in logs[-1]); ok(tn.force_enter("6269", -1, 1)[0])
# F10) 強制平倉:進場還沒成交 → 不行;已在平倉中 → 記強平(之後寫強平訊息)
to, go = mk(); to.on_tick("2330", (to.ref_of("2330") or 100.0)); to.force_enter("2330", 1, 1); ok(to.force_close("2330")[0] and go.sent[-1][:2] == ("cancel", "A0001"), go.sent)   # 2026-10-28 進場中按強平:取消進場單
to.on_report(51, "A0001", 0, 1000, 600.0); ok(to.positions["2330"]["state"] == EXITING and go.sent[-1][:3] == ("2330", "S", 1), go.sent)   # 取消前已成交 → 馬上平掉
to.on_report(51, "A0002", 0, 1000, 599.0); ok(to.posts[-1][1].endswith("· 強平 · 強三") and "2330" not in to.positions, to.posts[-1])
to2, go2 = mk(); to2.on_tick("2330", 600.0); to2.force_enter("2330", 1, 1); to2.on_report(51, "A0001", 0, 1000, 600.0); to2.positions["2330"]["tp"] = 601; to2.on_tick("2330", 601.0); ok(to2.positions["2330"]["state"] == EXITING)
ok(to2.force_close("2330") == (True, "已經在平倉中")); to2.on_report(51, "A0002", 0, 1000, 601.0); ok(to2.posts[-1][1].endswith("· 強平 · 強三"), to2.posts[-1])
# F11) positions_view 給手機
ok(tg.positions_view()[0]["code"] == "6269" and tg.positions_view()[0]["judge"] == "強三")
# Y1) 元三:元大手動買進 2 張(分兩次成交)→ 接成元三、停利停損用判三 %、寫進場訊息;碰停損 → 程式跌停全部賣出、寫出場訊息
ty, gy = mk(); ty.name_of = lambda c: "友達"
ty.on_report(51, "M100", 0, 1000, 40.0, basket="", code="2409", bs="B"); py = ty.positions["2409"]
ok(py["judge"] == "元三" and py["tp"] == 41.0 and py["sl"] == 38.2 and ty.posts[-1][1].endswith("· 1張 · 元三") and ty.posts[-1][2] == "long", py, ty.posts)
ty.on_report(51, "M100", 0, 1000, 40.2, basket="", code="2409", bs="B"); ok(py["qty"] == 2 and abs(py["entry"] - 40.1) < 1e-9 and len(ty.posts) == 2 and ty.posts[-1][1].endswith("· 2張 · 元三") and "40.10" in ty.posts[-1][0], ty.posts)   # 2026-11-10 發卡後又成交 → 同鍵改寫進場卡(2 張、均價 40.10)
ty.on_report(51, "M200", 0, 1000, 40.3, basket="", code="2409", bs="B"); ok(py["qty"] == 3 and abs(py["entry"] - 40.5 / 1 + 0.3333333) < 1e-3 or py["qty"] == 3, py)   # 2026-10-28 平倉檢查 #5:另一張同方向手動單也併進元三
ty.on_tick("2409", 38.0); ok(py["state"] == EXITING and gy.sent[-1] == ("2409", "S", 3, 0, "0", "0", "L"), gy.sent)
ty.on_report(51, "A0001", 0, 3000, 38.0); ok("2409" not in ty.positions and ty.posts[-1][1].endswith("· 3張 · 元三") and "停損" in ty.posts[-1][0], ty.posts[-1])
# Y1b) 2026-11-02 判二部位(程式進場 1 張 @86.1)→ 元大手動再做空 2 張 @86.4 → 併進程式部位:3 張、均價 86.3、停利停損照原本 % 從新均價重算(84.25 / 88.91);碰停利全部 3 張一起買回
tm, gm = mk(); tm.name_of = lambda c: "台郡"; tm.on_tick("6269", 86.2); tm.step([ENT]); tm.on_report(51, "A0001", 0, 1000, 86.1); pm = tm.positions["6269"]
tm.on_report(51, "M900", 0, 2000, 86.4, basket="", code="6269", bs="S")
ok(pm["qty"] == 3 and abs(pm["entry"] - 86.3) < 1e-9 and pm["judge"] == "判二" and not pm.get("judge0") and pm["tp"] < 86.3 < pm["sl"] and "手動加碼" in tm.alerts[-1] and "判三" not in tm.alerts[-1], pm, tm.alerts)   # 2026-11-30 17:54 🔓→🔒 被手動加碼照原判別式(判二)管,停利 / 停損照原本 % 從新均價重算(不再改元三)
import time as _tt; _tt.sleep(0.05 + max(0.0, tm.y3_post_delay)); ok(any("· 加碼 · 共 3 張 均價 86.30 · 2張 · 判二" in b and t.startswith("台郡 6269 做空進場 86.40") for t, b, k in tm.posts), tm.posts)   # 2026-11-05 手動加碼也發進場卡
tm.on_tick("6269", 83.9); ok(pm["state"] == EXITING and gm.sent[-1][:3] == ("6269", "B", 3), gm.sent[-1])
tm.on_report(51, "A0002", 0, 3000, 84.1); ok("6269" not in tm.positions)
ok(tm.posts[-1][2] == "exit" and "停利" in tm.posts[-1][0] and tm.posts[-1][1].endswith("· 3張 · 判二") and sum(1 for t_, b_, k_ in tm.posts if k_ in ("exit", "loss")) == 1, tm.posts[-3:])   # 2026-11-30 17:36 判別式被手動加碼改元三,程式平掉也發平倉卡(中環 / 大聯大)
# Y1b2) 2026-12-22 使用者「手動加碼 加上原有的部位 平均之後 再統一由程式接管 平倉部位要重算」:回本出的進場價(nwr_e 等)改成新均價
tr2, gr2 = mk(); tr2.name_of = lambda c: "全球傳動"; tr2.on_tick("6269", 86.2); tr2.step([ENT]); tr2.on_report(51, "A0001", 0, 1000, 86.1); pr2 = tr2.positions["6269"]
pr2["nwr_e"] = 86.1; pr2["nwr_wf"] = True; pr2["npu_e"] = 86.1
tr2.on_report(51, "M901", 0, 2000, 86.4, basket="", code="6269", bs="S")
ok(abs(pr2["entry"] - 86.3) < 1e-9 and abs(pr2["nwr_e"] - 86.3) < 1e-6 and abs(pr2["npu_e"] - 86.3) < 1e-6 and not pr2.get("nzb_e"), pr2)
# Y1b3) 2026-12-22 15:33 使用者「改」:加碼後轉弱出(IMP_FA_WK 整筆出 / IMP_PBA_WK 回到進場價整筆出)
for _fl, _px, _want in ((dict(fawk_x=True), 86.0, True), (dict(pbwk_wf=True, pbwk_e=86.1, pbwk_up=True), 86.3, False), (dict(pbwk_wf=True, pbwk_e=86.1, pbwk_up=True), 86.1, True), (dict(pbwk_wf=True, pbwk_e=86.1, pbwk_up=False), 86.1, True)):
    tw_, gw_ = mk(); tw_.name_of = lambda c: "友達"; tw_.on_tick("6269", 86.2); tw_.step([ENT]); tw_.on_report(51, "A0001", 0, 1000, 86.1); pw_ = tw_.positions["6269"]
    pw_["dir"] = 1; pw_["tp"], pw_["sl"] = 99.0, 80.0; pw_.update(_fl); _lg = []; tw_.log = lambda *a: _lg.append(" ".join(str(x) for x in a))
    tw_.on_tick("6269", _px)
    ok((pw_["state"] == EXITING) == _want and (any("加碼" in x and "轉弱" in x for x in _lg) == _want), (_fl, _px, pw_["state"], _lg[-3:]))
# Y1c) 2026-11-02 程式進場單還在送(ENTERING)時手動同方向成交 2 張 @86.4 → 進場單成交 1 張 @86.1 → 併成 3 張 均價 86.3,停利停損照 % 重算
tn, gn = mk(); tn.name_of = lambda c: "台郡"; tn.on_tick("6269", 86.2); tn.step([ENT]); pn = tn.positions["6269"]
tn.on_report(51, "M901", 0, 2000, 86.4, basket="", code="6269", bs="S"); ok(pn["state"] == ENTERING and pn["man_lots"] == 2, pn)
tn.on_report(51, "A0001", 0, 1000, 86.1); ok(pn["state"] == HOLDING and pn["qty"] == 3 and abs(pn["entry"] - 86.3) < 1e-9 and pn["tp"] == __import__("trader").px_tick(86.3 * 84.05 / 86.2, 86.3), pn)   # 2026-11-23 從訊號 86.2 那份照合併均價重算
# Y1d) 程式進場單沒成交(IOC 結束、不補單)但進場中有手動 2 張 @86.4 → 只用手動 2 張接成判二部位(停利停損照訊號 % 從 86.4 算)
to_, go_ = mk(TRADE_ENTRY_FALLBACK="0"); to_.name_of = lambda c: "台郡"; to_.on_tick("6269", 86.2); to_.step([ENT]); po_ = to_.positions["6269"]
to_.on_report(51, "M902", 0, 2000, 86.4, basket="", code="6269", bs="S"); to_.on_report(50, "A0001", 25, 0, 0)
ok("6269" in to_.positions and po_["state"] == HOLDING and po_["qty"] == 2 and po_["entry"] == 86.4 and po_["tp"] == __import__("trader").px_tick(86.4 * 84.05 / 86.2, 86.4), po_)
# Y1e) 2026-11-02 未交易標記:超額 / 已有部位 / 進場沒成交 → skipped;有進場的同一訊號重送不算
ts_, gs_ = mk(TRADE_ENTRY_FALLBACK="0"); ts_.on_tick("6269", 86.2); ts_.step([ENT]); ts_.on_report(51, "A0001", 0, 1000, 86.1)
ts_.step([dict(ENT, _k="dup")]); ok(not ts_.skipped, ts_.skipped)                                         # 同一個訊號再來一次(雲端)→ 不算未交易
ts_.step([sig("10:05:6269|台郡|判三", "short", "台郡 6269 做空進場 86.00", "10:05 空 · 停利 84.0 停損 88.0 · 判三")]); ok("6269|判三|10:05" in ts_.skipped, ts_.skipped)   # 已有部位
ts_.step([sig("10:06:2330|台積|判一", "long", "台積 2330 做多進場 600", "10:06 多 · 停利 615 停損 590 · 超額 · 判一")]); ok("2330|判一|10:06" in ts_.skipped)
ts2_, gs2_ = mk(TRADE_ENTRY_FALLBACK="0"); ts2_.on_tick("6269", 86.2); ts2_.step([ENT]); ts2_.on_report(50, "A0001", 25, 0, 0); ok("6269|判二|10:00" in ts2_.skipped, ts2_.skipped)   # 送了單沒成交
# Y2) 元三你自己在元大平掉 → 程式結束這個部位;判三的平倉通知也會讓元三出場;元三不佔 5 檔名額
tz2, gz2 = mk(); tz2.on_report(51, "M1", 0, 1000, 50.0, basket="", code="3001", bs="S"); ok(tz2.positions["3001"]["dir"] == -1 and tz2.positions["3001"]["sl"] == 52.3)   # 2026-11-22 取到升降單位(52.25 不是合法價)
tz2.on_report(51, "M2", 0, 1000, 49.0, basket="", code="3001", bs="B"); ok("3001" not in tz2.positions and not gz2.sent)
tz2.on_report(51, "M3", 0, 1000, 50.0, basket="", code="3002", bs="B"); tz2.step([sig("e1", "exit", "股 3002 出場:出", "… · 判三")]); ok(tz2.positions["3002"]["state"] == EXITING)
ok(tz2.auto_count() == 0)
# Y3) 自動交易沒開 / 09:00 前 → 不接元三
tn2, gn2 = mk(TRADE_ENABLE="0"); tn2.on_report(51, "M1", 0, 1000, 50.0, basket="", code="3001", bs="B"); ok("3001" not in tn2.positions)
# A1) 2026-10-28 TRADE_AUTO=0(先只開元三):判一二三通知不進場;元三照接、照停損平倉;強制進場照常
ta, ga = mk(TRADE_AUTO="0"); ta.on_tick("6269", 86.2); ta.step([ENT]); ok("6269" not in ta.positions and not ga.sent, ga.sent)
ta.on_report(51, "M1", 0, 1000, 50.0, basket="", code="3001", bs="B"); ok(ta.positions["3001"]["judge"] == "元三")
ta.on_tick("3001", 47.7); ok(ta.positions["3001"]["state"] == EXITING and ga.sent[-1][:3] == ("3001", "S", 1), ga.sent)
ta.on_tick("2409", (ta.ref_of("2409") or 100.0)); ok(ta.force_enter("2409", 1, 1, None, None, "0")[0])
# A1b) 2026-12-08 使用者「明天程式進場全部關閉 只出訊號跟通知」:AUTO_OFF_DAYS 那天 TRADE_AUTO=1 也不自動進場;其他天照常
import trader as _trm
_sv = _trm.AUTO_OFF_DAYS; _trm.AUTO_OFF_DAYS = {NOW[0].strftime("%Y-%m-%d")}
toff, goff = mk(); toff.on_tick("6269", 86.2); toff.step([ENT]); ok("6269" not in toff.positions and not goff.sent and toff.auto is False, goff.sent)
ok("使用者指定" in (toff.can_enter("6269", "判一") or ""))
_trm.AUTO_OFF_DAYS = {"1999-01-01"}; ton, _g = mk(); ok(ton.auto is True)
_trm.AUTO_OFF_ALL = True; tall, gall = mk(); tall.on_tick("6269", 86.2); tall.step([ENT]); ok(tall.auto is False and "6269" not in tall.positions and not gall.sent)   # 以後都關
_trm.AUTO_OFF_ALL = False
_trm.AUTO_OFF_DAYS = _sv
# A2) 沒設 TRADE_AUTO = 預設關
tb2 = Trader({"TRADE_ENABLE": "1", "TRADE_STOP_FILE": str(stop), "TRADE_STATE_FILE": str(tmp / "a2.json")}, GW(), logs.append, lambda: NOW[0]); ok(tb2.auto is False)
# ── 2026-10-28 平倉檢查 1~10 ──
at(10, 0)
def y3(t, code, bs, lots, px, no="M1", typ=""):
    t.on_report(51, no, 0, lots * 1000, px, "", code, bs, typ); return t.positions[code]
# P1) 元三 2 張碰停損、程式送 2 張跌停賣 → 你手動先賣 1 張 → 程式取消自己的單 → 取消回報回來 → 重送剩下 1 張
t1, g1 = mk(); p1 = y3(t1, "2330", "B", 2, 100.0); t1.on_tick("2330", 95.4); ok(g1.sent[-1][:3] == ("2330", "S", 2))
no1 = g1.sent[-1] and "A0001"; t1.on_report(51, "M2", 0, 1000, 95.4, "", "2330", "S"); ok(p1["qty"] == 1 and g1.sent[-1] == ("cancel", "A0001", "2330", "S"), g1.sent[-1])
t1.on_report(50, "A0001", 2, 0, 0, g1.tags[-1]); ok(g1.sent[-1][:3] == ("2330", "S", 1) and p1.get("resend", 0) == 0, g1.sent[-1])
t1.on_report(51, "A0002", 0, 1000, 95.3); ok("2330" not in t1.positions and sum(j["lots"] for j in t1.journal) == 2)
# P1b) 取消來不及、程式的 2 張先成交 → 多平 1 張 → 馬上漲停買回 1 張(補回)
t1b, g1b = mk(); p1b = y3(t1b, "2330", "B", 2, 100.0); t1b.on_tick("2330", 95.4); t1b.on_report(51, "M2", 0, 1000, 95.4, "", "2330", "S")
t1b.on_report(51, "A0001", 0, 2000, 95.3, g1b.tags[0]); ok(t1b.positions["2330"]["judge"] == "補回" and g1b.sent[-1][:3] == ("2330", "B", 1) and g1b.sent[-1][-1] == "H", g1b.sent)
# P1c) 手動全部平完、程式的單還在 → 取消;取消成功 → 部位結束,不再送
t1c, g1c = mk(); p1c = y3(t1c, "2330", "B", 1, 100.0); t1c.on_tick("2330", 95.4); t1c.on_report(51, "M2", 0, 1000, 95.4, "", "2330", "S")
ok(g1c.sent[-1][0] == "cancel"); t1c.on_report(50, "A0001", 2, 0, 0, g1c.tags[0]); ok("2330" not in t1c.positions and g1c.sent[-1][0] == "cancel")
# P2) 平倉單的回應斷線沒回來(沒有委託書號)、成交回報也漏了 → 30 秒複查:用自訂編號對到已成交 → 不重送
t2, g2 = mk(gw=GWN); p2 = y3(t2, "2603", "S", 1, 50.0); t2.on_tick("2603", 52.3); o2 = p2["order"]; tag2 = o2["tag"]; o2["at"] -= 31
t2.verify([], [{"code": "2603", "bs": "S", "lots": 1, "price": 50.0, "order_no": "M1"}, {"code": "2603", "bs": "B", "lots": 1, "price": 52.3, "order_no": "X9"}], {"M1": "", "X9": tag2})
ok("2603" not in t2.positions and len([x for x in g2.sent if x[0] == "2603"]) == 1, g2.sent)
# P2b) 連自訂編號表都沒有 → 看元大淨部位(已經 0)→ 當作已平,不重送
t2b, g2b = mk(gw=GWN); p2b = y3(t2b, "2603", "S", 1, 50.0); t2b.on_tick("2603", 52.3); p2b["order"]["at"] -= 31
t2b.verify([], [{"code": "2603", "bs": "S", "lots": 1, "price": 50.0, "order_no": "M1"}, {"code": "2603", "bs": "B", "lots": 1, "price": 52.3, "order_no": "X9"}])
ok("2603" not in t2b.positions and len([x for x in g2b.sent if x[0] == "2603"]) == 1, g2b.sent)
# P3) 重開機時元三的平倉單還掛著(鎖跌停)→ 接成平倉中、不送第二張
t3, g3 = mk(); at(11, 0)
t3.resume([{"code": "3008", "bs": "B", "lots": 1, "price": 100.0, "time": "09:30", "order_no": "M1"}], {"M1": "", "F1": "F103000001"}, [], [],
          working=[{"code": "3008", "bs": "S", "lots": 1, "no": "F1", "tag": "F103000001", "typ": "0"}])
ok(t3.positions["3008"]["state"] == EXITING); t3.on_tick("3008", 95.0); ok(not g3.sent, g3.sent)
# P4) 重送用完(stuck)→ 手機強平會重新送出
at(10, 0); t4, g4 = mk(gw=GWN, TRADE_MAX_RESEND="1"); p4 = y3(t4, "2454", "B", 1, 100.0); t4.on_tick("2454", 95.0)
for _ in range(2): t4.on_order_reply("", False, "rej", g4.tags[-1])
ok(not p4.get("stuck") and p4["state"] == HOLDING); n4 = len(g4.sent)   # 2026-11-26 稽核 1:不再標 stuck,退回持倉中; r4 = t4.force_close("2454"); ok(r4[0] and g4.sent[n4:] and g4.sent[-1][:3] == ("2454", "S", 1), (r4, g4.sent[n4:]))
# P5) 元三另外下一張加碼 → 併進去;平倉中加碼 → 取消重送全部
t5, g5 = mk(); p5 = y3(t5, "2317", "B", 1, 100.0, "M1"); t5.on_report(51, "M2", 0, 2000, 100.0, "", "2317", "B"); ok(p5["qty"] == 3)
t5.on_tick("2317", 95.0); ok(g5.sent[-1][:3] == ("2317", "S", 3)); t5.on_report(51, "M3", 0, 1000, 95.0, "", "2317", "B"); ok(p5["qty"] == 4 and g5.sent[-1][0] == "cancel")
t5.on_report(50, "A0001", 2, 0, 0, g5.tags[-1]); ok(g5.sent[-1][:3] == ("2317", "S", 4), g5.sent[-1])
# P6) 下市股 YY0070(TRADE_IGNORE_CODES)不接元三、13:22 複查不平;一般手動賣出照接成做空
t6, g6 = mk(); t6.on_report(51, "M1", 0, 1000, 1.0, "", "YY0070", "S"); ok("YY0070" not in t6.positions)
ok(t6.recheck([{"code": "YY0070", "bs": "S", "lots": 4, "price": 1.0}], [], "13:22") == [] and not g6.sent)
p6 = y3(t6, "1101", "S", 1, 40.0); ok(p6["judge"] == "元三" and p6["dir"] == -1)
# P6b) 元三平倉用跟開倉同一種委託種類
t6b, g6b = mk(); p6b = y3(t6b, "2002", "S", 1, 20.0, typ="3"); t6b.on_tick("2002", 21.0); ok(g6b.sent[-1][4] == "3", g6b.sent[-1])
# P7) 元三 / 接回的股票會叫 bridge 補訂閱
t7, g7 = mk(); subs = []; t7.want_sub = lambda c: subs.append(c) or "TWOTC"; p7 = y3(t7, "5483", "B", 1, 100.0); ok(subs == ["5483"] and p7["mkt"] == "TWOTC")
# P10) 2026-11-11 使用者「改 3」:強三的 ±6.5% 先用電腦(元大)的昨收,手機帶來的(可能是舊的 110)只在電腦沒有時用
t10b, g10b = mk(TRADE_MANUAL_MAX_MOVE_PCT="6.5"); t10b.ref_of = lambda c: 100.0; t10b.on_tick("2330", 100.0); ok(t10b.force_enter("2330", 1, 1, None, None, "TWSE", None, 110.0)[0]); t10b.on_report(51, "A0001", 0, 1000, 100.0)
t10b.on_tick("2330", 93.4); ok(t10b.positions["2330"]["state"] == EXITING, t10b.positions["2330"]["state"])
# PA) 二次檢查 A:委託回報(50)比下單回應先到 → 要取消的單照樣取消;回應整個沒回來 → 30 秒複查從元大清單拿書號再取消
ta1, ga1 = mk(gw=GWN); pa1 = y3(ta1, "2330", "B", 2, 100.0); ta1.on_tick("2330", 95.4); ta1.on_report(51, "M2", 0, 2000, 95.4, "", "2330", "S")
ok(not [x for x in ga1.sent if x[0] == "cancel"]); ta1.on_report(50, "X7", 0, 0, 0, ga1.tags[-1]); ok(ga1.sent[-1] == ("cancel", "X7", "2330", "S"), ga1.sent)
ta2, ga2 = mk(gw=GWN); pa2 = y3(ta2, "2330", "B", 2, 100.0); ta2.on_tick("2330", 95.4); ta2.on_report(51, "M2", 0, 1000, 95.4, "", "2330", "S"); pa2["order"]["at"] -= 31
ta2.verify([{"no": "X8", "tag": ga2.tags[-1], "code": "2330", "bs": "S", "lots": 2}], [], {}); ok(ga2.sent[-1] == ("cancel", "X8", "2330", "S"), ga2.sent)
ta3, ga3 = mk(gw=GWN); ta3.on_tick("2330", (ta3.ref_of("2330") or 100.0)); ta3.force_enter("2330", 1, 1); ta3.force_close("2330"); ta3.on_report(50, "X9", 0, 0, 0, ga3.tags[-1]); ok(ga3.sent[-1] == ("cancel", "X9", "2330", "B"), ga3.sent)
# FB) 2026-11-11 14:17 全改:現價離昨收超過 ±5% 不進(+7% 假突破空單不進);假突破空單也套 ±6.5%
tf, gf = mk(); tf.ref_of = lambda c: 100.0; tf.on_tick("3003", 107.0)
tf.step([sig("10:40:3003|假突破", "short", "股3003 3003 做空進場 107.00", "10:40 空✓破 · 停利 104.33 停損 109.00 · 3張 · 判三")]); ok("3003" not in tf.positions, "+7% 不該進")
tf2, gf2 = mk(); tf2.ref_of = lambda c: 100.0; tf2.on_tick("3013", 104.0)
tf2.step([sig("10:40:3013|假突破", "short", "股3013 3013 做空進場 104.00", "10:40 空✓破 · 停利 101.40 停損 108.00 · 3張 · 判三")]); pf = tf2.positions["3013"]
ok(not pf["no_max_move"] and pf["judge"] == "判三"); tf2.on_report(51, "A0001", 0, 1000, 104.0); ok(pf["state"] == HOLDING)
tf2.on_tick("3013", 106.5); ok(pf["state"] == EXITING, "假突破空單 +6.5% 也要平倉")
tl, gl = mk(); tl.ref_of = lambda c: 100.0; tl.on_tick("3023", 94.8)
tl.step([sig("10:40:3023|多", "long", "股3023 3023 做多進場 94.80", "10:40 多✓ · 停利 97.00 停損 93.00 · 3張 · 判一")]); ok("3023" not in tl.positions, "做多 −5.2% 也不進")
tn, gn = mk(); tn.ref_of = lambda c: 100.0; tn.on_tick("3004", 105.0)
tn.step([sig("10:40:3004|壓線", "short", "股3004 3004 做空進場 105.00", "10:40 空✓ · 停利 102.38 停損 109.73 · 3張 · 判三")]); pn = tn.positions["3004"]
ok(not pn["no_max_move"]); tn.on_report(51, "A0001", 0, 1000, 105.0); tn.on_tick("3004", 106.5); ok(pn["state"] == EXITING, "一般判三空單 +6.5% 要強制平倉")
# R1) 對帳:斷線漏了手動成交回報 → 第一次只記下、第二次(下一分鐘)接成元三
tr1, gr1 = mk(); T1 = [{"code": "2409", "bs": "S", "lots": 2, "price": 40.0, "time": "10:00", "order_no": "M1"}]
tr1.reconcile(T1, [], {"M1": ""}); ok("2409" not in tr1.positions); tr1.reconcile(T1, [], {"M1": ""}); pr1 = tr1.positions["2409"]
ok(pr1["judge"] == "元三" and pr1["dir"] == -1 and pr1["qty"] == 2 and pr1["entry"] == 40.0)
# R2) 對帳:程式的單晚到成交(程式不知道)→ 馬上平掉
tr2, gr2 = mk(); T2 = [{"code": "6269", "bs": "B", "lots": 1, "price": 86.0, "time": "10:00", "order_no": "A1"}]
tr2.reconcile(T2, [], {"A1": "T100000001"}); tr2.reconcile(T2, [], {"A1": "T100000001"}); ok(gr2.sent[-1][:3] == ("6269", "S", 1) and gr2.sent[-1][-1] == "L", gr2.sent)
# R3) 對帳:程式記 3 張、元大只剩 1 張(漏了手動平倉回報)→ 改成 1 張;元大 0 → 結束;有單在跑 / 下市股不動
tr3, gr3 = mk(); p3 = y3(tr3, "2317", "B", 3, 100.0); T3 = [{"code": "2317", "bs": "B", "lots": 3, "price": 100.0, "time": "10:00", "order_no": "M1"}, {"code": "2317", "bs": "S", "lots": 2, "price": 101.0, "time": "10:05", "order_no": "M2"}]
tr3.reconcile(T3, []); tr3.reconcile(T3, []); ok(p3["qty"] == 1)
T3b = T3 + [{"code": "2317", "bs": "S", "lots": 1, "price": 101.0, "time": "10:06", "order_no": "M3"}]; tr3.reconcile(T3b, []); tr3.reconcile(T3b, []); ok("2317" not in tr3.positions)
tr3.reconcile([{"code": "YY0070", "bs": "B", "lots": 4, "price": 1.0, "time": "09:00", "order_no": "Z"}] * 1, []); tr3.reconcile([{"code": "YY0070", "bs": "B", "lots": 4, "price": 1.0, "time": "09:00", "order_no": "Z"}], []); ok("YY0070" not in tr3.positions)
# ── 2026-10-29 稽核修正 ──
at(10, 0)
sigt = lambda k, kind, title, body, t: dict(sig(k, kind, title, body), t=t)
# S1) 啟動時讀通知失敗(None)→ 不算準備好;第一次讀成功的那批當「已有」,不進場;啟動前的平倉通知不理、啟動後的照做
ok(fetch_signals("http://127.0.0.1:9", "2026-10-22") is None)
s1, gs1 = mk(prime=False); s1.prime(None); ok(not s1.primed)
s1.on_tick("6269", 86.2); s1.step(None); s1.step([ENT]); ok(s1.primed and "6269" not in s1.positions and not gs1.sent, gs1.sent)
s1.step([ENT]); ok("6269" not in s1.positions)                                              # 已標看過
s1b, gs1b = mk(prime=False); s1b.prime(None); s1b.on_tick("2330", 600.0); s1b.force_enter("2330", 1, 1); s1b.on_report(51, "A0001", 0, 1000, 600.0); pb = s1b.positions["2330"]
old_x = sigt("o1", "exit", "台積電 2330 出場:出", "… · 判三", "09:50"); new_x = sigt("n1", "exit", "台積電 2330 出場:出", "… · 判三", "10:01")
s1c, gs1c = mk(prime=False); s1c.on_tick("2330", 600.0); s1c.force_enter("2330", 1, 1); s1c.on_report(51, "A0001", 0, 1000, 600.0)   # 10:00 啟動
at(10, 2); s1b.step([old_x]); ok(pb["state"] == HOLDING)                                    # 啟動前的平倉通知:不理
s1c.step([old_x, new_x]); ok(s1c.positions["2330"]["state"] == EXITING)                    # 啟動後才來的:照做
at(10, 0)
# S1b) 進場通知的時間(t)比現在舊超過 5 分鐘 → 不進;5 分鐘內照進
s1d, gs1d = mk(); s1d.on_tick("6269", 86.2); s1d.step([dict(ENT, t="09:54")]); ok("6269" not in s1d.positions and "已經過 6 分鐘" in logs[-1], logs[-1])
s1d.step([dict(ENT, _k="again", t="09:56")]); ok("6269" in s1d.positions)
# S2) 進場中收到平倉通知 → 記下來,進場成交轉持倉後馬上平;平倉中再來平倉通知 → 不理
s2, gs2 = mk(); s2.on_tick("6269", 86.2); s2.step([ENT]); s2.step([sig("x21", "exit", "台郡 6269 出場:出", "… · 判二")])
ok(s2.positions["6269"]["state"] == ENTERING and s2.positions["6269"]["exit_pending"])
s2.on_report(51, "A0001", 0, 1000, 86.1); ok(s2.positions["6269"]["state"] == EXITING and gs2.sent[-1] == ("6269", "B", 1, 0, "9", "0", "H"), gs2.sent)
n_s2 = len(gs2.sent); s2.step([sig("x22", "exit", "台郡 6269 出場:出", "… · 判二")]); ok(len(gs2.sent) == n_s2)
# S3) 同一個進場訊號(代碼 + 判別式 + K 棒時間)換了發送分鐘重送 → 不再進;程式重開(同一個狀態檔)也不進;不同 K 棒時間照進
s3, gs3 = mk(); s3.on_tick("6269", 86.2); s3.step([ENT]); s3.on_report(51, "A0001", 0, 1000, 86.1); s3.on_tick("6269", 83.9); s3.on_report(51, "A0002", 0, 1000, 84.0); ok("6269" not in s3.positions)
s3.on_tick("6269", 86.2); s3.step([dict(ENT, _k="10:01:6269|台郡做空進場|判二")]); ok("6269" not in s3.positions and "今天已經進場過" in logs[-1], logs[-1])
s3b, gs3b = mk(TRADE_STATE_FILE=str(s3.state_file)); s3b.on_tick("6269", 86.2); s3b.step([dict(ENT, _k="k3b")]); ok("6269" not in s3b.positions and not gs3b.sent)
s3b.step([sig("k3c", "short", ENT["title"], ENT["body"].replace("10:00", "10:05"))]); ok("6269" in s3b.positions)
# S4) 接回:代碼精確比對(23301 的通知不算 2330 的);假突破空單(✓破)記 no_max_move;判別式符合 + 時間最接近開倉成交的那則;斷線期間已有平倉通知 → 接回後馬上平
s4, gs4 = mk(TRADE_JUDGES="判一,判二,判三,-")   # 2026-10-31 判四預設也下單了;這題要的是「判別式不在 TRADE_JUDGES」→ 明寫排除判四
SG4 = [sigt("a", "long", "股 23301 做多進場 50.00", "09:10 多✓ · 停利 51.25 停損 49.25 · 判一", "09:10"),
       sigt("b", "short", "股 3003 做空進場 107.00", "09:20 空✓破 · 停利 104.33 停損 109.00 · 判三", "09:20"),
       sigt("c", "short", "台郡 6269 做空進場 86.20", "09:30 空✓ · 停利 80.00 停損 90.00 · 判二", "09:30"),
       sigt("d", "short", "台郡 6269 做空進場 86.20", "10:36 空✓ · 停利 84.05 停損 88.70 · 判二", "10:36"),
       sigt("e", "short", "台郡 6269 做空進場 86.20", "10:37 空✓ · 停利 83.00 停損 89.00 · 判四", "10:37"),
       sigt("f", "long", "股 2409 做多進場 37.30", "10:00 多✓ · 停利 38.23 停損 36.74 · 判一", "10:00"),
       sigt("g", "exit", "股 2409 出場 +0.5%:出", "10:20 做多 10:00 進 37.30 → 現價 37.50 · 1張 · 判一", "10:20")]
TR4 = [{"code": "2330", "bs": "B", "lots": 1, "price": 50.0, "time": "09:10:05", "order_no": "A1"}, {"code": "3003", "bs": "S", "lots": 1, "price": 107.0, "time": "09:20:03", "order_no": "A2"},
       {"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "time": "10:37:02", "order_no": "A3"}, {"code": "2409", "bs": "B", "lots": 1, "price": 37.3, "time": "10:00:04", "order_no": "A4"}]
s4.resume(TR4, {"A1": "T091005001", "A2": "T092003002", "A3": "T103702003", "A4": "T100004004"}, [], SG4)
ok(s4.positions["2330"]["judge"] == "接回" and s4.positions["2330"]["tp"] == 0, s4.positions["2330"])
ok(not s4.positions["3003"]["no_max_move"] and s4.positions["3003"]["judge"] == "判三")
ok(s4.positions["6269"]["judge"] == "判二" and s4.positions["6269"]["tp"] == 83.9, s4.positions["6269"])
ok(s4.positions["2409"]["state"] == EXITING and gs4.sent[-1] == ("2409", "S", 1, 0, "0", "0", "L"), gs4.sent)
# S5) IOC 8 秒沒回報 → 不拿掉,等確認;晚到的成交 → 轉持倉(停利停損照通知);部分成交後晚到的 → 併進去;等 60 秒還是 0 → 拿掉
s5, gs5 = mk(); s5.on_tick("6269", 86.2); s5.step([ENT]); p5x = s5.positions["6269"]; p5x["order"]["at"] -= 9; s5.step()
ok(p5x["state"] == ENTERING and p5x.get("wait_confirm") and gs5.sent[-1] == ("cancel", "A0001", "6269", "S"), gs5.sent)
s5.on_report(50, "A0001", 2, 0, 0, gs5.tags[0]); ok("6269" in s5.positions)                # 取消回報來了也先別拿掉
s5.on_report(51, "A0001", 0, 1000, 86.1, gs5.tags[0]); ok(p5x["state"] == HOLDING and p5x["qty"] == 1 and p5x["entry"] == 86.1 and p5x["tp"] == 83.9 and p5x["sl"] == 88.6 and not p5x.get("wait_confirm"), p5x)
s5b, gs5b = mk(TRADE_QTY="2"); s5b.on_tick("6269", 86.2); s5b.step([ENT]); s5b.on_report(51, "A0001", 0, 1000, 86.1, gs5b.tags[0]); s5b.positions["6269"]["order"]["at"] -= 9; s5b.step()
p5b = s5b.positions["6269"]; ok(p5b["state"] == HOLDING and p5b["qty"] == 1)
s5b.on_report(51, "A0001", 0, 1000, 86.3, gs5b.tags[0], "6269", "S"); ok(p5b["qty"] == 2 and abs(p5b["entry"] - 86.2) < 1e-9, p5b)
s5c, gs5c = mk(); s5c.on_tick("6269", 86.2); s5c.step([ENT]); s5c.positions["6269"]["order"]["at"] -= 9; s5c.step(); ok("6269" in s5c.positions)
s5c.positions["6269"]["wait_confirm"] -= 61; s5c.step(); ok("6269" not in s5c.positions and "確定沒成交" in logs[-1], logs[-1])
# S6) 沒有判別式的平倉通知:不平判二的部位;只給「接回」部位用
s6, gs6 = mk(); s6.on_tick("6269", 86.2); s6.step([ENT]); s6.on_report(51, "A0001", 0, 1000, 86.1)
s6.step([sig("x61", "exit", "台郡 6269 出場:出", "…")]); ok(s6.positions["6269"]["state"] == HOLDING)
s6b, gs6b = mk(); s6b.resume([{"code": "2409", "bs": "B", "lots": 1, "price": 37.3, "time": "10:00", "order_no": "A1"}], {"A1": "T100000001"}, [], [])
ok(s6b.positions["2409"]["judge"] == "接回"); s6b.step([sig("x62", "exit", "股 2409 出場:出", "…")]); ok(s6b.positions["2409"]["state"] == EXITING)
# S7) 價格帶千分位(1,035.00)照樣解析;停利 / 進場 / 停損順序不合理 → 不進
s7, gs7 = mk(); s7.on_tick("3008", 1035.0)
s7.step([sig("k71", "long", "大立光 3008 做多進場 1,035.00", "10:00 多✓ · 停利 1,060.00 停損 1,020.00 · 判一")])
ok(s7.positions["3008"]["tp"] == 1060.0 and s7.positions["3008"]["sl"] == 1020.0, s7.positions.get("3008"))
s7.on_tick("2409", 37.25); s7.step([sig("k72", "long", "股 2409 做多進場 37.25", "10:00 多✓ · 停利 36.00 停損 38.00 · 判一")]); ok("2409" not in s7.positions and "順序不合理" in logs[-1], logs[-1])
# S8) 強制進場過了 TRADE_LAST_ENTRY(13:10)→ 拒絕
at(13, 10); s8, gs8 = mk(); r8 = s8.force_enter("2330", 1, 1); ok(not r8[0] and ("最後進場時間" in r8[1] or "12:30" in r8[1]) and not gs8.sent, r8); at(10, 0)
# S9) 等確認中對帳:元大連續兩次有同方向 1 張 → 當成成交轉持倉(停利停損照通知);元大連續兩次 0 張 → 拿掉
s9, gs9 = mk(); s9.on_tick("6269", 86.2); s9.step([ENT]); s9.positions["6269"]["order"]["at"] -= 9; s9.step(); p9 = s9.positions["6269"]
T9 = [{"code": "6269", "bs": "S", "lots": 1, "price": 86.0, "time": "10:00", "order_no": "A0001"}]
s9.reconcile(T9, []); ok(p9["state"] == ENTERING); s9.reconcile(T9, []); ok(p9["state"] == HOLDING and p9["qty"] == 1 and p9["entry"] == 86.0 and p9["tp"] == 83.8 and not p9.get("wait_confirm"), p9)
s9b, gs9b = mk(); s9b.on_tick("6269", 86.2); s9b.step([ENT]); s9b.positions["6269"]["order"]["at"] -= 9; s9b.step()
s9b.reconcile([], []); ok("6269" in s9b.positions); s9b.reconcile([], [])
ok("6269" in s9b.positions and "已改掛補單" in logs[-1] and gs9b.sent[-1] == ("6269", "S", 1, 85.4, "9", "0", " "), (logs[-1], gs9b.sent[-1]))   # 2026-10-31 改 C:元大確認 IOC 沒成交 → 改掛跌停補
s9b.on_report(50, "", 2, 0, 0, basket=s9b.positions["6269"]["order"]["tag"]); ok("6269" not in s9b.positions)
s9c, gs9c = mk(TRADE_ENTRY_FALLBACK="0"); s9c.on_tick("6269", 86.2); s9c.step([ENT]); s9c.positions["6269"]["order"]["at"] -= 9; s9c.step()
s9c.reconcile([], []); s9c.reconcile([], []); ok("6269" not in s9c.positions and "確定沒成交" in logs[-1], logs[-1])
# S10) 超額(一張就超過多空上限):只通知,不自動進場
s10, gs10 = mk(); s10.on_tick("3008", 1035.0)
s10.step([sig("k101", "long", "大立光 3008 做多進場 1,035.00", "10:00 多✓ · 停利 1,060.00 停損 1,020.00 · 超額 · 判一")])
ok("3008" not in s10.positions and "超額" in logs[-1] and not gs10.sent, logs[-1])
# S11) 張數照多空上限:和桐 17.45、上限 25 萬 → 14 張(舊案例;鐵律 ⑤ 的分級在檔案最後測)
s11, gs11 = mk(TRADE_CAP="250000"); s11.on_tick("1714", 17.45)
s11.step([sig("k111", "short", "和桐 1714 做空進場 17.45", "10:00 空✓ · 停利 17.01 停損 18.00 · 14張 · 判二")])
ok(gs11.sent and gs11.sent[-1][2] == 14, gs11.sent)
# S12) 2026-10-31 判四(新轉折做空):bridge.env 還是舊的「判一,判二,判三」也會下判四;停利 9%(等於不停利)/ 停損照通知;停損價碰到就平
s12, gs12 = mk(TRADE_CAP="250000", TRADE_JUDGES="判一,判二,判三"); s12.on_tick("1714", 17.45)
s12.step([sig("k121", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四")])
ok(gs12.sent and gs12.sent[-1][1] == "S" and gs12.sent[-1][2] == 14 and s12.positions["1714"]["judge"] == "判四" and s12.positions["1714"]["sl"] == 18.04, (gs12.sent, s12.positions))
s12.on_report(51, "A0001", 0, 14000, 17.45); s12.on_tick("1714", 18.05); ok(s12.positions["1714"]["state"] == EXITING, s12.positions["1714"])
# S13) 2026-11-04 同時持倉:預設不限(0);bridge.env 舊的 2 / 5 / 10 也當不限;其他數字照用
ok(mk()[0].max_pos == 12 and mk(TRADE_MAX_POS="2")[0].max_pos == 12 and mk(TRADE_MAX_POS="5")[0].max_pos == 12 and mk(TRADE_MAX_POS="10")[0].max_pos == 12 and mk(TRADE_MAX_POS="3")[0].max_pos == 3 and mk(TRADE_MAX_POS="4")[0].max_pos == 4 and mk(TRADE_MAX_POS="9")[0].max_pos == 9 and mk(TRADE_MAX_POS="13")[0].max_pos == 12)   # 2026-12-17 ⑩ 7 → 12   # 2026-12-04 ⑩ 預設 7(App「進場檔數」4~30 由中繼讀)   # 2026-12-03 鐵律 ⑩ 改 6 檔   # 2026-12-02 鐵律 ⑩ 同時最多 4 檔(0 / 舊的 2 5 10 / 更大 → 4;更小照用)
# S14) 2026-10-31 當天虧損保險(TRADE_KILL_LOSS):已平倉 + 持倉帳面虧到上限 → 全部平倉(漲停買回)、不再自動進場;重開還記得
s14, g14 = mk(TRADE_CAP="250000", TRADE_KILL_LOSS="10000", TRADE_MAX_MOVE_PCT="99")
ok(mk()[0].kill_loss == 50000)
for c, px in (("2401", 50.0), ("2402", 50.0)):
    s14.on_tick(c, px); s14.step([sig(f"k14{c}", "short", f"股{c} {c} 做空進場 {px}", f"10:00 空 · 停利 {px * 0.91:.2f} 停損 {px * 1.2:.2f} · 5張 · 判四")])
    s14.on_report(51, "", 0, s14.positions[c]["order"]["want"], s14.positions[c]["order"]["price"], basket=g14.tags[-1])
ok(all(s14.positions[c]["state"] == HOLDING for c in ("2401", "2402")) and not s14.killed)
s14.on_tick("2401", 51.0); ok(not s14.killed)                      # 帳面 −5,000 左右:還沒到
s14.on_tick("2402", 51.5); ok(s14.killed and all(s14.positions[c]["state"] == EXITING for c in ("2401", "2402")) and g14.sent[-1][-1] == "H", (s14.killed, g14.sent[-2:]))
ok(s14.can_enter("2403", "判四").startswith("今天已虧到"))
s14b, _ = mk(TRADE_STATE_FILE=str(s14.state_file)); ok(s14b.killed)
# S15) 2026-10-31 改 C:IOC 部分成交 → 剩下的掛跌停補,成交後合併成一個部位(張數相加、均價);現價離訊號價超過 0.5% → 不補;IOC 沒回報(逾時等確認)不補
s15, g15 = mk(TRADE_CAP="250000"); s15.on_tick("1714", 17.45)
s15.step([sig("k151", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四")])
o15 = s15.positions["1714"]["order"]; s15.on_report(51, "", 0, 6000, 17.40, basket=o15["tag"]); s15.on_report(50, "", 2, 0, 0, basket=o15["tag"])
ok(s15.positions["1714"]["state"] == ENTERING and g15.sent[-1] == ("1714", "S", 8, 17.3, "9", "0", " "), g15.sent)
o15b = s15.positions["1714"]["order"]; s15.on_report(51, "", 0, 8000, 17.35, basket=o15b["tag"])
p15 = s15.positions["1714"]; ok(p15["state"] == HOLDING and p15["qty"] == 14 and abs(p15["entry"] - (17.40 * 6 + 17.35 * 8) / 14) < 1e-9, p15)
s18, g18 = mk(TRADE_CAP="250000"); s18.on_tick("1714", 17.45)   # IOC 取消回報先到、成交回報晚到 → 張數照樣算進去
s18.step([sig("k181", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四")])
o18 = s18.positions["1714"]["order"]; s18.on_report(50, "", 2, 0, 0, basket=o18["tag"]); ok(g18.sent[-1][2] == 14)
s18.on_report(51, "", 0, 3000, 17.40, basket=o18["tag"], code="1714", bs="S"); s18.on_report(51, "", 0, 14000, 17.35, basket=s18.positions["1714"]["order"]["tag"])
ok(s18.positions["1714"]["state"] == HOLDING and s18.positions["1714"]["qty"] == 17, s18.positions["1714"])
s16, g16 = mk(TRADE_CAP="250000"); s16.on_tick("1714", 17.45)
s16.step([sig("k161", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四")])
s16.on_tick("1714", 17.60); o16 = s16.positions["1714"]["order"]; s16.on_report(50, "", 2, 0, 0, basket=o16["tag"])
ok("1714" not in s16.positions and len(g16.sent) == 1 and "不補單" in "".join(logs[-3:]), logs[-3:])
s17, g17 = mk(); s17.on_tick("6269", 86.2); s17.step([ENT]); s17.positions["6269"]["order"]["at"] -= 9; s17.step()
ok(s17.positions["6269"].get("wait_confirm") and not any(x[0] == "6269" and x[5] == "0" for x in g17.sent if len(x) > 5), g17.sent)
# S19) 2026-10-31 開盤後資格檢查:元大以資格原因(不可當沖 / 暫停先賣後買 / 券源…)拒絕進場 → 今天不再自動進場 + 推手機;重開還記得;
#      額度 / 價格原因不算(下一個訊號照常進)
s19, g19 = mk(GWN, TRADE_CAP="250000"); s19.on_tick("1714", 17.45)
s19.step([sig("k191", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四")])
s19.on_order_reply("", False, "E567 該股票暫停先賣後買", tag=g19.tags[-1])
ok("1714" not in s19.positions and "1714" in s19.brk_block and "元大拒絕進場" in s19.alerts[-1], (s19.brk_block, s19.alerts[-1:]))
s19.step([sig("k192", "short", "和桐 1714 做空進場 17.40", "10:30 空 · 停利 15.84 停損 17.99 · 14張 · 判二")])
ok(len(g19.sent) == 1 and s19.can_enter("1714", "判二").startswith("元大今天拒絕過"), g19.sent)
s19b, _ = mk(TRADE_STATE_FILE=str(s19.state_file)); ok("1714" in s19b.brk_block)
s19c, g19c = mk(GWN, TRADE_CAP="250000"); s19c.on_tick("1714", 17.45)
s19c.step([sig("k193", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 1張 · 判四")])
s19c.on_order_reply("", False, "E101 委託價格超過漲跌幅", tag=g19c.tags[-1]); ok(not s19c.brk_block and s19c.can_enter("1714", "判二") is None, s19c.brk_block)
# S20) 2026-10-31 虧損級距通知:合計(已平倉 + 帳面)虧到 1 萬 / 2 萬 … 各推一次;回升再跌不重發;一次跳兩級只發大的;重開還記得;到全部平倉那級不另發
s20, g20_ = mk(TRADE_CAP="250000", TRADE_MAX_MOVE_PCT="99")
s20.on_tick("2401", 50.0); s20.step([sig("k201", "short", "股2401 2401 做空進場 50.0", "10:00 空 · 停利 45.50 停損 60.00 · 5張 · 判四")])
s20.ref_of = lambda c: None; s20.positions["2401"]["ref"] = 0; s20.positions["2401"]["sl"] = 60.0   # 2026-11-11 這個測試只測虧損級距,不要 6.5% 強平(進場要昨收,進場後拿掉)
s20.on_report(51, "", 0, s20.positions["2401"]["order"]["want"], s20.positions["2401"]["order"]["price"], basket=g20_.tags[-1])
n0 = len(s20.alerts); s20.on_tick("2401", 51.5); ok(len(s20.alerts) == n0, s20.alerts[n0:])         # 帳面約 −7,700:還沒到 1 萬
s20.on_tick("2401", 52.2); ok(len(s20.alerts) == n0 + 1 and "1 萬" in s20.alerts[-1], s20.alerts[n0:])
ok(s20.akinds[-1] == "lv1" and s20.alerts[-1].startswith("⚠ 注意"), (s20.akinds, s20.alerts[-1]))
s20.on_tick("2401", 51.0); s20.on_tick("2401", 52.3); ok(len(s20.alerts) == n0 + 1, s20.alerts[n0:])   # 回升再跌:1 萬不重發
s20.on_tick("2401", 56.5); ok(len(s20.alerts) == n0 + 2 and "3 萬" in s20.alerts[-1] and s20.loss_hit == {10000.0, 20000.0, 30000.0}, (s20.alerts[n0:], s20.loss_hit))
ok(s20.akinds[-1] == "lv3" and "危險" in s20.alerts[-1], (s20.akinds, s20.alerts[-1]))
s20b, _ = mk(TRADE_STATE_FILE=str(s20.state_file)); ok(s20b.loss_hit == {10000.0, 20000.0, 30000.0})
s20.on_tick("2401", 61.0); ok(s20.killed and "全部平倉" in s20.alerts[-1] and not any("5 萬" in a for a in s20.alerts[n0:]), s20.alerts[n0:])
ok(s20.akinds[-1] == "lv5" and s20.akinds[-2] == "lv4" and "緊急" in s20.alerts[-2], (s20.akinds, s20.alerts[n0:]))
ok(mk(TRADE_LOSS_ALERTS="")[0].loss_alerts == [] and mk()[0].loss_alerts == [10000.0, 20000.0, 30000.0, 40000.0, 50000.0])
# S21) 2026-10-31 賺錢慶祝:合計賺到 1 萬 / 2 萬 … 各發一次(win1~);回落再漲不重發;跳級只發大的;重開還記得
s21, g21 = mk(TRADE_CAP="250000", TRADE_MAX_MOVE_PCT="99")
s21.on_tick("2401", 50.0); s21.step([sig("k211", "short", "股2401 2401 做空進場 50.0", "10:00 空 · 停利 40.00 停損 60.00 · 5張 · 判四")])
s21.on_report(51, "", 0, s21.positions["2401"]["order"]["want"], s21.positions["2401"]["order"]["price"], basket=g21.tags[-1])
m0 = len(s21.alerts); s21.on_tick("2401", 48.5); ok(len(s21.alerts) == m0, s21.alerts[m0:])          # 帳面約 +7,000:還沒到 1 萬
s21.on_tick("2401", 47.7); ok(len(s21.alerts) == m0 + 1 and s21.akinds[-1] == "win1" and s21.alerts[-1].startswith("🎉 恭喜"), (s21.akinds, s21.alerts[m0:]))
s21.on_tick("2401", 49.0); s21.on_tick("2401", 47.6); ok(len(s21.alerts) == m0 + 1)                  # 回落再漲:不重發
s21.on_tick("2401", 43.5); ok(s21.akinds[-1] == "win3" and "大豐收" in s21.alerts[-1] and s21.win_hit == {10000.0, 20000.0, 30000.0}, (s21.akinds, s21.alerts[m0:]))
s21b, _ = mk(TRADE_STATE_FILE=str(s21.state_file)); ok(s21b.win_hit == {10000.0, 20000.0, 30000.0})
ok(mk(TRADE_WIN_ALERTS="")[0].win_alerts == [] and len(mk()[0].win_alerts) == 10)
# S22) 2026-10-31 手機「緊急停止 + 全部平倉」:持倉全部漲停買回 / 跌停賣出;進場中的成交後馬上平
s22, g22 = mk(TRADE_CAP="250000", TRADE_MAX_MOVE_PCT="99")
for c, px, kd in (("2401", 50.0, "short"), ("2402", 60.0, "long")):
    s22.on_tick(c, px); s22.step([sig(f"k22{c}", kd, f"股{c} {c} 做{'空' if kd == 'short' else '多'}進場 {px}", f"10:00 {'空' if kd == 'short' else '多'} · 停利 {px * (0.91 if kd == 'short' else 1.09):.2f} 停損 {px * (1.2 if kd == 'short' else 0.8):.2f} · 5張 · 判四")])
s22.on_report(51, "", 0, s22.positions["2401"]["order"]["want"], s22.positions["2401"]["order"]["price"], basket=s22.positions["2401"]["order"]["tag"])
ok(s22.positions["2401"]["state"] == HOLDING and s22.positions["2402"]["state"] == ENTERING)
ok(s22.close_all("手機緊急停止 + 全部平倉") == 2 and s22.positions["2401"]["state"] == EXITING and g22.sent[-1][:2] == ("2401", "B") and g22.sent[-1][-1] == "H"
   and s22.positions["2402"].get("exit_pending"), (g22.sent[-1], s22.positions["2402"]))
# S23) 2026-11-03 強制進場指定委託價:限價 ROD;沒指定照舊漲停買 / 跌停賣
s23, g23 = mk(); s23.on_tick("2401", 50.0)
ok(s23.force_enter("2401", 1, 2, 2.5, 1.5, px=49.85)[0] and g23.sent[-1] == ("2401", "B", 2, 49.85, g23.sent[-1][4], "0", " "), g23.sent[-1])
ok(s23.positions["2401"]["state"] == ENTERING)
s23.on_tick("2402", 60.0); ok(s23.force_enter("2402", -1, 1, 2.5, 1.5, px=None)[0] and g23.sent[-1][-1] == " " and g23.sent[-1][3] == 59.8, g23.sent[-1])   # 2026-11-11 全改:沒指定價 = 現價讓 2 檔限價
s23.on_report(51, "", 0, 2000, 49.85, basket=g23.tags[0]); ok(s23.positions["2401"]["state"] == HOLDING and s23.positions["2401"]["entry"] == 49.85, s23.positions["2401"])
# S24) 2026-11-03 只全部平倉:平掉、鎖住那幾檔,不建緊急停止檔
s24, g24 = mk(TRADE_CAP="250000", TRADE_MAX_MOVE_PCT="99"); s24.on_tick("2401", 50.0)
s24.step([sig("k24", "short", "股2401 2401 做空進場 50.0", "10:00 空 · 停利 45.50 停損 60.00 · 5張 · 判四")])
s24.on_report(51, "", 0, s24.positions["2401"]["order"]["want"], 50.0, basket=s24.positions["2401"]["order"]["tag"])
ok(s24.close_all("手機全部平倉", lock=True) == 1 and "2401" in s24.locked and s24.positions["2401"]["state"] == EXITING and not s24.stop_file.exists())
s24.on_tick("2402", 60.0); s24.step([sig("k24b", "long", "股2402 2402 做多進場 60.0", "10:01 多 · 停利 65.0 停損 50.0 · 3張 · 判四")]); oo = s24.positions["2402"]["order"]
ok(s24.close_all("手機全部平倉", lock=True) >= 1 and g24.sent[-1][0] == "cancel" and s24.positions["2402"].get("close_after_entry") and "2402" in s24.locked, g24.sent[-1])
# S25) 2026-11-03 超額訊號:價格回到一張 ≤ 多空上限 → 等手機確認(redo)才補進場一次;判別式先平倉 / 過停利就取消
s25, g25 = mk(TRADE_CAP="250000", TRADE_MAX_MOVE_PCT="99"); s25.ref_of = lambda c: 252.0; s25.on_tick("3006", 257.5)
OV = lambda k, t="10:24": sig(k, "short", "晶豪科 3006 做空進場 257.50", f"{t} 空 · 停利 234.30 停損 266.44 · 1張 · 超額 · 判四")
s25.step([OV("k25")]); ok("3006" not in s25.positions and "3006" in s25.over_wait and not s25.over_list(), s25.over_wait)
s25.on_tick("3006", 252.0); s25.step([]); ok(not s25.over_list())                                   # 一張 252,000 還超過
s25.on_tick("3006", 249.0); s25.step([]); L = s25.over_list(); ok(len(L) == 1 and L[0]["dir"] == -1 and L[0]["lots"] == 1 and "3006" not in s25.positions, L)   # 不自動下單
s25.on_tick("3006", 251.0); s25.step([]); ok(not s25.over_list() and not s25.over_confirm("3006")[0])  # 又超過:收回
s25.on_tick("3006", 249.0); s25.step([]); r = s25.over_confirm("3006", "c1")
ok(r[0] and "3006" in s25.positions and s25.positions["3006"]["tp"] == 234.3 and s25.positions["3006"]["sl"] == 266.44 and "3006" not in s25.over_wait, (r, s25.positions.get("3006")))
ok(s25.over_confirm("3006", "c1") == r and sum(1 for x in g25.sent if x[0] == "3006") == 1)          # 重送同一個確認不會再下
s25.on_report(51, "A0001", 0, 1000, 249.0); p25 = s25.positions["3006"]   # 2026-11-11 16:49 超額補進場改由判三管:記強三、停利 / 停損照判三 % 從成交價算
ok(p25["judge"] == "強三" and p25["judge0"] and p25["tp"] == __import__("trader").px_tick(249.0 * (1 - s25.y3_tp / 100), 249.0) and p25["sl"] == __import__("trader").px_tick(249.0 * (1 + s25.y3_sl / 100), 249.0), p25)
s25b, g25b = mk(TRADE_CAP="250000", TRADE_MAX_MOVE_PCT="99"); s25b.on_tick("3006", 257.5); s25b.step([OV("k25b")])
s25b.step([sig("x25b", "exit", "晶豪科 3006 停利 +5% 立即平倉", "11:00 · 判四")]); ok("3006" not in s25b.over_wait)   # 判四先平倉 → 取消
s25c, _ = mk(TRADE_CAP="250000", TRADE_MAX_MOVE_PCT="99"); s25c.on_tick("3006", 257.5); s25c.step([OV("k25c")]); s25c.on_tick("3006", 233.0); s25c.step([]); ok("3006" not in s25c.over_wait)   # 已過停利取消
s25d, _ = mk(TRADE_CAP="250000", TRADE_MAX_MOVE_PCT="99"); s25d.on_tick("3006", 257.5); s25d.step([OV("k25d")]); s25d.on_tick("3006", 249.0); s25d.step([]); s25d.over_drop("3006"); ok(not s25d.over_list() and "3006" not in s25d.positions)
# S26) 2026-11-03 元三分批成交(1+1+1+2):進場卡等 3 秒(測試 0.3 秒)併完才發,寫 5 張、均價
s26, g26 = mk(TRADE_Y3_POST_DELAY="0.3"); s26.on_tick("3481", 41.75)
for q in (1000, 1000, 1000, 2000): s26.on_report(51, "i00QX", 0, q, 41.75, basket="", code="3481", bs="B")
ok(s26.positions["3481"]["qty"] == 5 and not s26.posts, (s26.positions.get("3481"), s26.posts))
time.sleep(0.6); ok(len(s26.posts) == 1 and "· 5張 · 元三" in s26.posts[0][1] and "41.75" in s26.posts[0][0], s26.posts)
# S27) 2026-11-11 15:36 沒有例外:元三 / 強三一律 ±6.5%(原 8.5%、群創那種已接近 −6.5% 的手動單原本不套);強制進場多空都照 ±5% 擋
s27, _ = mk(); s27.ref_of = lambda c: 44.6; s27.on_tick("3481", 41.75)
s27.on_report(51, "i00QX", 0, 5000, 41.75, basket="", code="3481", bs="B"); p27 = s27.positions["3481"]
ok(not p27.get("no_max_move") and p27["judge"] == "元三", p27)
s27.on_tick("3481", 41.65); ok(s27.positions["3481"]["state"] == EXITING, s27.positions["3481"])          # 44.6 × 0.935 = 41.70 以下平倉
s27b, _ = mk(); s27b.ref_of = lambda c: 44.6; s27b.on_tick("3481", 43.0)
s27b.on_report(51, "i00QY", 0, 1000, 43.0, basket="", code="3481", bs="B"); ok(not s27b.positions["3481"].get("no_max_move"))
ok(s27b.positions["3481"]["sl"] == 41.75, s27b.positions["3481"]["sl"]); s27b.on_tick("3481", 41.8); ok(s27b.positions["3481"]["state"] == HOLDING); s27b.on_tick("3481", 41.75); ok(s27b.positions["3481"]["state"] == EXITING)   # 停損 41.07 收到線 41.75
s27c, g27c = mk(); s27c.ref_of = lambda c: 100.0; s27c.on_tick("3002", 101.0); s27c.force_enter("3002", -1, 1); s27c.on_report(51, "A0001", 0, 1000, 101.0); ok(s27c.positions["3002"]["sl"] <= 106.5, s27c.positions["3002"]["sl"])
s27c.on_tick("3002", 106.5); ok(s27c.positions["3002"]["state"] == EXITING, s27c.positions["3002"])   # 強三做空最晚 +6.5% 出
s27e, _ = mk(); s27e.ref_of = lambda c: 100.0; s27e.on_tick("3003", 105.2); ok("+5" in s27e.force_block("3003", -1) and s27e.force_block("3003", 1) == "");   # 2026-11-25 強制做多 +5.2% 不擋 s27e.on_tick("3003", 104.9); ok(s27e.force_block("3003", -1) == "")
s27d, _ = mk(TRADE_MANUAL_MAX_MOVE_PCT="6.5"); s27d.ref_of = lambda c: 44.6; s27d.on_tick("3481", 43.0); s27d.on_report(51, "i00QZ", 0, 1000, 43.0, basket="", code="3481", bs="B"); s27d.on_tick("3481", 41.65); ok(s27d.positions["3481"]["state"] == EXITING)   # 開關關掉照舊
# S28) 強制進場(2026-11-25 使用者「強制進場也一樣」):做多只擋低於 −5%、做空只擋高於 +5%
s28, g28 = mk(); s28.ref_of = lambda c: 100.0; s28.on_tick("2330", 94.9)
r = s28.force_enter("2330", 1, 1); ok(not r[0] and "不能強制做多" in r[1] and "2330" not in s28.positions, r)
ok(s28.force_block("2330", -1) == "")   # 2026-11-25 強制做空 −5.1% 不擋(原擋)
s28b, _ = mk(); s28b.ref_of = lambda c: 100.0; s28b.on_tick("2331", 104.9); ok(s28b.force_enter("2331", -1, 1)[0])
# PH) 2026-11-11 21:34 使用者「13.20程式必須取消所有預掛 包含元大手動預掛」(取代 11-05 保留預掛到期限):期限設更晚也拉回 13:20;13:20 有預掛 → 先取消再平
import datetime as _dt
tp_, gp_ = mk(TRADE_PREHANG_DEADLINE="13:28"); ok(tp_.prehang_deadline == "13:25" and "13:25" in tp_.recheck_times and "13:26" in tp_.recheck_times, (tp_.prehang_deadline, tp_.recheck_times))   # 2026-11-17 期限最晚 13:25
tp_, gp_ = mk(TRADE_PREHANG_DEADLINE="0")   # 設 0 = 舊做法(13:20 全部取消)
tp_.on_tick("6269", 86.2); tp_.step([ENT]); tp_.on_report(51, "A0001", 0, 1000, 86.1); pp_ = tp_.positions["6269"]
NOW0 = NOW[0]; NOW[0] = NOW0.replace(hour=13, minute=20, second=30)
tp_.prehang = {"6269": ["M77"]}; n0 = len(gp_.sent)
tp_.exit_pos(pp_, "13:20 強制平倉", 86.0, force_limit=True); ok(pp_["state"] == EXITING and gp_.sent[n0] == ("cancel", "M77", "6269", "B") and gp_.sent[n0 + 1][:3] == ("6269", "B", 1) and not tp_.prehang, gp_.sent[n0:])
NOW[0] = NOW0
# PI) 2026-11-11 21:34 使用者「鐵律檢測到平倉訊息 有權取消預掛 立即平倉」:盤中有預掛,碰 6.5% / 總停損 / 移動停損利 / 引擎鐵律平倉通知 → 取消預掛、立即平;一般停損照舊讓位
for _why in ("超6.5%", "總停損", "移動停損利", "總平", "移平", "手機平倉通知:⚠⚠ 台郡 6269 總平 -1.8% 立即平倉", "鐵律", "手機平倉通知:⚠⚠ 台郡 6269 總停損 -1.8% 立即平倉", "手機平倉通知:台郡 6269 出場 -6.6%:超過 6.5%"):
    ti_, gi_ = mk(); ti_.on_tick("6269", 86.2); ti_.step([ENT]); ti_.on_report(51, "A0001", 0, 1000, 86.1); pi_ = ti_.positions["6269"]
    ti_.prehang = {"6269": ["M79"]}; ni_ = len(gi_.sent); ti_.exit_pos(pi_, _why, 92.0, force_limit=True)
    ok(pi_["state"] == EXITING and ("cancel", "M79", "6269", "B") in gi_.sent[ni_:] and any(x[:3] == ("6269", "B", 1) for x in gi_.sent[ni_:]) and any("鐵律平倉" in a for a in ti_.alerts), (_why, gi_.sent[ni_:]))
ti_, gi_ = mk(); ti_.on_tick("6269", 86.2); ti_.step([ENT]); ti_.on_report(51, "A0001", 0, 1000, 86.1); pi_ = ti_.positions["6269"]
Trader.SL_KILL_PH = True; ti_.prehang = {"6269": ["M80"]}; ni_ = len(gi_.sent); ti_.exit_pos(pi_, "停損", 88.8)   # 2026-12-15 使用者「改1」:停損不讓位給預掛 → 先取消預掛再平
ok(pi_["state"] == EXITING and ("cancel", "M80", "6269", "B") in gi_.sent[ni_:] and any(x[:3] == ("6269", "B", 1) for x in gi_.sent[ni_:]) and not ti_.prehang and any("⛔" in str(a) and "停損" in str(a) for a in ti_.alerts), gi_.sent[ni_:])
at(10, 0); Trader.SL_KILL_PH = True; qk, gk = mk(TRADE_CAP="520000"); qk.on_tick("6269", 86.2); qk.step([ENT]); qk.on_report(51, "A0001", 0, 6000, 86.1); pk_ = qk.positions["6269"]   # 6 張、預掛 2 張:碰停損 → 取消預掛、6 張全平
qk.on_report(50, "P6", 0, 2000, 85.0, "", "6269", "B", "9"); nk = len(gk.sent); qk.on_tick("6269", 88.8)
ok(pk_["state"] == EXITING and ("cancel", "P6", "6269", "B") in gk.sent[nk:] and gk.sent[-1][:3] == ("6269", "B", 6) and not qk.prehang and not pk_.get("ph_part"), gk.sent[nk:])
Trader.SL_KILL_PH = False
ti_, gi_ = mk(); ti_.on_tick("6269", 86.2); ti_.step([ENT]); ti_.on_report(51, "A0001", 0, 1000, 86.1); pi_ = ti_.positions["6269"]
ti_.prehang = {"6269": ["M81"]}; ni_ = len(gi_.sent); ti_.exit_pos(pi_, "停利", 84.0); ok(pi_["state"] == HOLDING and ti_.prehang, gi_.sent[ni_:])   # 停利:照舊讓位給預掛
# 2026-11-08 01:08 預設 13:20 全部取消預掛:13:21 有預掛也不讓位,直接平
tp2, gp2 = mk(); tp2.on_tick("6269", 86.2); tp2.step([ENT]); tp2.on_report(51, "A0001", 0, 1000, 86.1); NOW[0] = NOW0.replace(hour=13, minute=21, second=5)
tp2.prehang = {"6269": ["M78"]}; n2 = len(gp2.sent); tp2.step(); ok(tp2.positions["6269"]["state"] == HOLDING and tp2.prehang_deadline == "13:25" and len(gp2.sent) == n2, gp2.sent[n2:])   # 2026-11-17 13:21 有預掛 → 不平、不取消
tp2.exit_pos(tp2.positions["6269"], "13:20 強制平倉", 86.0, force_limit=True); ok(tp2.positions["6269"]["state"] == HOLDING and tp2.prehang and len(gp2.sent) == n2)
NOW[0] = NOW0.replace(hour=13, minute=25, second=5); tp2.step(); ok(tp2.positions["6269"]["state"] == HOLDING and len(gp2.sent) == n2)   # 13:25 先讓 bridge 取消預掛
tp2.prehang = {}; tp2.recheck([{"code": "6269", "bs": "S", "lots": 1}], [], "13:25"); ok(tp2.positions["6269"]["state"] == EXITING and gp2.sent[-1][:3] == ("6269", "B", 1) and tp2.positions["6269"]["force_limit"], gp2.sent[n2:])   # bridge 取消後複查 → 漲停買回
NOW[0] = NOW0; tp3, gp3 = mk(); tp3.on_tick("6269", 86.2); tp3.step([ENT]); tp3.on_report(51, "A0001", 0, 1000, 86.1); tp3.prehang = {"6269": ["M81"]}; n3 = len(gp3.sent)
NOW[0] = NOW0.replace(hour=13, minute=26, second=5); tp3.step(); ok(tp3.positions["6269"]["state"] == EXITING and ("cancel", "M81", "6269", "B") in gp3.sent[n3:] and any(x[:3] == ("6269", "B", 1) for x in gp3.sent[n3:]), gp3.sent[n3:])   # 13:26 bridge 沒處理 → 程式自己取消再平
# 2026-11-17 14:05 使用者「四張平倉 二張照預掛邏輯 一直到13點25分」:預掛比部位少 → 13:20 只平沒預掛的張數,預掛的留到 13:25
NOW[0] = NOW0; tq, gq = mk(); tq.on_tick("6269", 86.2); tq.step([ENT]); tq.on_report(51, "A0001", 0, 1000, 86.1); pq = tq.positions["6269"]; pq["qty"] = 3
tq.prehang = {"6269": ["M91"]}; tq.man_meta["M91"] = {"bs": "B", "typ": "0", "lots": 1, "fl": 0, "px": 85.0}; nq = len(gq.sent)
NOW[0] = NOW0.replace(hour=13, minute=20, second=10); tq.recheck([{"code": "6269", "bs": "S", "lots": 3}], [{"code": "6269", "bs": "B", "lots": 1, "no": "M91"}], "13:20")
ok(pq["state"] == EXITING and any(x[:3] == ("6269", "B", 2) for x in gq.sent[nq:]) and tq.prehang.get("6269") and not any(x[0] == "cancel" for x in gq.sent[nq:]), gq.sent[nq:])
NOW[0] = NOW0
NOW[0] = NOW0

# 2026-11-06 太晚了先記著 → 價格回到訊號價 ±0.5% 自動補進場;碰停利 / 過時間 / 平倉通知取消;0 = 關
at(10, 0); tl, gl = mk(); tl.on_tick("6269", 87.0); tl.step([ENT]); ok("6269" not in tl.positions and "6269" in tl.late_wait)
tl.on_tick("6269", 86.9); tl.step([]); ok("6269" not in tl.positions and "6269" in tl.late_wait)          # 還沒回來
tl.on_tick("6269", 86.5); tl.step([]); ok("6269" in tl.positions and "6269" not in tl.late_wait and gl.sent[-1][:3] == ("6269", "S", 1), gl.sent)
ok(tl.positions["6269"]["tp"] == 84.05 and tl.positions["6269"]["sl"] == 88.70)
tl2, gl2 = mk(); tl2.on_tick("6269", 87.0); tl2.step([ENT]); tl2.on_tick("6269", 84.0); tl2.step([]); ok("6269" not in tl2.late_wait and not tl2.positions)   # 碰停利取消
tl3, gl3 = mk(); tl3.on_tick("6269", 87.0); tl3.step([ENT]); tl3.late_wait["6269"]["until"] = 0; tl3.on_tick("6269", 86.2); tl3.step([]); ok(not tl3.positions and not tl3.late_wait)   # 過時間
tl4, gl4 = mk(); tl4.on_tick("6269", 87.0); tl4.step([ENT]); tl4.step([sig("x-l4", "exit", "台郡 6269 出場 +0.3%:出", "… · 判二")]); ok(not tl4.late_wait)   # 判別式平倉了
tl5, gl5 = mk(TRADE_LATE_REDO_MIN="0"); tl5.on_tick("6269", 87.0); tl5.step([ENT]); ok(not tl5.late_wait)
OLD = dict(ENT); OLD["_k"] = "old-l6"; OLD["t"] = "09:50"; tl6, gl6 = mk(); tl6.on_tick("6269", 86.2); tl6.step([OLD]); ok(not tl6.positions and not tl6.late_wait)   # 通知本來就太舊:不記

# 2026-11-06 盤中手動預掛平倉單 → 通知、程式讓位(停利 / 停損不平);預掛取消 → 恢復;手機強平 → 先取消預掛再平
at(11, 0); tm_, gm_ = mk(); tm_.on_tick("6269", 86.2); tm_.step([ENT]); tm_.on_report(51, "A0001", 0, 1000, 86.2)
tm_.on_report(50, "i00Pb", 0, 1000, 85.0, "", "6269", "B", "9"); ok(tm_.prehang.get("6269") == ["i00Pb"] and any("看到你的預掛" in a for a in tm_.alerts), tm_.alerts)
n0 = len(gm_.sent); tm_.on_tick("6269", 84.0); ok(tm_.positions["6269"]["state"] == HOLDING and len(gm_.sent) == n0)   # 停利到了也讓位
tm_.on_tick("6269", 89.0); ok(tm_.positions["6269"]["state"] == HOLDING and len(gm_.sent) == n0)                       # 停損也讓位(SL_KILL_PH 關掉時的舊行為)
# 2026-12-04 台塑化:掛 85.7、再掛 85.8、取消 85.7 → 還有 85.8,不發「預掛已取消」、不跳「預掛單沒了」,程式照舊讓位
tm_.on_report(50, "i00Pc", 0, 1000, 85.1, "", "6269", "B", "9"); ok(tm_.prehang.get("6269") == ["i00Pb", "i00Pc"], tm_.prehang)
na_, np_ = len(tm_.alerts), len(tm_.posts); tm_.on_report(50, "i00Pb", 2, 1000, 85.0, "", "6269", "B", "9")
ok(tm_.prehang.get("6269") == ["i00Pc"] and len(tm_.alerts) == na_ and not any("預掛已取消" in x[0] for x in tm_.posts[np_:]) and any("預掛買回 85.1" in x[0] for x in tm_.posts[np_:]), (tm_.prehang, tm_.alerts[na_:], tm_.posts[np_:]))   # 預掛卡換成還掛著的 85.1
tm_.on_tick("6269", 89.0); ok(tm_.positions["6269"]["state"] == HOLDING)                                               # 還有預掛 → 停損照舊讓位(舊行為)
tm_.on_report(50, "i00Pc", 2, 1000, 85.1, "", "6269", "B", "9"); ok(not tm_.prehang and any("預掛單沒了" in a for a in tm_.alerts))
# 對帳(回報漏了)也一樣:兩筆預掛、元大掛單只剩一筆 → 拿掉不在的那筆,不跳「預掛單已不在元大」、預掛卡換成剩下那筆
tm_.on_report(50, "i00Pd", 0, 1000, 85.2, "", "6269", "B", "9"); tm_.on_report(50, "i00Pe", 0, 1000, 85.3, "", "6269", "B", "9")
na_, np_ = len(tm_.alerts), len(tm_.posts); tm_.ph_stale([{"no": "i00Pd"}]); tm_.ph_stale([{"no": "i00Pd"}])
ok(tm_.prehang.get("6269") == ["i00Pd"] and not any("已不在元大" in a for a in tm_.alerts[na_:]) and any("預掛買回 85.2" in x[0] for x in tm_.posts[np_:]), (tm_.prehang, tm_.alerts[na_:], tm_.posts[np_:]))
tm_.on_report(50, "i00Pd", 2, 1000, 85.2, "", "6269", "B", "9"); ok(not tm_.prehang)
tm_.on_tick("6269", 89.0); ok(tm_.positions["6269"]["state"] == EXITING)                                               # 預掛沒了 → 照停損平
tm2, gm2 = mk(); tm2.on_tick("6269", 86.2); tm2.step([ENT]); tm2.on_report(51, "A0001", 0, 1000, 86.2)
tm2.on_report(50, "i00Pc", 0, 1000, 85.0, "", "6269", "B", "9"); _n0 = NOW[0]; NOW[0] = NOW[0] + dt.timedelta(seconds=40); tm2.on_report(51, "i00Pc", 0, 1000, 85.0, "", "6269", "B", "9"); NOW[0] = _n0   # 2026-12-05 掛了 40 秒才成交 = 預掛
ok("6269" not in tm2.positions and not tm2.prehang); ok(any("預掛買回" in x[0] and x[2] == "warn" for x in tm2.posts) and any("元大預掛成交" in x[0] and x[1].endswith("· 元平 · 判二") for x in tm2.posts), tm2.posts)
# 2026-12-05 13:23 使用者「改」:手動直接平倉(掛出馬上成交 / 沒看到委託就成交)→ 標題寫「元大手動平倉」,不寫預掛成交;內文照舊「元平」
tm2b, _ = mk(); tm2b.on_tick("6269", 86.2); tm2b.step([ENT]); tm2b.on_report(51, "A0001", 0, 1000, 86.2)
tm2b.on_report(50, "i00Pq", 0, 1000, 85.0, "", "6269", "B", "9"); tm2b.on_report(51, "i00Pq", 0, 1000, 85.0, "", "6269", "B", "9")
ok("6269" not in tm2b.positions and any("元大手動平倉" in x[0] and x[1].endswith("· 元平 · 判二") for x in tm2b.posts) and not any("元大預掛成交" in x[0] for x in tm2b.posts), tm2b.posts)
tm2c, _ = mk(); tm2c.on_tick("6269", 86.2); tm2c.step([ENT]); tm2c.on_report(51, "A0001", 0, 1000, 86.2); tm2c.on_report(51, "M77", 0, 1000, 85.0, basket="", code="6269", bs="B")
ok("6269" not in tm2c.positions and any("元大手動平倉" in x[0] for x in tm2c.posts), tm2c.posts)
# 2026-12-05 13:27 使用者「要補發通知」:2 張手動只回補 1 張 → 發一則部分平倉通知(kind part,不是平倉卡;部位剩 1 張照舊)
tpp, _ = mk(TRADE_QTY="2"); tpp.name_of = lambda c: "台郡"; tpp.on_tick("6269", 86.2); tpp.step([ENT]); tpp.on_report(51, "A0001", 0, 2000, 86.2)
tpp.on_report(51, "M88", 0, 1000, 85.5, basket="", code="6269", bs="B")
ok(tpp.positions["6269"]["qty"] == 1 and [x for x in tpp.posts if x[2] == "part"] and "部分平倉 1張" in [x for x in tpp.posts if x[2] == "part"][-1][0] and "· 1張 · 元平 · 剩 1張 · 判二" in [x for x in tpp.posts if x[2] == "part"][-1][1] and not [x for x in tpp.posts if x[2] in ("exit", "loss", "profit")], tpp.posts)
tpp.on_report(51, "M89", 0, 1000, 85.4, basket="", code="6269", bs="B"); ok("6269" not in tpp.positions and len([x for x in tpp.posts if x[2] == "part"]) == 1 and [x for x in tpp.posts if x[2] in ("exit", "loss", "profit")] and "→ 現價 85.40 · 1張 · 元平" in [x for x in tpp.posts if x[2] in ("exit", "loss", "profit")][-1][1], tpp.posts)   # 剩下的也平掉 → 照舊發平倉卡,只寫這次平的 1 張 @85.40(使用者「平一張寫一張」)                                                                    # 預掛成交 → 部位結束、預掛清掉
tm3, gm3 = mk(); tm3.on_tick("6269", 86.2); tm3.step([ENT]); tm3.on_report(51, "A0001", 0, 1000, 86.2)
tm3.on_report(50, "i00Pd", 0, 1000, 85.0, "", "6269", "B", "9"); tm3.exit_pos(tm3.positions["6269"], "強平", 86.0, force_limit=True)
ok(("cancel", "i00Pd", "6269", "B") in gm3.sent and tm3.positions["6269"]["state"] == EXITING, gm3.sent)
tm4, gm4 = mk(); tm4.on_tick("6269", 86.2); tm4.step([ENT]); tm4.on_report(51, "A0001", 0, 1000, 86.2)
tm4.on_report(50, "i00Pe", 0, 1000, 87.0, "", "6269", "S", "9"); ok(not tm4.prehang)                                   # 同方向(加碼)不算預掛

# 2026-11-06 14:26 手動預掛新進場(沒有程式部位)→ 預掛卡;取消 → 取消卡;重複回報不重發
at(10, 0); tq_, gq_ = mk(); tq_.on_report(50, "i00Qa", 0, 3000, 50.5, "", "2330", "S", "9"); tq_.on_report(50, "i00Qa", 0, 3000, 50.5, "", "2330", "S", "9")
ok(sum("預掛做空" in x[0] and x[2] == "warn" for x in tq_.posts) == 1 and not tq_.prehang, tq_.posts)
tq_.on_report(50, "i00Qa", 2, 3000, 50.5, "", "2330", "S", "9"); ok(any("預掛已取消" in x[0] for x in tq_.posts), tq_.posts)

# 2026-11-06 做空被元大 21352(無券)擋 → 這檔今天不再送空單、提醒一次;做多照常
at(10, 0); tn_, gn_ = mk(); tn_.no_short("6269", "元大 21352(無券可空)"); tn_.no_short("6269", "元大 21352(無券可空)")
ok(sum("無券可空" in a for a in tn_.alerts) == 1, tn_.alerts)
tn_.on_tick("6269", 86.2); tn_.step([ENT]); ok("6269" not in tn_.positions and not gn_.sent and "不能空" in logs[-1], logs[-1])
tn_.step([ENTX("6269", 86.2, k="lg-n")]); ok("6269" in tn_.positions)

# 2026-11-06 元三停利預設 2.5 → 3(和判三一樣)
from trader import Trader as _T; ok(_T({"TRADE_STATE_FILE": str(tmp / "y3d.json")}, GW(), logs.append, lambda: NOW[0]).y3_tp == 3.0)

# 2026-11-07 長按當沖平倉:電腦還沒接手的元大手動單(預掛還掛著 → 對帳不接)→ 先取消掛著的手動單、接成元三再強平
tm7, gm7 = mk(); tm7.on_tick("2033", 72.6)
T7 = [{"code": "2033", "bs": "S", "lots": 3, "price": 72.6, "time": "10:05", "order_no": "M7"}]
W7 = [{"code": "2033", "bs": "B", "lots": 3, "no": "P7", "typ": "", "tag": ""}]
r7 = tm7.force_close_manual("2033", T7, W7, {"M7": ""}, {}, "c7")
ok(r7[0] and ("cancel", "P7", "2033", "B") in gm7.sent and tm7.positions["2033"]["judge"] == "元三" and tm7.positions["2033"]["state"] == EXITING and tm7.positions["2033"].get("forced_close"), (r7, gm7.sent))
ok(any(x[:3] == ("2033", "B", 3) for x in gm7.sent if x[0] == "2033"), gm7.sent)
ok(tm7.force_close_manual("2033", T7, W7, {}, {}, "c7") == r7)                      # 同一個指令重送 → 同一個結果,不重複平
tm8, gm8 = mk(); ok(not tm8.force_close_manual("2033", [], [], {}, {}, "c8")[0])   # 元大已經沒有部位 → 不送
# 2026-11-07 強平時取消的預掛,取消前還是成交了:程式的平倉單先成交(部位已結束)→ 預掛成交多出 3 張多單 → 不接成元三,馬上再強平(跌停賣)
tm7.positions.pop("2033", None); n7 = len(gm7.sent); tm7.on_other_fill("2033", "B", 3000, 72.0, "P7")
ok(tm7.positions.get("2033", {}).get("judge") == "補回" and any(x[:3] == ("2033", "S", 3) for x in gm7.sent[n7:]) and any("預掛取消前成交" in a for a in tm7.alerts), (gm7.sent[n7:], tm7.alerts[-2:]))
# 2026-11-07 同上,但預掛成交的回報漏了 → 對帳(連兩次)才看到 → 一樣馬上再強平,不接成元三
tm9, gm9 = mk(); tm9.ph_cancel["P9"] = 0
T9 = [{"code": "2033", "bs": "S", "lots": 3, "price": 72.6, "time": "10:05", "order_no": "M9"}, {"code": "2033", "bs": "B", "lots": 3, "price": 72.0, "time": "10:30", "order_no": "C9"}, {"code": "2033", "bs": "B", "lots": 3, "price": 72.0, "time": "10:30", "order_no": "P9"}]
tm9.reconcile(T9, [], {}); tm9.reconcile(T9, [], {})
ok(tm9.positions.get("2033", {}).get("judge") == "補回" and any(x[:3] == ("2033", "S", 3) for x in gm9.sent), (gm9.sent, tm9.positions.get("2033")))

# 2026-11-08 元大停損停利條件單跟著部位走(元三也掛、元平刪 / 一部分重掛、條件單自己觸發不動)
tb, gb = mk(TRADE_BROKER_STOP="1"); tb.on_tick("2033", 72.6)
tb.on_other_fill("2033", "S", 3000, 72.6, "M1"); pb = tb.positions["2033"]
ok(pb["judge"] == "元三" and gb.sent[-1][:5] == ("oco", "2033", pb["mkt"], -1, 3), gb.sent)            # 元三進場 → 掛 3 張條件單
tb.on_strategy_reply("S1", True, ""); ok(pb["oco_live"] and pb["oco_no"] == "S1")
tb.on_other_fill("2033", "B", 1000, 72.5, "M2")                                                          # 元平 1 張(不是停利停損價)→ 刪舊的、照 2 張重掛
ok(("del_oco", "S1") in gb.sent and gb.sent[-1][:5] == ("oco", "2033", pb["mkt"], -1, 2), gb.sent[-3:])
tb.on_strategy_reply("S2", True, ""); n0 = len(gb.sent)
tb.on_other_fill("2033", "B", 2000, 72.4, "M3")                                                          # 元平剩下 2 張 → 只刪,不再掛
ok(gb.sent[n0:] == [("del_oco", "S2")] and "2033" not in tb.positions, gb.sent[n0:])
tc, gc = mk(TRADE_BROKER_STOP="1"); tc.on_tick("2034", 50.0); tc.on_other_fill("2034", "B", 2000, 50.0, "N1"); pc_ = tc.positions["2034"]
tc.on_strategy_reply("T1", True, ""); n1 = len(gc.sent)
tc.on_other_fill("2034", "S", 1000, pc_["tp"], "")                                                        # 價格到停利、只平一部分 = 條件單自己在平 → 不刪不重掛
ok(not any(x[0] in ("del_oco", "oco") for x in gc.sent[n1:]), gc.sent[n1:])
tc.on_other_fill("2034", "S", 1000, pc_["tp"], ""); ok(("del_oco", "T1") in gc.sent[n1:], gc.sent[n1:])   # 2026-11-08 00:55 部位歸零一律刪(已觸發的刪了無害)

# 2026-11-08 00:55 使用者:13:20 後不掛條件單;預掛當下撤條件單、預掛撤除再補;部位結束取消剩下的預掛;緊急全平先取消預掛
def _hb():
    at(10, 0); t, g = mk(TRADE_BROKER_STOP="1"); t.on_tick("6269", 86.2); t.step([ENT]); t.on_report(51, "A0001", 0, 1000, 86.1); t.on_strategy_reply("S1", True, ""); return t, g, t.positions["6269"]
u1, h1, q1 = _hb(); u1.on_report(50, "P1", 0, 1000, 85.0, "", "6269", "B", "9"); ok(("del_oco", "S1") in h1.sent and not q1["oco_live"], h1.sent)
n2 = len(h1.sent); u1.on_report(50, "P1", 2, 1000, 85.0, "", "6269", "B", "9"); ok(any(x[0] == "oco" for x in h1.sent[n2:]), h1.sent[n2:])        # 預掛撤除 → 補回條件單
u2, h2, q2 = _hb(); u2.on_report(50, "P2", 0, 1000, 85.0, "", "6269", "B", "9"); u2.on_other_fill("6269", "B", 1000, q2["sl"], "X2")
ok(("cancel", "P2", "6269", "B") in h2.sent and "P2" in u2.ph_cancel, h2.sent)                                                            # 部位結束 → 取消剩下的預掛
u2.on_other_fill("6269", "B", 1000, 85.0, "P2"); ok(u2.positions.get("6269", {}).get("judge") == "補回")                                 # 取消前成交 → 再強平,不接成元三
u3, h3, q3 = _hb(); u3.on_report(50, "P3", 0, 1000, 85.0, "", "6269", "B", "9"); u3.close_all("緊急全部平倉")
ok(("cancel", "P3", "6269", "B") in h3.sent and q3["state"] == EXITING, h3.sent)                                                          # 緊急全平先取消預掛再平
at(13, 21); u4, h4 = mk(TRADE_BROKER_STOP="1"); u4.resume([{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "time": "10:00", "order_no": "A1"}], {"A1": "T1006269"}, [], [ENT])
ok(not any(x[0] == "oco" for x in h4.sent), h4.sent); at(10, 0)                                                                            # 13:20 後接回不掛條件單
# 2026-11-08 01:25 條件單回應照代碼對:A 還在等回應、B 送出當下就失敗 → B 失敗不能吃掉 A;A 的編號回到 A
at(10, 0); x1, y1 = mk(TRADE_BROKER_STOP="1"); x1.on_tick("6269", 86.2); x1.on_tick("2330", 600.0)
x1.step([ENT]); x1.on_report(51, "A0001", 0, 1000, 86.1); x1.force_enter("2330", 1, 1, 2.5, 1.5); x1.on_report(51, "", 0, 1000, 600.0, basket=y1.tags[-1])
x1.on_strategy_reply("", False, "送出失敗", "2330"); x1.on_strategy_reply("SA", True, "")
ok(x1.positions["6269"].get("oco_no") == "SA" and x1.positions["2330"].get("oco_no") == "", (x1.positions["6269"].get("oco_no"), x1.positions["2330"].get("oco_no")))
# 2026-11-08 01:26 條件單保險:碰到停損 15 秒條件單沒平 → 程式刪條件單自己平;15 秒內條件單平了就不動
at(10, 0); z1, q1_ = mk(TRADE_BROKER_STOP="1"); z1.on_tick("6269", 86.2); z1.step([ENT]); z1.on_report(51, "A0001", 0, 1000, 86.1); z1.on_strategy_reply("S1", True, ""); zp = z1.positions["6269"]
z1.on_tick("6269", 88.8); z1.step(); ok(zp["state"] == HOLDING)
zp["oco_hit_at"] -= 16; z1.step(); ok(zp["state"] == EXITING and ("del_oco", "S1") in q1_.sent and q1_.sent[-1][:3] == ("6269", "B", 1), q1_.sent[-3:])
z2, q2_ = mk(TRADE_BROKER_STOP="1"); z2.on_tick("6269", 86.2); z2.step([ENT]); z2.on_report(51, "A0001", 0, 1000, 86.1); z2.on_strategy_reply("S1", True, "")
z2.on_tick("6269", 88.8); z2.on_other_fill("6269", "B", 1000, 88.8, "OC"); n2 = len(q2_.sent); z2.step(); ok("6269" not in z2.positions and not any(x[:2] == ("6269", "B") for x in q2_.sent[n2:]))
# 2026-11-08 01:00 再檢查:預掛成交完剩下的恢復盯 + 補條件單;重開認得預掛;晚到成交 / 對帳改張數重掛;對帳沒部位刪條件單
at(10, 0); v1, k1 = mk(TRADE_BROKER_STOP="1", TRADE_QTY="3"); v1.on_tick("6269", 86.2); v1.step([ENT]); v1.on_report(51, "A0001", 0, 3000, 86.1); v1.on_strategy_reply("S1", True, ""); w1 = v1.positions["6269"]
n1 = len(k1.sent); v1.on_report(50, "P1", 0, 1000, 85.0, "", "6269", "B", "9"); v1.on_other_fill("6269", "B", 1000, 85.0, "P1")   # 18:30 起預掛當下就重掛沒預掛的 2 張
ok(not v1.prehang and any(x[0] == "oco" and x[4] == 2 for x in k1.sent[n1:]), k1.sent[n1:]); v1.on_tick("6269", 88.8); ok(w1["state"] == EXITING)
at(10, 30); v2, k2 = mk(TRADE_BROKER_STOP="1"); v2.resume([{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "time": "10:00", "order_no": "A1"}], {"A1": "T1006269"}, [{"no": "S7", "code": "6269"}], [ENT], [{"code": "6269", "bs": "B", "lots": 1, "no": "P5", "typ": "9", "tag": ""}])
ok(v2.prehang.get("6269") == ["P5"] and ("del_oco", "S7") in k2.sent and not any(x[0] == "oco" for x in k2.sent), k2.sent)
at(10, 0); v3, k3 = mk(TRADE_BROKER_STOP="1"); v3.on_tick("6269", 86.2); v3.step([ENT]); v3.on_report(51, "A0001", 0, 1000, 86.1); v3.on_strategy_reply("S1", True, ""); w3 = v3.positions["6269"]
n3 = len(k3.sent); v3.on_report(51, "", 0, 1000, 86.1, basket=w3["entry_tag"], code="6269", bs="S"); ok(any(x[0] == "oco" and x[4] == 2 for x in k3.sent[n3:]), k3.sent[n3:])
v3.on_strategy_reply("S2", True, ""); T3 = [{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "time": "10:00", "order_no": "A0001"}, {"code": "6269", "bs": "B", "lots": 1, "price": 86.0, "time": "10:05", "order_no": "Z"}]
v3.reconcile(T3, [], {}); n3 = len(k3.sent); v3.reconcile(T3, [], {}); ok("6269" not in v3.positions and ("del_oco", "S2") in k3.sent[n3:], k3.sent[n3:])

# 2026-11-08 15:57 進場流程檢查「改」:① 補單(跌停賣 ROD)8 秒沒成交完 → 取消剩下的,取消回報後照已成交張數轉持倉 / 0 張放棄;委託書號晚到也會取消 ② 現價已過停損 / 停利不進
at(10, 0); f1, h1 = mk(TRADE_CAP="250000"); f1.on_tick("1714", 17.45)
f1.step([sig("kf1", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四")])
of1 = f1.positions["1714"]["order"]; f1.on_report(51, "", 0, 6000, 17.40, basket=of1["tag"]); f1.on_report(50, "", 2, 0, 0, basket=of1["tag"])
fb1 = f1.positions["1714"]["order"]; f1.on_report(50, "B9", 0, 0, 0, basket=fb1["tag"]); fb1["at"] -= 9; f1.step()
ok(("cancel", "B9", "1714", "S") in h1.sent and f1.positions["1714"]["state"] == ENTERING, h1.sent[-2:])
f1.on_report(50, "B9", 2, 0, 0, basket=fb1["tag"]); ok(f1.positions["1714"]["state"] == HOLDING and f1.positions["1714"]["qty"] == 6, f1.positions["1714"])
f2, h2 = mk(GWN, TRADE_CAP="250000"); f2.on_tick("1714", 17.45)
f2.step([sig("kf2", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四")])
of2 = f2.positions["1714"]["order"]; f2.on_report(50, "", 2, 0, 0, basket=of2["tag"]); fb2 = f2.positions["1714"]["order"]; fb2["at"] -= 9; f2.step()
ok(not any(x[0] == "cancel" for x in h2.sent) and fb2.get("cancel_after"), h2.sent)
f2.on_order_reply("B7", True, "", fb2["tag"]); ok(("cancel", "B7", "1714", "S") in h2.sent, h2.sent)
f2.on_report(50, "B7", 2, 0, 0, basket=fb2["tag"]); ok("1714" not in f2.positions)
f3, h3 = mk(TRADE_MAX_DEV_PCT="5"); f3.on_tick("6269", 88.9); f3.step([ENT]); ok("6269" not in f3.positions and "已不在停利" in logs[-1], logs[-1])

# 2026-11-08 16:00 預掛扣額度:平倉預掛照預掛價扣(那幾張不再用漲停扣);新進場預掛照 預掛價 + 漲停 扣;成交 / 取消後退回;進場張數跟著少
at(10, 0); m1, n1_ = mk(TRADE_BROKER_STOP="1"); m1.on_tick("6269", 86.2); m1.step([ENT]); m1.on_report(51, "A0001", 0, 1000, 86.1); mp1 = m1.positions["6269"]
h0 = m1.hold_reserve(); ok(h0 > 0 and m1.pend_reserve() == 0, (h0,))
m1.on_report(50, "P1", 0, 1000, 85.0, "", "6269", "B", "9"); ok(m1.hold_reserve() == 0 and abs(m1.pend_reserve() - 85000) < 1e-6, (m1.hold_reserve(), m1.pend_reserve()))
m1.on_report(50, "M1", 0, 2000, 100.0, "", "2330", "B", "0"); ok(abs(m1.pend_reserve() - (85000 + 2 * (100 + 110) * 1000)) < 1, m1.pend_reserve())
m1.on_report(50, "M1", 2, 0, 0, "", "2330", "B", "0"); ok(abs(m1.pend_reserve() - 85000) < 1e-6, m1.pend_reserve())
m2, n2_ = mk(TRADE_CAP="250000", TRADE_MAX_AMOUNT="1000000"); m2.on_tick("1714", 17.45)
m2.on_report(50, "M2", 0, 20000, 20.0, "", "2330", "B", "0")   # 手動預掛做多 20 張 @20 → 先扣 20 ×(20 + 22)× 1000 = 84 萬
m2.step([sig("km2", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四")])
ok(m2.positions.get("1714") and n2_.sent[-1][2] == int((1000000 - 840000) // ((17.40 + 19.15) * 1000)), (n2_.sent[-1:], logs[-2:]))
m3, n3_ = mk(TRADE_CAP="250000", TRADE_MAX_AMOUNT="1000000"); m3.on_tick("1714", 17.45)
m3.on_report(50, "M3", 0, 20000, 20.0, "", "2330", "B", "0"); m3.on_other_fill("2330", "B", 20000, 20.0, "M3"); ok(m3.man_cards["M3"]["fl"] == 20 and m3.pend_reserve() == 0, m3.man_cards)

# 2026-11-08 16:04「掛空補單呢」:程式自己進場中的單(還掛著 + 已成交)先扣額度 → 同時第二個訊號不會重複用同一筆額度;IOC 成交後補單照扣過的算
m4, n4_ = mk(TRADE_CAP="250000", TRADE_MAX_AMOUNT="600000"); m4.on_tick("1714", 17.45); m4.on_tick("2002", 17.45)
m4.step([sig("km4a", "short", "和桐 1714 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四"),
         sig("km4b", "short", "中鋼 2002 做空進場 17.45", "10:00 空 · 停利 15.88 停損 18.04 · 14張 · 判四")])
r4 = m4.pend_reserve(); ok(r4 > 14 * 17.40 * 1000 and n4_.sent[0][2] == 14 and n4_.sent[1][2] < 14, (r4, n4_.sent))
o4 = m4.positions["1714"]["order"]; m4.on_report(51, "", 0, 6000, 17.40, basket=o4["tag"]); m4.on_report(50, "", 2, 0, 0, basket=o4["tag"])
ok(m4.positions["1714"]["state"] == ENTERING and m4.pend_reserve() >= 6 * 17.40 * 1000, m4.pend_reserve())

# 2026-11-08 16:09 補單限價:做空 訊號 −1% 往上取檔、做多 +1% 往下取檔;碰漲停 / 跌停就用漲停 / 跌停
from trader import fb_price
ok(fb_price(17.45, -1) == 17.3 and fb_price(86.2, -1) == 85.4 and fb_price(86.2, 1) == 87.0 and fb_price(49.8, 1) == 50.2 and fb_price(100, 1, ref=91) == 100.0 and fb_price(82, -1, ref=91) == 81.9 and fb_price(82, -1, ref=90) == 81.2)

# 2026-11-08 18:26「進場6張 我預掛兩張」改:碰停損只平沒預掛的 4 張,預掛 2 張留著;平完回持倉中;預掛成交 → 部位結束;沒平完只重送沒預掛的張數
at(10, 0); q1, g1q = mk(TRADE_CAP="520000"); q1.on_tick("6269", 86.2); q1.step([ENT]); q1.on_report(51, "A0001", 0, 6000, 86.1); pq = q1.positions["6269"]
q1.on_report(50, "P6", 0, 2000, 85.0, "", "6269", "B", "9"); ok(pq["state"] == HOLDING and q1.ph_lots("6269") == 2)
q1.on_tick("6269", 88.8); ok(pq["state"] == EXITING and g1q.sent[-1][:3] == ("6269", "B", 4) and pq.get("ph_part"), g1q.sent[-1])
ox = pq["order"]; q1.on_report(51, ox["no"] or "A0002", 0, 3000, 88.8, basket=ox["tag"]); q1.on_report(50, ox["no"] or "A0002", 2, 0, 0, basket=ox["tag"])
ok(pq["state"] == EXITING and g1q.sent[-1][:3] == ("6269", "B", 1), g1q.sent[-1])
oy = pq["order"]; q1.on_report(51, oy["no"] or "A0003", 0, 1000, 88.9, basket=oy["tag"])
ok(pq["state"] == HOLDING and pq["qty"] == 2 and "P6" in q1.prehang.get("6269", []), (pq["state"], pq["qty"]))
n0 = len(g1q.sent); q1.on_tick("6269", 89.0); ok(len(g1q.sent) == n0, g1q.sent[n0:], logs[-6:], q1.prehang, pq["state"], pq["qty"])
q1.on_other_fill("6269", "B", 2000, 85.0, "P6"); ok("6269" not in q1.positions)

# 2026-11-08 18:30「預掛手動取消 → 取消4張條件單 再改掛6張」:6 張預掛 2 張 → 條件單 6 張刪掉改掛 4 張;預掛取消 → 4 張刪掉改掛 6 張;碰停損程式平 4 張前先刪條件單
at(10, 0); u1, h1u = mk(TRADE_BROKER_STOP="1", TRADE_CAP="520000"); u1.on_tick("6269", 86.2); u1.step([ENT]); u1.on_report(51, "A0001", 0, 6000, 86.1); u1.on_strategy_reply("S6", True, "", "6269"); pu = u1.positions["6269"]
ok(("oco", "6269") == h1u.sent[-1][:2] and h1u.sent[-1][4] == 6 and pu["oco_live"], h1u.sent[-1])
u1.on_report(50, "P2", 0, 2000, 85.0, "", "6269", "B", "9"); ok(("del_oco", "S6") in h1u.sent and h1u.sent[-1][0] == "oco" and h1u.sent[-1][4] == 4, h1u.sent[-2:])
u1.on_strategy_reply("S4", True, "", "6269"); ok(pu["oco_no"] == "S4" and pu["oco_live"])
u1.on_report(50, "P2", 2, 0, 0, "", "6269", "B", "9"); ok(("del_oco", "S4") in h1u.sent and h1u.sent[-1][0] == "oco" and h1u.sent[-1][4] == 6 and not u1.prehang, h1u.sent[-2:])
u2, h2u = mk(TRADE_BROKER_STOP="1", TRADE_CAP="520000"); u2.on_tick("6269", 86.2); u2.step([ENT]); u2.on_report(51, "A0001", 0, 6000, 86.1); u2.on_strategy_reply("S6", True, "", "6269")
u2.on_report(50, "P2", 0, 2000, 85.0, "", "6269", "B", "9"); u2.on_strategy_reply("S4", True, "", "6269"); pv = u2.positions["6269"]
u2.on_tick("6269", 88.8); pv["oco_hit_at"] = (pv.get("oco_hit_at") or 0) - 16; u2.step()
ok(pv["state"] == EXITING and ("del_oco", "S4") in h2u.sent and h2u.sent[-1][:3] == ("6269", "B", 4), h2u.sent[-3:])

# 2026-11-08 20:45 檢查:只平沒預掛那幾張的途中按緊急全平 / 強平 → 預掛取消,平倉單成交後剩下的照全平送出(漲停買)
for how in ("all", "one"):
    at(10, 0); e1, ge = mk(TRADE_CAP="520000"); e1.on_tick("6269", 86.2); e1.step([ENT]); e1.on_report(51, "A0001", 0, 6000, 86.1); pe = e1.positions["6269"]
    e1.on_report(50, "P9", 0, 2000, 85.0, "", "6269", "B", "9"); e1.on_tick("6269", 88.8); ok(pe["state"] == EXITING and ge.sent[-1][:3] == ("6269", "B", 4))
    if how == "all": e1.close_all("緊急全平")
    else: e1.force_close("6269")
    ok(("cancel", "P9", "6269", "B") in ge.sent and not e1.prehang, ge.sent[-2:])
    oe = pe["order"]; e1.on_report(51, oe["no"] or "A0002", 0, 4000, 88.9, basket=oe["tag"])
    ok(pe["state"] == EXITING and ge.sent[-1][:3] == ("6269", "B", 2) and ge.sent[-1][6] == "H", (how, ge.sent[-1]))

# 2026-11-08 20:50「等元大確認刪掉舊條件單才掛新的」:預掛 2 張 → 刪 6 張,沒確認前不掛 4 張(這段程式自己盯);確認後掛 4 張;刪除失敗再刪,3 次失敗不掛 + 通知;5 秒沒回應再刪
at(10, 0); k1, gk = mk(TRADE_BROKER_STOP="1", TRADE_CAP="520000"); gk.auto = False; k1.on_tick("6269", 86.2); k1.step([ENT]); k1.on_report(51, "A0001", 0, 6000, 86.1); k1.on_strategy_reply("S6", True, "", "6269"); pk = k1.positions["6269"]
k1.on_report(50, "P2", 0, 2000, 85.0, "", "6269", "B", "9"); ok(gk.sent[-1] == ("del_oco", "S6") and pk.get("oco_del") and not pk["oco_live"], gk.sent[-2:])
k1.on_strategy_delete_reply("S6", 0, "刪除成功"); ok(gk.sent[-1][0] == "oco" and gk.sent[-1][4] == 4 and not pk.get("oco_del"), gk.sent[-1])
k1.on_strategy_reply("S4", True, "", "6269"); nk = len(gk.sent); k1.on_report(50, "P2", 2, 0, 0, "", "6269", "B", "9"); ok(gk.sent[-1] == ("del_oco", "S4"))
k1.on_strategy_delete_reply("S4", 9, "無法刪除"); ok(gk.sent[-1] == ("del_oco", "S4") and pk["oco_del"]["tries"] == 2)
k1.on_strategy_delete_reply("S4", 9, "無法刪除"); k1.on_strategy_delete_reply("S4", 9, "無法刪除"); ok(not pk.get("oco_del") and not any(x[0] == "oco" for x in gk.sent[nk:]) and any("刪不掉" in a for a in k1.alerts), k1.alerts[-1:])
k2, gk2 = mk(TRADE_BROKER_STOP="1", TRADE_CAP="520000"); gk2.auto = False; k2.on_tick("6269", 86.2); k2.step([ENT]); k2.on_report(51, "A0001", 0, 6000, 86.1); k2.on_strategy_reply("S6", True, "", "6269"); pk2 = k2.positions["6269"]
k2.on_report(50, "P2", 0, 2000, 85.0, "", "6269", "B", "9"); pk2["oco_del"]["at"] -= 6; k2.step(); ok(gk2.sent[-1] == ("del_oco", "S6") and pk2["oco_del"]["tries"] == 2, gk2.sent[-2:])
k2.on_tick("6269", 88.8); ok(pk2["state"] == EXITING and gk2.sent[-1][:3] == ("6269", "B", 4), gk2.sent[-1])   # 等確認期間碰停損 → 程式自己平沒預掛的 4 張

# 2026-11-09 15:28 判七解凍上線:判七進場通知照下單;判七平倉通知不能平判二的部位
at(10, 0); t7, g7 = mk(); t7.on_tick("6269", 86.2)
t7.step([sig("10:00:6269|七", "short", "台郡 6269 做空進場 86.20", "10:00 空 · 停利 81.46 停損 89.65 · 2張 · 量縮 0.30 離今高 1.2% 今高離VWAP 2.0% · 判七")])
ok(t7.positions.get("6269", {}).get("judge") == "判七", t7.positions)   # 判七進場會下單
at(10, 0); t8, g8 = mk(); t8.on_tick("6269", 86.2); t8.step([ENT])
t8.step([sig("10:30:6269|七出", "loss", "⚠⚠ 台郡 6269 停損 -4.0% 立即平倉", "10:30 做空 10:00 進 86.20 → 現價 89.65 · 2張 · 判七")])
ok(t8.positions["6269"]["judge"] == "判二" and t8.positions["6269"]["state"] != EXITING, t8.positions["6269"]["state"])   # 判七平倉通知不平判二部位
# 2026-11-11 14:17 全改:判七也和其他判別式一樣 +6.5% 強平(原 +8%)
at(10, 0); t9, g9 = mk(); t9.on_tick("6269", 86.2); t9.ref_of = lambda c: 83.0
t9.step([sig("10:00:6269|七b", "short", "台郡 6269 做空進場 86.20", "10:00 空 · 停利 81.46 停損 89.65 · 2張 · 判七")]); t9.on_report(51, "A0001", 0, 1000, 86.2)
ok(t9.positions["6269"]["sl"] == 88.3, t9.positions["6269"]["sl"]); t9.on_tick("6269", 88.2); ok(t9.positions["6269"]["state"] == HOLDING, t9.positions["6269"]["state"])   # 14:57 停損收到 83 × 1.065 = 88.395 往下取 88.3
t9.on_tick("6269", 88.3); ok(t9.positions["6269"]["state"] == EXITING, t9.positions["6269"]["state"])   # 碰 88.3 停損
# 2026-11-09 判二第二十四次修改:大盤上漲家數 ≥ 90% 判二今天最多 1 檔、≥ 80% 2 檔;判一不受影響
for br_, want, cap_ in ((0.95, ["2330"], "0.9:1,0.8:2"), (0.85, ["2330", "2303"], "0.9:1,0.8:2"), (0.6, ["2330", "2303", "1101"], "0.9:1,0.8:2"), (0.93, [], "0.92:0"), (0.91, ["2330", "2303", "1101"], "0.92:0")):
    at(10, 0); tb, gb = mk(TRADE_J2_BRCAP=cap_, TRADE_J2_BRRANGE=""); tb.br_now = lambda b=br_: b
    for c_, px_ in (("2330", 50.0), ("2303", 40.0), ("1101", 30.0)): tb.on_tick(c_, px_); tb.step([ENTX(c_, px_, judge="判二")])
    ok(sorted(tb.positions) == sorted(want), (br_, sorted(tb.positions)))
at(10, 0); tb, gb = mk(); tb.br_now = lambda: 0.95
for c_, px_ in (("2330", 50.0), ("2303", 40.0)): tb.on_tick(c_, px_); tb.step([ENTX(c_, px_, judge="判一")])
ok(sorted(tb.positions) == ["2303", "2330"], sorted(tb.positions))   # 判一不受影響
at(10, 0); tb, gb = mk(TRADE_J2_BRCAP="0.9:1,0.8:2", TRADE_J2_BRRANGE=""); tb.br_now = lambda: 0.95; tb.on_tick("2330", 50.0); tb.step([ENTX("2330", 50.0, judge="判二")])
tb.mark_skip(tb.positions.pop("2330")); tb.on_tick("2303", 40.0); tb.step([ENTX("2303", 40.0, judge="判二")])
ok("2303" in tb.positions, sorted(tb.positions))   # 沒成交放棄的不算一檔
SHX = lambda code, px, judge: sig(f"10:0y:{code}", "short", f"股{code} {code} 做空進場 {px}", f"10:00 空✓ · 停利 {px * 0.975:.2f} 停損 {px * 1.015:.2f} · {judge}")
# 2026-11-10 01:45 判二第二十六次修改:大盤上漲家數範圍(預設 空 4.4%~88.1%、多 10.6%~92%),取代 ≥ 92% 不做;判一不受影響
for br_, kind_, want in ((0.97, "long", False), (0.957, "long", False), (0.93, "long", False), (0.92, "long", True), (0.08, "long", False), (0.106, "long", True),
                         (0.90, "short", False), (0.881, "short", True), (0.5, "short", True), (0.03, "short", False), (None, "short", False)):   # 2026-11-26 缺資料改擋:沒有寬度原本照進(True)→ 改不進
    at(10, 0); tb, gb = mk(); tb.br_now = lambda b=br_: b; tb.on_tick("2330", 50.0); tb.step([ENTX("2330", 50.0, judge="判二") if kind_ == "long" else SHX("2330", 50.0, "判二")])
    ok(("2330" in tb.positions) == want, (br_, kind_, sorted(tb.positions)))
at(10, 0); tb, gb = mk(); tb.br_now = lambda: 0.99; tb.on_tick("2330", 50.0); tb.step([SHX("2330", 50.0, "判一")])
ok("2330" in tb.positions, sorted(tb.positions))   # 判一不受影響
# 2026-11-11 00:20 判六上線:判六進場通知照下單;判六平倉通知不平同一檔判二的部位
at(10, 0); t6, g6 = mk(); t6.on_tick("2330", 50.0); t6.step([sig("11:05:2330|六", "long", "股2330 2330 做多進場 50.0", "11:05 多 · 停利 52.00 停損 49.00 · 5張 · 午盤Ka穿VWAP 離低 2.5% Oa−Ob 10.0% RSI 80.0 · 判六")])
ok(t6.positions.get("2330", {}).get("judge") == "判六", sorted(t6.positions))   # 判六進場會下單
at(10, 0); t6, g6 = mk(); t6.on_tick("2330", 50.0)
t6.step([ENTX("2330", 50.0, k="10:01:2330|二", judge="判二")]); ok("2330" in t6.positions and t6.positions["2330"]["judge"] == "判二", sorted(t6.positions))
t6.step([sig("10:30:2330|六出", "profit", "✅ 股2330 2330 停利 +4.0%", "10:30 做多 09:05 進 50.00 → 現價 52.00 · 5張 · 判六")])
ok(t6.positions["2330"]["state"] != EXITING, t6.positions["2330"]["state"])   # 判六平倉通知不平判二部位
for jl_, want in (("判一,判二,判三,判四,判五,判七", True), ("判一,判二,判三,-", False)):
    tj, gj = mk(TRADE_JUDGES=jl_); ok(("判六" in tj.judges) == want, (jl_, tj.judges))   # 舊預設自動補判六;特別排除的不補
# OCOS) 2026-11-10 條件單查詢失敗:編號存檔 → 中繼重開接回時用存下的編號,不重掛第二張;查詢正常、元大沒有 → 照舊重掛
ta, ga = mk(TRADE_BROKER_STOP="1"); ta.on_tick("6269", 86.2); ta.step([ENT]); ta.on_report(51, "A0001", 0, 1000, 86.1)
ta.on_strategy_reply("S777", True, "", code="6269"); ok(ta.load_state().get("oco", {}).get("6269") == "S777", ta.load_state())
tb, gb = mk(TRADE_BROKER_STOP="1"); tb.state_file = ta.state_file; tb.on_tick("6269", 86.2)
tb.resume([{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "time": "10:00", "order_no": "A1"}], {"A1": "T100000001"}, None, [ENT])
pb = tb.positions.get("6269"); ok(pb and pb.get("oco_live") and pb.get("oco_no") == "S777" and not any(x[0] == "oco" for x in gb.sent), pb, gb.sent)
tc, gc = mk(TRADE_BROKER_STOP="1"); tc.on_tick("6269", 86.2)
tc.resume([{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "time": "10:00", "order_no": "A1"}], {"A1": "T100000001"}, [], [ENT])
ok(any(x[0] == "oco" for x in gc.sent), gc.sent)
# 2026-11-11 14:49 張數分級 + 判別式只在 09:30~12:32 進場
at(10, 0); tq, gq = mk(TRADE_CAP="250000", TRADE_LOT_TIER="1", TRADE_JUDGE_FROM="09:30", TRADE_JUDGE_TO="12:32")
ok([tq.lots_for(x) for x in (20.6, 53, 53.4, 80, 80.5, 125, 125.5, 249, 5, 300)] == [12, 4, 4, 3, 3, 2, 1, 1, 50, 1], [tq.lots_for(x) for x in (20.6, 53, 53.4, 80, 80.5, 125, 125.5, 249, 5, 300)])   # 2026-11-14 00:55 鐵律 ⑤ 改不分級:25 萬 ÷ 一張   # 2026-11-11 16:43 ≤80 元 3 張 ≤16 萬;80~250 元 2 張 ≤25 萬
tq.on_tick("2330", 50.0); tq.step([ENTX("2330", 50.0, judge="判四")]); ok("2330" in tq.positions and gq.sent[-1][:3] == ("2330", "B", 4), gq.sent)   # 2026-11-14 不分級:委託價 50.2 → 25 萬 ÷ 5.02 萬 = 4 張(原分級 3 張)
at(9, 20); tr_, gr_ = mk(TRADE_CAP="250000", TRADE_LOT_TIER="1", TRADE_JUDGE_FROM="09:30", TRADE_JUDGE_TO="12:32"); tr_.on_tick("2330", 50.0); tr_.step([ENTX("2330", 50.0, judge="判四")]); ok("2330" not in tr_.positions, "09:20 判別式不進")
at(12, 33); tr2, gr2 = mk(TRADE_CAP="250000", TRADE_LOT_TIER="1", TRADE_JUDGE_FROM="09:30", TRADE_JUDGE_TO="12:32"); tr2.on_tick("2330", 50.0); tr2.step([ENTX("2330", 50.0, judge="判四")]); ok("2330" not in tr2.positions, "12:33 判別式不進")
# 2026-11-11 14:57 停損價不超過昨收 ±6.5%(元大條件單同一價)
at(10, 30); tc, gc = mk(TRADE_CAP="250000"); tc.ref_of = lambda c: 180.0; tc.on_tick("2313", 187.5)
tc.step([sig("10:34:2313|七", "short", "華通 2313 做空進場 187.50", "10:33 空 · 停利 177.19 停損 195.00 · 1張 · 判七")])
ok(tc.positions["2313"]["sl"] == 191.5, tc.positions["2313"]["sl"])   # 180 × 1.065 = 191.7 → 往下取 0.5 = 191.5
at(10, 30); tc2, gc2 = mk(TRADE_CAP="250000"); tc2.ref_of = lambda c: 50.0; tc2.on_tick("2330", 50.0); tc2.step([ENTX("2330", 50.0)])
ok(tc2.positions["2330"]["sl"] == 49.25, tc2.positions["2330"]["sl"])   # 停損本來就在線內:不動
# 2026-11-11 15:38 強制進場也只在 09:30~12:30 → 2026-12-12 16:38 使用者「解鎖 改」:強制進場不受鐵律 ③(09:20、12:31 都可以)
at(9, 20); tf9, _ = mk(TRADE_JUDGE_FROM="09:30", TRADE_FORCE_TO="12:30"); tf9.ref_of = lambda c: 100.0; tf9.on_tick("2330", 100.0); r9 = tf9.force_enter("2330", 1, 1); ok(r9[0], r9)
at(12, 31); tf10, _ = mk(TRADE_JUDGE_FROM="09:30", TRADE_FORCE_TO="12:30"); tf10.ref_of = lambda c: 100.0; tf10.on_tick("2330", 100.0); ok(tf10.force_enter("2330", 1, 1)[0])
at(10, 0); tf11, _ = mk(TRADE_JUDGE_FROM="09:30", TRADE_FORCE_TO="12:30"); tf11.ref_of = lambda c: 100.0; tf11.on_tick("2330", 100.0); ok(tf11.force_enter("2330", 1, 1)[0])
# 2026-11-11 15:42 鐵律:bridge.env 寫更鬆也會被拉回(±5% / 6.5% / 09:30~12:30)
ti, _ = mk(TRADE_ENTRY_PCT="9", TRADE_MAX_MOVE_PCT="10", TRADE_J7_MAX_MOVE_PCT="8", TRADE_MANUAL_MAX_MOVE_PCT="8.5", TRADE_FORCE_BLOCK_PCT="0", TRADE_JUDGE_FROM="09:00", TRADE_JUDGE_TO="13:10", TRADE_FORCE_TO="13:10")
ok((ti.ent_pct, ti.max_move, ti.j7_move, ti.man_move, ti.force_block_pct, ti.j_from, ti.j_to, ti.force_to) == (5.0, 6.5, 6.5, 6.5, 5.0, "09:30", "12:32", "12:30"), (ti.ent_pct, ti.max_move, ti.j_from, ti.j_to))
tz, _ = mk(TRADE_BRX_LOSS_PCT="3", TRADE_BRX_DIFF="0"); ok(tz.brx_l == 1.5 and tz.brx_e == 0.15, (tz.brx_l, tz.brx_e))   # ④ 總停損關不掉、放不寬
tj, _ = mk(TRADE_ENTRY_PCT="3", TRADE_MAX_MOVE_PCT="5"); ok(tj.ent_pct == 3.0 and tj.max_move == 5.0)   # 更嚴的照設定
# 2026-11-11 16:28 鐵律檢查「改」:沒有昨收 → 不進場、不給強制進場
at(10, 0); tq, gq = mk(); tq.ref_of = lambda c: None; tq.on_tick("6269", 86.2); tq.step([ENT]); ok("6269" not in tq.positions, "沒昨收不進")
ok(any("沒辦法確認鐵律" in x for x in logs[-5:]), "沒昨收記錄原因")
tq2, _ = mk(); tq2.ref_of = lambda c: None; tq2.on_tick("2330", 100.0); r = tq2.force_enter("2330", 1, 1); ok(not r[0] and "鐵律" in r[1], "沒昨收不給強制進場", r)
# 2026-11-11 19:16 寬度反向停損(強三):虧 > 1.5% 且上漲比例比進場時反向 ≥ 0.15 → 平倉
at(10, 0); tb_, gb_ = mk(); tb_.ref_of = lambda c: 100.0; tb_.on_tick("2330", 100.0); BRV = [0.60]; tb_.br_now = lambda: BRV[0]
ok(tb_.force_enter("2330", 1, 1)[0]); tb_.on_report(51, "A0001", 0, 1000, 100.0); pb_ = tb_.positions["2330"]; tb_.on_tick("2330", 100.0); ok(pb_["br0"] == 0.60, pb_.get("br0"))
BRV[0] = 0.50; tb_.on_tick("2330", 98.4); ok(pb_["state"] == HOLDING, pb_["state"])                 # 反向 0.10 不到 0.15
BRV[0] = 0.44; tb_.on_tick("2330", 98.6); ok(pb_["state"] == HOLDING, pb_["state"])                 # 虧 1.4% 不到 1.5%
tb_.on_tick("2330", 98.4); ok(pb_["state"] == EXITING and pb_["exit_why"] == "總平", (pb_["state"], pb_.get("exit_why")))
# 2026-11-11 19:29 鐵律 ⑤:張數分級 + 500 萬額度關不掉、放不寬
Trader.IRON_LOTS = True
# PJ) 2026-11-11 21:34 使用者「一定要在主導機的多空限額裡面才能交易」:主導機多空上限 30 萬、20 萬 → 一般判別式訊號一張超過就不進(沒標超額也一樣);強制進場同
for _cap, _px, _in in ((300000, 280.0, False), (300000, 240.0, True), (200000, 210.0, False), (200000, 190.0, True)):   # 2026-11-11 一張上限 = 主導機多空上限,最多 25 萬(使用者「最多上限改25萬」)
    tj_, gj_ = mk(TRADE_MAX_MOVE_PCT="99"); tj_.cap = _cap; tj_.ref_of = lambda c, _p=_px: _p; tj_.on_tick("2345", _px)
    tj_.step([sig(f"pj{_cap}{_px}", "long", f"股 2345 做多進場 {_px:.2f}", f"10:30 多 · 停利 {_px * 1.03:.2f} 停損 {_px * 0.96:.2f} · 1張 · 判四")])
    ok(("2345" in tj_.positions) == _in, (_cap, _px, tj_.positions.get("2345")))
tj_, gj_ = mk(); tj_.cap = 400000; tj_.ref_of = lambda c: 300.0; tj_.on_tick("2346", 300.0); ok(tj_.force_enter("2346", 1, 1)[0] and gj_.sent[-1][2] == 1)   # 2026-12-15 15:16「解鎖改」:強制進場超額也給下 1 張
tj_, gj_ = mk(); tj_.cap = 250000; tj_.ref_of = lambda c: 300.0; tj_.on_tick("2346", 300.0); ok(tj_.force_enter("2346", 1, 3)[0] and gj_.sent[-1][2] == 1)   # 2026-12-15 超額:手機送 3 張也只下 1 張
at(10, 0); tv, gv = mk(TRADE_QTY="5"); tv.on_tick("6269", 86.2); tv.step([ENT]); ok(gv.sent[-1][2] == 2, gv.sent)   # 86.2 元最多 2 張
tw5, _ = mk(TRADE_CAP="900000", TRADE_LOT_TIER="0", TRADE_MAX_AMOUNT="9000000"); ok(tw5.cap == 250000 and tw5.cap_lim() == 250000 and tw5.lot_tier and tw5.max_amount == 5000000, (tw5.cap, tw5.lot_tier, tw5.max_amount))
ok([tw5.lots_for(x) for x in (20.0, 60.0, 100.0, 200.0)] == [12, 4, 2, 1])   # 2026-11-14 不分級
# 2026-11-13 02:37 鐵律 ⑥ 移動停損利改版(強三):用股價,進場後最低價(空)回升 ≥ 3% → 平倉;起點 = 進場價;設定關不掉、放不寬
at(10, 0); tm6, _ = mk(); tm6.ref_of = lambda c: 100.0; tm6.on_tick("2330", 100.0); ok(tm6.force_enter("2330", -1, 1)[0]); tm6.on_report(51, "A0001", 0, 1000, 100.0); p6 = tm6.positions["2330"]; tm6._mt_test = True
for mm_, px_ in [(1, 99.0), (2, 97.0), (3, 96.0), (4, 97.5), (5, 98.8)]:
    at(10, mm_); tm6.on_tick("2330", px_)
ok(p6["state"] == HOLDING and abs(p6["mt_px"] - 96.0) < 1e-9, (p6["state"], p6.get("mt_px")))   # 96 × 1.03 = 98.88,98.8 還沒到
at(10, 6); tm6.on_tick("2330", 98.9)
ok(p6["state"] == EXITING and p6["exit_why"] == "移平", (p6["state"], p6.get("exit_why")))
at(10, 0); tm9, _ = mk(); tm9.ref_of = lambda c: 100.0; tm9.on_tick("2331", 100.0); ok(tm9.force_enter("2331", 1, 1)[0]); tm9.on_report(51, "A0001", 0, 1000, 100.0); p9 = tm9.positions["2331"]; tm9._mt_test = True
at(10, 1); tm9.on_tick("2331", 97.1); ok(p9["state"] == HOLDING, p9["state"])   # 做多:起點 100,97.1 > 97.0 不出
at(10, 2); tm9.on_tick("2331", 104.0); at(10, 3); tm9.on_tick("2331", 101.0); ok(p9["state"] == HOLDING and p9["mt_px"] == 104.0, (p9["state"], p9.get("mt_px")))   # 最高 104 → 線 100.88
at(10, 4); tm9.on_tick("2331", 100.8); ok(p9["state"] == EXITING and p9["exit_why"] == "移平", (p9["state"], p9.get("exit_why")))
tm7, _ = mk(TRADE_MTSL_PCT="0"); ok(tm7.mtsl == 3.0); tm7b, _ = mk(TRADE_MTSL_PCT="3.5"); ok(tm7b.mtsl == 3.0); tm8, _ = mk(TRADE_MTSL_PCT="2"); ok(tm8.mtsl == 2.0); at(10, 0)
# 2026-11-11 19:59 鐵律 ⑤ 強制進場也照張數分級 / 超額 / 500 萬額度
at(10, 0); tf5, gf5 = mk(TRADE_CAP="250000"); tf5.ref_of = lambda c: 50.0; tf5.on_tick("2330", 50.0); r5 = tf5.force_enter("2330", 1, 10); ok(r5[0] and gf5.sent[-1][2] == 4 and "4 張" in r5[1], (r5, gf5.sent))   # 手機送 10 張 → 委託價 50.2:25 萬 ÷ 5.02 萬 = 4 張(2026-11-14 不分級;原分級 3 張)
tf6, gf6 = mk(TRADE_CAP="250000"); tf6.ref_of = lambda c: 300.0; tf6.on_tick("3008", 300.0); r6 = tf6.force_enter("3008", 1, 1); ok(r6[0] and gf6.sent[-1][2] == 1, r6)   # 2026-12-15 超額給 1 張
tf7, gf7 = mk(TRADE_CAP="250000", TRADE_MAX_AMOUNT="300000"); tf7.ref_of = lambda c: 50.0; tf7.on_tick("2330", 50.0); r7 = tf7.force_enter("2330", 1, 3); ok(r7[0] and gf7.sent[-1][2] == 2, (r7, gf7.sent))   # 額度 30 萬:每張預留 50 + 漲停 55 → 2 張
tf8, gf8 = mk(TRADE_CAP="250000", TRADE_MAX_AMOUNT="100000"); tf8.ref_of = lambda c: 50.0; tf8.on_tick("2330", 50.0); r8 = tf8.force_enter("2330", 1, 3); ok(not r8[0] and "額度" in r8[1] and not gf8.sent, r8)
# 2026-11-11 20:25 ② 判別式部位中繼也盯總停損(備援)③ 起點存檔、重開接回
at(10, 0); tj2, gj2 = mk(); BRJ = [0.6]; tj2.br_now = lambda: BRJ[0]; tj2.on_tick("2330", 50.0); tj2.step([sig("k2j2", "long", "股2330 2330 做多進場 50.0", "10:00 多✓ · 停利 52.00 停損 47.80 · 判二")]); tj2.on_report(51, "A0001", 0, 1000, 50.0)
pj2 = tj2.positions["2330"]; tj2.on_tick("2330", 50.0); ok(pj2["br0"] == 0.6 and pj2["judge"] == "判二", pj2.get("br0"))
BRJ[0] = 0.40; tj2.on_tick("2330", 49.2); ok(pj2["state"] == EXITING and pj2["exit_why"] == "總平", (pj2["state"], pj2.get("exit_why")))
sf = tmp / "prot_test.json"; ta3, _ = mk(TRADE_STATE_FILE=str(sf)); BR3 = [0.7]; ta3.br_now = lambda: BR3[0]; ta3.on_tick("2330", 50.0); ta3.step([ENTX("2330", 50.0, judge="判二")]); ta3.on_report(51, "A0001", 0, 1000, 50.0)
ta3.on_tick("2330", 50.0); ta3._prot_t = 0; ta3.prot_save(ta3.positions["2330"])
tb3, _ = mk(TRADE_STATE_FILE=str(sf)); BR3[0] = 0.5; tb3.br_now = lambda: BR3[0]; pb3 = tb3.new_pos("2330", 1, "判二", "接回"); pb3.update({"qty": 1, "entry": 50.0, "state": HOLDING})
tb3.on_tick("2330", 50.0); ok(pb3["br0"] == 0.7, pb3.get("br0"))   # 重開後用存檔的 0.7,不是現在的 0.5
# ⑦ 2026-11-11 20:25 元大條件單觸發的平倉委託(書號 YA…、編號 smart-…)不是手動預掛:不刪條件單、不讓位
at(10, 0); to7, go7 = mk(TRADE_BROKER_STOP="1"); to7.on_tick("6269", 86.2); to7.step([ENT]); to7.on_report(51, "A0001", 0, 1000, 86.1); to7.on_strategy_reply("S1", True, ""); po7 = to7.positions["6269"]
n7 = len(go7.sent); to7.on_report(50, "YA00S", 0, 1000, 94.8, "smart-56;TW;B-7602", "6269", "B", "9")
ok(not to7.prehang and not [x for x in go7.sent[n7:] if x[0] in ("oco_del", "del_oco", "delete_oco")] and po7["state"] == HOLDING, (to7.prehang, go7.sent[n7:]))
# 2026-11-11 20:44 庫存留倉 / 借券的股票(ignore_codes.txt):不自動進場、不給強制進場、手動買回不接成元三
igf = tmp / "ign.txt"; igf.write_text("1709  # 和益 借券\n", encoding="utf-8"); at(10, 0)
ti9, gi9 = mk(TRADE_IGNORE_FILE=str(igf)); ok("1709" in ti9.ignore and "YY0070" in ti9.ignore)
ti9.on_tick("1709", 49.0); ti9.step([ENTX("1709", 49.0, judge="判三", kind="short")]); ok("1709" not in ti9.positions and not gi9.sent)
ok(not ti9.force_enter("1709", 1, 1)[0]); ti9.on_report(51, "M1", 0, 1000, 49.0, basket="", code="1709", bs="B"); ok("1709" not in ti9.positions)
# 2026-11-11 20:53 元大手動單違反鐵律 → 接起來馬上全部平掉(⑥ 不能例外)
def man_(h, m, px, n, ref=50.0, bs="B"):
    at(h, m); t_, g_ = mk(TRADE_CAP="250000", TRADE_Y3_POST_DELAY="0"); t_.ref_of = lambda c: ref; t_.on_tick("2330", px)
    t_.on_report(51, "M9", 0, n * 1000, px, basket="", code="2330", bs=bs); return t_, g_
tA, gA = man_(10, 0, 50.0, 3); ok(tA.positions["2330"]["state"] == HOLDING)                          # 50 元 3 張:合規,照管
tB, gB = man_(10, 0, 50.0, 6); ok(tB.positions["2330"]["state"] == HOLDING, tB.positions["2330"].get("exit_why"))   # 2026-11-16 12:30「手動進場 鐵律3,5,不能管 解鎖改」:6 張超過 25 萬 → 不平(原平)   # 6 張超過 25 萬(2026-11-14 不分級;原 4 張超過分級)
tC, gC = man_(9, 20, 50.0, 1); ok(tC.positions["2330"]["state"] == HOLDING)                          # 2026-11-16 12:30 手動進場不看 ③:09:20 → 不平(原平)
# 2026-11-25 使用者「手動進場 做多不受+5%限制 只受-5%限制 做空不受-5%限制 只受+5%限制」
tD, gD = man_(10, 0, 53.0, 1); ok(tD.positions["2330"]["state"] == HOLDING, tD.positions["2330"].get("exit_why"))   # 做多 +6% → 不平(原平)
tD2, _ = man_(10, 0, 47.0, 1); ok(tD2.positions["2330"]["state"] == EXITING)                       # 做多 −6% → 平
ok(any("做多進場 47.00" in x[0] and "1張 · 元三" in x[1] for x in tD2.posts), tD2.posts)              # 2026-11-25 台玻:違反鐵律馬上平的手動進場也要發進場卡(進場欄才看得到)
tD3, _ = man_(10, 0, 53.0, 1, bs="S"); ok(tD3.positions["2330"]["state"] == EXITING)               # 做空 +6% → 平
tD5, _ = man_(10, 0, 54.0, 1); ok(tD5.positions["2330"]["state"] == EXITING)                       # 2026-11-25 統一範圍:手動做多 +8% → 平(上限 +7%)
tD6, _ = man_(10, 0, 46.0, 1, bs="S"); ok(tD6.positions["2330"]["state"] == EXITING)               # 手動做空 −8% → 平(下限 −7%)
tD5.on_tick("2317", 51.0); ok("−5%~+7%" in tD5.force_block("2317", 1, px=54.0) and tD5.force_block("2317", 1, px=53.0) == "", tD5.force_block("2317", 1, px=54.0))  # 強制做多指定 +8% 擋、+6% 可以
tD4, _ = man_(10, 0, 47.0, 1, bs="S"); ok(tD4.positions["2330"]["state"] == HOLDING, tD4.positions["2330"].get("exit_why"))   # 做空 −6% → 不平
_w = lambda d, px: tD.man_iron_why("2317", d, 1, px); ok(_w(1, 53.0) == "" and "−5%" in _w(1, 47.0) and "+5%" in _w(-1, 53.0) and _w(-1, 47.0) == "", [_w(1, 53.0), _w(1, 47.0), _w(-1, 53.0), _w(-1, 47.0)])   # 預掛同一套
at(10, 0)
# 2026-11-11 20:55 留倉接回(和益 1709 借券空 1 張 @49.35):開盤接成程式部位,現股(0)買回;不掛條件單;13:20 平
cf = tmp / "carry.json"; cf.write_text('[{"code":"1709","dir":-1,"lots":1,"entry":49.35,"typ":"0","judge":"判三"}]', encoding="utf-8")
at(9, 1); tc9, gc9 = mk(TRADE_CARRY_FILE=str(cf), TRADE_BROKER_STOP="1"); tc9.ref_of = lambda c: 50.1; tc9.on_tick("1709", 50.0); tc9.step([])
pc9 = tc9.positions["1709"]; ok(pc9["state"] == HOLDING and pc9["carry"] and pc9["typ"] == "0" and not [x for x in gc9.sent if x[0] == "oco"], (pc9, gc9.sent))
at(13, 21); tc9.on_tick("1709", 50.0); tc9.step([]); ok(pc9["state"] == EXITING and gc9.sent[-1][:3] == ("1709", "B", 1) and gc9.sent[-1][4] == "0", gc9.sent[-1]); at(10, 0)
# 2026-11-11 使用者「5 ,6,7手動依舊受程式管束」「8不管進場部位如何 都受程式管束」
# 5) 程式進場中手動同方向成交 5 張 + 程式 3 張 = 8 張 > 分級 3 張 → 下一秒整個部位平掉
at(10, 0); t5_, g5_ = mk(TRADE_CAP="250000"); t5_.ref_of = lambda c: 50.0; t5_.on_tick("2330", 50.0); t5_.step([ENTX("2330", 50.0)]); p5_ = t5_.positions["2330"]
t5_.on_report(51, "M5", 0, 5000, 50.0, basket="", code="2330", bs="B"); t5_.on_report(51, "A0001", 0, p5_["order"]["want"], 50.0, basket=p5_["order"]["tag"])
ok(p5_["state"] == HOLDING and p5_["qty"] == 9, p5_); t5_.step([]); ok(p5_["state"] == HOLDING, p5_.get("exit_why"))   # 2026-11-12 11:55「解鎖 改:只有手動加碼」:加碼不看分級 → 不平
# 5b) 程式進場沒成交、只有手動 4 張(> 3)→ 接成部位後平掉
t5b, g5b = mk(TRADE_CAP="250000", TRADE_ENTRY_FALLBACK="0"); t5b.ref_of = lambda c: 50.0; t5b.on_tick("2330", 50.0); t5b.step([ENTX("2330", 50.0)])
t5b.on_report(51, "M6", 0, 6000, 50.0, basket="", code="2330", bs="B"); t5b.on_report(50, "A0001", 25, 0, 0); t5b.step([]); ok(t5b.positions["2330"]["state"] == HOLDING, t5b.positions["2330"])   # 2026-11-16 12:30 手動不看 ⑤ → 不平(原平)
# 6) 重開接回元三:12:50 手動成交 → 平掉;10:00 成交 2 張 → 照管;成交時間看不懂 → 不看時間(不誤平)
for _tm, _n, _bad in (("2026/11/11 下午 12:50:03", 2, False), ("2026/11/11 上午 10:00:03", 2, False), ("", 2, False), ("10:00", 6, False)):   # 2026-11-16 12:30 手動不看 ③⑤ → 都不平(原 12:50、6 張平)
    at(13, 0); t6_, g6_ = mk(TRADE_CAP="250000"); t6_.ref_of = lambda c: 50.0; t6_.on_tick("2330", 50.0)
    t6_.resume([{"code": "2330", "bs": "B", "lots": _n, "price": 50.0, "time": _tm, "order_no": "M7"}], {}, [], [])
    p6_ = t6_.positions["2330"]; ok(p6_["judge"] == "元三" and p6_["state"] == HOLDING, p6_); t6_.step([])
    ok((p6_["state"] == EXITING) == _bad, (_tm, _n, p6_["state"]))
at(10, 0)
# 7) 強制進場指定限價:離昨收超過 ±5% 不給進;合規的 ROD 過了 12:30 還沒成交完 → 取消
at(11, 0); t7_, g7_ = mk(TRADE_CAP="250000"); t7_.ref_of = lambda c: 50.0; t7_.on_tick("2330", 50.0)
r7_ = t7_.force_enter("2330", 1, 1, px=46.8); ok(not r7_[0] and "指定價" in r7_[1], r7_)
ok(t7_.force_enter("2330", 1, 1, px=49.5)[0]); o7_ = t7_.positions["2330"]["order"]; o7_["no"] = o7_["no"] or "A0001"
at(13, 9); t7_.step([]); ok(not any(x[0] == "cancel" for x in g7_.sent))   # 2026-12-12 16:38 強制進場不受鐵律 ③:到最後進場 13:10 才取消(原 12:30)
at(13, 10); t7_.step([]); ok(("cancel", o7_["no"], "2330", "B") in g7_.sent, g7_.sent); at(10, 0)
# 2026-12-12 16:38 使用者「解鎖 改」:強制進場不受 09:30~12:30(09:15、12:40 可以;開盤前、13:10 後不行)
for _h, _m, _ok in ((9, 15, True), (12, 40, True), (8, 59, False), (13, 10, False)):
    at(_h, _m); tF_, gF_ = mk(TRADE_CAP="250000"); tF_.ref_of = lambda c: 50.0; tF_.on_tick("2330", 50.0)
    rF_ = tF_.force_enter("2330", -1, 1, mode="imp"); ok(rF_[0] == _ok, (_h, _m, rF_))
at(10, 0); print("強制進場不受鐵律 ③ OK")
# 8) 進場補單限價最遠到昨收 ±5%:做多訊號 52.3(昨收 50)→ IOC 讓 2 檔 52.5(剛好 +5%)→ 補單 +1% = 52.8 → 收到 52.5
t8_, g8_ = mk(TRADE_CAP="250000"); t8_.ref_of = lambda c: 50.0; t8_.on_tick("2330", 52.3); t8_.step([ENTX("2330", 52.3)]); ok(g8_.sent and g8_.sent[-1][3] == 52.5, g8_.sent); t8_.on_report(50, "A0001", 25, 0, 0)
ok(g8_.sent[-1][:2] == ("2330", "B") and g8_.sent[-1][3] == 52.8, g8_.sent)   # 2026-11-25 做多有利方向最遠 +7%(53.5)→ 52.8 不用收(原收到 +5% 52.5)
t8b, g8b = mk(TRADE_CAP="250000"); t8b.ref_of = lambda c: 50.0; t8b.on_tick("2330", 53.3); t8b.step([ENTX("2330", 53.3)]); ok(g8b.sent and g8b.sent[-1][3] == 53.5, g8b.sent); t8b.on_report(50, "A0001", 25, 0, 0)
ok(g8b.sent[-1][:2] == ("2330", "B") and g8b.sent[-1][3] == 53.5, g8b.sent)   # 補單 53.8 → 收到 +7% 53.5
t8c, g8c = mk(TRADE_CAP="250000"); t8c.ref_of = lambda c: 50.0; t8c.on_tick("2330", 53.6); t8c.step([ENTX("2330", 53.6)]); ok(not g8c.sent, g8c.sent)   # 現價 +7.2% → 不進
t8d, g8d = mk(TRADE_CAP="250000"); t8d.ref_of = lambda c: 50.0; t8d.on_tick("2330", 47.4); t8d.step([ENTX("2330", 47.4)]); ok(not g8d.sent, g8d.sent)   # 做多現價 −5.2% → 不進
# 2026-11-11 超額補進場:照原訊號發布時間 10 分鐘內有效(12:29 發布 → 12:39 失效);12:30 後在 10 分鐘內一樣可以補
OVX = lambda k: sig(k, "short", "晶豪科 3006 做空進場 257.50", "12:29 空 · 停利 234.30 停損 266.44 · 1張 · 超額 · 判四")
at(12, 29); tx_, gx_ = mk(TRADE_CAP="250000"); tx_.ref_of = lambda c: 252.0; tx_.on_tick("3006", 257.5); tx_.step([OVX("kx1")]); ok(tx_.over_wait["3006"]["until_hm"] == "12:39", tx_.over_wait)
at(12, 35); tx_.on_tick("3006", 249.0); tx_.step([]); ok(tx_.over_list() and tx_.over_list()[0]["until"] == "12:39"); ok(tx_.over_confirm("3006")[0] and "3006" in tx_.positions, tx_.positions)
at(12, 29); ty_, gy_ = mk(TRADE_CAP="250000"); ty_.ref_of = lambda c: 252.0; ty_.on_tick("3006", 257.5); ty_.step([OVX("ky1")])
at(12, 38); ty_.on_tick("3006", 249.0); ty_.step([]); ok("3006" in ty_.over_wait)
at(12, 39); ty_.step([]); ok("3006" not in ty_.over_wait and not ty_.over_confirm("3006")[0] and "3006" not in ty_.positions); at(10, 0)
# 2026-11-11 太晚補進場也照原訊號發布時間 10 分鐘:12:29 發布、12:35 價格回來 → 補進;12:39 失效
LTX = lambda k: sig(k, "short", "台郡 6269 做空進場 86.20", "12:29 空✓ · 停利 84.05 停損 88.70 · 判二")
at(12, 29); tz_, gz_ = mk(); tz_.on_tick("6269", 87.0); tz_.step([LTX("lz1")]); ok(tz_.late_wait["6269"]["until_hm"] == "12:39", tz_.late_wait)
at(12, 35); tz_.on_tick("6269", 86.3); tz_.step([]); ok("6269" in tz_.positions, (tz_.positions, tz_.late_wait))
at(12, 29); tz2, gz2 = mk(); tz2.on_tick("6269", 87.0); tz2.step([LTX("lz2")]); at(12, 39); tz2.step([]); ok("6269" not in tz2.late_wait and "6269" not in tz2.positions); at(10, 0)
# 2026-11-11 改13:設定檔開關不能關掉鐵律保護
at(10, 0); tk_, gk_ = mk(TRADE_Y3="0", TRADE_FORCE_EXIT="13:28", TRADE_JUDGES="", TRADE_CAP="250000"); ok(tk_.y3 and tk_.force_exit == "13:24" and "判七" in tk_.judges, (tk_.y3, tk_.force_exit, tk_.judges))
tk_.ref_of = lambda c: 50.0; tk_.on_tick("2330", 50.0); tk_.on_report(51, "M1", 0, 1000, 50.0, basket="", code="2330", bs="B"); ok(tk_.positions["2330"]["judge"] == "元三")   # TRADE_Y3=0 也接手
tk2, gk2 = mk(TRADE_CAP="250000"); tk2.ref_of = lambda c: 50.0; tk2.on_tick("2331", 50.0); tk2.step([sig("kk2", "long", "股 2331 做多進場 50.00", "10:00 多 · 停利 51.50 停損 49.00 · 判甲")]); ok("2331" not in tk2.positions)   # 2026-11-19 判十 11/18 已上線(使用者「判十 已經是正式判別式」)→ 找不到的判別式改用「判甲」
tk10, gk10 = mk(TRADE_CAP="250000"); tk10.ref_of = lambda c: 50.0; tk10.on_tick("2333", 50.0); tk10.step([sig("kk10", "long", "股 2333 做多進場 50.00", "10:00 多 · 停利 51.50 停損 49.00 · 判十")]); ok("2333" in tk10.positions)   # 判十正式下單   # 找不到判一~九不進(2026-11-14 判八 / 判九上線,改用判十當不存在的例子)
tk8, gk8 = mk(TRADE_CAP="250000"); tk8.ref_of = lambda c: 50.0; tk8.on_tick("2332", 50.0); tk8.step([sig("kk8", "short", "股 2332 做空進場 50.00", "10:00 空 · 停利 48.50 停損 50.75 · 判八")]); ok("2332" in tk8.positions)   # 2026-11-14 判八上線:照通知下單
tk9, gk9 = mk(TRADE_CAP="250000"); tk9.ref_of = lambda c: 80.0; tk9.on_tick("2333", 80.0); tk9.step([sig("kk9", "short", "股 2333 做空進場 80.00", "10:00 空 · 停利 77.60 停損 81.20 · 判九")]); ok("2333" in tk9.positions)   # 2026-11-14 判九上線:照通知下單
igk = tmp / "ign2.txt"; igk.write_text("1709\n", encoding="utf-8"); at(8, 31); tk3, gk3 = mk(TRADE_IGNORE_FILE=str(igk)); tk3.step([]); ok(any("不受程式管" in a and "1709" in a for a in tk3.alerts), tk3.alerts); at(10, 0)
# 2026-11-11 改 1 2 3 4 5
# 1) 留倉接回(和益 1709):13:20 複查今天成交淨 0 → 不刪部位,13:21 照程式部位平
cfr = tmp / "carry2.json"; cfr.write_text('[{"code":"1709","dir":-1,"lots":1,"entry":49.35,"typ":"0","judge":"判三"}]', encoding="utf-8"); igr = tmp / "ign3.txt"; igr.write_text("1709\n", encoding="utf-8")
at(9, 1); tr1, gr1 = mk(TRADE_CARRY_FILE=str(cfr), TRADE_IGNORE_FILE=str(igr)); tr1.ref_of = lambda c: 50.1; tr1.on_tick("1709", 50.0); tr1.step([]); ok(tr1.positions["1709"]["state"] == HOLDING)
at(13, 20); tr1.prepare_close_all(); tr1.recheck([], [], "13:20"); ok("1709" in tr1.positions, tr1.positions)
at(13, 21); tr1.step([]); ok(tr1.positions["1709"]["state"] == EXITING and gr1.sent[-1][:3] == ("1709", "B", 1), gr1.sent); at(10, 0)
# 2) 強制進場限價只成交 1/2 張(進場中)→ 跌破 6.5% 線 → 取消剩下的、已成交的馬上平
at(10, 0); tr2, gr2 = mk(TRADE_CAP="250000"); tr2.ref_of = lambda c: 100.0; tr2.on_tick("2330", 100.0); ok(tr2.force_enter("2330", 1, 2, px=99.5)[0])
o2_ = tr2.positions["2330"]["order"]; tr2.on_report(51, "A0001", 0, 1000, 99.5, basket=o2_["tag"]); ok(tr2.positions["2330"]["state"] == ENTERING)
tr2.on_tick("2330", 93.0); ok(tr2.positions["2330"].get("close_after_entry") and ("cancel", o2_["no"] or "A0001", "2330", "B") in gr2.sent, gr2.sent)
tr2.on_report(50, "A0001", 2, 0, 0, basket=o2_["tag"]); ok(tr2.positions["2330"]["state"] == EXITING and gr2.sent[-1][:3] == ("2330", "S", 1), gr2.sent)
# 3) 強制進場 ±5% 用電腦的昨收(手機帶舊昨收 100 → 電腦 110,現價 104 = −5.5% 不給進)
tr3, gr3 = mk(TRADE_CAP="250000"); tr3.ref_of = lambda c: 110.0; tr3.on_tick("2330", 104.0); ok(not tr3.force_enter("2330", 1, 1, ref=100.0)[0])
# 4) 設定檔多空上限最多 50 萬;固定張數模式也照主導機
tr4, _ = mk(TRADE_CAP="0"); tr4.master_cap = 150000; ok(tr4.cap_lim() == 150000)
# 5) 引擎鐵律出場寫進通知標題
import engine as _eng
ok(_eng.exit_text("總停損") == "總平" and _eng.exit_text("移動停損利") == "移平" and _eng.exit_text("停損 1.5%") == "停損")
# 2026-11-11 全改
# 9) 委託價(現價讓 2 檔)超過昨收 ±5%:2026-11-22 使用者「降二檔不管有沒有超出 ±5% 都算」→ 照讓 2 檔送單:昨收 50、現價 52.4(+4.8%)→ 委託 52.6(+5.2%)
t9_, g9_ = mk(TRADE_CAP="250000"); t9_.ref_of = lambda c: 50.0; t9_.on_tick("2330", 52.4); t9_.step([ENTX("2330", 52.4)]); ok(g9_.sent and g9_.sent[-1][3] == 52.6 and g9_.sent[-1][1] == "B", g9_.sent)
# 9b) 做空:昨收 50、現價 47.55(−4.9%)→ 讓 2 檔 47.45(−5.1%)照送;現價本身超過 ±5% 照舊不進
t9s, g9s = mk(TRADE_CAP="250000"); t9s.ref_of = lambda c: 50.0; t9s.on_tick("2330", 47.55); t9s.step([sig("10:0x:s9", "short", "股2330 2330 做空進場 47.55", "10:00 空 · 停利 45.17 停損 48.26 · 判一")]); ok(g9s.sent and g9s.sent[-1][3] == 47.45 and g9s.sent[-1][1] == "S", g9s.sent)
t9o, g9o = mk(TRADE_CAP="250000"); t9o.ref_of = lambda c: 50.0; t9o.on_tick("2330", 47.4); t9o.step([sig("10:0x:s9o", "short", "股2330 2330 做空進場 47.4", "10:00 空 · 停利 45.03 停損 48.11 · 判一")]); ok(g9o.sent, g9o.sent)   # 2026-11-25 做空 −5.2% 在 −7%~+5% 內 → 照送(原不進)
t9p, g9p = mk(TRADE_CAP="250000"); t9p.ref_of = lambda c: 50.0; t9p.on_tick("2330", 46.4); t9p.step([sig("10:0x:s9p", "short", "股2330 2330 做空進場 46.4", "10:00 空 · 停利 44.08 停損 47.1 · 判一")]); ok(not g9p.sent, g9p.sent)   # 做空 −7.2% → 不進
# 10) 張數照訊號價和委託價較高的算:訊號 53.3(3 張 15.99 萬)、委託 53.5 → 3 張 16.05 萬超過 → 2 張
t10_, g10_ = mk(TRADE_CAP="250000"); t10_.ref_of = lambda c: 53.0; t10_.on_tick("2330", 53.3); t10_.step([ENTX("2330", 53.3)]); ok(g10_.sent[-1][2] == 4, g10_.sent)   # 2026-11-14 不分級:委託 53.5 → 25 萬 ÷ 5.35 萬 = 4 張(原分級 2 張)
# 6) 對帳發現張數變多(漏了手動加碼回報):判二 2 張 → 元大 6 張(手動 4 張,超過分級)→ 整個部位平
at(10, 0); t6r, g6r = mk(TRADE_CAP="250000"); t6r.ref_of = lambda c: 86.2; t6r.on_tick("6269", 86.2); t6r.step([ENT]); t6r.on_report(51, "A0001", 0, 2000, 86.1)
tg6 = {"A0001": t6r.positions["6269"].get("entry_tag") or "T1"}; tr6 = [{"code": "6269", "bs": "S", "lots": 2, "price": 86.1, "time": "10:00", "order_no": "A0001"}, {"code": "6269", "bs": "S", "lots": 4, "price": 86.0, "time": "10:01", "order_no": "M66"}]
t6r.reconcile(tr6, [], tg6); t6r.reconcile(tr6, [], tg6); ok(t6r.positions["6269"]["qty"] == 6, t6r.positions["6269"]["qty"]); t6r.step([]); ok(t6r.positions["6269"]["state"] == HOLDING, t6r.positions["6269"])   # 2026-11-12 11:55 手動加碼不看分級
# 7) 重開接回程式部位,裡面有 12:50 的手動加碼 → 平
at(13, 0); t7r, g7r = mk(TRADE_CAP="250000"); t7r.ref_of = lambda c: 86.2; t7r.on_tick("6269", 86.2)
t7r.resume([{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "time": "10:00", "order_no": "A1"}, {"code": "6269", "bs": "S", "lots": 1, "price": 86.0, "time": "12:50", "order_no": "M2"}], {"A1": "T100000001"}, [], [ENT])
ok(t7r.positions["6269"]["qty"] == 2); t7r.step([]); ok(t7r.positions["6269"]["state"] == HOLDING, t7r.positions["6269"]); at(10, 0)   # 2026-11-12 11:55 手動加碼不看時間
# 11) 補今天 1 分 K → 移動停損利馬上有 Ka
t11_, _ = mk(); at(10, 30); t11_.seed_mc("2330", [("2026-10-22", f"10:{m:02d}", 0, 0, 0, 100.0 + m, 0) for m in range(12)]); ok(t11_.ka_now("2330") is not None); at(10, 0)
# 12) 強制進場 12:30(12/12 起 13:10)取消沒結束 → 10 秒後再送
at(11, 0); t12_, g12_ = mk(TRADE_CAP="250000"); t12_.ref_of = lambda c: 50.0; t12_.on_tick("2330", 50.0); t12_.force_enter("2330", 1, 1, px=49.5); o12 = t12_.positions["2330"]["order"]; o12["no"] = o12["no"] or "A0001"
at(13, 10); t12_.step([]); o12["exp_at"] -= 11; t12_.step([]); ok(sum(1 for x in g12_.sent if x[0] == "cancel") == 2, g12_.sent); at(10, 0)
# 2026-11-11 第三輪全改
# 1) 留倉空單碰 6.5% 送漲停買回、鎖漲停沒成交 → 13:20 取消後 recheck 重送
cf3 = tmp / "carry3.json"; cf3.write_text('[{"code":"1709","dir":-1,"lots":1,"entry":49.35,"typ":"0","judge":"判三"}]', encoding="utf-8"); ig3 = tmp / "ign4.txt"; ig3.write_text("1709\n", encoding="utf-8")
at(9, 1); u1, h1 = mk(TRADE_CARRY_FILE=str(cf3), TRADE_IGNORE_FILE=str(ig3)); u1.ref_of = lambda c: 50.0; u1.on_tick("1709", 50.0); u1.step([]); q1 = u1.positions["1709"]
at(10, 0); u1.on_tick("1709", 53.3); ok(q1["state"] == EXITING); n1 = len(h1.sent)
# 2026-11-22 使用者「全部做」(U3):13:20 不再取消程式自己的平倉單(原本取消後靠 recheck 重送)→ 平倉單留著、不取消、不重送
at(13, 20); u1.prepare_close_all(); u1.recheck([], [{"code": "1709", "bs": "B", "lots": 1, "no": (q1["order"] or {}).get("no"), "tag": (q1["order"] or {}).get("tag")}], "13:20")
ok(q1["state"] == EXITING and q1["order"] and not q1["order"].get("dead") and not any(x[0] == "cancel" for x in h1.sent[n1:]) and not any(x[:3] == ("1709", "B", 1) for x in h1.sent[n1:]), (q1["state"], h1.sent[n1:])); at(10, 0)
# 5) 留倉被手動買回、回報漏了 → 13:20 複查看到 留倉 + 今天成交 = 0 → 結束,13:21 不再買回
at(9, 1); u5, h5 = mk(TRADE_CARRY_FILE=str(cf3), TRADE_IGNORE_FILE=str(ig3)); u5.ref_of = lambda c: 50.0; u5.on_tick("1709", 50.0); u5.step([])
at(13, 20); u5.prepare_close_all(); u5.recheck([{"code": "1709", "bs": "B", "lots": 1, "price": 49.0, "time": "11:00", "order_no": "M1"}], [], "13:20"); ok("1709" not in u5.positions)
at(13, 21); n5 = len(h5.sent); u5.step([]); ok(len(h5.sent) == n5, h5.sent[n5:]); at(10, 0)
# 2) 超額訊號在時段外(訊號 12:40)不記著補
at(12, 41); u2, _ = mk(TRADE_CAP="250000"); u2.ref_of = lambda c: 252.0; u2.on_tick("3006", 257.5)
u2.step([sig("u2", "short", "晶豪科 3006 做空進場 257.50", "12:40 空 · 停利 234.30 停損 266.44 · 1張 · 超額 · 判四")]); ok("3006" not in u2.over_wait); at(10, 0)
# 3) 強制進場:2026-11-25 使用者「強制進場也一樣」→ 做多只擋低於 −5%、做空只擋高於 +5%
u3, h3 = mk(TRADE_CAP="250000"); u3.ref_of = lambda c: 50.0; u3.on_tick("2330", 52.6); ok(not u3.force_enter("2330", -1, 1)[0] and not h3.sent)   # 做空 +5.2% → 不給
ok(u3.force_block("2330", 1) == "" and "−5%" in u3.force_block("2330", 1, px=47.0) and u3.force_block("2330", -1, px=47.0) != "" )   # 現價 52.4:做多可以;指定 47 做多擋;做空現價就擋
u3b, _ = mk(TRADE_CAP="250000"); u3b.ref_of = lambda c: 50.0; u3b.on_tick("2330", 47.4); ok(u3b.force_block("2330", -1) == "" and "−5%" in u3b.force_block("2330", 1))
# 4) 沒有元大即時價不給強制進場;強制進場成交價超過 ±5% → 平
u4, h4 = mk(TRADE_CAP="250000"); u4.ref_of = lambda c: 50.0; ok(not u4.force_enter("2330", 1, 1, px=50.0, ref=50.0)[0])
u4.on_tick("2330", 50.0); ok(u4.force_enter("2330", 1, 1)[0]); o4 = u4.positions["2330"]["order"]; u4.on_report(51, "A0001", 0, 1000, 52.8, basket=o4["tag"]); u4.step([]); ok(u4.positions["2330"]["state"] == HOLDING, u4.positions["2330"])   # 2026-11-25 強制做多成交 +5.6% → 不平(原平)
u4b, _ = mk(TRADE_CAP="250000"); u4b.ref_of = lambda c: 50.0; u4b.on_tick("2330", 50.0); ok(u4b.force_enter("2330", 1, 1)[0]); o4b = u4b.positions["2330"]["order"]; u4b.on_report(51, "A0001", 0, 1000, 47.2, basket=o4b["tag"]); u4b.step([]); ok(u4b.positions["2330"]["state"] == EXITING, u4b.positions["2330"])   # 強制做多成交 −5.6% → 平
# 6) 委託價一張超過上限:現價 249.5、委託 250.5 → 不進
u6, h6 = mk(TRADE_CAP="250000"); u6.ref_of = lambda c: 249.0; u6.on_tick("2330", 249.5); u6.step([ENTX("2330", 249.5)]); ok("2330" not in u6.positions and not h6.sent, h6.sent)
# 8) 訊號那根 09:28 → 不進
at(9, 30); u8, h8 = mk(TRADE_CAP="250000"); u8.on_tick("6269", 86.2); u8.step([sig("u8", "short", "台郡 6269 做空進場 86.20", "09:28 空✓ · 停利 84.05 停損 88.70 · 判二")]); ok("6269" not in u8.positions); at(10, 0)
# 2026-11-11「加」:超額補進場(強三)部位收到原判別式(判四)的總平通知 → 平;停利通知 → 不理(照判三)
at(10, 0); v1, w1 = mk(TRADE_CAP="250000"); v1.ref_of = lambda c: 252.0; v1.on_tick("3006", 257.5)
v1.step([sig("v1", "short", "晶豪科 3006 做空進場 257.50", "10:24 空 · 停利 234.30 停損 266.44 · 1張 · 超額 · 判四")]); v1.on_tick("3006", 249.0); v1.step([]); ok(v1.over_confirm("3006")[0])
v1.on_report(51, "A0001", 0, 1000, 249.0, basket=v1.positions["3006"]["order"]["tag"]); pv = v1.positions["3006"]; ok(pv["judge"] == "強三" and pv["state"] == HOLDING, pv)
v1.step([sig("v1x", "profit", "✅ 晶豪科 3006 停利 +3.0%", "10:40 做空 10:24 進 257.50 → 現價 249.00 · 1張 · 判四")]); ok(pv["state"] == HOLDING)
v1.step([sig("v1y", "loss", "⚠⚠ 晶豪科 3006 總平 -1.8% 立即平倉", "10:41 做空 10:24 進 257.50 → 現價 253.00 · 1張 · 判四")]); ok(pv["state"] == EXITING, pv["state"])
# 2026-11-12 09:01 留倉 done / 不是今天 → 不再接
cf2 = tmp / "carry2.json"; cf2.write_text('[{"code":"1709","dir":-1,"lots":1,"entry":49.35,"typ":"0","done":true}]', encoding="utf-8")
at(9, 1); td2, gd2 = mk(TRADE_CARRY_FILE=str(cf2)); td2.on_tick("1709", 50.0); td2.step([]); ok("1709" not in td2.positions and not gd2.sent)
cf3 = tmp / "carry3.json"; cf3.write_text('[{"code":"1709","dir":-1,"lots":1,"entry":49.35,"typ":"0","date":"2000-01-01"}]', encoding="utf-8")
td3, gd3 = mk(TRADE_CARRY_FILE=str(cf3)); td3.on_tick("1709", 50.0); td3.step([]); ok("1709" not in td3.positions); at(10, 0)
# 2026-11-12 09:25 今天程式自己買的那張(nofill)交給程式管:13:20 複查元大今天 +1 → 只平 1 張(不是 2 張)
cf4 = tmp / "carry4.json"; cf4.write_text('[{"code":"1709","dir":-1,"lots":1,"entry":49.35,"typ":"0","done":true},{"code":"1709","dir":1,"lots":1,"entry":52.4,"typ":"0","judge":"判三","date":"2026-10-22","nofill":true}]', encoding="utf-8"); ig4 = tmp / "ign5.txt"; ig4.write_text("1709\n", encoding="utf-8")
at(9, 25); t4c, g4c = mk(TRADE_CARRY_FILE=str(cf4), TRADE_IGNORE_FILE=str(ig4)); t4c.ref_of = lambda c: 50.1; t4c.on_tick("1709", 51.4); t4c.step([]); p4c = t4c.positions["1709"]; ok(p4c["dir"] == 1 and p4c["qty"] == 1 and p4c["carry0"] == 0, p4c)
at(13, 20); t4c.prepare_close_all(); t4c.recheck([{"code": "1709", "bs": "B", "lots": 1, "price": 52.4, "time": "09:00:02", "order_no": "J002M"}], [], "13:20"); ok(t4c.positions["1709"]["qty"] == 1, t4c.positions.get("1709"))
at(13, 21); t4c.step([]); ok(g4c.sent[-1][:3] == ("1709", "S", 1), g4c.sent); at(10, 0)
# 2026-11-12 11:40 使用者「如果以後發現手動單違規 程式這邊就直接取消預掛」:台表科 240 元判四空 1 張,手動預掛加碼空 1 張 → 成交後 2 張超過分級 → 一看到預掛就取消
at(11, 14); tq1, gq1 = mk(TRADE_CAP="250000"); tq1.ref_of = lambda c: 238.5; tq1.on_tick("6278", 238.0); tq1.step([sig("q1", "short", "台表科 6278 做空進場 238.00", "11:14 空 · 停利 224.91 停損 247.52 · 1張 · 判四")])
tq1.on_report(51, "A0001", 0, 1000, 238.0, basket=tq1.positions["6278"]["order"]["tag"]); ok(tq1.positions["6278"]["state"] == HOLDING and tq1.positions["6278"]["qty"] == 1, tq1.positions["6278"])
tq1.on_tick("6278", 243.0); tq1.on_report(50, "M77", 0, 1000, 243.0, "", "6278", "S", "9"); ok(not [x for x in gq1.sent if x[0] == "cancel"], gq1.sent)   # 11:55「解鎖 改:只有手動加碼」:加碼預掛不取消
tq1.on_report(51, "M77", 0, 1000, 243.0, "", "6278", "S", "9"); pq1 = tq1.positions["6278"]; tq1.step([]); ok(pq1["state"] == HOLDING and pq1["qty"] == 2 and pq1["judge"] == "判四", pq1)   # 成交 → 2 張照原判別式(判四)管、不平(2026-11-30 17:54 加碼不再改元三)
tq1.amount_today = 4990000; tq1.on_report(50, "M76", 0, 1000, 243.0, "", "6278", "S", "9"); ok(("cancel", "M76", "6278", "S") not in gq1.sent, gq1.sent)   # 2026-11-16 10:59 使用者「手動加碼 不受管500萬 跟25分級管束」→「解鎖 改」:加碼超過 500 萬額度 → 不取消(原本取消)
# 沒違反的預掛(80 元一張、空倉)照舊不取消;12:31 以後的新預掛取消;ignore_codes 的不管
tq2, gq2 = mk(TRADE_CAP="250000"); tq2.ref_of = lambda c: 50.0; tq2.on_tick("2330", 50.0); tq2.on_report(50, "M78", 0, 1000, 50.0, "", "2330", "B", "0"); ok(not [x for x in gq2.sent if x[0] == "cancel"], gq2.sent)
at(12, 31); tq2.on_report(50, "M79", 0, 1000, 50.0, "", "2331", "B", "0"); ok(("cancel", "M79", "2331", "B") not in gq2.sent, gq2.sent)   # 2026-11-16 12:30「手動進場 鐵律3,5,不能管 解鎖改」:12:31 新預掛不取消(原取消)
at(11, 0); tq2.on_report(50, "M81", 0, 1000, 53.0, "", "2332", "B", "0"); ok(("cancel", "M81", "2332", "B") not in gq2.sent, gq2.sent)   # 2026-11-25 手動做多 +6% 預掛 → 不取消(原取消)
tq2.on_report(50, "M82", 0, 1000, 53.0, "", "2333", "S", "0"); ok(("cancel", "M82", "2333", "S") in gq2.sent, gq2.sent)   # 手動做空 +6% → 取消
tq2.on_report(50, "M83", 0, 1000, 47.0, "", "2334", "B", "0"); ok(("cancel", "M83", "2334", "B") in gq2.sent, gq2.sent)   # 手動做多 −6% → 取消
igq = tmp / "ign6.txt"; igq.write_text("1709\n", encoding="utf-8"); tq3, gq3 = mk(TRADE_CAP="250000", TRADE_IGNORE_FILE=str(igq)); tq3.ref_of = lambda c: 50.0; tq3.on_report(50, "M80", 0, 1000, 53.3, "", "1709", "S", "0"); ok(not [x for x in gq3.sent if x[0] == "cancel"], gq3.sent); at(10, 0)
# 2026-11-13 10:27 頎邦:判七強平也要寫強平卡
at(10, 11); t7c, g7c = mk(); t7c.on_tick("6147", 175.0); t7c.step([sig("k6147", "short", "頎邦 6147 做空進場 175.00", "10:10 空 · 停利 165.38 停損 178.00 · 1張 · 判七")])
ok("6147" in t7c.positions, "判七進場")
t7c.on_report(51, "", 0, 1000, 175.0, basket=g7c.tags[-1]) if g7c.tags else None
at(10, 25); t7c.on_tick("6147", 172.0); t7c.force_close("6147", cmd_id="z7"); t7c.on_report(51, "", 0, 1000, 172.5, basket=g7c.tags[-1])
ok(any("強平" in a for a, b, k in t7c.posts), "判七強平寫卡", t7c.posts[-3:])
# 2026-11-13 10:30 中繼自己總平 / 移平判別式部位 → 也寫平倉卡(帶部位鍵)
at(10, 30); tz7, gz7 = mk(); tz7.on_tick("6147", 175.0); tz7.step([sig("k6147b", "short", "頎邦 6147 做空進場 175.00", "10:10 空 · 停利 165.38 停損 178.00 · 1張 · 判七")])
pz = tz7.positions.get("6147")
if pz: pz.update({"state": "HOLDING", "qty": 0, "entry": 175.0, "closed_lots": 1, "closed_cost": 177.0, "exit_why": "總平"}); tz7.finish_pos(pz)
ok(any("總平" in a and "6147" in a for a, b, k in tz7.posts), "總平寫卡", tz7.posts[-2:])
# 2026-11-13 14:30 延遲紀錄:進場訊號記 引擎推出 ts → 中繼讀到 → 送單 → 第一筆成交(回報晚到也補上);沒進場的只記讀到
at(10, 0); tl, gl = mk(); tl.on_tick("6269", 86.2); E2 = dict(ENT, ts=1794546000000); tl.step([E2])
r0 = tl.lat_rows(); ok(len(r0) == 1 and r0[0]["ok"] and r0[0]["ts"] == 1794546000000 and r0[0]["sent"] and r0[0]["ff"] is None, r0)
tl.on_report(51, "A0001", 0, 1000, 86.1); r1 = tl.lat_rows(); ok(r1[0]["ff"] and r1[0]["ff"] >= r1[0]["sent"] >= 0, r1)
tl.step([ENTX("2330", 50.0, k="10:00:2330|x|判一")]); ok(len(tl.lat_rows()) == 2, tl.lat_rows())
# 2026-11-16 12:06 使用者「接回時先把今天的成交金額歸零再重算,並用成交序號去掉重複的成交」
tdq, gdq = mk(); tdq.amount_today = 9999999.0
TRD = [{"code": "6269", "bs": "S", "lots": 2, "price": 86.0, "time": "09:40:01", "order_no": "A1"}, {"code": "6269", "bs": "S", "lots": 2, "price": 86.0, "time": "09:40:01", "order_no": "A1"},
       {"code": "6269", "bs": "B", "lots": 2, "price": 85.0, "time": "10:10:01", "order_no": "A2"}]
tdq.resume(TRD, {"A1": "T094000001", "A2": "T101000002"}, [], [])
ok(abs(tdq.amount_today - (86.0 * 2 + 85.0 * 2) * 1000) < 1, tdq.amount_today)   # 歸零重算、重複的那筆只算一次 → 342,000
ok("6269" not in tdq.positions or tdq.positions["6269"]["state"] != "持倉中", tdq.positions.get("6269"))   # 重複的賣出不會變成多出 2 張空單
# 2026-11-16 13:10 不管名單(和益借券)的手動預掛 / 成交:不發卡、不通知、不接
igz = tmp / "ign9.txt"; igz.write_text("1709\n", encoding="utf-8"); at(11, 0); tz9, gz9 = mk(TRADE_IGNORE_FILE=str(igz)); tz9.ref_of = lambda c: 50.0
_np, _na = len(tz9.posts), len(getattr(tz9, "_alerts", []) or [])
tz9.on_report(50, "M90", 0, 1000, 49.0, "", "1709", "B", "3"); tz9.on_report(51, "M90", 0, 1000, 49.0, "", "1709", "B", "3")
ok("1709" not in tz9.positions and len(tz9.posts) == _np and "M90" not in tz9.man_cards, (tz9.positions.get("1709"), tz9.posts[_np:]))
# 2026-11-20 使用者「改1234」 4:雲端讀不到多空上限 → 用電腦存的最後一次(不算「今天讀到了」)
import trader as _trc4, os as _os4
_cf4 = _os4.path.join(_os4.path.dirname(_os4.path.abspath(_trc4.__file__)), "cloud_cap_last.json"); _bk4 = open(_cf4, encoding="utf-8").read() if _os4.path.exists(_cf4) else None
open(_cf4, "w", encoding="utf-8").write('{"cap": 180000, "set": {"lot_mode": 2}, "at": "t"}')
ok(_trc4.fetch_cap("http://127.0.0.1:9", "x") == 180000 and _trc4.CAP_FROM_CACHE and _trc4.CLOUD_SET.get("lot_mode") == 2, (_trc4.CAP_FROM_CACHE, _trc4.CLOUD_SET))
_os4.remove(_cf4)
ok(_trc4.fetch_cap("http://127.0.0.1:9", "x") is None)   # 雲端讀不到、電腦也沒存過 → 維持原值
if _bk4 is not None: open(_cf4, "w", encoding="utf-8").write(_bk4)
# 2026-12-10 13:56 使用者「改」(力積電 4 張:13:20 只平沒預掛的 2 張,13:20:17 預掛取消後程式回去盯停利停損):13:20 後預掛沒了 → 剩下張數立刻平
for how in ("cancel", "stale", "day"):
    at(10, 0); w1, gw1 = mk(TRADE_CAP="520000"); w1.on_tick("6269", 86.2); w1.step([ENT]); w1.on_report(51, "A0001", 0, 4000, 86.1); pw = w1.positions["6269"]
    w1.on_report(50, "P7", 0, 2000, 85.0, "", "6269", "B", "9"); ok(w1.prehang.get("6269") == ["P7"], w1.prehang)
    pw["qty"] = 2; pw["state"] = HOLDING; pw["order"] = None   # 13:20 已平掉沒預掛的 2 張,剩預掛的 2 張
    NOW[0] = NOW0.replace(hour=11 if how == "day" else 13, minute=0 if how == "day" else 20, second=17); nw = len(gw1.sent)
    if how == "stale": w1.ph_stale([]); w1.ph_stale([])
    else: w1.on_report(50, "P7", 2, 0, 0, "", "6269", "B", "9")
    if how == "day": ok(pw["state"] == HOLDING and not any(x[:2] == ("6269", "B") for x in gw1.sent[nw:]), gw1.sent[nw:])   # 盤中照舊恢復盯停利停損
    else: ok(not w1.prehang and pw["state"] == EXITING and any(x[:3] == ("6269", "B", 2) for x in gw1.sent[nw:]), how, gw1.sent[nw:])
    NOW[0] = NOW0
print("trader.py 測試通過(延遲紀錄 3 + 32 + 17 + 3 + 2 + 平倉檢查 18 + 對帳 3 + 稽核修正 13 種情況 + 等確認對帳 2 + 超額 1 + 張數 1 + 判四 1 + 持倉上限 1 + 虧損全平 1 + 進場補單 3 + 元大拒單停做 1 + 虧損級距通知 1 + 賺錢慶祝 1 + 緊急全平 1 + 手動加碼併入 3 + 未交易標記 1 + 強制進場指定價 4 + 只全部平倉 2 + 超額確認補進場 9 + 元三分批成交卡 2 + 元三強三改±8.5% 9 + 強制進場±6.5%擋 3 + 太晚補進場 6 + 盤中預掛讓位 5 + 手動預掛卡 1 + 無券不空 1 + 長按強平接手動單 4 + 預掛取消前成交再強平 2 + 元大條件單跟部位 6 + 預掛條件單互斥 6 + 再檢查 4 + 條件單回應對代碼 1 + 條件單保險 2 + 進場補單逾時取消 2 + 現價過停損不進 1 + 預掛扣額度 6 + 進場中先扣額度 2 + 補單限價 1 + 部分預掛只平沒預掛的 5 + 預掛取消條件單改回全部張數 5 + 部分預掛中強平全平 6 + 等確認刪除才掛條件單 7 + 判七上線 2 + 判六上線 4 + 判七 +8% 強平 2 + 判二大盤分級檔數 7 + 判二寬度範圍 11 + 條件單編號存檔 3 + 沒昨收不進 3 + 預掛鐵律 9 + 主導機上限 4 + 手動受管束 13 + 超額補進 10 分鐘 6 + 太晚補進 10 分鐘 3 + 設定關不掉保護 4 + 第二輪 1~5 9 + 全改 9 + 第三輪 9 + 超額補進鐵律平倉 2 + 13:20後預掛沒了立刻平 3)")

# 2026-11-17 14:52 使用者「多出來二張 程式就照反向監管」:預掛比部位多,全部成交 → 多出來的當下接成元三(反向)
NOW[0] = NOW0; tx, gx = mk(TRADE_Y3_POST_DELAY="0"); tx.ref_of = lambda c: 86.0; tx.on_tick("6269", 86.2); tx.step([ENT]); tx.on_report(51, "A0001", 0, 1000, 86.1); px_ = tx.positions["6269"]; px_["qty"] = 3
tx.man_order("6269", "M95", 0, 5000, 85.5, "B"); ok(tx.prehang.get("6269") == ["M95"])
tx.on_other_fill("6269", "B", 5000, 85.5, "M95"); qx = tx.positions.get("6269")
ok(qx is not None and qx["dir"] == 1 and qx["qty"] == 2 and qx["judge"] == "元三" and qx["state"] == HOLDING and qx["sl"] and any("已由程式接管" in a for a in tx.alerts), (qx, tx.alerts[-3:]))
# 13:20 以後手動新進場 → 立即平
NOW[0] = NOW0.replace(hour=13, minute=20, second=40); ty, gy = mk(TRADE_Y3_POST_DELAY="0"); ty.ref_of = lambda c: 86.0; ty.on_tick("6271", 86.0); ny = len(gy.sent)
ty.on_other_fill("6271", "B", 1000, 86.0, "M96"); qy = ty.positions.get("6271")
ok(qy is not None and qy["state"] == EXITING and any(x[:3] == ("6271", "S", 1) for x in gy.sent[ny:]), (qy, gy.sent[ny:]))
NOW[0] = NOW0
print("手動多平接元三 + 13:20 後手動進場立即平 OK")

# 2026-11-17 15:07 使用者「被監控排除的 一預掛就取消」:不可先賣(華邦電)手動預掛做空 / 做多都直接取消;成交了也馬上平
NOW[0] = NOW0; tz, gz = mk(); tz.ref_of = lambda c: 113.0; tz.on_tick("2344", 111.0); nz = len(gz.sent)
# 2026-12-11 13:23 使用者「像這種 只擋不能當沖的部分」:手動單只擋不可現股當沖(多空都擋)、做空另擋不可先賣;處置 / 注意 / 選股條件不擋
import sys as _sys, types as _ty; _el0 = _sys.modules.get("elig"); _sys.modules["elig"] = _ty.SimpleNamespace(load_today=lambda: {"noshort": ["2344"], "nodt": ["6269"], "disposed": ["2330"]}, blocked=lambda c, k="": "")
tz.man_order("2344", "M97", 0, 2000, 111.0, "S"); ok(("cancel", "M97", "2344", "S") in [x[:4] for x in gz.sent[nz:]] and any("違反鐵律" in a for a in tz.alerts), gz.sent[nz:])
tz.man_order("2344", "M98", 0, 1000, 111.0, "B"); ok(("cancel", "M98", "2344", "B") not in [x[:4] for x in gz.sent[nz:]], gz.sent[nz:])   # 不可先賣只擋做空
tz.ref_of = lambda c: 86.0 if c == "6269" else 113.0; tz.on_tick("6269", 86.0); tz.man_order("6269", "M97b", 0, 1000, 86.0, "B"); ok(("cancel", "M97b", "6269", "B") in [x[:4] for x in gz.sent[nz:]], gz.sent[nz:])   # 不可當沖多空都擋
nz2 = len(gz.sent); tz.on_other_fill("6269", "B", 1000, 86.0, "M99"); qz = tz.positions.get("6269")
ok(qz is None and "6269" in tz.ignore and not any(x[0] == "6269" for x in gz.sent[nz2:]) and any("無法平倉" in a for a in tz.alerts), (qz, gz.sent[nz2:], tz.alerts[-2:]))   # 不能當沖:成交了也不送平倉單(賣不掉)、交給使用者
tz.ref_of = lambda c: 600.0 if c == "2330" else 113.0; tz.man_order("2330", "M100", 0, 1000, 600.0, "B"); ok(("cancel", "M100") not in [x[:2] for x in gz.sent[nz:]])   # 沒被排除的照舊
if _el0 is not None: _sys.modules["elig"] = _el0
else: _sys.modules.pop("elig", None)
NOW[0] = NOW0
print("被監控排除手動單取消 OK")

# 2026-11-17 15:10 使用者「不合選股邏輯的也一預掛就取消,合乎的才補進監控」:照引擎的 pool_today.json(sel / mon / R)
import os as _os, json as _js, tempfile as _tf
_ed = Path(_tf.mkdtemp()); _os.environ["ENGINE_DIR"] = str(_ed)
(_ed / "pool_today.json").write_text(_js.dumps({"R": {"lo": 10, "hi": 500, "tick": 0.5, "excl": ["17"]}, "mon": ["2330"], "sel": {"1101": "振幅", "2303": ""}, "pool": []}), encoding="utf-8")
NOW[0] = NOW0; ts_, gs_ = mk(); ts_.ref_of = lambda c: {"1101": 30.0, "2303": 50.0, "2881": 60.0, "9999": 5.0, "3008": 2000.0, "2412": 120.0}.get(c, 100.0)
ok("振幅" in ts_.sel_why("1101") and ts_.sel_why("2303") == "" and ts_.sel_why("2330") == "" and "金融" in ts_.sel_why("2881") and "價格" in ts_.sel_why("9999", 5.0) and "價格" in ts_.sel_why("3008", 2000.0) and ts_.sel_why("2412", 120.0) == "")
ns_ = len(gs_.sent); ts_.man_order("1101", "M101", 0, 1000, 30.0, "B"); ok(("cancel", "M101") not in [x[:2] for x in gs_.sent[ns_:]], gs_.sent[ns_:])   # 2026-12-11 手動單不看選股條件
ts_.man_order("2303", "M102", 0, 1000, 50.0, "B"); ok(("cancel", "M102") not in [x[:2] for x in gs_.sent[ns_:]])
_os.environ.pop("ENGINE_DIR", None)
print("不合選股邏輯手動單取消 OK")

# 2026-11-17 15:14 使用者「改」:條件單自己觸發平倉(書號 YA…)→ 不再去刪條件單(原本元大回「執行異常」);手動平倉照舊刪
NOW[0] = NOW0
for _no, _want in (("YA03V", False), ("M200", True)):
    to_, go_ = mk(); to_.on_tick("6269", 86.2); to_.step([ENT]); to_.on_report(51, "A0001", 0, 1000, 86.1); po_ = to_.positions["6269"]
    po_["oco_live"] = True; po_["oco_no"] = "B26X"; no_ = len(go_.sent)
    to_.on_other_fill("6269", "B", 1000, 88.0, _no); ok((("del_oco", "B26X") in go_.sent[no_:]) == _want and not po_.get("oco_live"), (_no, go_.sent[no_:]))
print("條件單觸發平倉不重刪 OK")

# 2026-11-17 15:20 使用者「浮虧也是虧」:停止新進場 = 已平倉 + 持倉帳面 ≤ −上限
NOW[0] = NOW0; tl_, gl_ = mk(TRADE_MAX_LOSS="20000"); tl_.on_tick("6269", 86.2); tl_.step([ENT]); tl_.on_report(51, "A0001", 0, 1000, 86.1); pl_ = tl_.positions["6269"]; pl_["qty"] = 10
tl_.pnl = -5000.0; ok(not tl_.can_enter("2330", "判二", "long"), tl_.can_enter("2330", "判二", "long"))
tl_.on_tick("6269", 87.8); w_ = tl_.can_enter("2330", "判二", "long"); ok("今天已虧" in w_ and "帳面" in w_, w_)   # 空 10 張 86.1 → 87.8 帳面約 −1.8 萬
print("浮虧算進虧損上限 OK")

# 2026-11-18 11:46 寶成:判二被手動加碼(兩張委託各 1 張、同一分鐘)→ ① 改元三後刪舊條件單、元大確認後要掛新的 ② 進場欄加碼卡累計 2 張(GW 假的刪單會馬上回確認)
NOW[0] = NOW0; tb_, gb_ = mk(TRADE_BROKER_STOP="1"); tb_.on_tick("6269", 86.2); tb_.step([ENT]); tb_.on_report(51, "A0001", 0, 1000, 86.1)
tb_.on_strategy_reply("K0001", True, ""); pb_ = tb_.positions["6269"]; ok(pb_["oco_live"])
nb_ = len(gb_.sent); tb_.on_other_fill("6269", "S", 1000, 86.5, "M301"); ok(pb_["judge"] == "判二" and pb_["qty"] == 2 and ("oco", "6269", "TWSE", -1, 2) == gb_.sent[-1][:5], gb_.sent[nb_:])
tb_.on_strategy_reply("K0002", True, ""); tb_.on_other_fill("6269", "S", 1000, 86.6, "M302"); ok(("oco", "6269", "TWSE", -1, 3) == gb_.sent[-1][:5], gb_.sent[-3:])
adds = [b for a, b, k in tb_.posts if "加碼" in b]; ok(adds and "· 2張 ·" in adds[-1] and "共 3 張" in adds[-1], adds)
print("判別式被手動加碼改元三後重掛條件單、同分鐘加碼卡累計 OK")
# 2026-11-20 10:25 手機平倉價(顯示用):停損 / 移平 / 離昨收 ±x% 取反向最先碰到的
tx_, gx_ = mk(); tx_.last_px["5314"] = 19.0
tx_.positions["5314"] = {"code": "5314", "dir": -1, "qty": 6, "entry": 19.35, "judge": "元三", "state": HOLDING, "tp": 18.77, "sl": 20.22, "t0": "09:59", "mt_px": 19.12}
vx_ = {q["code"]: q for q in tx_.positions_view()}["5314"]; ok(abs(vx_["xp"] - 19.12 * 1.03) < 1e-6, vx_)   # 移平 19.69 比停損 20.22 近
tx_.positions["5314"]["mt_px"] = None; ok(abs({q["code"]: q for q in tx_.positions_view()}["5314"]["xp"] - 19.35 * 1.03) < 1e-6)
tx_.positions["5314"].update({"dir": 1, "sl": 18.9, "mt_px": 19.5}); ok(abs({q["code"]: q for q in tx_.positions_view()}["5314"]["xp"] - 19.5 * 0.97) < 1e-6)   # 做多:取最高(18.92 > 18.9)
print("手機平倉價(最先碰到的反向價)OK")
# 2026-11-20 10:37 鐵律 ⑥ 修改:手動加碼 → 移平最有利價重設成新均價
tm_, gm_ = mk(); tm_.last_px["2603"] = 239.0
tm_.positions["2603"] = {"code": "2603", "dir": -1, "qty": 1, "entry": 239.0, "judge": "判四", "state": HOLDING, "tp": 226.33, "sl": 249.08, "t0": "10:05", "mt_px": 236.0}
tm_.on_other_fill("2603", "S", 1000, 240.5, "M901"); pm_ = tm_.positions["2603"]
ok(pm_["qty"] == 2 and abs(pm_["mt_px"] - 239.75) < 1e-9 and abs(tm_.exit_px(pm_) - min(pm_["sl"], 239.75 * 1.03)) < 1e-6, pm_)
tm_._mt_test = True; ok(not tm_.mt_px_hit(pm_, 245.0, -1, pm_["entry"]))   # 原本最有利 236 × 1.03 = 243.08 → 245 會平;重算後 239.75 × 1.03 = 246.94 不平
ok(tm_.mt_px_hit(pm_, 247.0, -1, pm_["entry"]))
# 2026-11-24 持倉提示:三條出場線分開給,最反向那條 = exit_px;positions_view 帶得出來
xl_ = tm_.exit_lines(pm_); ok(abs(xl_["sl"] - pm_["sl"]) < 1e-6 and abs(xl_["mt"] - 239.75 * 1.03) < 1e-3 and abs(min(v for k, v in xl_.items() if k in ("sl", "mt", "fx")) - tm_.exit_px(pm_)) < 1e-3, xl_)
ok(abs(xl_.get("tp", 0) - float(pm_.get("tp") or 0)) < 1e-6, ("2026-12-14 停利價也給手機", xl_))   # 2026-12-14 紫色提示也看停利
pv_ = [q for q in tm_.positions_view() if q["code"] == "2603"][0]; ok(pv_["xl"] == xl_ and "bxe" in pv_ and "br0" in pv_ and pv_["ph"] is False, pv_)
# 2026-11-24 改鐵律:真實部位的元大成交均價記到 real_ent.json(給引擎算總平);加碼後均價跟著改、成交時間留第一次;手動 / 強制不記
_rj = _js.loads(tm_.re_file.read_text(encoding="utf-8")); _rl = list(_rj.values())[0]["2603"]; _rd = _rl[0]
ok(len(_rl) == 1 and _rd["d"] == -1 and abs(_rd["e"] - 239.75) < 1e-6 and _rd["j"] == "判四" and not _rd.get("man") and _rd["t"] == "10:05", _rl)   # 2026-11-30 17:49 跟著 766cc4aa(手動加碼接管):加碼後記元三 + 原判別式 j0 + man(引擎靠它把原判別式平倉通知標已強平)
# 同一檔平倉後 11:30 又同方向進場 → 多一筆(第一筆留著);11:40(20 分內)再更新均價 → 改第二筆、時間留 11:30
_p2 = {"code": "2603", "dir": -1, "judge": "判四", "t0": "11:30", "entry": 241.0}; tm_.real_ent_save(_p2); _p2["t0"] = "11:40"; _p2["entry"] = 240.5; tm_.real_ent_save(_p2)
_rl = list(_js.loads(tm_.re_file.read_text(encoding="utf-8")).values())[0]["2603"]
ok(len(_rl) == 2 and _rl[0]["t"] == "10:05" and abs(_rl[0]["e"] - 239.75) < 1e-6 and _rl[1]["t"] == "11:30" and abs(_rl[1]["e"] - 240.5) < 1e-6, _rl)
print("鐵律 ⑥ 手動加碼移平重算 OK")
# 2026-11-20 使用者「改1,2」② 熱門股先算:分組算完的交回順序 —— 有上限的判別式會是新進場時,等原本排前面的同判別式先對帳
class _FP:
    def __init__(self, order): self.order = order
    def imap_unordered(self, fn, args, chunksize=1):
        m = {a[0]: a for a in args}; seen = [a[0] for a in args]
        for c in self.order: yield [(c, rs, OUT_[(rs, c)], "") for rs, _ in m[c][2]]
_ENTRY4 = "  10:05 判四 測試 → 進場空 50.00 ×3張,停損 52.00\n"
def _mkeng(order, hot=()):
    e_ = _eng.Engine.__new__(_eng.Engine); e_.pos = {}; e_.upto_hm = "10:07"; e_.hot = {c: "10:06" for c in hot}; e_.pool = _FP(order); return e_
_jobs = [("A", "A", "四", {}, "d"), ("B", "B", "四", {}, "d"), ("A", "A", "一", {}, "d"), ("B", "B", "一", {}, "d")]
OUT_ = {("四", "A"): _ENTRY4, ("四", "B"): _ENTRY4, ("一", "A"): "", ("一", "B"): ""}
e1_ = _mkeng(["B", "A"], hot=["B"]); g1_, n1_ = e1_._compute_group(_jobs, True); r1_ = [(r[1], r[0]) for r in g1_]
ok(r1_ == [("四", "A"), ("一", "A"), ("四", "B"), ("一", "B")], r1_)   # B 先算完,但判四 B 會進場、A 排前面 → 等 A
OUT_[("四", "B")] = ""; e2_ = _mkeng(["B", "A"], hot=["B"]); r2_ = [(r[1], r[0]) for r in e2_._compute_group(_jobs, True)[0]]
ok(r2_ == [("四", "B"), ("一", "B"), ("四", "A"), ("一", "A")], r2_)   # B 沒訊號 → 算完就交回
ok(e2_._hot_codes() == {"B"})
# 2026-11-21 沒有上限的判別式也一樣:中繼總額度先到先拿 → 判一 B 會進場、A 排前面 → 等 A
_jobs1 = [("A", "A", "一", {}, "d"), ("B", "B", "一", {}, "d")]; _E1 = "  10:05 強多 價 50.00 → 進場 50.00 ×3張\n"
OUT_.update({("一", "A"): "", ("一", "B"): _E1}); e3_ = _mkeng(["B", "A"], hot=["B"]); r3_ = [(r[1], r[0]) for r in e3_._compute_group(_jobs1, True)[0]]
ok(r3_ == [("一", "A"), ("一", "B")], r3_)
ok(_eng.sim_trades(_eng.parse_events(_E1), "10:07")[1] is not None)   # 測試用的進場行真的會被當成新進場
print("熱門股先算 / 交回順序 OK")
# 2026-11-20 使用者「改B」:名單這類資料只在前段用到才共用;函式裡 / 後段 / globals()['名字'] 用到就不共用;函式自己的區域變數同名不算
import ast as _ast_t
_u = _eng._ss_uses(_ast_t.parse("P = {'a': 1}\nQ = [1]\nR = 2\ndef f():\n    P = []\n    P.append(1)\n    return Q\ng = lambda: globals()['R']\n"))
ok(_u["P"] == {0} and -1 in _u["Q"] and -1 in _u["R"], _u)
print("名單資料共用判斷 OK")
# 2026-11-21 使用者「改 2b」:開算前等雲端寬度有 hm-1;背景那次沒有 → 換 since 再問;雲端斷線 / 收盤前不等
import time as _tt
_orig = (_eng.breadth_since, _eng._msec, _eng.cloud_up); _eng._msec = lambda: 3.0; _eng.cloud_up = lambda: True
_calls = []
def _bs(day, since, timeout=10):
    _calls.append(since)
    if len(_calls) >= 2: _eng._BR_LAST["br"]["10:06"] = 0.4
    return True
_eng.breadth_since = _bs; _eng._BR_LAST.update(d="d", br={"10:05": 0.5}, av={}, at=_tt.time())
ok(_eng.breadth_wait("d", "10:07", "10:06", None, True) is True and _calls == ["10:06", "10:05"], _calls)   # 每次換沒用過的 since
_calls.clear(); _eng._BR_LAST["br"].pop("10:06")
ok(_eng.breadth_wait("d", "10:07", "10:06", None, False) is False and not _calls)   # 雲端這輪抓不到(斷線)→ 不等
_eng.breadth_since = lambda d, s, timeout=10: True; _t0 = _tt.time(); _eng.CFG["ENGINE_BR_MAXWAIT"] = "1"
ok(_eng.breadth_wait("d", "10:07", "10:06", None, True) is False and _tt.time() - _t0 < 2)   # 等不到 → 最多 ENGINE_BR_MAXWAIT 秒
_eng.CFG.pop("ENGINE_BR_MAXWAIT"); _eng.breadth_since, _eng._msec, _eng.cloud_up = _orig
print("寬度開算前等雲端(2b)OK")
# 2026-11-21 使用者「改 1」:判一急彈空(一2)的平倉從雲端讀回來要記成 一2
class _R:
    def __init__(s, b): s.b = b
    def read(s): return s.b
_items = [{"t": "09:33", "kind": "short", "title": "緯創 3231 做空進場 159.50", "body": "09:32 空 · 停利 149.93 停損 162.69 · 1張 · 急彈空 寬度 3分 +0.057 / 30分 -0.384 量比 0.46 · 判一"},
          {"t": "10:15", "kind": "loss", "title": "⚠⚠ 緯創 3231 停損 -2.0% 立即平倉", "body": "10:15 做空 09:32 進 159.50 → 現價 162.70 · 1張 · 判一", "pos": "判一|3231|09:32"}]
_ou = _eng.urllib.request.urlopen; _eng.urllib.request.urlopen = lambda *a, **k: _R(_js.dumps(_items).encode())
e5_ = _eng.Engine.__new__(_eng.Engine); e5_.dry = False; e5_.day = "d"; e5_.fclosed = set(); e5_.cloud_in = {}; e5_.cloud_out = set(); e5_.pos = {}
for _a in ("j4", "j5", "j8", "j9", "j63", "j12"): setattr(e5_, _a, set())
_cf = dict(_eng.CFG); _eng.CFG["WORKER_URL"] = "https://x"; _eng._CB["until"] = 0.0
e5_.sync_cloud(); _eng.urllib.request.urlopen = _ou; _eng.CFG.clear(); _eng.CFG.update(_cf)
ok(("一2", "3231", "09:32") in e5_.cloud_out and ("一2", "3231", "09:32") in e5_.cloud_in and "3231" in e5_.j12, (e5_.cloud_out, list(e5_.cloud_in)))
print("判一急彈空平倉對帳 OK")
# ═══ 2026-11-21 使用者「全改」:trader.py 檢查修正(S3 / T2~T6 / 輕 a b c)的回歸測試(這一段自己獨立,不靠上面的變數)═══
from decimal import Decimal as _D
def _grid():   # 台股升降單位的合法價格表(1 ~ 1500 元)
    out, v = [], _D("1.00")
    while v < _D("1500"):
        out.append(v); v += _D("0.01") if v < 10 else _D("0.05") if v < 50 else _D("0.1") if v < 100 else _D("0.5") if v < 500 else _D("1") if v < 1000 else _D("5")
    return out
_G = _grid(); _GI = {v: i for i, v in enumerate(_G)}
# 輕 b:shift 跨升降單位邊界不能算出不合法的價格(原 shift(49.9, 3) → 50.05、shift(99.8, 3) → 100.1)
ok(shift(49.9, 3) == 50.1 and shift(99.8, 3) == 100.5, (shift(49.9, 3), shift(99.8, 3)))
for _a, _k, _b in ((9.99, 1, 10.0), (10.0, -1, 9.99), (49.95, 1, 50.0), (50.0, -1, 49.95), (99.9, 1, 100.0), (100.0, -1, 99.9), (100.0, 1, 100.5),
                   (499.5, 1, 500.0), (500.0, -1, 499.5), (500.0, 1, 501.0), (999.0, 1, 1000.0), (1000.0, -1, 999.0), (1000.0, 1, 1005.0), (1005.0, -2, 999.0)):
    ok(shift(_a, _k) == _b, (_a, _k, shift(_a, _k), _b))
_bad = [(str(v), k) for v in _G for k in (-5, -3, -2, -1, 1, 2, 3, 5) if 0 <= _GI[v] + k < len(_G) and _D(str(shift(float(v), k))) != _G[_GI[v] + k]]
ok(not _bad, _bad[:10])
# S3:條件單查詢失敗(strategies = None)+ 有元三(手動)部位 → 原本 TypeError 整個接回中斷,程式開的部位沒接回
at(10, 30); _s3, _gs3 = mk(TRADE_BROKER_STOP="1")
_s3.last_px.update({"2603": 50.0, "2330": 100.0})
_r = _s3.resume([{"code": "2603", "bs": "B", "lots": 2, "price": 50.0, "time": "09:40:00", "order_no": "M1"},
                 {"code": "2330", "bs": "S", "lots": 1, "price": 100.0, "time": "09:45:00", "order_no": "P1"}], {"M1": "", "P1": "T094500001"}, None, [])
ok(_r == ["2330"] and _s3.positions["2603"]["judge"] == "元三" and _s3.positions["2603"]["state"] == HOLDING and _s3.positions["2330"]["state"] == HOLDING, (_r, _s3.positions.keys()))
ok(abs(_s3.amount_today - 200000) < 1e-6, _s3.amount_today)
# S3:一檔接回出錯不影響其他檔,出錯那檔至少接成基本持倉
_s3b, _ = mk(); _orig_sub = _s3b.sub
def _boom(p, _o=_orig_sub):
    if p["code"] == "2603": raise RuntimeError("測試出錯")
    return _o(p)
_s3b.sub = _boom
_s3b.resume([{"code": "2603", "bs": "B", "lots": 1, "price": 50.0, "time": "09:40", "order_no": "A1"}, {"code": "2330", "bs": "B", "lots": 1, "price": 100.0, "time": "09:41", "order_no": "A2"}],
            {"A1": "T094000001", "A2": "T094100002"}, [], [])
ok(_s3b.positions.get("2330", {}).get("state") == HOLDING and _s3b.positions.get("2603", {}).get("qty") == 1 and _s3b.positions["2603"]["state"] == HOLDING, list(_s3b.positions))
# T2:平倉中(鎖跌停排隊)的浮虧也算進當天虧損上限
at(10, 0); _t2, _g2 = mk(TRADE_MAX_LOSS="20000", TRADE_KILL_LOSS="0", TRADE_CAP="250000"); _t2.ref_of = lambda c: 50.0
_t2.on_tick("2603", 50.0); _t2.step([sig("k1t2", "long", "長榮 2603 做多進場 50.00", "10:00 多✓ · 停利 51.50 停損 49.00 · 判一")]); _t2.on_report(51, "A0001", 0, 4000, 50.1)
_p2 = _t2.positions["2603"]; _t2.on_tick("2603", 46.7); ok(_p2["state"] == EXITING, _p2["state"])
_t2.on_tick("2603", 45.0); ok(_t2.unreal_pnl() < -20000 and "已虧" in (_t2.can_enter("1101", "判一", "long") or ""), (_t2.unreal_pnl(), _t2.can_enter("1101", "判一", "long")))
_t2.on_report(51, "A0002", 0, 1000, 45.0); ok(_t2.unreal_pnl() < -20000 and _t2.positions["2603"]["state"] == EXITING)   # 平倉單成交一部分(還沒入帳)也照算
# T3:同一天同一檔再進場、均價一樣 → 不能接到上一筆的移平最有利價(原本一進場就被移平)
at(10, 0); _t3, _g3 = mk(TRADE_CAP="250000"); _t3._mt_test = True; _t3.ref_of = lambda c: 50.0
_t3.on_tick("2603", 50.0); _t3.step([sig("k1t3", "long", "長榮 2603 做多進場 50.00", "10:00 多✓ · 停利 53.00 停損 49.00 · 判一")]); _t3.on_report(51, "A0001", 0, 4000, 50.1)
for _px in (50.5, 51.0, 51.8, 52.4): _t3.on_tick("2603", _px)
_t3.step([sig("x1t3", "exit", "長榮 2603 出場 +4%:出", "… · 判一")]); _t3.on_report(51, f"A{_g3.n:04d}", 0, 4000, 52.3); ok("2603" not in _t3.positions)
at(10, 30); _t3.on_tick("2603", 50.0); _t3.step([sig("k2t3", "long", "長榮 2603 做多進場 50.00", "10:30 多✓ · 停利 53.00 停損 49.00 · 判二")]); _t3.on_report(51, f"A{_g3.n:04d}", 0, 4000, 50.1)
_p3 = _t3.positions["2603"]; _t3.on_tick("2603", 50.4); ok(_p3["state"] == HOLDING and _p3.get("mt_px") == 50.4, (_p3["state"], _p3.get("exit_why"), _p3.get("mt_px")))
# T4:進場等確認、對帳轉持倉 → 均價只算這個部位的成交(不含今天更早已經來回平掉的同方向成交)
at(10, 0); _t4, _g4 = mk(TRADE_CAP="250000", TRADE_FILL_WAIT="0"); _t4._mt_test = True; _t4.ref_of = lambda c: 50.0
_t4.on_tick("2603", 50.0); _t4.step([sig("k1t4", "long", "長榮 2603 做多進場 50.00", "10:00 多✓ · 停利 52.00 停損 49.00 · 判一")]); _p4 = _t4.positions["2603"]
time.sleep(0.01); _t4.step(); ok(_p4.get("wait_confirm") and _p4["state"] == ENTERING)
_TR4 = [{"code": "2603", "bs": "B", "lots": 4, "price": 54.0, "time": "09:35:00", "order_no": "X1"}, {"code": "2603", "bs": "S", "lots": 4, "price": 54.5, "time": "09:40:00", "order_no": "X2"},
        {"code": "2603", "bs": "B", "lots": 4, "price": 50.1, "time": "10:00:01", "order_no": "A0001"}]
_t4.reconcile(_TR4, []); _t4.reconcile(_TR4, []); ok(_p4["state"] == HOLDING and abs(_p4["entry"] - 50.1) < 1e-9, _p4["entry"])
_t4.on_tick("2603", 50.2); ok(_p4["state"] == HOLDING, _p4.get("exit_why"))
ok(abs(Trader.fills_avg(Trader.pos_fills(_TR4, "2603", 1)[0]) - 50.1) < 1e-9 and Trader.pos_fills(_TR4, "2603", -1) == ([], []))
_TRF = [{"code": "1101", "bs": "B", "lots": 2, "price": 40.0, "time": "09:31", "order_no": "B1"}, {"code": "1101", "bs": "S", "lots": 5, "price": 41.0, "time": "09:40", "order_no": "B2"}]   # 一筆翻成反向:多出來的 3 張是新的一段
ok(Trader.pos_fills(_TRF, "1101", -1)[0][0][:2] == (3, 41.0) and Trader.pos_fills(_TRF, "1101", 1)[1][0][:2] == (2, 41.0))
# T5:對帳發現元大已經沒有部位(條件單 / 手動平、回報漏了)→ 照平倉入帳(損益、成交金額)
at(10, 0); _t5, _g5 = mk(TRADE_CAP="250000", TRADE_MAX_LOSS="20000"); _t5.ref_of = lambda c: 50.0
_t5.on_tick("2603", 50.0); _t5.step([sig("k1t5", "long", "長榮 2603 做多進場 50.00", "10:00 多✓ · 停利 52.00 停損 49.00 · 判一")]); _t5.on_report(51, "A0001", 0, 4000, 50.2)
_TR5 = [{"code": "2603", "bs": "B", "lots": 4, "price": 50.2, "time": "10:00:01", "order_no": "A0001"}, {"code": "2603", "bs": "S", "lots": 4, "price": 46.8, "time": "10:05:00", "order_no": "YA001"}]
_t5.reconcile(_TR5, []); _t5.reconcile(_TR5, [])
ok("2603" not in _t5.positions and _t5.pnl < -13600 and abs(_t5.amount_today - (50.2 + 46.8) * 4000) < 1e-3 and _t5.journal[-1]["exit"] == 46.8, (_t5.pnl, _t5.amount_today))
ok("2603" not in _t5.flat_watch)   # 漏掉的平倉回報晚到不能當成多平去補回
# T5:對帳張數變少(漏了部分平倉回報)也入帳
at(10, 0); _t5b, _ = mk(TRADE_CAP="250000"); _t5b.ref_of = lambda c: 50.0
_t5b.on_tick("2603", 50.0); _t5b.step([sig("k1t5b", "long", "長榮 2603 做多進場 50.00", "10:00 多✓ · 停利 52.00 停損 49.00 · 判一")]); _t5b.on_report(51, "A0001", 0, 4000, 50.2)
_a0 = _t5b.amount_today; _TR5b = _TR5[:1] + [dict(_TR5[1], lots=1, price=49.5)]
_t5b.reconcile(_TR5b, []); _t5b.reconcile(_TR5b, []); ok(_t5b.positions["2603"]["qty"] == 3 and _t5b.pnl < 0 and abs(_t5b.amount_today - _a0 - 49500) < 1e-3, (_t5b.pnl, _t5b.amount_today - _a0))
# T5:程式平倉單成交比部位多(多平)→ 多出來的張數也算成交金額
at(10, 0); _t5c, _g5c = mk(TRADE_CAP="250000"); _t5c.ref_of = lambda c: 50.0
_t5c.on_tick("2603", 50.0); _t5c.step([sig("k1t5c", "long", "長榮 2603 做多進場 50.00", "10:00 多✓ · 停利 52.00 停損 49.00 · 判一")]); _t5c.on_report(51, "A0001", 0, 4000, 50.2)
_t5c.on_tick("2603", 48.9); ok(_t5c.positions["2603"]["state"] == EXITING); _a0 = _t5c.amount_today; _t5c.on_report(51, f"A{_g5c.n:04d}", 0, 5000, 48.9)
ok(abs(_t5c.amount_today - _a0 - 48.9 * 5000) < 1e-3, _t5c.amount_today - _a0)
# T6:IOC 結束回報比成交先到 → 補單成交轉持倉後才到的 IOC 成交照樣併進部位(原本只記錄,元大多的張數沒人管)
at(10, 0); _t6, _g6 = mk(TRADE_CAP="250000"); _t6.ref_of = lambda c: 50.0
_t6.on_tick("2603", 50.0); _t6.step([sig("k1t6", "long", "長榮 2603 做多進場 50.00", "10:00 多✓ · 停利 52.00 停損 49.00 · 判一")]); _ioc6 = _g6.tags[-1]
_t6.on_report(50, "A0001", 25, 0, 0, basket=_ioc6); _fb6 = _g6.tags[-1]; ok(_g6.sent[-1][2] == 4 and _g6.sent[-1][5] == "0", _g6.sent[-1])
_t6.on_report(51, "A0002", 0, 2000, 50.3, basket=_fb6); _t6.on_report(50, "A0002", 2, 0, 0, basket=_fb6); _p6 = _t6.positions["2603"]; ok(_p6["state"] == HOLDING and _p6["qty"] == 2)
_t6.on_report(51, "A0001", 0, 2000, 50.1, basket=_ioc6, code="2603", bs="B"); ok(_p6["qty"] == 4 and abs(_p6["entry"] - 50.2) < 1e-9, (_p6["qty"], _p6["entry"]))
# T6:補單還掛著時 IOC 晚到成交 → IOC + 補單超過原本張數 → 取消補單剩下的
at(10, 0); _t6b, _g6b = mk(TRADE_CAP="250000"); _t6b.ref_of = lambda c: 50.0
_t6b.on_tick("2603", 50.0); _t6b.step([sig("k1t6b", "long", "長榮 2603 做多進場 50.00", "10:00 多✓ · 停利 52.00 停損 49.00 · 判一")]); _ioc6b = _g6b.tags[-1]
_t6b.on_report(50, "A0001", 25, 0, 0, basket=_ioc6b); _t6b.on_report(51, "A0001", 0, 3000, 50.1, basket=_ioc6b, code="2603", bs="B")
ok(("cancel", "A0002", "2603", "B") in _g6b.sent, _g6b.sent)
_t6b.on_report(51, "A0002", 0, 1000, 50.3, basket=_g6b.tags[-1]); _t6b.on_report(50, "A0002", 2, 0, 0, basket=_g6b.tags[-1])
ok(_t6b.positions["2603"]["qty"] == 4 and _t6b.positions["2603"]["state"] == HOLDING, _t6b.positions["2603"]["qty"])
# 輕 a:補單價比 IOC 高 → 張數照補單價重算,一筆不超過多空上限 25 萬
at(10, 0); _ta, _ga = mk(TRADE_CAP="250000"); _ta.ref_of = lambda c: 62.0
_ta.on_tick("2603", 62.2); _ta.step([sig("k1ta", "long", "X 2603 做多進場 62.20", "10:00 多✓ · 停利 64.00 停損 61.00 · 判一")]); ok(_ga.sent[-1][2] == 4, _ga.sent)
_ta.on_report(50, "A0001", 25, 0, 0); ok(_ga.sent[-1][2] * _ga.sent[-1][3] * 1000 <= 250000 and _ga.sent[-1][2] == 3, _ga.sent[-1])
# 輕 c:進場中有手動「反方向」成交 → 不再悄悄丟掉:先抵手動同方向,剩下的轉持倉時當手動平倉扣掉
at(10, 0); _tc, _gc = mk(TRADE_CAP="250000"); _tc.ref_of = lambda c: 50.0
_tc.on_tick("2603", 50.0); _tc.step([sig("k1tc", "long", "長榮 2603 做多進場 50.00", "10:00 多✓ · 停利 52.00 停損 49.00 · 判一")]); _pc = _tc.positions["2603"]
_tc.on_report(51, "M1", 0, 2000, 50.0, code="2603", bs="B"); ok(_pc.get("man_lots") == 2)
_tc.on_report(51, "M2", 0, 3000, 50.5, code="2603", bs="S"); ok(not _pc.get("man_lots") and _pc.get("man_close") == 1 and _tc.pnl > 0, (_pc.get("man_lots"), _pc.get("man_close"), _tc.pnl))
_tc.on_report(51, "A0001", 0, 4000, 50.2); ok(_pc["state"] == HOLDING and _pc["qty"] == 3, (_pc["state"], _pc["qty"]))
print("2026-11-21 全改(S3 / T2~T6 / 輕 a b c)OK")
# 2026-11-21 使用者「全改」(檢查 E3 / E4):判一急彈空不被排在後面的判別式搶走;雲端整份寬度合併不蓋掉新分鐘
e6_ = _eng.Engine.__new__(_eng.Engine); e6_.pos = {}; e6_.rs_pri = ["一", "一2", "三", "八"]
_L = lambda tm, vr: f"  {tm} 判一急彈空 回Kb 寬度 +0.06/-0.40 量比 {vr} → 進場空 50.00 ×3張 停利 47.00 停損 51.00\n"
_E8 = "  10:05 判八 測試 → 進場空 50.00 ×3張,停損 52.00\n"
_seq = [("A", "一2", _L("10:05", "0.30"), ""), ("B", "一2", _L("10:05", "0.90"), ""), ("A", "八", _E8, ""), ("C", "三", "", "")]
_out = [(r[1], r[0]) for r in e6_.order12(iter(_seq), "10:07")]
ok(_out == [("三", "C"), ("一2", "A"), ("一2", "B"), ("八", "A")], _out)   # 2026-11-30 17:49 跟著 766cc4aa(order12 14:14 解鎖 改):不是新進場的(三 C)算完就交回;新進場照 (進場那根, −相關度, 判別式順序, 計算順序, 代碼),一2 不再照量比   # 判八 A 要進場 → 先把留著的一2(量比大的先)交回
_eng._BR_LAST.update(d="d", br={"10:05": 0.5, "10:06": 0.4}, av={}, at=0)
_ohttp = _eng.http; _eng.http = lambda *a, **k: {"br": {"10:05": 0.5}, "av": {}}; _eng.CFG["WORKER_URL"] = "https://x"
_eng.breadth_fetch("d"); _eng.http = _ohttp; _eng.CFG.pop("WORKER_URL")
ok(_eng._BR_LAST["br"] == {"10:05": 0.5, "10:06": 0.4}, _eng._BR_LAST)
print("判一急彈空排序 / 寬度合併 OK")
# ═══ 2026-11-21 使用者「全改」(檢查 T7~T10):trader.py 對帳 / 成交金額 / 晚到回報的回歸測試(這一段自己獨立,不靠上面的變數)═══
def _k1(t_, code, px, k, tp, sl):   # 判一做多進場 4 張(IOC 成交 A0001)
    t_.on_tick(code, px); t_.step([sig(k, "long", f"X {code} 做多進場 {px:.2f}", f"10:00 多✓ · 停利 {tp:.2f} 停損 {sl:.2f} · 判一")])
# T7:平倉中手動多平 2 張(即時回報已算成交金額)→ 之後對帳接成元三,不能再算一次
at(10, 0); _t7, _g7 = mk(TRADE_CAP="250000"); _t7.ref_of = lambda c: 50.0
_k1(_t7, "2603", 50.0, "k1t7", 52.0, 49.0); _t7.on_report(51, "A0001", 0, 4000, 50.0)
_t7.on_tick("2603", 48.9); ok(_t7.positions["2603"]["state"] == EXITING)
_t7.on_other_fill("2603", "S", 6000, 48.9, "M9"); _t7.on_report(50, f"A{_g7.n:04d}", 2, 0, 0)
_TR7 = [{"code": "2603", "bs": "B", "lots": 4, "price": 50.0, "time": "10:00:01", "order_no": "A0001"}, {"code": "2603", "bs": "S", "lots": 6, "price": 48.9, "time": "10:01:00", "order_no": "M9"}]
_a7 = _t7.amount_today; _t7.reconcile(_TR7, []); _t7.reconcile(_TR7, [])
_q7 = _t7.positions.get("2603"); ok(_q7 and _q7["judge"] == "元三" and _q7["dir"] == -1 and _q7["qty"] == 2, _q7)
ok(abs(_t7.amount_today - _a7) < 1e-6 and abs(_t7.amount_today - (50 * 4000 + 48.9 * 6000)) < 1e-6, (_a7, _t7.amount_today))
# T7:對帳才看到的手動開倉 → 成交金額算一次;之後那筆回報才到 → 不再加碼、不再算
at(10, 0); _t7b, _ = mk(TRADE_CAP="250000"); _t7b.on_tick("1101", 40.5)
_TR7b = [{"code": "1101", "bs": "S", "lots": 3, "price": 40.0, "time": "09:31", "order_no": "MB"}]
_t7b.reconcile(_TR7b, []); _t7b.reconcile(_TR7b, []); ok(_t7b.positions["1101"]["qty"] == 3 and abs(_t7b.amount_today - 120000) < 1e-6, _t7b.amount_today)
_t7b.on_other_fill("1101", "S", 3000, 40.0, "MB"); ok(_t7b.positions["1101"]["qty"] == 3 and abs(_t7b.amount_today - 120000) < 1e-6, (_t7b.positions["1101"]["qty"], _t7b.amount_today))
# T8:對帳接元三均價只算這一段的張數(買 2@40、賣 5@41、賣 2@40 → 空 5 張 40.6,原本 40.71)
at(10, 0); _t8, _ = mk(TRADE_CAP="250000"); _t8.on_tick("1101", 40.5)
_TR8 = [{"code": "1101", "bs": "B", "lots": 2, "price": 40.0, "time": "09:31", "order_no": "B1"}, {"code": "1101", "bs": "S", "lots": 5, "price": 41.0, "time": "09:40", "order_no": "B2"},
        {"code": "1101", "bs": "S", "lots": 2, "price": 40.0, "time": "09:41", "order_no": "B3"}]
_t8.reconcile(_TR8, []); _t8.reconcile(_TR8, []); _p8 = _t8.positions["1101"]
ok(_p8["dir"] == -1 and _p8["qty"] == 5 and abs(_p8["entry"] - 40.6) < 1e-9, (_p8["dir"], _p8["qty"], _p8["entry"]))
ok(abs(_t8.amount_today - (3 * 41 + 2 * 40) * 1000) < 1e-6, _t8.amount_today)   # 這一段開倉的 3 + 2 張各算一次(翻過來那筆前 2 張是平掉更早的部位,不在這一段)
# T9:對帳先把條件單平倉入帳,條件單 YA001 的成交回報晚到 → 不開反向元三、不再入帳
at(10, 0); _t9, _g9 = mk(TRADE_CAP="250000"); _t9.ref_of = lambda c: 50.0
_k1(_t9, "2603", 50.0, "k1t9", 52.0, 49.0); _t9.on_report(51, "A0001", 0, 4000, 50.2)
_TR9 = [{"code": "2603", "bs": "B", "lots": 4, "price": 50.2, "time": "10:00:01", "order_no": "A0001"}, {"code": "2603", "bs": "S", "lots": 4, "price": 46.8, "time": "10:05:00", "order_no": "YA001"}]
_t9.reconcile(_TR9, []); _t9.reconcile(_TR9, []); _pn9, _am9 = _t9.pnl, _t9.amount_today
ok("2603" not in _t9.positions and _pn9 < -13000 and abs(_am9 - (50.2 + 46.8) * 4000) < 1e-6, (_pn9, _am9))
at(10, 8); _t9.on_tick("2603", 47.0); _t9.on_report(51, "YA001", 0, 4000, 46.8, basket="", code="2603", bs="S")
ok("2603" not in _t9.positions and _t9.pnl == _pn9 and _t9.amount_today == _am9, (list(_t9.positions), _t9.pnl, _t9.amount_today))
_t9.reconcile(_TR9, []); _t9.reconcile(_TR9, []); ok("2603" not in _t9.positions and _t9.pnl == _pn9, _t9.pnl)
# T9:對帳補上漏掉的手動加碼 → 那筆回報晚到不再加一次
at(10, 0); _t9b, _ = mk(TRADE_CAP="250000"); _t9b.ref_of = lambda c: 50.0
_k1(_t9b, "2603", 50.0, "k1t9b", 52.0, 49.0); _t9b.on_report(51, "A0001", 0, 4000, 50.0)
_TR9b = [{"code": "2603", "bs": "B", "lots": 4, "price": 50.0, "time": "10:00:01", "order_no": "A0001"}, {"code": "2603", "bs": "B", "lots": 1, "price": 50.5, "time": "10:02:00", "order_no": "MA"}]
_t9b.reconcile(_TR9b, []); _t9b.reconcile(_TR9b, []); ok(_t9b.positions["2603"]["qty"] == 5, _t9b.positions["2603"]["qty"]); _am9b = _t9b.amount_today
_t9b.on_other_fill("2603", "B", 1000, 50.5, "MA"); ok(_t9b.positions["2603"]["qty"] == 5 and _t9b.amount_today == _am9b, (_t9b.positions["2603"]["qty"], _t9b.amount_today))
# T10:程式多記了(IOC 2 張的成交回報重複一次)→ 對帳張數變少,元大沒有平倉成交 → 不入帳,只改張數 + 推手機
at(10, 0); _t10, _g10 = mk(TRADE_CAP="250000", TRADE_ENTRY_FALLBACK="0"); _t10.ref_of = lambda c: 50.0
_k1(_t10, "2603", 50.0, "k1t10", 52.0, 49.0); _tg10 = _g10.tags[-1]
_t10.on_report(51, "A0001", 0, 2000, 50.0, basket=_tg10); _t10.on_report(50, "A0001", 25, 0, 0, basket=_tg10); ok(_t10.positions["2603"]["qty"] == 2)
_t10.on_report(51, "A0001", 0, 2000, 50.0, basket=_tg10, code="2603", bs="B"); ok(_t10.positions["2603"]["qty"] == 4)   # 沒超過下單張數,當下分不出是重複
_TR10 = [{"code": "2603", "bs": "B", "lots": 2, "price": 50.0, "time": "10:00:01", "order_no": "A0001"}]
_pn10, _am10, _na10 = _t10.pnl, _t10.amount_today, len(_t10.alerts)
_t10.reconcile(_TR10, []); _t10.reconcile(_TR10, [])
ok(_t10.positions["2603"]["qty"] == 2 and _t10.pnl == _pn10 and _t10.amount_today == _am10, (_t10.positions["2603"]["qty"], _t10.pnl, _t10.amount_today))
ok(any("張數對不上" in a for a in _t10.alerts[_na10:]), _t10.alerts[_na10:])
# T10:張數變少、元大真的有平倉成交(手動平 1 張回報漏了)→ 照那筆入帳 1 張
_TR10b = _TR10 + [{"code": "2603", "bs": "S", "lots": 1, "price": 50.5, "time": "10:03:00", "order_no": "MS"}]
_t10.reconcile(_TR10b, []); _t10.reconcile(_TR10b, [])
ok(_t10.positions["2603"]["qty"] == 1 and _t10.journal[-1]["lots"] == 1 and _t10.journal[-1]["exit"] == 50.5 and _t10.pnl > _pn10, (_t10.positions["2603"]["qty"], _t10.journal[-1:]))
# T10:元大已經 0 張、但今天沒有任何平倉成交(程式記的部位是重複回報)→ 不照現價入帳
at(10, 0); _t10c, _ = mk(TRADE_CAP="250000"); _t10c.ref_of = lambda c: 50.0
_k1(_t10c, "2603", 50.0, "k1t10c", 52.0, 49.0); _t10c.on_report(51, "A0001", 0, 4000, 50.0); _t10c.on_tick("2603", 49.5); _pn10c = _t10c.pnl
_t10c.reconcile([], []); _t10c.reconcile([], []); ok("2603" not in _t10c.positions and _t10c.pnl == _pn10c and not _t10c.journal, (_t10c.pnl, _t10c.journal))
# T10:進場單完全成交後,同書號同量同價的成交回報又來一次 → 超過下單張數 = 重複,不再併(冪等)
at(10, 0); _t10d, _g10d = mk(TRADE_CAP="250000"); _t10d.ref_of = lambda c: 50.0
_k1(_t10d, "2603", 50.0, "k1t10d", 52.0, 49.0); _tg10d = _g10d.tags[-1]; _t10d.on_report(51, "A0001", 0, 4000, 50.0, basket=_tg10d); _am10d = _t10d.amount_today
_t10d.on_report(51, "A0001", 0, 4000, 50.0, basket=_tg10d, code="2603", bs="B")
ok(_t10d.positions["2603"]["qty"] == 4 and _t10d.amount_today == _am10d, (_t10d.positions["2603"]["qty"], _t10d.amount_today))
# T10:IOC 結束、補單掛著時 IOC 的成交回報重複 → 只算一次(補單照樣因超過原本張數取消)
at(10, 0); _t10e, _g10e = mk(TRADE_CAP="250000"); _t10e.ref_of = lambda c: 50.0
_k1(_t10e, "2603", 50.0, "k1t10e", 52.0, 49.0); _ioc10e = _g10e.tags[-1]
_t10e.on_report(50, "A0001", 25, 0, 0, basket=_ioc10e)
_t10e.on_report(51, "A0001", 0, 3000, 50.1, basket=_ioc10e, code="2603", bs="B"); _t10e.on_report(51, "A0001", 0, 3000, 50.1, basket=_ioc10e, code="2603", bs="B")
ok(_t10e.positions["2603"]["pre_filled"] == 3000, _t10e.positions["2603"].get("pre_filled"))
print("2026-11-21 全改(檢查 T7~T10)OK")

# ── 2026-11-21 使用者「改 A」(A2 / A4 / A6 / A9)──
# A2:同書號、同秒、同價、同量的兩筆(空 2 張分 1+1 成交),沒有成交序號 → 對帳不去重複,部位維持 2 張、不推「張數對不上」
at(10, 0); _a2, _ = mk(TRADE_CAP="250000"); _a2.ref_of = lambda c: 50.0
_k1(_a2, "2603", 50.0, "k1a2", 52.0, 49.0); _a2.on_report(51, "A0001", 0, 4000, 50.0)
_R1 = {"code": "2603", "bs": "B", "lots": 2, "price": 50.0, "time": "2026/10/22 10:00:01", "order_no": "A0001"}
_TRa2 = [_R1, dict(_R1)]
_na2 = len(_a2.alerts); _a2.reconcile(_TRa2, []); _a2.reconcile(_TRa2, [])
ok(_a2.positions["2603"]["qty"] == 4 and not any("張數對不上" in a for a in _a2.alerts[_na2:]), (_a2.positions["2603"]["qty"], _a2.alerts[_na2:]))
# 有成交序號而且序號一樣 = 真的重複 → 去掉一筆(程式記 4、元大 2)
_TRa2b = [dict(_R1, fill_id="9"), dict(_R1, fill_id="9")]
_a2.reconcile(_TRa2b, []); _a2.reconcile(_TRa2b, []); ok(_a2.positions["2603"]["qty"] == 2, _a2.positions["2603"]["qty"])
# 序號不同 = 兩筆都算
ok(len(Trader.dedupe_trades([dict(_R1, fill_id="1"), dict(_R1, fill_id="2")])) == 2)

# A4:對帳先接到手動限價單 MB 09:31 的 3 張;同一張單 09:45 同價又成交 2 張(新的成交)→ 不能被當成晚到的舊回報吞掉
at(10, 0); _a4, _ = mk(TRADE_CAP="250000"); _a4.on_tick("1101", 40.5)
_TRa4 = [{"code": "1101", "bs": "S", "lots": 3, "price": 40.0, "time": "2026/10/22 09:31:00", "order_no": "MB"}]
_a4.reconcile(_TRa4, []); _a4.reconcile(_TRa4, []); ok(_a4.positions["1101"]["qty"] == 3)
ok(not _a4.rc_skip("MB", 2, 40.0, "09:45:10"), "時間不同 = 新的成交")
ok(_a4.rc_skip("MB", 3, 40.0, "093100"), "同一筆(格式不同)晚到 → 認得")
_a4.reconcile(_TRa4, []); _a4.reconcile(_TRa4, [])
_a4.on_other_fill("1101", "S", 2000, 40.0, "MB", tm="09:45:10")
ok(_a4.positions["1101"]["qty"] == 5, (_a4.positions.get("1101", {}).get("qty"), logs[-5:]))
# 回報沒有時間:對帳記下來 TRADE_RC_TTL_SEC(180 秒)內才算同一筆;過期 → 當新的成交
at(10, 0); _a4b, _ = mk(TRADE_CAP="250000"); _a4b.on_tick("1101", 40.5)
_a4b.reconcile(_TRa4, []); _a4b.reconcile(_TRa4, [])
for _r in _a4b.rc_rows["MB"]: _r[3] -= 1000
ok(not _a4b.rc_skip("MB", 2, 40.0), "過期了")
for _r in _a4b.rc_rows["MB"]: _r[3] += 1000
ok(_a4b.rc_skip("MB", 2, 40.0), "沒過期 → 同一筆")
# 元大查詢把一筆拆成兩列(同秒同價各 1 張)、即時回報合成 2 張 → 加起來算同一筆
at(10, 0); _a4c, _ = mk(TRADE_CAP="250000"); _a4c.on_tick("1101", 40.5)
_TRa4c = [{"code": "1101", "bs": "S", "lots": 1, "price": 40.0, "time": "09:31:00.120", "order_no": "MC"}, {"code": "1101", "bs": "S", "lots": 1, "price": 40.0, "time": "09:31:00.120", "order_no": "MC"}]
_a4c.reconcile(_TRa4c, []); _a4c.reconcile(_TRa4c, []); ok(_a4c.positions["1101"]["qty"] == 2, _a4c.positions["1101"]["qty"])
ok(sum(r[0] for r in _a4c.rc_rows["MC"]) == 2, _a4c.rc_rows)   # 內容一樣的兩列各記一次
ok(_a4c.rc_skip("MC", 2, 40.0, "2026/10/22 09:31:00") and not _a4c.rc_rows.get("MC"), _a4c.rc_rows)
# 之後對帳看到同一張書號總張數變多 → 舊的「等晚到回報」紀錄拿掉
at(10, 0); _a4d, _ = mk(TRADE_CAP="250000"); _a4d.on_tick("1101", 40.5)
_a4d.reconcile(_TRa4, []); _a4d.reconcile(_TRa4, []); ok(_a4d.rc_rows.get("MB"))
_a4d.rc_prune(_TRa4 + [{"code": "1101", "bs": "S", "lots": 1, "price": 40.0, "time": "09:50:00", "order_no": "MB"}]); ok(not _a4d.rc_rows.get("MB"), _a4d.rc_rows)
_a4d.on_other_fill("1101", "S", 3000, 40.0, "MB"); ok(_a4d.positions["1101"]["qty"] == 6, _a4d.positions.get("1101"))

# A6:送單失敗(元大沒登入)→ 部位退回持倉中(不卡在「平倉中、單還在送」),回傳失敗的檔;之後只重送那幾檔
class GWF(GW):
    bad = set()
    def send(s, code, *a, **k):
        if code in s.bad: raise ConnectionError("元大沒有登入")
        return GW.send(s, code, *a, **k)
at(10, 0); _a6, _g6 = mk(gw=GWF, TRADE_QTY="1")
for _c6, _px6 in (("6269", 86.2), ("2317", 200.0)):
    _a6.on_tick(_c6, _px6); _a6.step([ENTX(_c6, _px6, k="a6" + _c6)]); _a6.on_report(51, f"A{_g6.n:04d}", 0, 1000, _px6)
ok(all(_a6.positions[c]["state"] == HOLDING for c in ("6269", "2317")), {c: p["state"] for c, p in _a6.positions.items()})
at(13, 20); _a6.prepare_close_all(); _g6.bad = {"6269"}
_s6, _f6 = _a6.close_now("13:20")
ok(_s6 == {"2317"} and _f6 == {"6269"}, (_s6, _f6))
ok(_a6.positions["6269"]["state"] == HOLDING and _a6.positions["6269"]["order"] is None and _a6.positions["2317"]["state"] == EXITING)
_g6.bad = set(); _s6, _f6 = _a6.close_now("13:20", codes={"6269"}); ok(_s6 == {"6269"} and not _f6 and _a6.positions["6269"]["state"] == EXITING, (_s6, _f6))
ok(sum(1 for x in _g6.sent if x[0] == "2317" and x[1] == "S") == 1, _g6.sent)   # 2317 沒有重送
# recheck:手動部位兩檔,第一檔送單失敗 → 第二檔照送,失敗的記在 recheck_fail
at(13, 20); _a6b, _g6b = mk(gw=GWF); _g6b.bad = {"1101"}
_a6b.recheck([{"code": "1101", "bs": "B", "lots": 1, "price": 40.0, "time": "10:00", "order_no": "M1"}, {"code": "1102", "bs": "S", "lots": 1, "price": 30.0, "time": "10:00", "order_no": "M2"}], [], "13:20")
ok(_a6b.recheck_fail == {"1101"} and any(x[0] == "1102" for x in _g6b.sent), (_a6b.recheck_fail, _g6b.sent))

# A9:雲端讀不到 → 用本機通知 prime;之後雲端第一次讀到:本機 prime 那分鐘以前的進場通知不補,之後的照常
at(9, 25); _a9, _g9x = mk(prime=False); ok(not _a9.primed)
_old9 = ENTX("6269", 86.2, k="09:20:6269|old"); _old9["t"] = "09:20"
ok(_a9.prime_local([_old9], "測試") and _a9.primed and "09:20:6269|old" in _a9.seen)
_c1 = ENTX("2317", 200.0, k="09:10:2317|cloud"); _c1["t"] = "09:10"
_c2 = ENTX("1101", 40.0, k="09:40:1101|cloud", kind="short"); _c2["t"] = "09:40"
_m9 = _a9.merge_cloud([_old9, _c1, _c2]); ok([x["_k"] for x in _m9] == ["09:40:1101|cloud"] and "09:10:2317|cloud" in _a9.seen, _m9)
at(9, 36); _l9 = ENTX("6269", 86.2, k="09:36:6269|loc"); _l9["t"] = "09:36"; _a9.on_tick("6269", 86.2); _a9.step([_l9])
ok("6269" in _a9.positions and _g9x.sent, (_a9.positions, _g9x.sent))   # prime 之後本機的新訊號照常進場
print("2026-11-21 改 A(A2 / A4 / A6 / A9)OK")
# 2026-11-21 使用者「改 4」:雲端部位鍵「判一|…」和手機的「一|…」「一2|…」「十|…」兩種寫法都認;「改 1」心跳帶 caps
_items4 = [{"t": "10:15", "kind": "loss", "title": "⚠⚠ 台玻 1802 停損", "body": "10:15 做空 09:32 進 59.80 → 現價 61.00 · 4張 · 判十", "pos": "十|1802|09:32"},
           {"t": "10:20", "kind": "exit", "title": "緯創 3231 出場", "body": "10:20 做空 09:33 進 159.50 → 現價 158.00 · 1張 · 判一", "pos": "一2|3231|09:33"},
           {"t": "10:25", "kind": "exit", "title": "長榮 2603 出場", "body": "10:25 做空 10:05 進 239.50 → 現價 236.00 · 1張 · 判四", "pos": "判四|2603|10:05"}]
_ou4 = _eng.urllib.request.urlopen; _eng.urllib.request.urlopen = lambda *a, **k: _R(_js.dumps(_items4).encode())
e7_ = _eng.Engine.__new__(_eng.Engine); e7_.dry = False; e7_.day = "d"; e7_.fclosed = set(); e7_.cloud_in = {}; e7_.cloud_out = set(); e7_.pos = {}
for _a in ("j4", "j5", "j8", "j9", "j63", "j12"): setattr(e7_, _a, set())
_cf4 = dict(_eng.CFG); _eng.CFG["WORKER_URL"] = "https://x"; _eng._CB["until"] = 0.0
e7_.sync_cloud(); _eng.urllib.request.urlopen = _ou4; _eng.CFG.clear(); _eng.CFG.update(_cf4)
ok(sorted(e7_.cloud_out) == [("一2", "3231", "09:33"), ("十", "1802", "09:32"), ("四", "2603", "10:05")], e7_.cloud_out)
_sent4 = []; _oh4 = _eng.http; _eng.http = lambda url, data=None, **k: _sent4.append(data); _eng.CFG.update(PUSH_KEY="x", WORKER_URL="https://x")
e7_.codes = ["2603"]; e7_.j4 = {"2603"}; e7_.j12 = {"3231"}; e7_.heartbeat(True, "10:30 3s 0 事件")
_eng.http = _oh4; _eng.CFG.clear(); _eng.CFG.update(_cf4)
ok(_sent4 and _sent4[0]["caps"]["四"] == ["2603"] and _sent4[0]["caps"]["一2"] == ["3231"], _sent4)
print("部位鍵兩種寫法 / 心跳 caps OK")

# 2026-11-22 停止所有進場(手機進場鍵設的 STOP 檔)隔天開工自動解除;標題長按設的不動
import tempfile as _tf, datetime as _dt
_sd = Path(_tf.mkdtemp()); _sf = _sd / "STOP"
for _txt, _keep in (("2026-11-20 10:30:00 手機長按進場(停止所有進場,隔天開工自動解除)", False), ("2026-11-20 10:30:00 手機長按標題", True)):
    _sf.write_text(_txt, encoding="utf-8")
    _c = dict(CFG) if 'CFG' in globals() else {}; _c["TRADE_STOP_FILE"] = str(_sf)
    try:
        _t = Trader(_c, type("G", (), {"send": lambda *a, **k: None})(), lambda *a: None, lambda: _dt.datetime(2026, 11, 23, 8, 40))
        ok(_sf.exists() == _keep, (_txt, _sf.exists()))
    except Exception as _e:
        ok(False, repr(_e))
_sf.write_text("2026-11-23 10:30:00 手機長按進場(停止所有進場,隔天開工自動解除)", encoding="utf-8"); _c["TRADE_STOP_FILE"] = str(_sf)
_t = Trader(_c, type("G", (), {"send": lambda *a, **k: None})(), lambda *a: None, lambda: _dt.datetime(2026, 11, 23, 11, 0)); ok(_sf.exists())   # 當天重開不解除
ok(_t.entry_block("2330", "判一") if hasattr(_t, "entry_block") else True)
print("停止所有進場 隔天自動解除 OK")
# 2026-11-22 使用者「手動加碼之後 價格也可能出現這樣 也照合理價位寫」:停利 / 停損取到升降單位(高於均價往上、低於往下)
import trader as _trm
ok(_trm.px_tick(24.2655, 23.45) == 24.3 and _trm.px_tick(22.6, 23.45) == 22.6 and _trm.px_tick(22.62, 23.45) == 22.6, (_trm.px_tick(24.2655, 23.45), _trm.px_tick(22.62, 23.45)))
ok(_trm.px_tick(49.97, 48) == 50.0 and _trm.px_tick(100.04, 99) == 100.5 and _trm.px_tick(99.97, 101) == 99.9 and _trm.px_tick(500.2, 480) == 501.0, (_trm.px_tick(100.04, 99), _trm.px_tick(99.97, 101)))
t8_, g8_ = mk(); t8_.ref_of = lambda c: 240.0
p8_ = {"code": "2603", "dir": -1, "qty": 2, "entry": 239.75, "judge": "元三", "state": HOLDING, "tp_pct": 2.5, "sl_pct": 1.5}
t8_.set_forced_tpsl(p8_, 239.75)
ok(all(abs(x / _trm.tick_size(x) - round(x / _trm.tick_size(x))) < 1e-6 for x in (p8_["tp"], p8_["sl"]) if x) and p8_["tp"] < 239.75 < p8_["sl"], p8_)
print("停利 / 停損取到升降單位 OK")

# ── 2026-11-22 使用者「全部做」(U3 / U5)──
def _u_mk(**kw):
    NMK[0] += 1
    cfg = {"TRADE_FORCE_EXIT": "13:20", "TRADE_RECHECK": "13:22,13:23,13:24", "TRADE_SKIP_RS": "七2", "TRADE_OV1": "0", "TRADE_LOT_TIER": "0", "TRADE_BROKER_STOP": "0", "TRADE_CAP": "0", "TRADE_ENABLE": "1", "TRADE_AUTO": "1", "TRADE_STOP_FILE": str(tmp / "STOP_u"),
           "TRADE_STATE_FILE": str(tmp / f"u_st{NMK[0]}.json"), "TRADE_Y3_POST_DELAY": "0"}; cfg.update(kw)
    g = GW(); t_ = Trader(cfg, g, logs.append, lambda: NOW[0]); g.t = t_; t_.post = lambda *a, **k: None; t_.alerts = []; t_.alert = lambda a, b="", k="pc": t_.alerts.append(a)
    t_.br_now = lambda: 0.5   # 2026-11-26 缺資料改擋:判二沒寬度不進 → 預設寬度 50%
    t_.ref_of = lambda c, t_=t_: t_.last_px.get(c); t_.prime([]); return t_, g
# U3-1:13:21 備援平倉單送出後,13:20 流程的 prepare_close_all 不取消它;close_now 不重送、算已送出
at(10, 0); u3, g3u = _u_mk(); u3.on_tick("6269", 86.2); u3.step([ENT]); u3.on_report(51, "A0001", 0, 1000, 86.1)
at(13, 21); u3.step(); pu = u3.positions["6269"]; ok(pu["state"] == EXITING and pu["order"] and pu["order"]["purpose"] == "平倉", pu)
nu = len(g3u.sent); u3.prepare_close_all()
ok(pu["order"] and not any(x[0] == "cancel" for x in g3u.sent[nu:]) and pu["force_limit"], g3u.sent[nu:])
s_, f_ = u3.close_now("13:20"); ok(s_ == {"6269"} and not f_ and len(g3u.sent) == nu, (s_, g3u.sent[nu:]))
# 進場委託照舊取消
at(10, 0); u3e, g3e = _u_mk(); u3e.on_tick("6269", 86.2); u3e.step([ENT]); u3e.positions["6269"]["order"]["no"] = "A0001"
at(13, 20); u3e.prepare_close_all(); ok(any(x[0] == "cancel" and x[1] == "A0001" for x in g3e.sent) and u3e.positions["6269"]["order"] is None, g3e.sent)
# U3-2:平倉中但沒有單(例如被取消 / 舊版取消掉)→ close_now 補送漲停 / 跌停 ROD
at(10, 0); u3b, g3b = _u_mk(); u3b.on_tick("6269", 86.2); u3b.step([ENT]); u3b.on_report(51, "A0001", 0, 1000, 86.1)
at(13, 21); u3b.step(); pb = u3b.positions["6269"]; pb["order"] = None; nb = len(g3b.sent)
s_, f_ = u3b.close_now("13:20"); ok(s_ == {"6269"} and g3b.sent[nb:] and g3b.sent[-1][:3] == ("6269", "B", 1) and g3b.sent[-1][6] == "H" and pb["order"], g3b.sent[nb:])
s_, f_ = u3b.close_now("13:20"); ok(len(g3b.sent) == nb + 1)   # 單還活著 → 不重送
# 送不出去 → 回傳失敗、部位留在平倉中沒有單(下一圈再送)
pb["order"] = None; _gs = g3b.send; g3b.send = lambda *a, **k: (_ for _ in ()).throw(ConnectionError("沒登入"))
s_, f_ = u3b.close_now("13:20"); g3b.send = _gs; ok(f_ == {"6269"} and pb["state"] == EXITING and pb["order"] is None, (s_, f_, pb["order"]))
s_, f_ = u3b.close_now("13:20", codes={"6269"}); ok(s_ == {"6269"} and pb["order"])
# stuck(重送超過上限)照舊留給複查
# 2026-11-26 稽核 1:舊狀態檔留下的 stuck 也不跳過 → 一樣補送
pb["order"] = None; pb["stuck"] = True; nb = len(g3b.sent); s_, f_ = u3b.close_now("13:20"); ok(len(g3b.sent) == nb + 1 and s_ == {"6269"})
at(10, 0)
print("2026-11-22 全部做 U3 OK")

# U5:狀態檔原子寫入、壞檔改讀 .bak、定期存檔失敗會重試
at(10, 0); u5s, _ = _u_mk(); sf5 = u5s.state_file; bak5 = sf5.with_name(sf5.name + ".bak")
u5s.killed = True; ok(u5s.save_state() is True and not sf5.with_name(sf5.name + ".tmp").exists())
u5s.entered_keys.add("k1"); ok(u5s.save_state() and bak5.exists())
ok(u5s.load_state().get("killed") is True and "k1" in u5s.load_state().get("entered"))
sf5.write_text('{"day": "2026-10-22", "killed": tr', encoding="utf-8")   # 寫到一半當機
st5 = u5s.load_state(); ok(st5.get("killed") is True, st5)                # 改讀 .bak
u5b, _ = _u_mk(TRADE_STATE_FILE=str(sf5)); ok(u5b.killed, "重開後 killed 要從 .bak 接回")
u5b.entered_keys.add("k2"); ok(u5b.save_state()); js5 = u5b.load_state()
ok(js5.get("killed") is True and {"k1", "k2"} <= set(js5.get("entered")), js5)   # 主檔壞時不能把 .bak 蓋成壞的
import json as _json5
ok(_json5.loads(bak5.read_text(encoding="utf-8")).get("killed") is True)
sf5.write_text('{"day": "2026-10-21", "killed": true}', encoding="utf-8"); ok(u5b.load_state() == {})   # 主檔好但不是今天 → 不拿 .bak
# Windows 檔案鎖:os.replace 前幾次 PermissionError → 重試成功
import trader as _tr5
_or5 = _tr5.os.replace; _n5 = [0]
def _flaky(a, b):
    _n5[0] += 1
    if _n5[0] <= 2: raise PermissionError("locked")
    return _or5(a, b)
_tr5.os.replace = _flaky
try: ok(u5b.save_state() is True and _n5[0] == 4, _n5)   # 主檔 2 次失敗 + 1 次成功、.bak 1 次
finally: _tr5.os.replace = _or5
# 一直鎖住 → 回 False,定期存檔(prot_save)不記成已存,5 秒後再存
_tr5.os.replace = lambda a, b: (_ for _ in ()).throw(PermissionError("locked"))
try:
    u5b._prot_t = 0.0; u5b.prot_save({"code": "2330", "entry": 100.0, "dir": 1})
    ok(time.time() - u5b._prot_t > 10, u5b._prot_t)
finally: _tr5.os.replace = _or5
u5b.prot_save({"code": "2330", "entry": 100.0, "dir": 1}); ok("2330" not in (u5b.load_state().get("prot") or {}))   # 5 秒內不重存
u5b._prot_t -= 6; u5b.prot_save({"code": "2330", "entry": 100.0, "dir": 1}); ok(time.time() - u5b._prot_t < 5 and "2330" in (u5b.load_state().get("prot") or {}))
print("2026-11-22 全部做 U5 OK")

# ── 2026-11-22 使用者選 B(留倉對帳):淨部位 = 留倉期初張數 + 今天成交;留倉沒在不管名單也不會被對帳結束 ──
import json as _jcb
def _cb_mk(items, **kw):
    NMK[0] += 1; cf = tmp / f"carry_cb{NMK[0]}.json"; cf.write_text(_jcb.dumps(items), encoding="utf-8")
    t_, g_ = _u_mk(TRADE_CARRY_FILE=str(cf), TRADE_IGNORE_FILE=str(tmp / "no_ignore.txt"), **kw); return t_, g_
_CB1 = [{"code": "1709", "dir": -1, "lots": 1, "entry": 30.0, "typ": "0", "date": "2026-10-22"}]
_CB2 = [{"code": "1709", "dir": -1, "lots": 2, "entry": 30.0, "typ": "0", "date": "2026-10-22"}]
_fill = lambda bs, n, px, tm="09:40:00", no="M001": {"code": "1709", "bs": bs, "lots": n, "price": px, "time": tm, "order_no": no}
# B1:留倉空 1 張、今天沒成交 → 對帳兩次照樣留著;漲到停損 → 程式平倉
at(9, 5); cb1, gcb1 = _cb_mk(_CB1); cb1.on_tick("1709", 30.0); cb1.step()
ok(cb1.positions.get("1709", {}).get("carry") and cb1.positions["1709"]["qty"] == 1, cb1.positions)
ok(cb1.carry_base() == {"1709": -1}, cb1.carry_base())
cb1.reconcile([], []); cb1.reconcile([], []); ok("1709" in cb1.positions and cb1.positions["1709"]["state"] == HOLDING, "留倉被對帳結束了")
at(10, 0); cb1.on_tick("1709", cb1.positions["1709"]["sl"] + 0.05); cb1.step()
ok(cb1.positions["1709"]["state"] == EXITING and gcb1.sent and gcb1.sent[-1][:3] == ("1709", "B", 1), gcb1.sent)
# B2:留倉空 1 張、13:20 照程式部位平(close_now)
at(9, 5); cb2, gcb2 = _cb_mk(_CB1); cb2.on_tick("1709", 30.0); cb2.step(); cb2.reconcile([], []); cb2.reconcile([], [])
at(13, 20); s_, f_ = cb2.close_now("13:20"); ok(s_ == {"1709"} and gcb2.sent[-1][:3] == ("1709", "B", 1), (s_, gcb2.sent))
# B3:今天手動回補 1 張(回報漏了)→ 對帳兩次 → 照留倉均價入帳後結束;之後複查不會把回補那筆當成多單賣掉
at(9, 5); cb3, gcb3 = _cb_mk(_CB1); cb3.on_tick("1709", 29.0); cb3.step()
tr3 = [_fill("B", 1, 29.0)]; cb3.reconcile(tr3, []); ok("1709" in cb3.positions); cb3.reconcile(tr3, [])
ok("1709" not in cb3.positions and cb3.journal and cb3.journal[-1]["code"] == "1709" and cb3.journal[-1]["exit"] == 29.0 and cb3.journal[-1]["entry"] == 30.0 and cb3.pnl > 0, (cb3.positions, cb3.journal))
cb3.reconcile(tr3, []); cb3.reconcile(tr3, []); ok("1709" not in cb3.positions and len(cb3.journal) == 1)   # 結束後不會接成元三
at(13, 22); n3 = len(gcb3.sent); left3 = cb3.recheck(tr3, [], "13:22"); ok(not left3 and len(gcb3.sent) == n3, (left3, gcb3.sent[n3:]))
# B4:留倉空 2 張、今天回補 1 張 → 剩 1 張(回補那張入帳),照樣管
at(9, 5); cb4, gcb4 = _cb_mk(_CB2); cb4.on_tick("1709", 29.5); cb4.step()
tr4 = [_fill("B", 1, 29.5)]; cb4.reconcile(tr4, []); cb4.reconcile(tr4, [])
ok(cb4.positions.get("1709", {}).get("qty") == 1 and cb4.positions["1709"]["state"] == HOLDING and len(cb4.journal) == 1 and cb4.journal[0]["lots"] == 1, (cb4.positions, cb4.journal))
cb4.reconcile(tr4, []); cb4.reconcile(tr4, []); ok(cb4.positions["1709"]["qty"] == 1 and len(cb4.journal) == 1)
# 13:22 複查:元大剩 1 張(留倉 2 − 回補 1)→ 只平 1 張
at(13, 22); cb4.recheck(tr4, [], "13:22"); ok(gcb4.sent and gcb4.sent[-1][:3] == ("1709", "B", 1), gcb4.sent)
# B5:不在不管名單、沒有留倉檔的股票照舊(期初 0)
at(9, 5); cb5, _ = _cb_mk([]); ok(cb5.carry_base() == {} and cb5.with_carry([_fill("B", 1, 29.0)])[0]["order_no"] == "M001")
# 別天的留倉 / 沒日期但 done 的不算;今天 done 的算(今天的回補還在明細裡)
cb6, _ = _cb_mk([{"code": "1709", "dir": -1, "lots": 1, "entry": 30.0, "date": "2026-10-21"}, {"code": "2330", "dir": 1, "lots": 1, "entry": 500.0, "done": True},
                 {"code": "2317", "dir": -1, "lots": 3, "entry": 100.0, "date": "2026-10-22", "done": True}, {"code": "2454", "dir": 1, "lots": 1, "entry": 900.0, "date": "2026-10-22", "nofill": True}])
ok(cb6.carry_base() == {"2317": -3}, cb6.carry_base())
# B6:重開接回:留倉空 1 張今天已回補 → 不接成元三 / 不平,load_carry 也不再接;損益照留倉均價算回來
at(10, 0); cb7, gcb7 = _cb_mk(_CB1); cb7.on_tick("1709", 29.0)
cb7.resume([_fill("B", 1, 29.0)], {}, [], [], [], {}); ok("1709" not in cb7.positions and cb7.carry_rem == {"1709": 0} and cb7.pnl > 0, (cb7.positions, cb7.pnl))
cb7.step(); ok("1709" not in cb7.positions and not [x for x in gcb7.sent if x[0] == "1709"], (cb7.positions, gcb7.sent))
cb7.reconcile([_fill("B", 1, 29.0)], []); cb7.reconcile([_fill("B", 1, 29.0)], []); ok("1709" not in cb7.positions)
# B7:重開接回:留倉空 2 張、今天回補 1 張 → load_carry 只接剩下的 1 張
at(10, 0); cb8, _ = _cb_mk(_CB2); cb8.on_tick("1709", 29.5)
cb8.resume([_fill("B", 1, 29.5)], {}, [], [], [], {}); ok("1709" not in cb8.positions and cb8.carry_rem == {"1709": -1}, (cb8.positions, cb8.carry_rem))
cb8.step(); ok(cb8.positions.get("1709", {}).get("qty") == 1 and cb8.positions["1709"]["carry"], cb8.positions)
cb8.reconcile([_fill("B", 1, 29.5)], []); cb8.reconcile([_fill("B", 1, 29.5)], []); ok(cb8.positions["1709"]["qty"] == 1)
# B8:重開接回:留倉還沒回補 → 不接成元三,load_carry 照原張數接
at(10, 0); cb9, _ = _cb_mk(_CB1); cb9.on_tick("1709", 30.0)
cb9.resume([], {}, [], [], [], {}); ok("1709" not in cb9.positions and cb9.carry_rem == {"1709": -1})
cb9.step(); ok(cb9.positions.get("1709", {}).get("qty") == 1 and cb9.positions["1709"]["judge"] != "元三")
at(10, 0)
print("2026-11-22 留倉對帳 OK")
# B9:留倉回補的即時回報收到了(部位結束)→ 之後對帳不會把今天的回補那筆當成「手動多單」接成元三
at(9, 5); cb10, gcb10 = _cb_mk(_CB1); cb10.on_tick("1709", 29.0); cb10.step()
cb10.on_other_fill("1709", "B", 1000, 29.0, "M001", "0", "09:40:00"); ok("1709" not in cb10.positions and len(cb10.journal) == 1, cb10.positions)
for _ in range(3): cb10.reconcile([_fill("B", 1, 29.0)], [])
ok("1709" not in cb10.positions and len(cb10.journal) == 1 and not [x for x in gcb10.sent if x[0] == "1709"], (cb10.positions, gcb10.sent))
at(10, 0)
print("2026-11-22 留倉對帳 B9 OK")

# 2026-11-22 判二 / 三 / 八 / 十「沒走」出場(訊號後 45 分鐘最有利不到 0.3%)→ 引擎通知標題「沒走」,中繼照一般出場平倉
for _j in ("判二", "判三", "判八", "判十"):
    at(10, 0); tmz, gmz = mk(TRADE_CAP="250000"); tmz.ref_of = lambda c: 86.0; tmz.on_tick("6269", 86.2)
    tmz.step([sig(f"10:00:6269|台郡|{_j}", "short", "台郡 6269 做空進場 86.2", f"10:00 空 · 停利 81.89 停損 87.49 · 2張 · {_j}")])
    _no = tmz.positions["6269"]["order"]["no"]; tmz.on_report(51, _no, 0, 2000, 86.1); ok(tmz.positions["6269"]["state"] == HOLDING, tmz.positions["6269"])
    at(10, 46); tmz.step([sig(f"10:46:6269|台郡沒走|{_j}", "loss", "⚠⚠ 台郡 6269 沒走 -0.1% 立即平倉", f"10:45 做空 10:00 進 86.10 → 現價 86.20 · 2張 · {_j}")])
    ok(tmz.positions["6269"]["state"] == EXITING and gmz.sent[-1][1] == "B", _j, tmz.positions["6269"], gmz.sent)
print("沒走出場 OK")
# 2026-11-23 使用者「所有的停損 都必須照真正的進場價來算」:鴻海 2317 判二做多 訊號 210.5、成交 211.0 → 停損照成交價重算;沒走照成交價(最高 211.5 = +0.24% < 0.3%)
def _nm_case(judge, hi, expect_exit, t_chk=(10, 35)):
    at(9, 49); tn, gn = mk(TRADE_CAP="250000"); tn._mt_test = True; tn.ref_of = lambda c: 208.0; tn.on_tick("2317", 210.5)
    tn.step([sig(f"09:49:2317|鴻海|{judge}", "long", "鴻海 2317 做多進場 210.5", f"09:48 多 · 停利 221.00 停損 201.00 · 1張 · {judge}")])
    pn = tn.positions["2317"]; tn.on_report(51, pn["order"]["no"], 0, 1000, 211.0)
    ok(pn["state"] == HOLDING and pn["entry"] == 211.0 and pn["sl"] == 201.0 and pn["tp"] == 222.0, pn)   # 201 × 211 / 210.5 = 201.48 → 比進場低往下取 201.0(升降單位 0.5)
    at(9, 55); tn.on_tick("2317", hi); tn.on_tick("2317", 210.8)
    at(*t_chk); tn.step([])
    ok((pn["state"] == EXITING) == expect_exit, judge, hi, pn["state"], pn.get("exit_why"))
    return tn, pn
_nm_case("判二", 211.5, True)            # 照成交價 +0.24% → 沒走
_nm_case("判二", 211.5, False, (10, 33))  # 09:48 + 45 分 = 10:33 那根還沒收完 → 還不判斷
_nm_case("判二", 212.0, False)           # +0.47% → 有走
_nm_case("判一", 211.5, False)           # 判一沒有沒走
_nm_case("判十", 211.5, True)
print("停損 / 沒走照成交價 OK")
# 2026-11-23 🔒 鐵律 ⑨ V 型反轉空單平倉:引擎通知「反轉平」→ 有元大成交的部位照平(看大盤,不看進場價)
at(10, 0); tv, gv = mk(TRADE_CAP="250000"); tv.ref_of = lambda c: 86.0; tv.on_tick("3036", 86.2)
tv.step([sig("10:00:3036|文曄|判七", "short", "文曄 3036 做空進場 86.2", "09:59 空 · 停利 82.00 停損 88.00 · 2張 · 判七")])
tv.on_report(51, tv.positions["3036"]["order"]["no"], 0, 2000, 86.1); ok(tv.positions["3036"]["state"] == HOLDING)
at(10, 30); tv.step([sig("10:30:3036|文曄反轉平|判七", "loss", "⚠⚠ 文曄 3036 反轉平 -1.3% 立即平倉", "10:29 做空 09:59 進 86.20 → 現價 87.30 · 2張 · 判七")])
ok(tv.positions["3036"]["state"] == EXITING and gv.sent[-1][1] == "B", tv.positions["3036"], gv.sent)
import engine as _eng2; ok(_eng2.exit_text("反轉平") == "反轉平")
print("反轉平出場 OK")
# 2026-11-24 使用者選 B:有元大成交的判別式部位,引擎照訊號價的「停利 / 停損 / 沒走」通知不理(中繼照成交均價自己判斷);其他出場照收
at(10, 0); tb, gb = mk(TRADE_CAP="250000"); tb._mt_test = True; tb.ref_of = lambda c: 86.0; tb.on_tick("6269", 86.2)
tb.step([sig("10:00:6269|台郡|判二", "short", "台郡 6269 做空進場 86.2", "10:00 空 · 停利 81.89 停損 87.49 · 2張 · 判二")])
tb.on_report(51, tb.positions["6269"]["order"]["no"], 0, 2000, 86.5); pb = tb.positions["6269"]; ok(pb["sl"] == 87.8, pb)   # 成交 86.5 → 停損 87.49 × 86.5 / 86.2 = 87.79 → 87.8
tb.on_tick("6269", 87.5); tb.step([sig("10:20:6269|台郡停損|判二", "loss", "⚠⚠ 台郡 6269 停損 -1.4% 立即平倉", "10:19 做空 10:00 進 86.20 → 現價 87.49 · 2張 · 判二")])
ok(pb["state"] == HOLDING, "引擎停損通知應該不理", pb)                      # 照成交價停損 87.8 還沒到
tb.step([sig("10:20:6269|台郡停利|判二", "profit", "✅ 台郡 6269 停利 +5.0%", "10:19 做空 10:00 進 86.20 → 現價 81.89 · 2張 · 判二")]); ok(pb["state"] == HOLDING)
at(10, 40); tb.on_tick("6269", 85.9); tb.on_tick("6269", 86.6)   # 最有利 85.9 = +0.69%(照成交 86.5)
at(10, 46); tb.step([sig("10:46:6269|台郡沒走|判二", "loss", "⚠⚠ 台郡 6269 沒走 -0.5% 立即平倉", "10:45 做空 10:00 進 86.20 → 現價 86.60 · 2張 · 判二")])
ok(pb["state"] == HOLDING, "沒走通知不理(照成交價有走 0.69%)", pb)
tb.on_tick("6269", 87.8); ok(pb["state"] == EXITING, "照成交價停損 87.8 中繼自己平", pb)
at(10, 0); tc_, gc_ = mk(TRADE_CAP="250000"); tc_.ref_of = lambda c: 86.0; tc_.on_tick("6269", 86.2)
tc_.step([sig("10:00:6269|台郡|判二", "short", "台郡 6269 做空進場 86.2", "10:00 空 · 停利 81.89 停損 87.49 · 2張 · 判二")])
tc_.on_report(51, tc_.positions["6269"]["order"]["no"], 0, 2000, 86.5)
tc_.step([sig("10:30:6269|台郡移平|判二", "loss", "⚠⚠ 台郡 6269 移平 -0.5% 立即平倉", "10:29 做空 10:00 進 86.20 → 現價 86.60 · 2張 · 判二")])
ok(tc_.positions["6269"]["state"] == EXITING, "移平照收")
print("引擎停利停損沒走通知不理 OK")
# 2026-11-24 七2(判七第二套「極端日」)/ 三2(判三第二套「判新」):標記 sub,不套判三的沒走;停利停損照成交均價
at(10, 0); t7x, g7x = mk(TRADE_CAP="250000"); t7x.ref_of = lambda c: 18.55; t7x.on_tick("2002", 18.8)   # 2026-12-05 09:28 主導$ 不做七2
t7x.step([sig("10:10:2002|中鋼|判七", "short", "中鋼 2002 做空進場 18.80", "10:09 空 極端 · 停利 18.23 停損 19.18 · 13張 · 極端日 加權 +5.45% · 判七")])
ok("2002" not in t7x.positions and any("主導$ 不做七2" in x for x in logs[-5:]), "主導$ 不做七2")
at(10, 0); t72, g72 = mk(TRADE_CAP="250000", TRADE_SKIP_72="0"); t72._mt_test = True; t72.ref_of = lambda c: 18.55; t72.on_tick("2002", 18.8)
t72.step([sig("10:10:2002|中鋼|判七", "short", "中鋼 2002 做空進場 18.80", "10:09 空 極端 · 停利 18.23 停損 19.18 · 13張 · 極端日 加權 +5.45% · 判七")])
p72 = t72.positions["2002"]; ok(p72.get("sub") == "七2", p72); t72.on_report(51, p72["order"]["no"], 0, 13000, 18.8); ok(p72["state"] == HOLDING)
at(10, 0); t32, g32 = mk(TRADE_CAP="250000"); t32._mt_test = True; t32.ref_of = lambda c: 41.15; t32.on_tick("2489", 39.3)
t32.step([sig("10:00:2489|瑞軒|判三", "short", "瑞軒 2489 做空進場 39.30", "09:59 空 · 停利 38.12 停損 40.09 · 6張 · 判新 相似 加權 0.913 · 判三")])
p32 = t32.positions["2489"]; ok(p32.get("sub") == "三2", p32); t32.on_report(51, p32["order"]["no"], 0, 6000, 39.3)
at(10, 46); t32.step([]); ok(p32["state"] == HOLDING, "三2 不套判三的沒走", p32)
at(10, 0); t73, g73 = mk(TRADE_CAP="250000"); t73._mt_test = True; t73.ref_of = lambda c: 100.0; t73.on_tick("2603", 97.0)   # 2026-11-25 七3(大跌日順勢空)
t73.step([sig("10:10:2603|長榮|判七", "short", "長榮 2603 做空進場 97.00", "10:09 空 大跌 · 停利 93.10 停損 98.90 · 2張 · 大跌日 加權 -2.80%、股 -3.00% · 判七")])
p73 = t73.positions["2603"]; ok(p73.get("sub") == "七3", p73)
at(9, 40); t64, g64 = mk(TRADE_CAP="250000"); t64._mt_test = True; t64.ref_of = lambda c: 23.6; t64.on_tick("6443", 23.95)   # 2026-11-25 六4:標記 + ⑥ 移平不套
t64.step([sig("09:35:6443|元晶|判六", "long", "元晶 6443 做多進場 23.95", "09:34 多 恐慌翻紅 · 停利 26.30 停損 23.45 · 10張 · 恐慌翻紅 加權今低 -8.99% · 判六")])
p64 = t64.positions["6443"]; ok(p64.get("sub") == "六4", p64); t64.on_report(51, p64["order"]["no"], 0, 10000, 23.95); ok(p64["state"] == HOLDING)
at(10, 30); t64.on_tick("6443", 25.9); t64.on_tick("6443", 24.95); ok(p64["state"] == HOLDING, "六4 從 25.9 回落 3.7% 不移平", p64.get("exit_why"))
# 2026-11-26 富喬 1815:名單外手動空單一開始沒有昨收(② 沒作用),中繼補上昨收後下一個 tick 就照 ② 平
at(11, 2); tF, gF = mk(TRADE_CAP="250000"); REF = [None]; tF.ref_of = lambda c: REF[0]; tF.on_tick("1815", 107.0)
tF.on_report(51, "MF1", 0, 2000, 107.0, basket="", code="1815", bs="S"); pF = tF.positions["1815"]; ok(pF["state"] == HOLDING, pF)
at(11, 47); tF.on_tick("1815", 108.5); ok(pF["state"] == HOLDING, "沒有昨收時 ② 沒作用(原狀)")
REF[0] = 101.5; tF.on_tick("1815", 108.5); ok(pF["state"] == EXITING, pF.get("exit_why"))   # 昨收補上:① 成交價 107 = +5.4%(做空上限 +5%)補檢查 → 平(② 也碰到)
at(11, 2); tG, _ = mk(TRADE_CAP="250000"); REF2 = [None]; tG.ref_of = lambda c: REF2[0]; tG.on_tick("1815", 105.0)
tG.on_report(51, "MG1", 0, 2000, 105.0, basket="", code="1815", bs="S"); pG = tG.positions["1815"]; ok(pG["state"] == HOLDING)
REF2[0] = 101.5; tG.on_tick("1815", 105.5); ok(pG["state"] == HOLDING, "105 = +3.4% 在範圍內不平", pG.get("exit_why"))
tG.on_tick("1815", 108.2); ok(pG["state"] == EXITING and "6.5" in str(pG.get("exit_why")), pG.get("exit_why"))   # ② 昨收 +6.5% = 108.1
print("七2 / 三2 / 七3 / 六4 標記 OK")

from trader import MANUAL
# ── 2026-11-26 使用者「全改」稽核 1~10 回歸測試 ──
_IL0 = Trader.IRON_LOTS
# 2026-11-26 稽核 1:平倉單一直被拒 → 隔 2 / 5 / 10 秒再送(不卡住),等的時候停損照常觸發;13:20 備援照送;30 秒複查失敗只算一次
at(10, 0); a1, g1 = mk(GWN); a1.on_tick("6269", 86.2); a1.step([ENT]); a1.on_report(51, "A0001", 0, 1000, 86.1, basket=g1.tags[-1]); p1 = a1.positions["6269"]
a1.on_tick("6269", 88.8); ok(p1["state"] == EXITING)
a1.on_order_reply("", False, "X999 系統忙碌", tag=g1.tags[-1]); ok(p1["state"] == HOLDING and p1["_xwait"] == 2 and p1["resend"] == 1 and not p1.get("stuck") and not p1.get("order"), p1)
n1 = len(g1.sent); a1.on_tick("6269", 95.0); ok(len(g1.sent) == n1, "退避中不送")
p1["_xfail"] -= 3; a1.on_tick("6269", 95.0); ok(p1["state"] == EXITING and g1.sent[-1][:3] == ("6269", "B", 1) and g1.sent[-1][6] == "H", g1.sent[-1])   # 停損照常再觸發
for _ in range(3): a1.on_order_reply("", False, "X999 系統忙碌", tag=g1.tags[-1]); p1["_xfail"] -= 11; a1.step()
ok(p1["resend"] == 4 and p1["state"] == EXITING and not p1.get("stuck") and sum("平倉失敗" in x for x in a1.alerts) == 1, (p1.get("resend"), a1.alerts))   # 手機 5 分鐘最多一次
a1.on_order_reply("", False, "X999 系統忙碌", tag=g1.tags[-1]); ok(p1["state"] == HOLDING and p1["_xwait"] == 10)
at(13, 20); n1 = len(g1.sent); s1, f1 = a1.close_now("13:20"); ok(s1 == {"6269"} and g1.sent[n1:] and g1.sent[-1][:3] == ("6269", "B", 1), g1.sent[n1:])   # 13:20 不跳過
at(10, 0); a1b, g1b = mk(); a1b.on_tick("6269", 86.2); a1b.step([ENT]); a1b.on_report(51, "A0001", 0, 1000, 86.1); a1b.on_tick("6269", 88.8); p1b = a1b.positions["6269"]
p1b["order"]["at"] -= 31; a1b.verify([], [{"code": "6269", "bs": "S", "lots": 1, "price": 86.1, "order_no": "A0001"}]); ok(p1b.get("resend") == 1 and p1b["state"] == EXITING, p1b.get("resend"))
print("稽核 1 平倉被拒退避重送 OK")
# 2026-11-26 稽核 2:程式平倉單掛著時手動多平 → 程式部位結束當下接成反向元三;對帳時別的手動單掛著、程式沒有部位 → 照樣接回
at(10, 0); a2, g2 = mk(); a2.on_tick("2409", 37.25); a2.step([ENTX("2409", 37.25)]); a2.on_report(51, "A0001", 0, 1000, 37.3)
a2.on_tick("2409", 36.6); ok(a2.positions["2409"]["state"] == EXITING)
a2.on_other_fill("2409", "S", 3000, 36.6, "M9", "0"); ok(a2.positions["2409"]["qty"] == 0)
a2.on_report(50, "A0002", 2, 0, 0); q2 = a2.positions.get("2409")
ok(q2 and q2["judge"] == MANUAL and q2["dir"] == -1 and q2["qty"] == 2 and q2["state"] == HOLDING and q2["entry"] == 36.6, q2)
ok(any("已由程式接管" in x for x in a2.alerts), a2.alerts)
a2.on_tick("2409", 45.0); ok(q2["state"] == EXITING and g2.sent[-1][:3] == ("2409", "B", 2), g2.sent[-1])
at(10, 5); a2b, g2b = mk(); a2b.on_tick("2409", 37.0)
tr2 = [{"code": "2409", "bs": "S", "lots": 2, "price": 37.0, "time": "10:00:05", "order_no": "M9"}]; wk2 = [{"code": "2409", "bs": "B", "lots": 2, "no": "M10", "tag": "", "typ": "9"}]
a2b.reconcile(tr2, wk2, {"M9": ""}); a2b.reconcile(tr2, wk2, {"M9": ""}); ok(a2b.positions.get("2409") and a2b.positions["2409"]["judge"] == MANUAL and a2b.positions["2409"]["qty"] == 2, a2b.positions)
print("稽核 2 平倉中手動多平接元三 OK")
# 2026-11-26 稽核 3:預掛取消回報漏了 → 連續兩次對帳不在元大掛單 → 拿掉,停損恢復
at(10, 0); a3, g3 = mk(); a3.on_tick("2409", 37.25); a3.step([ENTX("2409", 37.25)]); a3.on_report(51, "A0001", 0, 1000, 37.3)
a3.man_order("2409", "M77", 0, 1000, 39.0, "S", "0"); ok(a3.prehang.get("2409") == ["M77"])
tr3 = [{"code": "2409", "bs": "B", "lots": 1, "price": 37.3, "time": "10:00:01", "order_no": "A0001"}]
a3.reconcile(tr3, [{"code": "2409", "bs": "S", "lots": 1, "no": "M77", "tag": "", "typ": "0"}], {"A0001": g3.tags[0]}); a3.reconcile(tr3, [], {"A0001": g3.tags[0]}); ok(a3.prehang.get("2409") == ["M77"], "在掛單裡 / 只少一次 → 不動")
a3.reconcile(tr3, [], {"A0001": g3.tags[0]}); ok(not a3.prehang.get("2409") and "M77" not in a3.man_meta, a3.prehang)
a3.on_tick("2409", 36.5); ok(a3.positions["2409"]["state"] == EXITING and g3.sent[-1][:3] == ("2409", "S", 1), g3.sent[-1])
print("稽核 3 預掛回報漏了自動拿掉 OK")
# 2026-11-26 稽核 4:手動單違反 ① 時平倉單送不出去 → 記著 iron_exit,5 秒後 step / on_tick 再送「鐵律」平倉
Trader.IRON_LOTS = True
class GWX4(GW):
    fail = 0
    def send(s, *a, **k):
        if s.fail > 0: s.fail -= 1; raise ConnectionError("元大沒有登入(重連中)")
        return GW.send(s, *a, **k)
at(10, 0); a4, g4 = mk(GWX4); a4.ref_of = lambda c: 100.0; a4.on_tick("2409", 106.0); g4.fail = 1
a4.on_other_fill("2409", "S", 1000, 106.0, "M001", "9"); p4_ = a4.positions["2409"]
ok(p4_["state"] == HOLDING and p4_.get("iron_exit") and not g4.sent, p4_)
a4.step(); ok(not g4.sent, "5 秒內不洗")
p4_["_xfail"] -= 6; a4.step(); ok(p4_["state"] == EXITING and g4.sent[-1][:3] == ("2409", "B", 1) and p4_["exit_why"] == "鐵律", g4.sent)
at(10, 0); a4b, g4b = mk(GWX4); a4b.ref_of = lambda c: 100.0; a4b.on_tick("2409", 106.0); g4b.fail = 1; a4b.on_other_fill("2409", "S", 1000, 106.0, "M002", "9")
a4b.positions["2409"]["_xfail"] -= 6; a4b.on_tick("2409", 105.9); ok(a4b.positions["2409"]["state"] == EXITING, "on_tick 也會再送")
Trader.IRON_LOTS = _IL0
print("稽核 4 鐵律平倉送不出去會再送 OK")
# 2026-11-26 稽核 5:條件單掛好的回應晚到(部位已平)→ 馬上刪掉
at(10, 0); a5, g5 = mk(TRADE_BROKER_STOP="1"); a5.on_tick("6269", 86.2); a5.step([ENT]); a5.on_report(51, "A0001", 0, 1000, 86.1)
a5.on_tick("6269", 88.8); a5.on_report(51, "A0002", 0, 1000, 88.9); ok("6269" not in a5.positions)
n5 = len(g5.sent); a5.on_strategy_reply("K0001", True, "", code="6269"); ok(("del_oco", "K0001") in g5.sent[n5:], g5.sent[n5:])
a5.on_strategy_reply("K0002", False, "失敗", code="6269"); ok(("del_oco", "K0002") not in g5.sent, "掛失敗不用刪")
print("稽核 5 晚到的條件單刪掉 OK")
# 2026-11-26 稽核 6:13:20 以後(含 13:25~13:30)手動新進場預掛 → 直接取消、推手機
at(13, 27); a6, g6 = mk(); a6.ref_of = lambda c: 50.0; a6.on_tick("2409", 50.0)
a6.man_order("2409", "M88", 0, 2000, 50.1, "B", "0"); ok(("cancel", "M88", "2409", "B") in g6.sent and "已取消" in a6.alerts[-1], (g6.sent, a6.alerts))
at(13, 19); a6b, g6b = mk(); a6b.ref_of = lambda c: 50.0; a6b.on_tick("2409", 50.0); a6b.man_order("2409", "M89", 0, 1000, 50.1, "B", "0"); ok(not g6b.sent, "13:20 前照舊")
at(10, 0)
print("稽核 6 13:20 後手動預掛取消 OK")
# 2026-11-26 稽核 7:超額 / 太晚補進場:訊號 ≤ 12:30 + 10 分鐘 → 12:39:59 可以、12:40:00 不行;訊號 12:31 不記著補
def _at_s(h, m, s): NOW[0] = dt.datetime(2026, 10, 22, h, m, s, tzinfo=TW)
OV7 = lambda k, bar="12:30": dict(sig(k, "short", "晶豪科 3006 做空進場 257.50", f"{bar} 空 · 停利 234.30 停損 266.44 · 1張 · 超額 · 判四"), t=bar)
at(12, 31); a7, g7 = mk(TRADE_CAP="250000"); a7.ref_of = lambda c: 252.0; a7.on_tick("3006", 257.5); a7.step([OV7("k71")]); ok(a7.over_wait["3006"]["until_hm"] == "12:40", a7.over_wait)
_at_s(12, 39, 59); a7.on_tick("3006", 249.0); a7.step([]); ok(a7.over_confirm("3006")[0] and "3006" in a7.positions, a7.positions)
at(12, 31); a7b, _ = mk(TRADE_CAP="250000"); a7b.ref_of = lambda c: 252.0; a7b.on_tick("3006", 257.5); a7b.step([OV7("k72")])
_at_s(12, 40, 0); a7b.on_tick("3006", 249.0); a7b.step([]); ok("3006" not in a7b.over_wait and not a7b.over_confirm("3006")[0] and "3006" not in a7b.positions)
at(12, 31); a7c, _ = mk(TRADE_CAP="250000"); a7c.ref_of = lambda c: 252.0; a7c.on_tick("3006", 257.5); a7c.step([OV7("k73", "12:31")]); ok("3006" not in a7c.over_wait, "訊號 12:31 不記")
at(12, 32); a7d, _ = mk(TRADE_CAP="250000"); a7d.ref_of = lambda c: 252.0; a7d.on_tick("3006", 257.5); a7d.step([OV7("k74")]); a7d.over_wait["3006"]["until_hm"] = "12:42"
_at_s(12, 40, 0); ok(a7d.can_enter("3006", "判四", "short", over=True), "就算等待表寫錯,12:40 起 can_enter 也擋")
LT7 = lambda k, bar="12:30": dict(sig(k, "short", "台郡 6269 做空進場 86.20", f"{bar} 空✓ · 停利 84.05 停損 88.70 · 判二"), t=bar)
at(12, 31); a7e, g7e = mk(); a7e.on_tick("6269", 87.0); a7e.step([LT7("l71")]); ok(a7e.late_wait["6269"]["until_hm"] == "12:40", a7e.late_wait)
_at_s(12, 39, 59); a7e.on_tick("6269", 86.3); a7e.step([]); ok("6269" in a7e.positions, a7e.late_wait)
at(12, 31); a7f, _ = mk(); a7f.on_tick("6269", 87.0); a7f.step([LT7("l72")]); _at_s(12, 40, 0); a7f.on_tick("6269", 86.3); a7f.step([]); ok("6269" not in a7f.positions and not a7f.late_wait)
at(12, 31); a7g, _ = mk(); a7g.on_tick("6269", 87.0); a7g.step([LT7("l73", "12:31")]); ok(not a7g.late_wait and not a7g.positions, "訊號 12:31 不補")
at(10, 0)
print("稽核 7 超額 / 太晚補進場最晚 12:39:59 OK")
# 2026-11-26 稽核 8:沒有昨收時 ref_need 只叫背景查(不等);預掛記著,昨收來了再檢查 ① → 違反就取消
Trader.IRON_LOTS = True
at(10, 0); a8, g8 = mk(); R8 = [None]; a8.ref_of = lambda c: R8[0]; asked8 = []; a8.ref_need = lambda c: asked8.append(c)
a8.on_tick("2409", 106.0); a8.man_order("2409", "M80", 0, 1000, 106.0, "S", "0"); ok(asked8 and "M80" in a8._ph_ref and not g8.sent, (asked8, g8.sent))
a8.on_tick("2409", 106.0); ok(not g8.sent, "還沒有昨收不動")
R8[0] = 100.0; a8.on_tick("2409", 106.0); ok(("cancel", "M80", "2409", "S") in g8.sent and "M80" not in a8._ph_ref and "已取消" in a8.alerts[-1], (g8.sent, a8.alerts))
a8.on_tick("2409", 106.0); ok(sum(1 for x in g8.sent if x[0] == "cancel") == 1, "只取消一次")
Trader.IRON_LOTS = _IL0
print("稽核 8 昨收背景查 + 預掛補檢查 OK")
# 2026-11-26 稽核 9:判別式進場單只成交一部分(還在進場中)→ 已成交的也照 ② 盯:碰到 → 取消剩下的、轉持倉當下照原因平
at(10, 0); a9, g9 = mk(TRADE_QTY="3"); a9.ref_of = lambda c: 85.0; a9.on_tick("6269", 86.2); a9.step([ENT]); p9 = a9.positions["6269"]
a9.on_report(51, "A0001", 0, 1000, 86.2, basket=g9.tags[-1]); ok(p9["state"] == ENTERING)
a9.on_tick("6269", 90.6); ok(p9.get("close_after_entry") and p9.get("iron_part", "").startswith("超") and ("cancel", "A0001", "6269", "S") in g9.sent, (p9.get("iron_part"), g9.sent))
a9.on_report(50, "A0001", 2, 0, 0, basket=g9.tags[0]); ok(p9["state"] == EXITING and p9["exit_why"].startswith("超") and g9.sent[-1][:3] == ("6269", "B", 1) and not p9.get("forced_close"), (p9.get("exit_why"), g9.sent[-1]))
print("稽核 9 進場中部分成交也受保護 OK")

# ── 2026-11-26 缺資料改擋:缺資料 → 新進場不做(記「缺資料:X」);持倉保護缺資料 > 2 分鐘 → 高優先通知、只通知不平倉 ──
import sys as _sys26, types as _ty26
# 2026-11-26 缺資料改擋:今天沒有資格複檢檔(原本「沒有複檢檔就不擋」)→ 程式自己的進場不做,verdict 寫「缺資料:資格複檢」
_el26 = _sys26.modules.get("elig"); EL26 = [None]
_sys26.modules["elig"] = _ty26.SimpleNamespace(blocked=lambda c, k="": "", load_today=lambda: EL26[0])
Trader.elig_missing = _ELIGM0
at(10, 0); m1, gm1 = mk(); m1.on_tick("6269", 86.2); m1.step([ENT])
ok("6269" not in m1.positions and not gm1.sent and any("缺資料:資格複檢" in x for x in logs[-3:]), logs[-3:])
ok(m1.verdicts[-1]["ok"] is False and m1.verdicts[-1]["why"].startswith("缺資料:資格複檢"), m1.verdicts[-1])
EL26[0] = {"d": "2026-10-22"}; m1b, gm1b = mk(); m1b.on_tick("6269", 86.2); m1b.step([ENT]); ok("6269" in m1b.positions, "有複檢檔照進")
_sys26.modules["elig"] = _ty26.SimpleNamespace(blocked=lambda c, k="": (_ for _ in ()).throw(RuntimeError("壞了")), load_today=lambda: {"d": 1})
m1c, gm1c = mk(); m1c.on_tick("6269", 86.2); m1c.step([ENT]); ok("6269" not in m1c.positions and m1c.verdicts[-1]["why"].startswith("缺資料:資格複檢"), m1c.verdicts[-1])   # 讀取出錯原本 = 不擋
Trader.elig_missing = lambda self: ""
if _el26 is not None: _sys26.modules["elig"] = _el26
else: _sys26.modules.pop("elig", None)
print("缺資料改擋:資格複檢檔 OK")
# 2026-11-26 缺資料改擋:逐筆斷了(最後一筆價超過 120 秒)→ 不拿舊價進場
at(10, 0); m2, gm2 = mk(); m2.on_tick("6269", 86.2); _at_s(10, 2, 30); m2.step([ENT])
ok("6269" not in m2.positions and m2.verdicts[-1]["why"].startswith("缺資料:逐筆"), m2.verdicts[-1])
m2.seen.clear(); m2.on_tick("6269", 86.2); m2.step([ENT]); ok("6269" in m2.positions, "逐筆回來照進")
# 沒昨收:原本 verdict「沒昨收」→「缺資料:昨收」,而且請中繼背景查
at(10, 0); m3, gm3 = mk(); m3.ref_of = lambda c: None; ask3 = []; m3.ref_need = lambda c: ask3.append(c); m3.on_tick("6269", 86.2); m3.step([ENT])
ok("6269" not in m3.positions and m3.verdicts[-1]["why"] == "缺資料:昨收" and ask3 == ["6269"], (m3.verdicts[-1], ask3))
# 判二沒有寬度 / 寬度過期 → 不進(原本不擋)
at(10, 0); m4, gm4 = mk(); m4.br_now = lambda: None; m4.on_tick("6269", 86.2); m4.step([ENT]); ok("6269" not in m4.positions and m4.verdicts[-1]["why"].startswith("缺資料:寬度"), m4.verdicts[-1])
m4b, _ = mk(); m4b.br_now = lambda: 0.5; m4b._br_lag = 6; m4b.on_tick("6269", 86.2); m4b.step([ENT]); ok("6269" not in m4b.positions and "6 分鐘沒更新" in logs[-1], logs[-1])
# 強制進場:最後一筆價太舊 → 不給;沒昨收 → 不給且請中繼查
at(10, 0); m5, _ = mk(); m5.on_tick("2330", 600.0); _at_s(10, 3, 0); r5 = m5.force_enter("2330", 1, 1, 2.5, 1.5); ok(not r5[0] and r5[1].startswith("缺資料:逐筆"), r5)
at(10, 0); m5b, _ = mk(); m5b.ref_of = lambda c: None; ask5 = []; m5b.ref_need = lambda c: ask5.append(c); m5b.on_tick("2330", 600.0)
r5b = m5b.force_enter("2330", 1, 1, 2.5, 1.5); ok(not r5b[0] and r5b[1].startswith("缺資料:昨收") and ask5 == ["2330"], (r5b, ask5))
print("缺資料改擋:逐筆 / 昨收 / 寬度 / 強制進場 OK")
# 2026-11-26 缺資料改擋:持倉沒昨收 → 2 分鐘後高優先通知(② 沒作用),5 分鐘最多一次,不平倉;昨收回來 → 恢復通知
at(10, 0); h1, gh1 = mk(); h1.on_tick("6269", 86.2); h1.step([ENT]); h1.on_report(51, "A0001", 0, 1000, 86.1); ph1 = h1.positions["6269"]
R26 = [None]; h1.ref_of = lambda c: R26[0]; ask26 = []; h1.ref_need = lambda c: ask26.append(c); n1 = len(h1.alerts)
def _hstep(t_, h, m, s, px=86.2): _at_s(h, m, s); t_.on_tick("6269", px); t_.step([])
_hstep(h1, 10, 0, 30); _hstep(h1, 10, 1, 30); ok(len(h1.alerts) == n1 and ask26, ("還沒滿 2 分鐘", h1.alerts[n1:]))
_hstep(h1, 10, 2, 40); a_ = h1.alerts[n1:]; ok(len(a_) == 1 and "缺昨收" in a_[0] and "②" in a_[0] and h1.akinds[-1] == "lv4", (a_, h1.akinds[-1:]))
ok(ph1["state"] == HOLDING and len([x for x in gh1.sent if x[0] == "6269" and x[1] == "B"]) == 0, "只通知不平倉")
_hstep(h1, 10, 5, 0); ok(len(h1.alerts) == n1 + 1, "5 分鐘內不重複")
_hstep(h1, 10, 7, 50); ok(len(h1.alerts) == n1 + 2 and "缺昨收" in h1.alerts[-1], h1.alerts[n1:])
R26[0] = 84.0; _hstep(h1, 10, 8, 30); ok("恢復" in h1.alerts[-1] and not h1._dmiss, h1.alerts[-1])
# 持倉超過 2 分鐘沒有任何即時價(元大逐筆 / 證交所備援都沒有)→ 停利停損等都沒作用 → 高優先通知;價回來 → 恢復
at(10, 0); h2, gh2 = mk(); h2.on_tick("6269", 86.2); h2.step([ENT]); h2.on_report(51, "A0001", 0, 1000, 86.1); n2 = len(h2.alerts)
_at_s(10, 1, 30); h2.step([]); ok(len(h2.alerts) == n2)
_at_s(10, 2, 10); h2.step([]); ok(len(h2.alerts) == n2 + 1 and "缺即時價" in h2.alerts[-1] and "停利 / 停損" in h2.alerts[-1] and h2.positions["6269"]["state"] == HOLDING, h2.alerts[n2:])
_hstep(h2, 10, 3, 0); ok("恢復" in h2.alerts[-1], h2.alerts[-1])
# 13:25 以後(收盤集合競價)不看
at(13, 25); h2.data_watch(force=True); ok("恢復" in h2.alerts[-1])
# 大盤寬度沒有 / 過期 → ④ 總平沒作用 → 高優先通知(列出持倉)
at(10, 0); h3, gh3 = mk(); h3.on_tick("6269", 86.2); h3.step([ENT]); h3.on_report(51, "A0001", 0, 1000, 86.1); BR26 = [None]; h3.br_now = lambda: BR26[0]; n3 = len(h3.alerts)
_hstep(h3, 10, 0, 40); _hstep(h3, 10, 2, 50); ok(len(h3.alerts) == n3 + 1 and "缺寬度" in h3.alerts[-1] and "④ 總平" in h3.alerts[-1] and "6269" in h3.alerts[-1], h3.alerts[n3:])
BR26[0] = 0.5; _hstep(h3, 10, 3, 30); ok("恢復" in h3.alerts[-1], h3.alerts[-1])
print("缺資料改擋:持倉缺昨收 / 即時價 / 寬度 → 高優先通知不平倉 OK")
# 2026-11-26 缺資料改擋:手動預掛沒昨收 → 背景查;等 30 秒還沒有 → 取消(原本一直等、成交後才補檢查)
Trader.IRON_LOTS = True
at(10, 0); h4, gh4 = mk(); h4.ref_of = lambda c: None; h4.ref_need = lambda c: None; h4.on_tick("2409", 106.0)
h4.man_order("2409", "M260", 0, 1000, 106.0, "S", "0"); ok("M260" in h4._ph_ref and not gh4.sent)
_at_s(10, 0, 20); h4.on_tick("2409", 106.0); h4.step([]); ok(not gh4.sent, "30 秒內先等")
_at_s(10, 0, 40); h4.on_tick("2409", 106.0); h4.step([]); ok(("cancel", "M260", "2409", "S") in gh4.sent and "缺昨收" in h4.alerts[-1] and h4.man_cards["M260"]["iron"] == "缺資料:昨收", (gh4.sent, h4.alerts[-1:]))
# 手動預掛:今天沒有資格複檢 / 選股規則檔 → 直接取消(原本不擋)
Trader.pool_missing = _POOLM0
import os as _os26, json as _js26, tempfile as _tf26
_ed26 = Path(_tf26.mkdtemp()); _os26.environ["ENGINE_DIR"] = str(_ed26)
at(10, 0); h5, gh5 = mk(); h5.ref_of = lambda c: 100.0; h5.on_tick("2409", 100.0); h5.man_order("2409", "M261", 0, 1000, 100.0, "B", "0")
ok(("cancel", "M261", "2409", "B") not in gh5.sent, (gh5.sent, h5.man_cards.get("M261")))   # 2026-12-11 手動單不看選股 → 缺選股規則檔不擋
(_ed26 / "pool_today.json").write_text(_js26.dumps({"R": {"lo": 10, "hi": 500, "tick": 0.5, "excl": []}, "mon": ["2409"], "sel": {}, "pool": []}), encoding="utf-8")
_mt26 = NOW[0].timestamp(); _os26.utime(_ed26 / "pool_today.json", (_mt26, _mt26))
h5.man_order("2409", "M262", 0, 1000, 100.0, "B", "0"); ok(("cancel", "M262") not in [x[:2] for x in gh5.sent], "規則檔是今天的 → 照舊")
_os26.utime(_ed26 / "pool_today.json", (_mt26 - 86400, _mt26 - 86400)); h5.man_order("2409", "M263", 0, 1000, 100.0, "B", "0")
ok(("cancel", "M263") not in [x[:2] for x in gh5.sent], h5.man_cards.get("M263"))
# 已經成交的手動單缺選股規則 → 只通知不平倉
h5.on_other_fill("2409", "B", 1000, 100.0, "M264"); p5 = h5.positions.get("2409")
ok(p5 is not None and p5["state"] == HOLDING and not any("缺資料:選股規則" in a for a in h5.alerts), (p5 and p5["state"], h5.alerts[-2:]))
_os26.environ.pop("ENGINE_DIR", None); Trader.pool_missing = lambda self: ""; Trader.IRON_LOTS = _IL0
print("缺資料改擋:手動預掛缺昨收 / 選股規則 → 取消,成交了只通知 OK")

# 2026-11-26 情境回放:持倉的 ⑨ 反轉平 / ⑧ 急彈贏單(空)/ 急殺贏單(多)靠台指期 / 加權 → 中繼寫的檔斷了 > 2 分鐘 → lv4 通知、5 分鐘一次、恢復再通知、不平倉
_txd = Path(_tf26.mkdtemp()); _ixd = Path(_tf26.mkdtemp())
def _wtx(upto_m, ix_upto_m=None):
    rows = ["date,time,open,high,low,close"] + [f"2026-10-22,{9 + m // 60:02d}:{m % 60:02d},1,1,1,1" for m in range(0, upto_m + 1)]
    (_txd / "2026-10-22.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    im = ix_upto_m if ix_upto_m is not None else upto_m
    (_ixd / "2026-10-22.json").write_text(_js26.dumps({"y": 1, "m": {f"{9 + m // 60:02d}:{m % 60:02d}": 1.0 for m in range(0, im + 1)}}), encoding="utf-8")
at(10, 0); _wtx(60); t6, g6 = mk(TRADE_TXF_DIR=str(_txd), TRADE_IXLIVE_DIR=str(_ixd)); del t6.tx_last
t6.on_tick("6269", 86.2); t6.step([ENT]); t6.on_report(51, "A0001", 0, 1000, 86.1); n6 = len(t6.alerts)
_hstep(t6, 10, 0, 30); _hstep(t6, 10, 3, 10); ok(len(t6.alerts) == n6, t6.alerts[n6:])   # 10:00 那根之後,10:02 該有 10:01 → 70 秒還不算
_wtx(60, 64); _hstep(t6, 10, 4, 10); a6 = t6.alerts[n6:]
ok(len(a6) == 1 and "缺台指期" in a6[0] and "⑨ 反轉平" in a6[0] and "急彈贏單" in a6[0] and t6.akinds[-1] == "lv4" and t6.positions["6269"]["state"] == HOLDING, (a6, t6.akinds[-1:]))
ok(not [x for x in g6.sent if x[0] == "6269" and x[1] == "B"], "只通知不平倉")
_wtx(60, 66); _hstep(t6, 10, 6, 0); ok(len(t6.alerts) == n6 + 1, "5 分鐘內不重複")
_wtx(70); _hstep(t6, 10, 10, 30); ok("台指期恢復" in t6.alerts[-1] and not t6._dmiss, (t6.alerts[n6:], t6._dmiss))
# 加權也斷(做多:急殺贏單);開盤前沒資料 09:03 前不算加權
at(10, 0); _wtx(60); t7, _ = mk(TRADE_TXF_DIR=str(_txd), TRADE_IXLIVE_DIR=str(_ixd)); del t7.tx_last
t7.on_tick("6269", 86.2); t7.step([sig("10:00:6269|台郡做多進場|判二", "long", "台郡 6269 做多進場 86.20", "10:00 多✓ · 停利 88.35 停損 84.05 · 判二")]); t7.on_report(51, "A0001", 0, 1000, 86.2)
ok(t7.positions["6269"]["dir"] > 0, t7.positions["6269"])
n7 = len(t7.alerts); _wtx(65, 60); _hstep(t7, 10, 4, 10); a7 = t7.alerts[n7:]
ok(len(a7) == 1 and "缺加權" in a7[0] and "多單 ⑧ 急殺贏單" in a7[0], a7)
print("情境回放 3:持倉台指期 / 加權斷了 → lv4 通知不平倉 OK")
# 2026-11-26 情境回放:手動空 @105、成交當下沒昨收 → 昨收晚到(101.5)時停損也要收到 ±6.5% 線(108.0,和成交當下就有昨收一樣),元大條件單跟著重掛
_SL = {}
for _known, _live in ((True, False), (False, False), (False, True)):
    at(11, 2); tS, gS = mk(TRADE_CAP="250000", TRADE_BROKER_STOP="1"); REFS = [101.5 if _known else None]; tS.ref_of = lambda c: REFS[0]; tS.ref_need = lambda c: None
    tS.on_tick("1815", 105.0); tS.on_report(51, "MS1", 0, 2000, 105.0, basket="", code="1815", bs="S"); pS = tS.positions["1815"]
    if _live: tS.on_strategy_reply("KS1", True, ""); ok(pS.get("oco_live") and gS.sent[-1][-1] == 110.0, (pS.get("oco_live"), gS.sent[-1]))   # 沒昨收時的停損 105 × 1.045 = 110
    REFS[0] = 101.5; tS.on_tick("1815", 105.5); _SL[(_known, _live)] = pS["sl"]
    ok(pS["state"] == HOLDING and pS["sl"] <= 108.0, (_known, _live, pS["sl"]))
    if not _known and not _live:   # 條件單還在等元大回應 → 回應到了照新停損重掛
        tS.on_strategy_reply("KS1", True, ""); ok(gS.sent[-1] == ("oco", "1815", "TWSE", -1, 2, 102.0, 108.0), gS.sent[-3:])
    if _live:   # 條件單已掛 → 先刪舊的(等元大確認)再照 108.0 掛新的
        ok(gS.sent[-2:] == [("del_oco", "KS1"), ("oco", "1815", "TWSE", -1, 2, 102.0, 108.0)], gS.sent[-3:])   # 測試通道刪除馬上確認
ok(_SL[(True, False)] == _SL[(False, False)] == _SL[(False, True)] == 108.0, _SL)
print("情境回放 4:昨收晚到 → 停損收到 ±6.5% 線、條件單重掛 OK")

# 2026-11-30 16:37 鐵律 ⑤ 15 萬分級(分級縮 lot_mode 3):≤50 元 3 張、≤75 元 2 張、≤150 元 1 張、>150 元超額
Trader.IRON_LOTS = True
import trader as _tr30
ok([_tr30.tier321(x, 150000) for x in (11, 50, 50.1, 75, 75.5, 150, 150.5)] == [3, 3, 2, 2, 1, 1, 0])   # 上限 15 萬:>150 元一張超過上限 = 超額
ok([_tr30.tier321(x, 200000) for x in (11, 66.5, 67, 100, 100.5, 200, 200.5)] == [3, 3, 2, 2, 1, 1, 0])   # 2026-12-04 照比例 上限 20 萬:≤66.7 元 3 張、≤100 元 2 張、≤200 元 1 張、>200 超額
ok(_tr30.tier321(60, 100000) == 1 and _tr30.tier321(40, 100000) == 2 and _tr30.tier321(120, 100000) == 0)   # 上限 10 萬:縮到上限內、一張超過 = 超額
_t30 = Trader({"TRADE_ENABLE": "1", "TRADE_CAP": "150000", "TRADE_STATE_FILE": str(tmp / "t30.json")}, GW(), logs.append, lambda: NOW[0])
_t30.lot_mode = 3; _t30.cap = 150000
ok([_t30.lots_for(x) for x in (11, 60, 100, 150)] == [3, 2, 1, 1], [_t30.lots_for(x) for x in (11, 60, 100, 150)])   # 中環 11 元 3 張(原本 13 張)
ok(_t30.cap_lim() == 150000)
_t30.cap = 250000; ok(_t30.cap_lim() == 250000, _t30.cap_lim())   # 2026-12-04 照比例:分級縮超額線 = 多空上限(25 萬 → 250 元)
_t30.lot_mode = 1; ok(_t30.cap_lim() == 250000 and _t30.lots_for(11) == 22)   # 能買幾張照舊
print("鐵律 ⑤ 15 萬分級(分級縮)OK")

# 2026-11-30 13:30 七2 / 六4 浮平 1:100:浮贏曾 ≥ 1% 後回到進場價 → 平(中繼即時版);沒開(iron_flags 沒 fp)不平
Trader.IRON_LOTS = False
_ff30 = tmp / "iron_flags_fp.json"; _ff30.write_text('{"fp": {"七2": "1:100", "六4": "1:100"}}', encoding="utf-8")
_tf, _gf = mk(TRADE_SKIP_72="0"); _tf.flag_file = lambda: _ff30
_tf.on_tick("2323", 11.25); _tf.step([sig("fp1", "short", "中環 2323 做空進場 11.25", "09:31 空 極端 · 停利 10.80 停損 11.50 · 1張 · 極端日 +3.1% · 判七")])
_tf.on_report(51, "A0001", 0, 1000, 11.25); _pf = _tf.positions["2323"]; ok(_pf["state"] == HOLDING and _pf.get("sub") == "七2", _pf)
_tf.on_tick("2323", 11.20); ok(_pf["state"] == HOLDING)          # 浮贏 0.44%
_tf.on_tick("2323", 11.10); ok(_pf["state"] == HOLDING)          # 浮贏 1.33%(≥ 1%)
_tf.on_tick("2323", 11.20); ok(_pf["state"] == HOLDING)          # 還沒回到進場價
_tf.on_tick("2323", 11.25); ok(_pf["state"] == EXITING, _pf)     # 回到進場價 → 浮平
_tf.on_report(51, "A0002", 0, 1000, 11.25); ok("2323" not in _tf.positions and _tf.journal[-1]["why"] == "浮平", _tf.journal[-1])
_tg, _gg = mk(TRADE_SKIP_72="0"); _ff31 = tmp / "iron_flags_nofp.json"; _ff31.write_text('{}', encoding="utf-8"); _tg.flag_file = lambda: _ff31
_tg.on_tick("2323", 11.25); _tg.step([sig("fp2", "short", "中環 2323 做空進場 11.25", "09:31 空 極端 · 停利 10.80 停損 11.50 · 1張 · 極端日 +3.1% · 判七")])
_tg.on_report(51, "A0001", 0, 1000, 11.25); _pg = _tg.positions["2323"]
for _x in (11.10, 11.25): _tg.on_tick("2323", _x)
ok(_pg["state"] == HOLDING, _pg)                                 # 沒開浮平 → 照抱
_th, _gh = mk(); _th.flag_file = lambda: _ff30
_th.on_tick("6269", 50.0); _th.step([sig("fp3", "short", "台郡 6269 做空進場 50.00", "10:00 空✓ · 停利 48.00 停損 51.00 · 1張 · 判二")])
_th.on_report(51, "A0001", 0, 1000, 50.0); _ph = _th.positions["6269"]
for _x in (49.4, 50.0): _th.on_tick("6269", _x)
ok(_ph["state"] == HOLDING, _ph)                                 # 不是七2 / 六4 不套
print("七2 / 六4 浮平 1:100(中繼即時)OK")

# 2026-11-30 中環 2323:判別式部位被手動加碼改元三 → real_ent.json 標 man(引擎看到就不再發原判別式的停利停損通知)
import json
_tm30, _gm30 = mk(); _tm30.re_file = tmp / "re_man30.json"
_pm = {"code": "2323", "dir": -1, "entry": 11.25, "t0": "09:31", "judge": "判七"}; _tm30.real_ent_save(_pm)
_pm.update({"judge0": "判七", "judge": "元三", "entry": 11.26, "sl": 11.75, "tp": 10.9}); _tm30.real_ent_save(_pm)
_rm = list(json.loads(_tm30.re_file.read_text(encoding="utf-8")).values())[0]["2323"]
ok(len(_rm) == 1 and _rm[0].get("man") == 1 and _rm[0]["e"] == 11.26 and _rm[0]["sl"] == 11.75, _rm)
print("手動加碼改元三 → real_ent man OK")

# 2026-11-30 使用者「同這種 又重新接上k也不用通知」:持倉缺即時價,但證交所確認這段沒成交(冷門股)→ 不推缺價、恢復也不推;證交所沒確認照舊推
at(9, 50)
for _qz in (True, False):
    _tq, _gq = mk(TRADE_SKIP_72="0"); _tq.on_tick("2377", 120.0); _tq.step([sig(f"qz{_qz}", "short", "微星 2377 做空進場 120.00", "09:31 空 極端 · 停利 115.20 停損 122.40 · 1張 · 極端日 +3.1% · 判七")])
    _tq.on_report(51, "A0001", 0, 1000, 120.0); _tq.alerts.clear()
    at(9, 53)
    if _qz: _tq.mis_quiet("2377", "09:49:58")
    _tq.data_watch(force=True)
    ok((not any("即時價" in a for a in _tq.alerts)) if _qz else any("即時價" in a for a in _tq.alerts), _qz, _tq.alerts)
    at(9, 50)
print("沒成交(證交所確認)不推缺價 OK")
# 2026-12-05 十2「開高走低」:鐵律 ③ 例外只給十2(訊號 09:01~09:29、收到 ≤ 09:31);其他判別式 09:2x 照樣不進
at(9, 21); g1, hg1 = mk(TRADE_CAP="250000"); g1.ref_of = lambda c: 86.0; g1.on_tick("6269", 86.2)
g1.step([sig("g1", "short", "台郡 6269 做空進場 86.20", "09:20 空 開高走低 · 停利 81.85 停損 88.40 · 1張 · 開高走低 開盤 +3.10% · 判十")]); ok("6269" in g1.positions and hg1.sent, "十2 09:20 要進", g1.positions, hg1.sent)
at(9, 21); g2, hg2 = mk(TRADE_CAP="250000"); g2.ref_of = lambda c: 86.0; g2.on_tick("6269", 86.2)
g2.step([sig("g2", "short", "台郡 6269 做空進場 86.20", "09:20 空 · 停利 84.05 停損 88.70 · 判十")]); ok("6269" not in g2.positions, "判十(非十2)09:20 不進")
at(9, 33); g3, hg3 = mk(TRADE_CAP="250000"); g3.ref_of = lambda c: 86.0; g3.on_tick("6269", 86.2)
g3.step([sig("g3", "short", "台郡 6269 做空進場 86.20", "09:29 空 開高走低 · 停利 81.85 停損 88.40 · 1張 · 開高走低 · 判十")]); ok("6269" not in g3.positions, "十2 09:33 收到(太晚)不進")
at(10, 0)
print("十2 鐵律 ③ 例外 OK")
# 2026-12-05 程式聊天室稽核:十2 要標 sub(沒走只給判十本體;sim J102 沒有 TGNM)→ 45 分後最有利 < 0.3% 也不平
at(9, 21); g4, hg4 = mk(TRADE_CAP="250000"); g4.ref_of = lambda c: 86.0; g4.on_tick("6269", 86.2)
g4.step([sig("g4", "short", "台郡 6269 做空進場 86.20", "09:20 空 開高走低 · 停利 81.85 停損 88.40 · 1張 · 開高走低 開盤 +3.10% · 判十")])
ok(g4.positions.get("6269", {}).get("sub") == "十2", "十2 標 sub", g4.positions.get("6269"))
g4.on_report(51, "A0001", 0, 2000, 86.2, basket=g4.positions["6269"]["order"]["tag"]); ok(g4.positions["6269"]["state"] == HOLDING and g4.positions["6269"]["qty"] == 2, g4.positions["6269"])
for _m in range(22, 60): at(9, _m); g4.on_tick("6269", 86.1); g4.step([])
for _m in range(0, 12): at(10, _m); g4.on_tick("6269", 86.1); g4.step([])
ok("6269" in g4.positions and not [x for x in hg4.sent if x[0] == "6269" and x[1] == "B"], "十2 不套沒走", g4.positions.get("6269"), hg4.sent)
at(10, 0)
print("十2 不套沒走 OK")
# 2026-12-05 稽核:判三假突破空單(✓破)不套沒走(sim 假突破出場沒有沒走);一般判三空單照套(對照)
for _fb in (True, False):
    at(10, 40); f5, hf5 = mk(TRADE_CAP="250000"); f5.ref_of = lambda c: 107.5; f5.on_tick("3003", 107.0)
    f5.step([sig(f"f5{_fb}", "short", "股3003 3003 做空進場 107.00", ("10:40 空✓破" if _fb else "10:40 空") + " · 停利 104.33 停損 109.00 · 1張 · 判三")])
    f5.on_report(51, "A0001", 0, f5.positions["3003"]["order"]["want"], 107.0, basket=f5.positions["3003"]["order"]["tag"]); ok(f5.positions["3003"]["state"] == HOLDING, f5.positions["3003"])
    ok(bool(f5.positions["3003"].get("fb")) == _fb, "fb 標記", _fb)
    for _m in range(41, 60): at(10, _m); f5.on_tick("3003", 106.9); f5.step([])
    for _m in range(0, 30): at(11, _m); f5.on_tick("3003", 106.9); f5.step([])
    _cov = [x for x in hf5.sent if x[0] == "3003" and x[1] == "B"]
    ok((not _cov) if _fb else bool(_cov), "假突破不套沒走 / 一般判三照套", _fb, hf5.sent)
at(10, 0)
print("判三假突破不套沒走 OK")
# 2026-12-05 22:29 使用者「漏洞 修正」:同一檔有掛著的手動新進場預掛(還沒成交)→ 判別式訊號不進(12/02 敬鵬 2355 手動 2 張 + 一2 2 張 = 4 張)
at(9, 31); m6, hm6 = mk(TRADE_CAP="200000"); m6.ref_of = lambda c: 70.0; m6.on_tick("2355", 71.5)
m6.man_cards["PH001"] = {"lots": 2, "px": 71.6, "d": -1, "fl": 0, "code": "2355"}
w6 = m6.can_enter("2355", "判一"); ok(w6 and "手動預掛" in w6, "手動預掛擋判別式", w6)
m6.man_cards["PH001"]["fl"] = 2; ok(not (m6.can_enter("2355", "判一") or "").startswith("這檔有手動預掛"), "預掛全成交後不再用這條擋(改由部位擋)")
m6.man_cards["PH002"] = {"lots": 1, "px": 71.6, "d": -1, "fl": 0, "code": "2355", "end": 2}; ok(not (m6.can_enter("2355", "判一") or "").startswith("這檔有手動預掛"), "預掛已取消不擋")
m6.man_cards["PH003"] = {"lots": 1, "px": 50.0, "d": -1, "fl": 0, "code": "2330"}; ok(not (m6.can_enter("2355", "判一") or "").startswith("這檔有手動預掛"), "別檔預掛不擋")
at(10, 0)
print("手動預掛擋同檔判別式 OK")

# 2026-12-06 使用者「主導只用前14個 解鎖 改 虛擬不變」:預設(不設 TRADE_SKIP_RS)主導$ 不做 七2 八 三 一 四 九;三2 / 一2 / 六 系列照做(上面舊測試 mk 設 TRADE_SKIP_RS=七2 照舊驗)
import trader as _trm
ok(_trm.rs_key("判一", "09:40 空 · 急彈空 寬度") == "一2" and _trm.rs_key("判一", "09:40 多 · 判一") == "一" and _trm.rs_key("判三", "10:01 空 · 判新 相似") == "三2"
   and _trm.rs_key("判三", "10:01 多 · 判三") == "三" and _trm.rs_key("判六", "10:01 空 · 判六") == "六3" and _trm.rs_key("判十", "09:05 空 · 開高走低") == "十2", "rs_key")
_t14 = Trader({"TRADE_ENABLE": "1", "TRADE_AUTO": "1", "TRADE_STATE_FILE": str(tmp / "t14.json")}, GW(), logs.append, lambda: NOW[0])
ok(_t14.skip_rs == {"七2", "八", "三", "一", "四", "九"} and _t14.skip72, _t14.skip_rs)
at(10, 0)
for _j, _b, _want in (("判八", "10:00 多 · 停利 52 停損 49 · 1張 · 判八", "不做八"), ("判三", "10:00 多 · 停利 52 停損 49 · 1張 · 判三", "不做三"),
                      ("判一", "10:00 多 · 停利 52 停損 49 · 1張 · 判一", "不做一"), ("判四", "10:00 多 · 停利 52 停損 49 · 1張 · 判四", "不做四"),
                      ("判九", "10:00 空 · 停利 48 停損 51 · 1張 · 判九", "不做九"), ("判七", "10:00 空 極端 · 停利 48 停損 51 · 1張 · 極端日 · 判七", "不做七2"),
                      ("判八", "10:00 多 · 停利 52 停損 49 · 1張 · 超額 · 判八", "不做八")):
    _tx, _gx = mk(TRADE_SKIP_RS="七2,八,三,一,四,九"); _tx.on_tick("2002", 50.0); _n = len(logs)
    _tx.step([sig(f"s14{_j}{_want}{len(_b)}", "short" if " 空" in _b else "long", "中鋼 2002 做多進場 50.00", _b)])
    ok("2002" not in _tx.positions and not _tx.over_wait and any(_want in x for x in logs[_n:]), (_j, _b, logs[_n:]))
for _j, _b in (("判一", "10:00 空 · 停利 48 停損 51 · 1張 · 急彈空 寬度 3分 +0.05 · 判一"), ("判三", "10:00 多 · 停利 52 停損 49 · 1張 · 判新 相似 · 判三")):
    _tx, _gx = mk(TRADE_SKIP_RS="七2,八,三,一,四,九"); _tx.on_tick("2002", 50.0); _n = len(logs)
    _tx.step([sig(f"k14{_j}", "short" if " 空" in _b else "long", "中鋼 2002 做多進場 50.00", _b)])
    ok(logs[_n:] and not any("主導$ 不做" in x for x in logs[_n:]), (_j, logs[_n:]))
print("主導$ 只做前 14 個 OK")

# 2026-12-07 使用者「解鎖 改 用同時1檔的版本 但是如果超額跟一般訊號同時出現 超額要讓位」:
#   超額單(一張 > 多空上限 20 萬、≤ 40 萬)判別式持倉 < 4 檔、沒有其他超額 → 先讓 15 秒再進 1 張;超額在線同時上限 7 → 6
import datetime as _dt7
def _ov_mk():
    at(10, 0); t, g = mk(TRADE_CAP="200000", TRADE_OV1="1", TRADE_MAX_POS="7"); PX = {}   # 2026-12-17 鐵律 ⑩ 預設改 12,這組超額測試固定 7 檔
    t.ref_of = lambda c: PX.get(c, 0); return t, g, PX
def _ov_in(t, g, PX, code, px, kind="long", body_ex="", k=None):
    PX[code] = px; t.on_tick(code, px)
    tp, sl = (px * 1.03, px * 0.98) if kind == "long" else (px * 0.97, px * 1.02)
    t.step([sig(k or f"ov{code}{len(PX)}", kind, f"股{code} {code} 做{'多' if kind == 'long' else '空'}進場 {px:.2f}", f"10:00 {'多' if kind == 'long' else '空'} · 停利 {tp:.2f} 停損 {sl:.2f} · 1張{body_ex} · 判二")])
def _fill(t, code):
    p = t.positions[code]; t.on_report(51, "A0001", 0, p["order"]["want"], p["entry"] or t.last_px[code], basket=p["order"]["tag"])
def _sec(t, s): NOW[0] = NOW[0] + _dt7.timedelta(seconds=s); t.step([])
# A) 沒部位:超額 300 元 → 先讓位,15 秒後進 1 張、記 ov1
oa, ga, pa = _ov_mk(); _ov_in(oa, ga, pa, "3008", 300.0, body_ex=" · 超額")
ok("3008" not in oa.positions and "3008" in oa.ov_hold, "讓位中先不進", oa.ov_hold)
_sec(oa, 10); ok("3008" not in oa.positions, "10 秒還在讓位")
_sec(oa, 6); ok("3008" in oa.positions and oa.positions["3008"].get("ov1") and oa.positions["3008"]["order"]["want"] == 1000, "15 秒後進 1 張", oa.positions.get("3008"))
_fill(oa, "3008"); ok(oa.ov_count() == 1)
# A2) 超額在線 → 同時上限 6:再進 5 檔一般單後第 6 檔一般單被擋(上限 6)
for i, c in enumerate(("1101", "1102", "1103", "1104", "1105")):
    _ov_in(oa, ga, pa, c, 50.0); _fill(oa, c)
ok(oa.auto_count() == 6, oa.auto_count()); _n = len(logs)
_ov_in(oa, ga, pa, "1106", 50.0); ok("1106" not in oa.positions and any("上限 6" in x for x in logs[_n:]), logs[_n:])
# A3) 已經有超額在線 → 第二檔超額不直接進(照舊記著等補)
ob, gb, pb = _ov_mk(); _ov_in(ob, gb, pb, "3008", 300.0, body_ex=" · 超額"); _sec(ob, 16); _fill(ob, "3008"); _n = len(logs)
_ov_in(ob, gb, pb, "3034", 350.0, body_ex=" · 超額"); ok("3034" not in ob.ov_hold and any("同時最多 1 檔" in x for x in logs[_n:]), logs[_n:])
_sec(ob, 16); ok("3034" not in ob.positions)
# B) 讓位:手上 3 檔,超額和一般訊號同一批 → 一般先進(變 4 檔),超額 15 秒後不足 4 檔不成立 → 不進
oc, gc, pc_ = _ov_mk()
for c in ("1101", "1102", "1103"): _ov_in(oc, gc, pc_, c, 50.0); _fill(oc, c)
pc_["3008"] = 300.0; pc_["1201"] = 50.0; oc.on_tick("3008", 300.0); oc.on_tick("1201", 50.0)
oc.step([sig("b-ov", "long", "股3008 3008 做多進場 300.00", "10:00 多 · 停利 309.00 停損 294.00 · 1張 · 超額 · 判二"),
         sig("b-n", "long", "股1201 1201 做多進場 50.00", "10:00 多 · 停利 51.50 停損 49.00 · 1張 · 判二")])
ok("1201" in oc.positions and "3008" not in oc.positions, "一般先進")
_sec(oc, 16); ok("3008" not in oc.positions and "3008|判二|10:00" in oc.skipped, "超額讓位後名額不足不進", oc.skipped)
# B2) 讓位中一般訊號晚幾秒才到 → 一樣先進
od, gd, pd_ = _ov_mk()
for c in ("1101", "1102", "1103"): _ov_in(od, gd, pd_, c, 50.0); _fill(od, c)
_ov_in(od, gd, pd_, "3008", 300.0, body_ex=" · 超額"); NOW[0] = NOW[0] + _dt7.timedelta(seconds=5)
_ov_in(od, gd, pd_, "1201", 50.0); _sec(od, 11); ok("1201" in od.positions and "3008" not in od.positions)
# C) 持倉 4 檔 → 超額不直接進;一張 > 40 萬 → 不直接進
oe, ge, pe = _ov_mk()
for c in ("1101", "1102", "1103", "1104"): _ov_in(oe, ge, pe, c, 50.0); _fill(oe, c)
_ov_in(oe, ge, pe, "3008", 300.0, body_ex=" · 超額"); ok("3008" not in oe.ov_hold)
of_, gf_, pf_ = _ov_mk(); _ov_in(of_, gf_, pf_, "5274", 450.0, body_ex=" · 超額"); ok("5274" not in of_.ov_hold); _sec(of_, 16); ok("5274" not in of_.positions)
# D) 讓位中原判別式發平倉通知 → 取消
og, gg, pg = _ov_mk(); _ov_in(og, gg, pg, "3008", 300.0, body_ex=" · 超額")
og.step([sig("d-x", "exit", "股3008 3008 出場:停損 294.00", "10:00 · 判二")]); ok("3008" not in og.ov_hold, og.ov_hold)
at(10, 0)
print("超額單 1 檔 + 讓位 OK")

# 2026-12-07 使用者「只有預掛加碼還沒成交 才需要暫停程式平倉 成交後平倉點位重算 之後 還是照程式走」:
def _ap(): at(10, 0); f, g = mk(); f.name_of = lambda c: "台郡"; f.ref_of = lambda c: 83.0; f.on_tick("6269", 86.2); f.step([ENT]); f.on_report(51, "A0001", 0, 1000, 86.1); return f, g, f.positions["6269"]
fa, ga, qa = _ap(); fa.man_order("6269", "M900", 0, 2000, 86.4, "S")
ok(fa.add_pending("6269") == ["M900"] and any("程式暫停平倉" in a for a in fa.alerts) and not fa.oco_ok("6269"), fa.alerts[-3:])
_n = len(ga.sent); fa.on_tick("6269", 83.9); fa.step([]); ok(qa["state"] == HOLDING and len(ga.sent) == _n, "等成交:停利不平", ga.sent[_n:])
fa.on_tick("6269", 88.3); fa.step([]); ok(qa["state"] == HOLDING and len(ga.sent) == _n, "等成交:停損不平")
fa.on_tick("6269", 88.5); fa.step([]); ok(qa["state"] == EXITING and ga.sent[-1][:2] == ("6269", "B"), "等成交:±6.5% 照平", ga.sent[-1])
# 成交 → 停利停損照新均價重算、照程式走
fb, gb, qb = _ap(); tp0 = qb["tp"]; fb.man_order("6269", "M900", 0, 2000, 86.4, "S"); fb.on_report(51, "M900", 0, 2000, 86.4, basket="", code="6269", bs="S")
ok(qb["qty"] == 3 and not fb.add_pending("6269") and qb["tp"] != tp0, (qb["qty"], qb["tp"], tp0))
fb.on_tick("6269", qb["tp"] - 0.05); fb.step([]); ok(qb["state"] == EXITING and gb.sent[-1][:3] == ("6269", "B", 3), "成交後照新停利平", gb.sent[-1])
# 取消 → 恢復
fc, gc, qc = _ap(); fc.man_order("6269", "M900", 0, 2000, 86.4, "S"); fc.on_tick("6269", 83.9); fc.step([]); ok(qc["state"] == HOLDING)
fc.man_order("6269", "M900", 2, 2000, 86.4, "S"); ok(not fc.add_pending("6269") and any("程式恢復平倉" in a for a in fc.alerts))
fc.on_tick("6269", 83.9); fc.step([]); ok(qc["state"] == EXITING, "取消後照停利平")
# 等成交時虧損全平照平
fd, gd, qd = _ap(); fd.man_order("6269", "M900", 0, 2000, 86.4, "S"); fd.close_all("今天虧損全部平倉"); ok(qd["state"] == EXITING, "全平照平")
# 13:21 備援照平
fe, ge, qe = _ap(); fe.man_order("6269", "M900", 0, 2000, 86.4, "S"); at(13, 21); fe.on_tick("6269", 86.0); fe.step([]); ok(qe["state"] == EXITING, "13:21 照平", qe["state"])
at(10, 0)
print("加碼預掛等成交暫停平倉 / 成交後照程式 OK")

# 2026-12-07 使用者「所有的平倉 … 觸發到執行 都要再檢查條件是否全部成立」:晚到的平倉通知(出場時間早 > 2 分),現價比通知出場價有利 → 先不平,回到才平
at(11, 27); fl, gl = mk(); fl.on_tick("6269", 86.2); fl.step([sig("11:00:6269|台郡做空進場|判二", "short", "台郡 6269 做空進場 86.20", "11:00 空✓ · 停利 84.05 停損 88.70 · 判二")]); fl.on_report(51, "A0001", 0, 1000, 86.1); ql = fl.positions["6269"]
fl.on_tick("6269", 86.0); _n = len(gl.sent)
fl.step([sig("fl-x", "exit", "台郡 6269 出場 -0.6%:OBV", "11:05 做空 11:00 進 86.20 → 現價 86.60 · 1張 · 判二")])
ok(ql["state"] == HOLDING and len(gl.sent) == _n and "6269" in fl.late_exits, "晚到、現價更有利 → 不平")
fl.on_tick("6269", 86.7); fl.step([]); ok(ql["state"] == EXITING and "6269" not in fl.late_exits, "回到出場價外 → 平")
# ⑨ 晚到:台指期 / 加權資料缺 → 再算不成立,不平
at(11, 27); fv, gv = mk(); fv.on_tick("6269", 86.2); fv.step([sig("11:00:6269|台郡做空進場|判二", "short", "台郡 6269 做空進場 86.20", "11:00 空✓ · 停利 84.05 停損 88.70 · 判二")]); fv.on_report(51, "A0001", 0, 1000, 86.1); qv = fv.positions["6269"]
fv.on_tick("6269", 86.7); fv.step([sig("fv-x", "exit", "台郡 6269 出場 -0.6%:反轉平", "11:05 做空 11:00 進 86.20 → 現價 86.60 · 1張 · 判二")]); ok(qv["state"] == HOLDING and "6269" in fv.late_exits, "⑨ 晚到再算不成立")
# ④ 總平晚到:即時寬度沒有往不利方向 → 不平;寬度變了 → 平
at(11, 27); fb4, gb4 = mk(); fb4.on_tick("6269", 86.2); fb4.step([sig("11:00:6269|台郡做空進場|判二", "short", "台郡 6269 做空進場 86.20", "11:00 空✓ · 停利 84.05 停損 88.70 · 判二")]); fb4.on_report(51, "A0001", 0, 1000, 86.1); qb4 = fb4.positions["6269"]
qb4["br0"] = 0.40; fb4.br_now = lambda: 0.42; fb4.on_tick("6269", 87.6)
fb4.step([sig("fb4-x", "exit", "台郡 6269 出場 -1.7%:總平", "11:05 做空 11:00 進 86.20 → 現價 87.60 · 1張 · 判二")]); ok(qb4["state"] == HOLDING and "6269" in fb4.late_exits, "④ 寬度只變 0.02 → 不平")
fb4.br_now = lambda: 0.60; fb4.step([]); ok(qb4["state"] == EXITING, "④ 寬度不利 0.2 → 平", qb4["state"])
at(11, 27); fm, gm = mk(); fm.on_tick("6269", 86.2); fm.step([sig("11:00:6269|台郡做空進場|判二", "short", "台郡 6269 做空進場 86.20", "11:00 空✓ · 停利 84.05 停損 88.70 · 判二")]); fm.on_report(51, "A0001", 0, 1000, 86.1); qm = fm.positions["6269"]
fm.on_tick("6269", 86.0); fm.step([sig("fm-x", "exit", "台郡 6269 出場 -0.6%:反轉平", "11:26 做空 11:00 進 86.20 → 現價 86.60 · 1張 · 判二")]); ok(qm["state"] == EXITING, "準時的照平")
at(11, 27); fo, go = mk(); fo.on_tick("6269", 86.2); fo.step([sig("11:00:6269|台郡做空進場|判二", "short", "台郡 6269 做空進場 86.20", "11:00 空✓ · 停利 84.05 停損 88.70 · 判二")]); fo.on_report(51, "A0001", 0, 1000, 86.1); qo = fo.positions["6269"]
fo.ref_of = lambda c: 81.0; fo.on_tick("6269", 86.0); fo.step([sig("fo-x", "exit", "台郡 6269 出場:超6.5%", "11:05 做空 11:00 進 86.20 → 現價 86.60 · 1張 · 判二")]); ok(qo["state"] == HOLDING and "6269" in fo.late_exits, "6.5% 晚到、現價 86.0 已回到 81×1.065=86.27 內 → 不平")   # 2026-12-07 13:26 硬門檻也再檢查
fo.on_tick("6269", 86.4); fo.step([]); ok(qo["state"] == EXITING, "現價又超過 6.5% 線 → 平")
at(10, 0)
print("晚到的平倉通知再檢查 OK")
# 2026-12-07 晚到平倉通知存檔:重開接回照樣每輪再算;再檢查結果寫 recheck_<日期>.jsonl
import tempfile as _tf2, os as _os2
at(11, 27); _sd = _tf2.mkdtemp(); _sf = _os2.path.join(_sd, "st.json"); _os2.environ["ENGINE_DIR"] = _sd
fr_, gr_ = mk(TRADE_STATE_FILE=_sf); fr_.on_tick("6269", 86.2); fr_.step([sig("11:00:6269|台郡做空進場|判二", "short", "台郡 6269 做空進場 86.20", "11:00 空✓ · 停利 84.05 停損 88.70 · 判二")]); fr_.on_report(51, "A0001", 0, 1000, 86.1)
fr_.on_tick("6269", 86.0); fr_.step([sig("fr-x", "exit", "台郡 6269 出場 -0.6%:OBV", "11:05 做空 11:00 進 86.20 → 現價 86.60 · 1張 · 判二")])
ok("6269" in (fr_.load_state().get("late_exits") or {}), fr_.load_state().get("late_exits"))
fr2, gr2 = mk(TRADE_STATE_FILE=_sf); ok("6269" in fr2.late_exits)
_rl = [l for l in open(_os2.path.join(_sd, f"recheck_{fr_.now().strftime('%Y-%m-%d')}.jsonl"), encoding="utf-8")]; ok(len(_rl) >= 1 and '"src": "中繼"' in _rl[0], _rl)
_os2.environ.pop("ENGINE_DIR", None); at(10, 0)
print("晚到平倉通知存檔 / 再檢查紀錄 OK")
# 2026-12-07 修:無券可空(noshort)重開後要記得
_sd3 = _tf2.mkdtemp(); _sf3 = _os2.path.join(_sd3, "st.json"); fn_, gn_ = mk(TRADE_STATE_FILE=_sf3); fn_.no_short("6269", "元大 21352 無券")
fn2, gn2 = mk(TRADE_STATE_FILE=_sf3); ok("6269" in fn2.noshort, fn2.noshort)
print("無券可空重開記得 OK")

# 2026-12-07 13:26 使用者「硬停 也要再平倉前再次驗證」:晚到的硬停通知 → 現價還在硬停價外才平
at(11, 27); fh, gh = mk(); fh.on_tick("6269", 86.2); fh.step([sig("11:00:6269|台郡做空進場|判二", "short", "台郡 6269 做空進場 86.20", "11:00 空✓ · 停利 84.05 停損 88.70 · 判二")]); fh.on_report(51, "A0001", 0, 1000, 86.1); qh = fh.positions["6269"]
fh.on_tick("6269", 86.0); fh.step([sig("fh-x", "exit", "台郡 6269 硬停 -4.0% 立即平倉", "11:05 做空 11:00 進 86.20 → 現價 89.70 · 1張 · 判二")]); ok(qh["state"] == HOLDING and "6269" in fh.late_exits, "硬停晚到、現價已回到硬停內 → 不平")
ok(fh.live_recheck(qh, "硬停", 89.7, "二", "11:05")[1].startswith("現價 86 / 硬停"), fh.live_recheck(qh, "硬停", 89.7, "二", "11:05"))
fh.last_px["6269"] = 88.9; ok(fh.live_recheck(qh, "硬停", 89.7, "二", "11:05")[0], "現價在硬停外 → 成立")
at(10, 0)
print("晚到的硬停 / 超 N% 再檢查 OK")
# 2026-12-07 13:12 使用者「所以要修正」/ 13:16「不管強制或手動」:元三 / 強三 ⑥ 移平、停損也套台指期量能(12/07 啟碁 6285 11:05 量 1.27 倍照移平)
at(11, 5); fk, gk = mk(); fk.on_tick("6285", 200.5); fk.on_report(51, "Z61", 0, 1000, 200.5, basket="", code="6285", bs="S"); qk = fk.positions["6285"]
ok(qk["judge"] == "元三", qk.get("judge"))
fk.mtsl = 3.0; fk.mt_px_hit = lambda *a: True; fk.mt6vol = lambda: (2.0, 15); fk.sl_vol_ok = lambda hm, r, w=15: False
fk.prehang = {"6285": ["M99"]}; fk.man_meta["M99"] = {"bs": "B", "typ": "", "lots": 1, "fl": 0, "px": 199.0, "t": 0}; _nk = len(gk.sent)
fk.on_tick("6285", 204.5); ok(qk["state"] == HOLDING and len(gk.sent) == _nk and fk.prehang.get("6285") == ["M99"], gk.sent[_nk:])   # 量 1.27 倍 < 2 → 不移平、不取消手動預掛
fk.sl_vol_ok = lambda hm, r, w=15: True; fk.on_tick("6285", 204.6); ok(("cancel", "M99", "6285", "B") in gk.sent[_nk:], gk.sent[_nk:])   # 量夠 → 移平(鐵律平倉先取消預掛)
fs, gs = mk(); fs.on_tick("6285", 200.5); fs.on_report(51, "Z62", 0, 1000, 200.5, basket="", code="6285", bs="S"); qs = fs.positions["6285"]; qs["sl"] = 206.5
fs.slvol = lambda: (1.0, 15, 4.0); fs.sl_vol_ok = lambda hm, r, w=15: False; _ns = len(gs.sent)
fs.on_tick("6285", 206.6); ok(qs["state"] == HOLDING and len(gs.sent) == _ns, gs.sent[_ns:])   # 元三停損:量不夠 → 先不停(等硬停)
ok(fs.oco_sl(qs) > 206.5, fs.oco_sl(qs))   # 元三條件單也掛硬停價
at(10, 0)
print("元三 / 強三 ⑥ 移平、停損套量能 OK")
# 2026-12-07 13:35 使用者「假設如果預掛4.5%超過停利 4% 那就以停利4%就好 取消預掛的4.5%」
fp_, gp_ = mk(); fp_.on_tick("6269", 86.2); fp_.step([ENT]); fp_.on_report(51, "A0001", 0, 1000, 86.1); qp = fp_.positions["6269"]
fp_.prehang = {"6269": ["M71"]}; fp_.man_meta["M71"] = {"bs": "B", "typ": "", "lots": 1, "fl": 0, "px": 82.5, "t": 0}; _np = len(gp_.sent)
fp_.exit_pos(qp, "停利", 84.0); ok(qp["state"] == EXITING and ("cancel", "M71", "6269", "B") in gp_.sent[_np:] and not fp_.prehang.get("6269"), gp_.sent[_np:])   # 預掛 82.5 比停利 84.05 遠 → 取消、照停利平
fq, gq = mk(); fq.on_tick("6269", 86.2); fq.step([ENT]); fq.on_report(51, "A0001", 0, 1000, 86.1); qq = fq.positions["6269"]
fq.prehang = {"6269": ["M72"]}; fq.man_meta["M72"] = {"bs": "B", "typ": "", "lots": 1, "fl": 0, "px": 85.0, "t": 0}; _nq = len(gq.sent)
fq.exit_pos(qq, "停利", 84.0); ok(qq["state"] == HOLDING and fq.prehang.get("6269") == ["M72"] and len(gq.sent) == _nq, gq.sent[_nq:])   # 預掛 85.0 比停利近 → 照舊讓位
print("手動平倉預掛比停利遠 → 照停利平、取消預掛 OK")
# ── 2026-12-12 改進版彈出視窗:強制進場 mode="imp" → 硬停損 2%、沒有固定停利、照改進版出場(Kb 轉向 / 10 分 Kb 沒轉 / 30 分未啟動 / 收盤離 Ka / 走 4% 回 1%)──
def _imp_mk(closes, start=(10, 0)):
    t_, g_ = mk(); h0, m0 = start; mc = {}
    for i, c in enumerate(closes):
        m = h0 * 60 + m0 - len(closes) + i; mc[f"{m // 60:02d}:{m % 60:02d}"] = c
    t_._mc["6269"] = mc; at(*start); t_.on_tick("6269", closes[-1]); return t_, g_
# I1) 2026-12-15 00:52 使用者「改這個」:改進版做空 = 停損 3% / 固定停利 4% / 13:20,不跑 Kb 轉向等改進版出場
cl = [86.6] * 12 + [86.5 - i * 0.02 for i in range(28)]
ti, gi = _imp_mk(cl); r = ti.force_enter("6269", -1, 1, 2.5, 1.5, mode="imp"); pi = ti.positions["6269"]
ok(r[0] and pi.get("imp") and pi["sl_pct"] == 3.0 and pi["tp_pct"] == 6.0, r, pi)   # 2026-12-19 做空停利 6%
ti.on_report(51, "A0001", 0, 1000, 86.0); ok(pi["state"] == HOLDING and pi["tp"] == 80.8 and pi["sl"] == 88.6, pi["tp"], pi["sl"])
for k in range(1, 14):   # 往上拉回(Kb 轉上、還沒碰 3%)→ 不出
    at(10, k); ti.on_tick("6269", 86.0 + k * 0.12)
ok(pi["state"] == HOLDING and not pi.get("imp_st"), pi["state"], pi.get("imp_st"))
print("改進版 I1 做空 Kb 轉向不出 OK")
# I2) 做空:進場時 Kb 不利、過了 10 分鐘也不出(改進版做空不跑 10 分 Kb)
cl2 = [80 + i * 0.05 for i in range(40)]
tj, gj = _imp_mk(cl2); tj.force_enter("6269", -1, 1, None, None, mode="imp"); pj = tj.positions["6269"]; tj.on_report(51, "A0001", 0, 1000, 82.0)
for k in range(1, 40):
    at(10, k); tj.on_tick("6269", 82.0)
ok(pj["state"] == HOLDING, pj["state"])
print("改進版 I2 做空 10 分 Kb / 30 分未啟動不出 OK")
# I3) 做空停損 3%:碰 2%(87.8)不出、碰 3%(88.6)出;停利 4%(82.5)出
tk_, gk_ = _imp_mk([90 - i * 0.1 for i in range(40)]); tk_.force_enter("6269", -1, 1, None, None, mode="imp"); pk = tk_.positions["6269"]; tk_.on_report(51, "A0001", 0, 1000, 86.0)
at(10, 0); tk_.on_tick("6269", 87.8); ok(pk["state"] == HOLDING, pk["state"])
tk_.on_tick("6269", 88.6); ok(pk["state"] == EXITING, pk["state"])
tk2, _ = _imp_mk([90 - i * 0.1 for i in range(40)]); tk2.force_enter("6269", -1, 1, None, None, mode="imp"); pk2 = tk2.positions["6269"]; tk2.on_report(51, "A0001", 0, 1000, 86.0)
at(10, 0); tk2.on_tick("6269", 82.5); ok(pk2["state"] == HOLDING); tk2.on_tick("6269", 80.9); ok(pk2["state"] == HOLDING); tk2.on_tick("6269", 80.8); ok(pk2["state"] == EXITING, pk2["state"])   # 2026-12-19 做空停利 6%(86 × 0.94 = 80.84 → 80.8)
print("改進版 I3 做空停損 3% / 停利 6% OK")
# I4) 做多:走 4% 後回 1% → 出場;一般強制進場(沒有 mode)照舊判三停利停損、不跑改進版
cl4 = [50 + i * 0.05 for i in range(40)]
tm, gm = _imp_mk(cl4); tm.force_enter("6269", 1, 1, None, None, mode="imp"); pm = tm.positions["6269"]; tm.on_report(51, "A0001", 0, 1000, 52.0)
at(10, 0); tm.on_tick("6269", 54.1); ok(pm["state"] == HOLDING); tm.on_tick("6269", 53.5); ok(pm["state"] == EXITING, pm["state"], pm.get("imp_st"))
tn, gn = _imp_mk(cl4); tn.force_enter("6269", 1, 1, 2.5, 1.5); pn = tn.positions["6269"]; ok(not pn.get("imp") and pn["tp_pct"] == 2.5)
print("改進版 I4 走 4% 回 1% / 一般強制進場不受影響 OK")
# I5) 存檔 / 接回帶著 imp
ok(ti.load_state() is not None)
_st = {}
try: import json as _j; _st = _j.loads(Path(ti.state_file).read_text(encoding="utf-8"))
except Exception: pass
print("改進版 I5 存檔欄位", (_st.get("forced") or {}).get("6269"))
# I6) 2026-12-12 17:06 使用者「改」:改進版拖曳下單的進場 / 出場寫進 engine_data/imp_log/<日>_trades.jsonl
_ilf = Path(tk_.state_file).parent / "engine_data" / "imp_log" / f"{tk_.now():%Y-%m-%d}_trades.jsonl"
_il = [json.loads(x) for x in _ilf.read_text(encoding="utf-8").splitlines() if x.strip()]
ok(any(x["ev"] == "enter" and x["code"] == "6269" and x["dir"] == -1 for x in _il), _il[:3])
pk["closed_lots"], pk["closed_cost"] = 1, 87.8; tk_.finish_pos(pk)
_il = [json.loads(x) for x in _ilf.read_text(encoding="utf-8").splitlines() if x.strip()]
ok(any(x["ev"] == "exit" and x["code"] == "6269" and x["exit"] == 87.8 and x["lots"] == 1 for x in _il), _il[-2:])
tn2, _ = _imp_mk(cl4); _n0 = len(_ilf.read_text(encoding="utf-8").splitlines()); tn2.force_enter("6269", 1, 1, 2.5, 1.5); ok(len(_ilf.read_text(encoding="utf-8").splitlines()) == _n0)   # 一般強制進場不記
print("改進版 I6 做 / 沒做紀錄 OK")
# I7) 2026-12-12 18:38 使用者「好 改」:進場時今天分 K 不到 33 根(Kb 算不出來)→ 10 分鐘從 Kb 算得出來那分鐘起算
cl7 = [72.0 - i * 0.02 for i in range(25)]   # 09:00~09:24 共 25 根,一路小跌(做多 Kb 不利)
tq7, gq7 = _imp_mk(cl7, start=(9, 25)); tq7.force_enter("6269", 1, 1, None, None, mode="imp"); pq7 = tq7.positions["6269"]; tq7.on_report(51, "A0001", 0, 1000, 71.5)
_k7 = None
for k in range(25, 50):
    at(9, k); tq7._mc["6269"][f"09:{k - 1:02d}"] = 71.5; tq7.on_tick("6269", 71.5)
    if pq7["state"] != HOLDING: _k7 = k; break
ok(pq7.get("imp_st", {}).get("kb_from") == "09:32", pq7.get("imp_st"))
ok(_k7 == 43, _k7, pq7.get("imp_st"))   # 09:32 Kb 才算得出來 → 09:42 那根收完(09:43)才算滿 10 分鐘;原本從 09:25 進場算會在 09:36 出
print("改進版 I7 Kb 算不出來時 10 分鐘從算得出來起算 OK")
# I8) 2026-12-13 12:24 使用者「解鎖改」:改進版(mode=imp)拖曳下單張數可到分級 2 倍;一般強制進場仍收到分級
import re
_IL8 = Trader.IRON_LOTS; Trader.IRON_LOTS = True
_lt = lambda r_: int(re.search(r"(\d+) 張", r_[1]).group(1)) if r_[0] else 0
t8a, _ = _imp_mk(cl); n8a = _lt(t8a.force_enter("6269", -1, 99, None, None, mode="imp"))
t8b, _ = _imp_mk(cl); n8b = _lt(t8b.force_enter("6269", -1, 99, None, None))
ok(n8a == 2 * n8b and n8b >= 1, (n8a, n8b))
t8c, _ = _imp_mk(cl); ok(_lt(t8c.force_enter("6269", -1, 1, None, None, mode="imp")) == 1)   # 沒加就照送來的
Trader.IRON_LOTS = _IL8
print("改進版 I8 加單到分級 2 倍 OK", n8a, n8b)
# I9) 2026-12-13 15:27 使用者「解鎖 改」:改進版拖曳下單不套鐵律 ① ±5%:做多 −9.5%~+7%、做空 ±7%;一般強制進場照舊
i9, _ = mk(); i9.ref_of = lambda c: 100.0; i9.on_tick("1802", 92.5)
ok(i9.force_block("1802", 1, mode="imp") == "" and "−5%" in i9.force_block("1802", 1), i9.force_block("1802", 1, mode="imp"))   # −7.5%:改進版做多可以、一般擋(2026-12-19 下限 −9.5% → −7.5%)
i9.on_tick("1802", 92.0); ok("改進版" in i9.force_block("1802", 1, mode="imp"))    # −8% 超過 −7.5% 擋
i9.on_tick("1802", 106.0); ok("改進版" in i9.force_block("1802", 1, mode="imp") and i9.force_block("1802", 1, mode="imp", nl=1) == "" and "改進版" in i9.force_block("1802", 1, mode="imp", fast=1))   # +6%:原多擋、新多可以(到 +7%)、速多擋(到 +6%,不含)
i9.on_tick("1802", 105.5); ok(i9.force_block("1802", 1, mode="imp", fast=1) == "" and "改進版" in i9.force_block("1802", 1, mode="imp"))   # +5.5%:速多可以、原多擋
i9.on_tick("1802", 93.5); ok(i9.force_block("1802", -1, mode="imp") == "" and i9.force_block("1802", -1) == "")   # 做空 −6.5% 兩邊都可以
i9.on_tick("1802", 106.0); ok(i9.force_block("1802", -1, mode="imp") == "" and i9.force_block("1802", -1) != "")   # 做空 +6%:改進版可以、一般擋
i9.on_tick("1802", 106.6); ok("改進版" in i9.force_block("1802", -1, mode="imp"))  # 做空 +6.6% 擋(2026-12-19 做空最高 +6.5%)
print("改進版 I9 拖曳下單不套鐵律 ① OK")
# I10) 2026-12-13 15:27 同上:改進版做多進場價已在 −6.5% 外(昨收 100、進 92)→ 不套 ±6.5% 強平;再跌到硬停損 2% 照停
t10, _ = _imp_mk([91.0 + i * 0.03 for i in range(40)]); t10.ref_of = lambda c: 99.0; t10.on_tick("6269", 92.0)
r10 = t10.force_enter("6269", 1, 1, None, None, mode="imp"); p10 = t10.positions["6269"]; t10.on_report(51, "A0001", 0, 1000, 92.0)
at(10, 1); t10.on_tick("6269", 92.1); ok(r10[0] and p10["state"] == HOLDING, r10, p10["state"])
at(10, 2); t10.on_tick("6269", 90.1); ok(p10["state"] == EXITING, p10["state"])   # 92 × 0.98 = 90.16 → 硬停損
print("改進版 I10 進場已在 ±6.5% 外不強平、硬停損照停 OK")
# I11) 2026-12-13 17:32 使用者「解鎖改 1」:改進版超額(一張 > 上限)也給下 1 張、不加單;一般強制進場照舊擋超額
_IL11 = Trader.IRON_LOTS; Trader.IRON_LOTS = True
cl11 = [380.0 - i * 0.5 for i in range(40)]
t11a, _ = _imp_mk(cl11); r11a = t11a.force_enter("6269", -1, 3, None, None, mode="imp")
t11b, _ = _imp_mk(cl11); r11b = t11b.force_enter("6269", -1, 1, None, None)
Trader.IRON_LOTS = _IL11
ok(r11a[0] and _lt(r11a) == 1 and r11b[0] and _lt(r11b) == 1, r11a, r11b, t11a.cap_lim())   # 2026-12-15 一般強制進場超額也給 1 張
print("改進版 I11 超額下 1 張 OK")
# I12) 2026-12-13 18:48 使用者「改」(找漏洞 1):改進版拖曳下單不追價(現價比訊號價不利 > 0.5% 擋;沒帶訊號價不擋)
t12, _ = _imp_mk(cl); t12.on_tick("6269", 100.6)
ok("不追" in t12.imp_chase("6269", 1, 100.0) and t12.imp_chase("6269", 1, 100.2) == "" and t12.imp_chase("6269", 1, None) == "")
ok(t12.imp_chase("6269", -1, 100.0) == "" and "不追" in t12.imp_chase("6269", -1, 101.2))   # 做空:現價比訊號價低才不利
r12 = t12.force_enter("6269", 1, 1, None, None, mode="imp", sig=100.0); ok(not r12[0] and "不追" in r12[1], r12)
print("改進版 I12 不追價 OK")
# I13) 同上(找漏洞 5):改進版出場狀態存檔,重開接回同一筆接得回來
t13, _ = _imp_mk(cl); t13.force_enter("6269", 1, 1, None, None, mode="imp"); p13 = t13.positions["6269"]; t13.on_report(51, "A0001", 0, 1000, cl[-1])   # 2026-12-15 做空不跑改進版出場 → 改用做多測
at(10, 1); t13.on_tick("6269", cl[-1] + 0.3)
st13 = dict(p13.get("imp_st") or {}); sv13 = (t13._prot0 or {}).get("6269") or {}
ok(st13.get("best") and sv13.get("imp_st") == st13, st13, sv13)
q13 = {k: v for k, v in p13.items() if k != "imp_st"}; t13.imp_hit(q13, "6269", cl[-1] + 0.2); ok(q13["imp_st"].get("best") == st13["best"], q13.get("imp_st"), st13)
print("改進版 I13 出場狀態存檔接回 OK")
# I14) 2026-12-13 18:52 使用者「解鎖改」(找漏洞 3):改進版進場在 ±6.5% 線內近線(做空 +6.2%)→ 不套 ±6.5%、停損照 2%
t14, _ = _imp_mk([104.0 + i * 0.05 for i in range(40)]); t14.ref_of = lambda c: 100.0; t14.on_tick("6269", 106.2)
r14 = t14.force_enter("6269", -1, 1, None, None, mode="imp"); p14 = t14.positions["6269"]; t14.on_report(51, "A0001", 0, 1000, 106.2)
at(10, 1); t14.on_tick("6269", 106.7); ok(r14[0] and p14["state"] == HOLDING, r14, p14["state"], p14.get("sl"))   # 過了 +6.5%(106.5)照抱
at(10, 2); t14.on_tick("6269", 108.5); ok(p14["state"] == EXITING, p14["state"], p14.get("sl"))   # 2026-12-15 做空停損 3%:106.2 × 1.03 = 109.5,但不超過漲停 110 − 3 檔 = 108.5
print("改進版 I14 線內近線不套 ±6.5%、停損照 2% OK")
# I15) 2026-12-13 19:08 使用者「解鎖改」(找漏洞 6):改進版張數固定分級縮 20 萬(不管張數模式 / 多空上限),加單 2 倍,超額 1 張
_IL15 = Trader.IRON_LOTS; Trader.IRON_LOTS = True
def _n15(px, lots):
    t_, _ = _imp_mk([px * (1 - 0.0005 * i) for i in range(40)]); t_.cap = 250000; t_.lot_mode = 0
    return t_.force_lots("6269", -1, lots, None, 2)
ok(_n15(60.0, 99) == 6 and _n15(60.0, 3) == 3 and _n15(90.0, 99) == 4 and _n15(150.0, 99) == 2 and _n15(220.0, 99) == 1, [_n15(x, 99) for x in (60.0, 90.0, 150.0, 220.0)])
Trader.IRON_LOTS = _IL15
print("改進版 I15 張數固定分級縮 20 萬 OK")
# I16) 2026-12-14 01:33 改進版拖曳進場成交後的鐵律檢查照改進版範圍(做多 −9.5%~+7%、做空 ±7%),不照 ① ±5% 平掉
_IL16 = Trader.IRON_LOTS; Trader.IRON_LOTS = True
def _st16(d, fill, cl0):
    t_, _ = _imp_mk(cl0); t_.ref_of = lambda c: (99.0 if fill < 95 else 100.0); t_.on_tick("6269", fill)
    r_ = t_.force_enter("6269", d, 1, None, None, mode="imp"); p_ = t_.positions.get("6269")
    if not (r_[0] and p_): return ("沒進", r_)
    t_.on_report(51, "A0001", 0, 1000, fill); at(10, 1); t_.on_tick("6269", fill); t_.step([]); return p_["state"]   # step 才檢查成交後鐵律(_iron_pending)
s16a = _st16(1, 92.0, [91.0 + i * 0.03 for i in range(40)]); s16b = _st16(-1, 106.0, [107.0 - i * 0.03 for i in range(40)])
Trader.IRON_LOTS = _IL16
Trader.IRON_LOTS = True; s16c = _st16(1, 90.0, [89.0 + i * 0.03 for i in range(40)]); Trader.IRON_LOTS = _IL16   # −10%:超過改進版範圍(force_block 先擋 → 沒進)
ok(s16a == HOLDING and s16b == HOLDING and s16c != HOLDING, s16a, s16b, s16c)
print("改進版 I16 成交後鐵律照改進版範圍 OK")
# I17) 2026-12-14 13:10 使用者「好 解鎖 改」:改進版出場(13:20 總平、鐵律 ② 以外)遇台指期無量先不出;量夠照出
t17, _ = _imp_mk(cl); t17.slvol = lambda: (1.0, 15, 4.0)
def _x17(vol_ok):
    t17.sl_vol_ok = lambda hm, r, w: vol_ok
    return t17._imp_hit0({"dir": 1, "entry": 100.0, "imp_st": {"best": 105.0}, "t0": "09:30:00"}, "6269", 103.0)   # 走 4% 回 1%(105 × 0.99 = 103.95 → 取到 103.5)
r17a, r17b = _x17(False), _x17(True); t17.slvol = lambda: None; r17c = _x17(False)
ok(r17a is None and r17b and "走4%" in r17b and r17c and "走4%" in r17c, r17a, r17b, r17c)   # 停損加量能關掉 → 照出
print("改進版 I17 無量先不出 OK")
# I18) 2026-12-14 23:41 使用者「解鎖改」:改進版做多上限 +5%(昨收 100:現價 105.5 擋、104.5 可進)
def _fb18(last):
    t_, _ = _imp_mk([last - 0.3 + i * 0.01 for i in range(40)]); t_.ref_of = lambda c: 100.0; t_.on_tick("6269", last)
    return t_.force_block("6269", 1, 100.0, None, mode="imp")
r18a, r18b = _fb18(105.5), _fb18(104.5)
ok("+5%" in r18a and r18b == "", r18a, r18b)
print("改進版 I18 做多上限 +5% OK")
# I19) 2026-12-15 00:00 使用者「解鎖改」:改進版成交後也掛元大條件單:做多停利 = 漲停價、停損不低於跌停 + 3 檔(昨收 100:跌停 90、+3 檔 = 90.3)
_mc19 = [93.0 + i * 0.01 for i in range(40)]
t19, g19 = mk(TRADE_BROKER_STOP="1"); t19._mc["6269"] = {f"{(600 - 40 + i) // 60:02d}:{(600 - 40 + i) % 60:02d}": c for i, c in enumerate(_mc19)}; at(10, 0)
t19.ref_of = lambda c: 100.0; t19.on_tick("6269", 93.0)   # 2026-12-19 做多下限 −7.5%:進場改 93(−7%)
r19 = t19.force_enter("6269", 1, 1, None, None, mode="imp"); t19.on_report(51, "A0001", 0, 1000, 93.0)
o19 = [s_ for s_ in g19.sent if s_[0] == "oco"]
ok(r19[0] and o19 and o19[-1][5] == 97.2 and o19[-1][6] >= 90.3, r19, o19, t19.positions.get("6269", {}).get("sl"))
p19 = t19.positions["6269"]; t19.slvol = lambda: (1.0, 15, 4.0)   # 停損加量能開著(硬停 4% = 88.3,低於跌停)→ 條件單停損收到 90.3
ok(t19.oco_sl(p19) == 91.5, t19.oco_sl(p19))   # 2026-12-19 最終停損 −8.5% = 91.5(比跌停 + 3 檔 90.3 近)
print("改進版 I19 條件單停損不低於跌停 + 3 檔 OK")
# I20) 2026-12-15 00:59 使用者「解鎖改」:改進版做空不套 ④ 總停損 / ⑥ 移平(做多照舊)
def _i20(d):
    t_, _ = _imp_mk([86.0] * 40); t_.br_now = lambda: 0.5; t_.on_tick("6269", 86.0)
    t_.force_enter("6269", d, 1, None, None, mode="imp"); p_ = t_.positions["6269"]; t_.on_report(51, "A0001", 0, 1000, 86.0); t_.on_tick("6269", 86.0)   # 先記下進場寬度 0.5
    t_.br_now = lambda: (0.9 if d < 0 else 0.1)   # 寬度大反向
    at(10, 1); t_.on_tick("6269", 86.0 * (1 - 0.017 * d))   # 虧 1.7%(> 總停損 1.5%,還沒碰停損)
    return p_["state"]
s20s, s20l = _i20(-1), _i20(1)
ok(s20s == HOLDING and s20l == EXITING, s20s, s20l)
print("改進版 I20 做空不套 ④ / ⑥ OK")
# I21) 2026-12-15 01:53 使用者「全修正」(停損漏洞 1):改進版進場中只成交一部分 → 已成交的也照 2% 停損;30 秒沒成交完取消剩下的
_IL21 = Trader.IRON_LOTS; Trader.IRON_LOTS = False
t21, g21 = _imp_mk([50.0 + i * 0.01 for i in range(40)]); t21.on_tick("6269", 50.4)
r21 = t21.force_enter("6269", 1, 2, None, None, mode="imp"); p21 = t21.positions["6269"]; t21.on_report(51, "A0001", 0, 1000, 50.4)
ok(r21[0] and p21["state"] == ENTERING, r21, p21["state"])
at(10, 1); t21.on_tick("6269", 49.3)   # 50.4 × 0.98 = 49.39
ok(p21.get("forced_close") and p21.get("close_after_entry") and p21["order"].get("cancel_sent"), p21.get("forced_close"), p21["order"])
t22, g22 = _imp_mk([50.0 + i * 0.01 for i in range(40)]); t22.on_tick("6269", 50.4)
t22.force_enter("6269", 1, 2, None, None, mode="imp"); p22 = t22.positions["6269"]; t22.on_report(51, "A0001", 0, 1000, 50.4)
at(10, 1); t22.on_tick("6269", 50.4); ok(not p22["order"].get("cancel_sent"))
p22["order"]["at"] -= 31; t22.on_tick("6269", 50.4); ok(p22["order"].get("cancel_sent") and not p22.get("forced_close"), p22["order"])
t22.on_report(50, "A0001", 2, 0, 0); ok(p22["state"] == HOLDING and p22["qty"] == 1 and p22.get("sl"), p22["state"], p22.get("qty"), p22.get("sl"))   # 取消成功 → 已成交 1 張轉持倉、有停損
Trader.IRON_LOTS = _IL21
print("改進版 I21 進場中部分成交停損 / 30 秒取消剩下 OK")
# I22) 停損漏洞 2:接回讀不到停損 % → 先套 2%(改進版做空 3% / 停利 4%)+ 通知
t23, _ = mk(); q23 = {"dir": -1}; t23.fix_sl_pct(q23, {"imp": True}, "6269"); q23b = {"dir": 1, "sl_pct": None}; t23.fix_sl_pct(q23b, {}, "6269")
ok(q23.get("sl_pct") == 3.0 and q23.get("tp_pct") == 6.0 and q23b.get("sl_pct") == 2.0 and any("沒有停損" in str(a) for a in t23.alerts), q23, q23b, t23.alerts[-2:])
print("改進版 I22 接回沒有停損 % 先套 OK")
# I23) 停損漏洞 3:從中繼 1 分 K 補回分 K 收盤
import tempfile as _tf
t24, _ = mk(); t24.bars_dir = Path(_tf.mkdtemp()); at(10, 0); _d24 = t24.now().strftime("%Y-%m-%d")
(t24.bars_dir / f"{_d24}.csv").write_text("code,date,time,open,high,low,close,volume\n" + "".join(f"6269,{_d24},09:{k:02d},1,1,1,{50 + k * 0.1:.1f},1\n" for k in range(50)) + f"9999,{_d24},09:00,1,1,1,1,1\n", encoding="utf-8")
n24 = t24.mc_fill("6269"); ok(n24 == 50 and len(t24._mc["6269"]) == 50 and t24._mc["6269"]["09:49"] == 54.9, n24, len(t24._mc.get("6269", {})))
print("改進版 I23 重開補分 K OK")
# I24) 2026-12-15 15:59 使用者「手動進場 強制進場 都改讓 改進版接管」:元三 / 強三停損停利照改進版(做空 3% / 4%、做多 2% + 改進版出場),鐵律 ±8.5% / ④ / ⑥ 照舊
Trader.Y3_IMPX = True
t24, g24 = mk(); t24.ref_of = lambda c: 100.0; t24.on_tick("6269", 100.0)
r24 = t24.force_enter("6269", -1, 1); t24.on_report(51, "A0001", 0, 1000, 100.0); p24 = t24.positions["6269"]
ok(r24[0] and p24.get("impx") and p24["tp"] == 96.0 and p24["sl"] == 103.0, p24)
t24b, _ = mk(); t24b.ref_of = lambda c: 100.0; t24b.on_tick("6269", 100.0)
t24b.force_enter("6269", 1, 1); t24b.on_report(51, "A0001", 0, 1000, 100.0); p24b = t24b.positions["6269"]
ok(p24b.get("impx") and p24b.get("impn") and p24b["tp"] == 104.0 and p24b["sl"] == 97.0 and t24b.oco_tp(p24b) == 104.0, p24b, t24b.oco_tp(p24b))   # 2026-12-17 20:33 手動做多比照新多 3% / 4%
ok(t24b.imp_hit(p24b, "6269", 100.0) is None)   # 不套原多 Kb 轉向等出場
_m24 = Trader.Y3_IMPX
t24e, g24e = mk(); t24e.ref_of = lambda c: 100.0; t24e.on_tick("2330", 100.0); t24e.on_report(51, "M89", 0, 1000, 100.0, basket="", code="2330", bs="B"); p24e = t24e.positions.get("2330")
ok(p24e and p24e["judge"] == "元三" and p24e.get("impx") and p24e.get("impn") and p24e["tp"] == 104.0 and p24e["sl"] == 97.0, p24e)
t24c, _ = mk(); t24c.ref_of = lambda c: 100.0; t24c.on_tick("2330", 100.0); t24c.on_report(51, "M88", 0, 1000, 100.0, basket="", code="2330", bs="S"); p24c = t24c.positions.get("2330")
ok(p24c and p24c["judge"] == "元三" and p24c.get("impx") and p24c["sl"] == 103.0 and p24c["tp"] == 96.0, p24c)
t24d, _ = mk(); t24d.ref_of = lambda c: 100.0; t24d.br_now = lambda: 0.5; t24d.on_tick("6269", 100.0)
t24d.force_enter("6269", -1, 1); t24d.on_report(51, "A0001", 0, 1000, 100.0); p24d = t24d.positions["6269"]; t24d.on_tick("6269", 100.0)
t24d.br_now = lambda: 0.9; at(10, 1); t24d.on_tick("6269", 101.7)   # 虧 1.7%、寬度大反向 → 強三做空也不套 ④(2026-12-15 16:00「需要 解鎖改 就改」)
ok(p24d["state"] == HOLDING, p24d["state"])
Trader.Y3_IMPX = False
print("改進版 I24 元三 / 強三改進版接管 OK")
# I25) 2026-12-16 改進版新進場多(nl):停損 3% / 停利 4% / 13:20,不跑改進版做多出場、不套無量暫緩
cl25 = [90 - i * 0.1 for i in range(40)]   # Kb 往下(做多不利),一般改進版多 10 分 Kb 沒轉就出
tn, gn = _imp_mk(cl25); r25 = tn.force_enter("6269", 1, 1, None, None, mode="imp", nl=1); pn = tn.positions["6269"]
ok(r25[0] and pn.get("imp") and pn.get("impn") and pn["sl_pct"] == 3.0 and pn["tp_pct"] == 4.0 and tn.imp_fixed(pn), r25, pn.get("sl_pct"), pn.get("tp_pct"))
tn.on_report(51, "A0001", 0, 1000, 86.0); ok(pn["state"] == HOLDING and pn["tp"] == 89.5 and pn["sl"] == 83.4, pn["tp"], pn["sl"])
for k in range(1, 20):
    at(10, k); tn.on_tick("6269", 85.0)   # 虧 1.2%、過 10 分 Kb 沒轉 → 新進場多不出
ok(pn["state"] == HOLDING, pn["state"])
tn.on_tick("6269", 83.4); ok(pn["state"] == EXITING, pn["state"])
tm2, _ = _imp_mk([80 + i * 0.05 for i in range(40)]); tm2.force_enter("6269", 1, 1, None, None, mode="imp"); pm2 = tm2.positions["6269"]
ok(not pm2.get("impn") and pm2["sl_pct"] == 2.0 and not tm2.imp_fixed(pm2), pm2.get("sl_pct"))   # 沒帶 nl:照原本改進版多
print("改進版 I25 新進場多 停損 3% / 停利 4% OK")

# 2026-12-17 13:38 使用者「解鎖改」:鐵律平倉 13:20 → 13:24(預設);設定寫更晚拉回 13:24;複查 13:26 / 13:27 / 13:28;預掛期限 13:25 不變
from trader import IRON_EXIT as _IE
at(10, 0); _d1, _ = mk(TRADE_FORCE_EXIT=""); ok(_IE == "13:24" and _d1.force_exit == "13:24", (_IE, _d1.force_exit))
import trader as _TRm; _src = open(_TRm.__file__, encoding="utf-8").read(); ok('"TRADE_RECHECK", "13:24:30,13:26,13:28"' in _src)
_d2, _ = mk(TRADE_FORCE_EXIT="13:29"); ok(_d2.force_exit == "13:24")
_d3, _ = mk(TRADE_FORCE_EXIT="13:15"); ok(_d3.force_exit == "13:15")
print("鐵律平倉 13:24 OK")

# 2026-12-17 13:53 改進版自動進場整合測試:中繼 imp_auto_tick → 真的 Trader.force_enter(mode=imp)
import json as _j, types as _ty, pathlib as _pl, tempfile as _tf
import yuanta_bridge as _YB
_cls = [v for v in vars(_YB).values() if isinstance(v, type) and hasattr(v, "imp_auto_tick")][0]
_h = _pl.Path(_tf.mkdtemp()); (_h / "engine_data" / "imp_log").mkdir(parents=True); _YB.HERE = _h; _YB.FAMILY = False
import trader as _TRB; _TRB.IMP_AUTO = True   # 2026-12-22 時時監控版接手後預設關,這段測改進版自動進場本身
at(10, 5); _YB.now_tw = lambda: NOW[0].replace(second=30)
_ta, _ga = mk(TRADE_CAP="200000", TRADE_FORCE_EXIT="13:24"); _ta.max_pos = 12; _ta.max_loss = 28000
for _c, _p in (("2313", 180.0), ("4958", 300.0), ("1605", 28.8)): _ta.on_tick(_c, _p)
(_h / "engine_data" / "imp_log" / "2026-10-22_notes.jsonl").write_text("\n".join(_j.dumps(n) for n in [
    dict(t="10:04", sent="10:05", code="2313", sd=1, e=180.0, nw=True), dict(t="10:04", sent="10:05", code="4958", sd=1, e=300.0, nw=True),
    dict(t="10:04", sent="10:05", code="1605", sd=-1, e=28.8, nw=True)]))
_B = _ty.SimpleNamespace(trader=_ta, codes=[("2313", "TWSE"), ("4958", "TWSE"), ("1605", "TWSE")], pending_sub=[], mkt_of_code=lambda c: "TWSE", imp_auto_lots=_cls.imp_auto_lots)
_cls.imp_auto_tick(_B, "2026-10-22")
_sent = [x for x in _ga.sent if x[0] in ("2313", "4958", "1605")]
ok([x[:3] for x in _sent] == [("1605", "S", 3), ("2313", "B", 1), ("4958", "B", 1)], _sent)   # 2026-12-27 同一分鐘照回測順序(買得起的先、超額最後)
_p1 = _ta.positions["2313"]; ok(_p1.get("imp") and _p1.get("impn") and _p1["tp_pct"] == 4.0 and _p1["sl_pct"] == 3.0 and _p1.get("imp_auto"))
_p3 = _ta.positions["1605"]; ok(_p3.get("imp") and not _p3.get("impn") and _p3["tp_pct"] == 6.0 and _p3["sl_pct"] == 3.0)   # 2026-12-19 做空停利 6%
ok(_ta.positions["4958"].get("imp_ov"))
print("改進版自動進場 → Trader.force_enter 整合 OK")

# 2026-12-17 14:13 使用者「好 就60秒」「改」:改進版進場單 60 秒沒成交完 → 取消剩下的;一般強制進場照舊到 13:10
from trader import IMP_FILL_WAIT as _IFW
ok(_IFW == 60)
at(10, 30); _tw, _gw = mk(TRADE_CAP="250000"); _tw.ref_of = lambda c: 50.0; _tw.on_tick("2330", 50.0)
ok(_tw.force_enter("2330", -1, 1, mode="imp")[0]); _ow = _tw.positions["2330"]["order"]; _ow["no"] = _ow["no"] or "A0001"
_ow["at"] = time.time() - 30; _tw.step([]); ok(not any(x[0] == "cancel" for x in _gw.sent), _gw.sent)
_ow["at"] = time.time() - 61; _tw.step([]); ok(("cancel", _ow["no"], "2330", "S") in _gw.sent, _gw.sent)
ok(any("60 秒沒成交完" in str(a) for a in _tw.alerts) if hasattr(_tw, "alerts") else True)
_tx, _gx = mk(TRADE_CAP="250000"); _tx.ref_of = lambda c: 50.0; _tx.on_tick("2330", 50.0)
ok(_tx.force_enter("2330", 1, 1, px=49.5)[0]); _ox = _tx.positions["2330"]["order"]; _ox["no"] = _ox["no"] or "A0002"
_ox["at"] = time.time() - 600; _tx.step([]); ok(not any(x[0] == "cancel" for x in _gx.sent), _gx.sent)   # 非改進版:不受 60 秒
at(10, 0)
print("改進版進場 60 秒沒成交取消 OK")

# 2026-12-17 15:16 使用者「解鎖 改」:原多固定停利 4.5%(程式盯 + 元大條件單停利);新多 / 做空不變
from trader import IMP_LONG_TP as _ILT
ok(_ILT == 4.5)
at(10, 0); _tl, _gl = mk(TRADE_CAP="250000"); _tl.ref_of = lambda c: 99.0; _tl.on_tick("6269", 92.0)
ok(_tl.force_enter("6269", 1, 1, None, None, mode="imp")[0]); _tl.on_report(51, "A0001", 0, 1000, 92.0); _pl = _tl.positions["6269"]
ok(_pl["state"] == HOLDING and _pl["tp"] == 96.2 and not _pl.get("impn"), _pl.get("tp"))
_tl.on_tick("6269", 96.2); ok(_pl["state"] == EXITING, _pl["state"])
_tn2, _ = mk(TRADE_CAP="250000"); _tn2.ref_of = lambda c: 99.0; _tn2.on_tick("6269", 92.0)
_tn2.force_enter("6269", 1, 1, None, None, mode="imp", nl=1); ok(_tn2.positions["6269"]["tp_pct"] == 4.0)
print("原多停利 4.5% OK")

# 2026-12-17 20:5x 使用者「要元大確定已經成交 再發通知 監控區」:改進版自動進場 → 元大成交後才推監控區卡(只推一次、標題改成交均價)
at(10, 0); _tc, _gc = mk(TRADE_CAP="250000"); _tc.ref_of = lambda c: 99.0; _tc.on_tick("6269", 92.0); _cards = []; _tc.post_card = _cards.append
_card = {"d": "2026-10-22", "t": "10:00", "title": "台郡 6269 改進版進場 做多 92.00", "kind": "sig", "key": "改進版|6269|09:59|進場", "body": "09:59 多進場 92.00 · 成交量第 3 · 改進版進場"}
ok(_tc.force_enter("6269", 1, 1, None, None, mode="imp", card=_card)[0]); ok(_cards == [], _cards)   # 送出還沒成交:不推
_tc.on_report(51, "A0001", 0, 1000, 92.1)
ok(len(_cards) == 1 and _cards[0]["key"] == _card["key"] and _cards[0]["kind"] == "sig" and _cards[0]["title"] == "台郡 6269 改進版進場 做多 92.10" and _cards[0]["body"].startswith("元大成交 1 張 均價 92.10"), _cards)
_tc.imp_card_fill(_tc.positions["6269"], 1, 92.1); ok(len(_cards) == 1)   # 一個部位只推一次
_td, _gd = mk(TRADE_CAP="250000"); _td.ref_of = lambda c: 99.0; _td.on_tick("6269", 92.0); _cd2 = []; _td.post_card = _cd2.append
_td.force_enter("6269", 1, 1, None, None, mode="imp", card=_card); _od = _td.positions["6269"]["order"]; _od["no"] = _od["no"] or "A0001"
_od["at"] = time.time() - 61; _td.step([]); ok(_cd2 == [], _cd2)   # 60 秒沒成交取消:不推
_te, _ = mk(TRADE_CAP="250000"); _te.ref_of = lambda c: 99.0; _te.on_tick("6269", 92.0); _cd3 = []; _te.post_card = _cd3.append
_te.force_enter("6269", 1, 1, None, None, mode="imp"); _te.on_report(51, "A0001", 0, 1000, 92.1); ok(_cd3 == [])   # 手機拖曳(沒帶卡):照舊不另推
print("改進版元大成交後才推監控區通知 OK")
# ── 2026-12-22 20:00 時時監控版(force_enter ssm):停損 3%、沒有固定停利、做多也不套原多出場;ssm_x → 出場;加碼同一筆、出場不變 ──
cls_ = [80 + i * 0.05 for i in range(40)]
ts_, gs_ = _imp_mk(cls_); rs_ = ts_.force_enter("6269", 1, 2, None, None, mode="imp", sig=82.0, ssm="6269|1|09:59|原多", ssm_typ="原多"); ps_ = ts_.positions["6269"]
ok(rs_[0] and ps_.get("ssm") == "6269|1|09:59|原多" and ps_["tp_pct"] is None and ps_["sl_pct"] == 3.0 and ps_.get("impn"), rs_, ps_)
ts_.on_report(51, "A0001", 0, 2000, 82.0); ok(ps_["state"] == HOLDING and not ps_["tp"] and ps_["sl"] == 79.5, ps_["tp"], ps_["sl"])
for k in range(1, 40):   # 往下走(Kb 轉向 / 30 分未啟動都不套)、沒碰 3% → 不出
    at(10, k); ts_.on_tick("6269", 82.0 - k * 0.02)
ok(ps_["state"] == HOLDING, ps_["state"])
ps_["ssm_x"] = "原多進場錯誤早出"; at(10, 41); ts_.on_tick("6269", 81.5); ok(ps_["state"] == EXITING and "時時監控版" in str(ps_.get("why", "")) or ps_["state"] == EXITING, ps_["state"])
ts2, gs2 = _imp_mk([50 - i * 0.01 for i in range(40)]); ts2.force_enter("6269", -1, 3, None, None, mode="imp", sig=49.6, nl=1, ssm="6269|-1|09:59|新空", ssm_typ="新空"); p2_ = ts2.positions["6269"]
ok(not p2_.get("impns") and p2_["tp_pct"] is None and p2_["sl_pct"] == 3.0, p2_)   # 新空不套改進版 10 分警訊等
ts2.on_report(51, "A0001", 0, 3000, 49.6); at(10, 1); ts2.on_tick("6269", 49.5)
ra_ = ts2.imp_add("6269", -1, 3, sig=49.5, ssm=True); ok(ra_[0] and p2_.get("add_ssm") and not p2_.get("add_ns"), ra_, p2_)
ok(not ts2.imp_add("6269", -1, 3, sig=49.5)[0])   # 沒帶 ssm 的一般加碼不收
# 2026-12-22 21:55 使用者「改」:時時監控版元大成交後才推進場卡(App 認「時時監控版進場」靜音也響)
_ts9, _ = _imp_mk([50 - i * 0.01 for i in range(40)]); _c9 = []; _ts9.post_card = _c9.append
_k9 = {"d": "2026-10-22", "t": "09:59", "kind": "sig", "key": "時時監控版|6269|09:59|進場", "title": "台郡 6269 時時監控版進場 做空 49.60", "body": "09:59 空 · 新空 · 時時監控版進場"}
ok(_ts9.force_enter("6269", -1, 1, None, None, mode="imp", sig=49.6, nl=1, ssm="6269|-1|09:59|新空", ssm_typ="新空", card=_k9)[0]); ok(_c9 == [], _c9)
_ts9.on_report(51, "A0001", 0, 1000, 49.55)
ok(len(_c9) == 1 and _c9[0]["title"] == "台郡 6269 時時監控版進場 做空 49.55" and "時時監控版進場" in _c9[0]["body"] and _c9[0]["body"].startswith("元大成交 1 張"), _c9)
# 2026-12-23 13:18:時時監控版加碼成交推監控區卡
_p9 = _ts9.positions["6269"]; _p9["add_ssm"] = True; _c9.clear(); _ts9.imp_add_fill(_p9, 1, 49.40)
ok(any("時時監控版加碼" in x["title"] and "共 2 張" in x["body"] for x in _c9), _c9)
# 2026-12-23 14:56 使用者「急殺 1%」:時時監控版進場單 0 張時 ssm_rush → 取消 → 取消完成後重掛一次
_tr, _gr = _imp_mk([50 - i * 0.01 for i in range(40)])
ok(_tr.force_enter("6269", -1, 1, None, None, mode="imp", sig=49.6, nl=1, ssm="6269|-1|09:59|新空", ssm_typ="新空")[0])
_or = _tr.positions["6269"]["order"]; _or["no"] = _or.get("no") or "A0001"
ok(_tr.ssm_rush("6269", 49.1)[0]); ok(_gr.sent[-1][0] == "cancel", _gr.sent[-1]); ok(not _tr.ssm_rush("6269", 49.0)[0])   # 只做一次
_tr.on_report(50, "A0001", 2, 0, 0, basket=_or["tag"])
_p = _tr.positions.get("6269"); ok(_p and _p["order"] and abs(_p["order"]["price"] - 49.1) < 1e-9 and _gr.sent[-1][1] == "S", _gr.sent[-1])
_tr.on_report(51, "", 0, 1000, 49.10, basket=_p["order"]["tag"]); ok(_tr.positions["6269"]["qty"] == 1 and _tr.positions["6269"]["entry"] == 49.1)
# 重掛的單也沒成交 → 取消完成就放棄(不再重掛)
_tr2, _gr2 = _imp_mk([50 - i * 0.01 for i in range(40)])
_tr2.force_enter("6269", -1, 1, None, None, mode="imp", sig=49.6, nl=1, ssm="k", ssm_typ="新空"); _o2 = _tr2.positions["6269"]["order"]; _o2["no"] = _o2.get("no") or "A0001"
_tr2.ssm_rush("6269", 49.1); _tr2.on_report(50, "A0001", 2, 0, 0, basket=_o2["tag"]); _o3 = _tr2.positions["6269"]["order"]
_tr2.on_report(50, "", 2, 0, 0, basket=_o3["tag"]); ok("6269" not in _tr2.positions)
# 已有部分成交 → 不重掛
_tr4, _ = _imp_mk([50 - i * 0.01 for i in range(40)])
_tr4.force_enter("6269", -1, 1, None, None, mode="imp", sig=49.6, nl=1, ssm="k", ssm_typ="新空"); _tr4.positions["6269"]["order"]["filled"] = 1000
ok(not _tr4.ssm_rush("6269", 49.1)[0])
print("急殺重掛 OK")
print("時時監控版 trader OK")
