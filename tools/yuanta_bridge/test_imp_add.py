# 2026-12-18 21:35 速單合併加碼(trader.imp_add / imp_add_fill / 加碼單結束 / 60 秒取消)
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_trader.py"), encoding="utf-8").read().split("\n")
exec("\n".join(_src[:50]))
def _imp_mk(closes, start=(10, 0), code="6269"):
    t_, g_ = mk(); h0, m0 = start; mc = {}
    for i, c in enumerate(closes):
        m = h0 * 60 + m0 - len(closes) + i; mc[f"{m // 60:02d}:{m % 60:02d}"] = c
    t_._mc[code] = mc; at(*start); t_.on_tick(code, closes[-1]); return t_, g_
# A1) 速空 1 張 86.0 → 加碼 2 張(新空)→ 成交併進:3 張、均價、停利 4% / 停損 3% 照均價重算、出場從加碼那刻起算
cl = [86.6] * 12 + [86.5 - i * 0.02 for i in range(28)]
t, g = _imp_mk(cl); r = t.force_enter("6269", -1, 1, mode="imp"); p = t.positions["6269"]; p["imp_fast"] = True
t.on_report(51, "A0001", 0, 1000, 86.0); ok(p["state"] == HOLDING and p["qty"] == 1, p)
at(10, 5); t.on_tick("6269", 85.9)
ok(t.imp_add("6269", 1, 2)[0] is False)                       # 方向不對
r = t.imp_add("6269", -1, 2, sig=85.9); ok(r[0], r); tag = p["add_tag"]
ok(g.sent[-1][:3] == ("6269", "S", 2) and g.sent[-1][5] == "0" and g.tags[-1] == tag, g.sent[-1], g.tags[-1])
ok(t.imp_add("6269", -1, 2)[0] is False)                      # 只加一次
t.on_order_reply("A0009", True, "", tag); ok(p.get("add_no") == "A0009", p.get("add_no"))
t.on_report(51, "A0009", 0, 2000, 85.8, basket=tag, code="6269")
ok(p["qty"] == 3 and abs(p["entry"] - (86.0 + 85.8 * 2) / 3) < 1e-6, p["qty"], p["entry"])
ok(p["t0"] == "10:05" and p["imp_st"] == {} and p["tp_pct"] == 4.0 and p["sl_pct"] == 3.0 and p.get("add_done"), p)
ok(abs(p["tp"] - 82.4) < 0.11 and abs(p["sl"] - 88.4) < 0.11, p["tp"], p["sl"])
t.on_report(51, "A0009", 0, 2000, 85.8, basket=tag, code="6269"); ok(p["qty"] == 3, p["qty"])   # 重複回報不再併
print("A1 速空加碼併入 OK")
# A2) 速多 + 新多加碼 → 改新多規則(impn、停損 3% 停利 4%)
cl2 = [50 + i * 0.01 for i in range(40)]
t2, g2 = _imp_mk(cl2, code="2330"); t2.force_enter("2330", 1, 2, mode="imp"); p2 = t2.positions["2330"]; p2["imp_fast"] = True
t2.on_report(51, "A0001", 0, 2000, 50.4); ok(p2["state"] == HOLDING and not p2.get("impn"), p2)
at(10, 3); t2.on_tick("2330", 50.6); r = t2.imp_add("2330", 1, 3, nl=1, sig=50.6); ok(r[0], r)
t2.on_report(51, "A0010", 0, 3000, 50.6, basket=p2["add_tag"], code="2330")
ok(p2["qty"] == 5 and p2.get("impn") and p2["tp_pct"] == 4.0 and p2["sl_pct"] == 3.0, p2)
print("A2 速多加新多 → 新多規則 OK")
# A3) 不是速單不能加;加碼單被拒 / 結束 / 60 秒沒成交取消
t3, g3 = _imp_mk(cl, code="6269"); t3.force_enter("6269", -1, 1, mode="imp"); p3 = t3.positions["6269"]; t3.on_report(51, "A0001", 0, 1000, 86.0)
ok(t3.imp_add("6269", -1, 1)[0] is False)                     # 不是速單
p3["imp_fast"] = True; r = t3.imp_add("6269", -1, 1, sig=86.0); ok(r[0], r); tg = p3["add_tag"]
t3.on_order_reply("", False, "委託失敗 測試", tg); ok(p3.get("add_done") and p3["qty"] == 1, p3)
t4, g4 = _imp_mk(cl, code="6269"); t4.force_enter("6269", -1, 1, mode="imp"); p4 = t4.positions["6269"]; t4.on_report(51, "A0001", 0, 1000, 86.0); p4["imp_fast"] = True
r = t4.imp_add("6269", -1, 1, sig=86.0); t4.on_order_reply("A0020", True, "", p4["add_tag"]); p4["add_at"] -= 61; t4.step([])
ok(p4.get("add_done") and ("cancel", "A0020", "6269", "S") in g4.sent, g4.sent[-3:])
t5, g5 = _imp_mk(cl, code="6269"); t5.force_enter("6269", -1, 1, mode="imp"); p5 = t5.positions["6269"]; t5.on_report(51, "A0001", 0, 1000, 86.0); p5["imp_fast"] = True
t5.imp_add("6269", -1, 1, sig=86.0); t5.on_report(50, "A0030", 2, 0, 0, basket=p5["add_tag"], code="6269"); ok(p5.get("add_done") and p5["qty"] == 1, p5)
print("A3 不是速單不加 / 被拒 / 60 秒取消 / 委託結束 OK")
# A4) 2026-12-19「B 改」:一般單抱著、速單訊號來了加碼 —— 新多 + 速多 → 改速多(= 原多)規則:impn 拿掉、停利 4.5%;空單照做空 3% / 4%
t6, g6 = _imp_mk(cl2, code="2330"); t6.force_enter("2330", 1, 2, mode="imp", nl=1); p6 = t6.positions["2330"]
t6.on_report(51, "A0001", 0, 2000, 50.4); ok(p6.get("impn") and not p6.get("imp_fast"), p6)
at(10, 3); t6.on_tick("2330", 50.6)
ok(t6.imp_add("2330", 1, 3, sig=50.6)[0] is False)              # 不是速單訊號(fast=False)不能加在一般單上
r = t6.imp_add("2330", 1, 3, sig=50.6, fast=True); ok(r[0], r)
t6.on_report(51, "A0011", 0, 3000, 50.6, basket=p6["add_tag"], code="2330")
ok(p6["qty"] == 5 and not p6.get("impn") and p6["tp_pct"] == 4.5 and p6.get("add_fast") and p6["t0"] == "10:03", p6)
ok(t6.imp_add("2330", 1, 1, sig=50.6, fast=True)[0] is False)  # 只加一次
t7, g7 = _imp_mk(cl, code="6269"); t7.force_enter("6269", -1, 1, mode="imp"); p7 = t7.positions["6269"]; t7.on_report(51, "A0001", 0, 1000, 86.0)
p7["imp_fast"] = True; ok(t7.imp_add("6269", -1, 1, sig=86.0, fast=True)[0] is False)   # 速單 + 速單訊號不加
p7["imp_fast"] = False; p7["impx"] = True; ok(t7.imp_add("6269", -1, 1, sig=86.0, fast=True)[0] is False)   # 元三 / 強三 不加
p7["impx"] = False; r = t7.imp_add("6269", -1, 2, sig=86.0, fast=True); ok(r[0], r)
t7.on_report(51, "A0012", 0, 2000, 85.9, basket=p7["add_tag"], code="6269"); ok(p7["qty"] == 3 and p7["tp_pct"] == 4.0 and p7["sl_pct"] == 3.0, p7)
print("A4 一般單加碼速單訊號 OK")
# A5) 2026-12-19 找漏洞:加碼單還沒成交完就平倉 → 先取消加碼單;書號晚到(已在取消狀態)→ 補送取消
t8, g8 = _imp_mk(cl, code="6269"); t8.force_enter("6269", -1, 1, mode="imp"); p8 = t8.positions["6269"]; t8.on_report(51, "A0001", 0, 1000, 86.0); p8["imp_fast"] = True
r = t8.imp_add("6269", -1, 2, sig=86.0); t8.on_order_reply("A0040", True, "", p8["add_tag"])
t8.exit_pos(p8, "停損 測試", 88.7); ok(p8.get("add_done") and ("cancel", "A0040", "6269", "S") in g8.sent, g8.sent[-4:])
t9, g9 = _imp_mk(cl, code="6269"); t9.force_enter("6269", -1, 1, mode="imp"); p9 = t9.positions["6269"]; t9.on_report(51, "A0001", 0, 1000, 86.0); p9["imp_fast"] = True
r = t9.imp_add("6269", -1, 2, sig=86.0); p9.pop("add_no", None); g9.sent.clear(); p9["add_at"] -= 61; t9.step([]); ok(p9.get("add_done") and not any(x[0] == "cancel" for x in g9.sent), g9.sent[-3:])
t9.on_order_reply("A0050", True, "", p9["add_tag"]); ok(("cancel", "A0050", "6269", "S") in g9.sent, g9.sent[-3:])
print("A5 平倉先取消加碼單 / 書號晚到補取消 OK")
# A6) 2026-12-19「改」:時間類出場從訊號那根算(force_enter / imp_add 帶 sig_t);接回沒有時間 → 從現在起算(不會整個不判)
cl3 = [50 + (i % 3) * 0.01 for i in range(40)]
ta, ga = _imp_mk(cl3, code="2330"); ta.force_enter("2330", 1, 2, mode="imp", sig_t="09:58"); pa = ta.positions["2330"]
ta.on_report(51, "A0001", 0, 2000, 50.0); ok(pa.get("imp_t0") == "09:58" and pa["t0"] == "10:00", pa)
at(10, 4); ta.on_tick("2330", 50.0); r = ta.imp_add("2330", 1, 1, sig=50.0, fast=True, sig_t="10:04"); ok(r[0], r)
at(10, 5); ta.on_tick("2330", 50.0); ta.on_report(51, "A0060", 0, 1000, 50.0, basket=pa["add_tag"], code="2330"); ok(pa.get("imp_t0") == "10:04", pa.get("imp_t0"))
pa["imp_t0"] = None; pa["t0"] = ""; at(10, 7); ta.on_tick("2330", 50.01); ta.imp_hit(pa, "2330", 50.01); ok(pa.get("imp_t0") == "10:05", pa.get("imp_t0"))   # 最後一根收完的分 K
print("A6 訊號時間起算 / 接回沒時間補上 OK")
# A7) 2026-12-19 隔壁找漏洞 1 / 2:手動預掛在等 → 不加;超額股 → 不加
tb_, gb_ = _imp_mk(cl, code="6269"); tb_.force_enter("6269", -1, 1, mode="imp"); pb_ = tb_.positions["6269"]; tb_.on_report(51, "A0001", 0, 1000, 86.0); pb_["imp_fast"] = True
tb_.prehang["6269"] = ["A0099"]; r = tb_.imp_add("6269", -1, 1, sig=86.0); ok(not r[0] and "手動預掛" in r[1], r)
tb_.prehang.pop("6269"); pb_["imp_ov"] = True; r = tb_.imp_add("6269", -1, 1, sig=86.0); ok(r[0], r)   # 2026-12-19 02:34「超額可以加碼」
print("A7 手動預掛不加碼 / 超額照加 OK")
# A8) 2026-12-19 09:32 使用者「最終停損 設+-9%」(做空 +9% = 109 比「漲停 − 3 檔」108.5 遠 → 取比較近的 108.5):改進版做多碰到昨收 −9% 一律出(不等硬停 / 無量暫緩);停損價 / 條件單停損也收到 −9% 線
import trader as _TRm
ok(_TRm.final_guard(100.0, 1) == 91.5 and _TRm.final_guard(100.0, -1) == 108.5 and _TRm.final_guard(0, 1) == 0, (_TRm.final_guard(100.0, 1), _TRm.final_guard(100.0, -1)))
tf9, gf9 = _imp_mk([92.5 + i * 0.01 for i in range(40)], code="2330"); tf9.ref_of = lambda c: 100.0; tf9.on_tick("2330", 92.6)
r = tf9.force_enter("2330", 1, 1, mode="imp"); pf9 = tf9.positions["2330"]; tf9.on_report(51, "A0001", 0, 1000, 92.6)
ok(r[0] and pf9["sl"] == 91.5, (r, pf9["sl"]))   # 2% 停損 = 90.75 → 收到 −8.5% 線 91.5
tf9.slvol = lambda: (1.0, 15, 4.0); tf9.sl_vol_ok = lambda *a: False   # 無量:一般停損會暫緩
at(10, 2); tf9.on_tick("2330", 91.0); ok(pf9["state"] == EXITING and "最終停損" in str(pf9.get("exit_why")), (pf9["state"], pf9.get("exit_why")))
print("A8 最終停損 ±8.5% OK")
# A9) 2026-12-19 11:33 使用者「改」:Kb 轉向還要 Ka 在 Kb 不利側(做多 Ka < Kb)才出
def _kb9(tail10):
    cl9 = [110.0] * 5 + [100.0] * 18 + tail10                       # 33 根:Kb 從 110 那段換掉 → fav < 0
    t9_, _ = _imp_mk(cl9, code="2330"); at(10, 0)
    t9_._mc["2330"] = {f"{(600 - 33 + i) // 60:02d}:{(600 - 33 + i) % 60:02d}": c_ for i, c_ in enumerate(cl9)}
    p9_ = {"dir": 1, "entry": 100.0, "imp": True, "imp_t0": "09:50", "imp_st": {"kbok": True, "turned": True, "kb_from": "09:50", "act": True}}
    t9_.slvol = lambda: None
    return t9_._imp_hit0(p9_, "2330", tail10[-1])
r_a = _kb9([108.0] * 5 + [105.0] * 5)   # Ka 106.5 > Kb 102.3:Kb 轉向但 Ka 還在 Kb 上 → 不出
r_b = _kb9([95.0] * 10)                 # Ka 95 < Kb:出
ok(r_a is None and r_b == "改進版:Kb轉向", (r_a, r_b))
print("A9 Kb 轉向要 Ka 在 Kb 不利側 OK")
