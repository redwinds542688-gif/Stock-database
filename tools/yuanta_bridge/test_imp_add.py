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
ok(p["t0"] == "10:05" and p["imp_st"] == {} and p["tp_pct"] == 6.0 and p["sl_pct"] == 3.0 and p.get("add_done"), p)   # 2026-12-19 做空停利 6%
ok(abs(p["tp"] - 80.7) < 0.11 and abs(p["sl"] - 88.4) < 0.11, p["tp"], p["sl"])   # 2026-12-19 做空停利 6%(85.87 × 0.94 = 80.7)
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
t7.on_report(51, "A0012", 0, 2000, 85.9, basket=p7["add_tag"], code="6269"); ok(p7["qty"] == 3 and p7["tp_pct"] == 6.0 and p7["sl_pct"] == 3.0, p7)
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
# A10) 2026-12-19 12:13 使用者「照建議 做空跌停 做多漲停 只要讓1檔就好」:改進版做空停利 6%;停利最遠到 跌停 + 1 檔 / 漲停 − 1 檔
import v1zk_live as _VL
ok(_VL.imp_lim_tp(100.0, -1) == 90.1 and _VL.imp_lim_tp(100.0, 1) == 109.5, (_VL.imp_lim_tp(100.0, -1), _VL.imp_lim_tp(100.0, 1)))
ta10, _ = _imp_mk([94.0 - i * 0.01 for i in range(40)], code="2330"); ta10.ref_of = lambda c: 100.0; ta10.on_tick("2330", 94.0)
r = ta10.force_enter("2330", -1, 1, mode="imp"); pa10 = ta10.positions["2330"]; ta10.on_report(51, "A0001", 0, 1000, 94.0)
ok(r[0] and pa10["tp_pct"] == 6.0 and pa10["tp"] == 90.1, (r, pa10.get("tp_pct"), pa10.get("tp")))   # 94 × 0.94 = 88.36 → 收到跌停 90 + 1 檔 = 90.1
tb10, _ = _imp_mk([105.0 + i * 0.01 for i in range(40)], code="2330"); tb10.ref_of = lambda c: 100.0; tb10.on_tick("2330", 105.5)
r = tb10.force_enter("2330", 1, 1, mode="imp", nl=1); pb10 = tb10.positions.get("2330"); tb10.on_report(51, "A0001", 0, 1000, 105.5)
ok(r[0] and pb10["tp"] == 109.5, (r, pb10 and pb10.get("tp")))   # 新多 4%:105.5 × 1.04 = 109.72 → 收到漲停 110 − 1 檔 = 109.5
tlong = [100.0] * 40 + [101.0, 104.0, 106.0]
xt_, xp_, why_ = _VL.imp_sim([[f"09:{i:02d}" if i < 60 else f"10:{i-60:02d}", c_, c_ + 0.2, c_ - 0.2, c_, 1] for i, c_ in enumerate(tlong)], 39, 1, 100.0, None, 94.0)   # 原多:昨收 94(漲停 103)、停利 4.5% = 104.5 → 收到 103 − 0.5 = 102.5
ok(why_.startswith("停利") and xp_ == 102.5, (xt_, xp_, why_))
print("A10 做空停利 6% / 停利不超過漲跌停讓 1 檔 OK")
import trader as _TRm; _ts0 = _TRm.IMP_TS_S; _TRm.IMP_TS_S = None   # A11 測舊的 4% 保本(縮停損另在 A11b)
# A11) 2026-12-19 12:16 使用者「要保本 改」:改進版做空賺到 4% → 停損移到成本;回到成本就出
t11, g11 = _imp_mk([86.6] * 12 + [86.5 - i * 0.02 for i in range(28)], code="6269"); t11.ref_of = lambda c: 90.0; t11.on_tick("6269", 86.0)
r = t11.force_enter("6269", -1, 1, mode="imp"); p11 = t11.positions["6269"]; t11.on_report(51, "A0001", 0, 1000, 86.0)
at(10, 1); t11.on_tick("6269", 82.6); ok(not p11.get("be_on") and p11["sl"] == 88.6, p11.get("sl"))   # 賺 3.95%:還沒保本
t11.on_tick("6269", 82.5); ok(p11.get("be_on") and p11["sl"] == 86.0 and p11["state"] == HOLDING, (p11.get("sl"), p11["state"]))   # 賺 4.07%:停損移到 86
at(10, 3); t11.on_tick("6269", 85.9); ok(p11["state"] == HOLDING); t11.on_tick("6269", 86.0); ok(p11["state"] == EXITING, p11["state"])   # 回到成本 → 出
xt_, xp_, why_ = _VL.imp_sim([[f"10:{i:02d}", c_, c_ + 0.1, c_ - 0.1, c_, 1] for i, c_ in enumerate([86.0, 85.0, 82.5, 84.0, 86.2, 80.0])], 0, -1, 86.0, None, 90.0)
ok(why_ == "保本" and xp_ == 86.0 and xt_ == "10:04", (xt_, xp_, why_))
print("A11 做空到 4% 保本 OK")
_TRm.IMP_TS_S = _ts0
# A11b) 2026-12-28 12:19 使用者「改 只改主導$」:改進版做空賺到 2.5% → 停損從成本 +3% 縮到成本 +1.5%;回到那裡就出;到 4% 再保本到成本
t11b, _ = _imp_mk([86.6] * 12 + [86.5 - i * 0.02 for i in range(28)], code="6269"); t11b.ref_of = lambda c: 90.0; t11b.on_tick("6269", 86.0)
t11b.force_enter("6269", -1, 1, mode="imp"); p11b = t11b.positions["6269"]; t11b.on_report(51, "A0001", 0, 1000, 86.0)
at(10, 1); t11b.on_tick("6269", 83.9); ok(not p11b.get("ts_on") and p11b["sl"] == 88.6, p11b.get("sl"))   # 賺 2.44%:還沒
t11b.on_tick("6269", 83.8); ok(p11b.get("ts_on") and p11b["sl"] == 87.3 and p11b["state"] == HOLDING, (p11b.get("sl"), p11b["state"]))   # 賺 2.56%:86 × 1.015 = 87.29 → 87.3
t11b.on_tick("6269", 82.5); ok(p11b.get("be_on") and p11b["sl"] == 86.0, p11b.get("sl"))   # 再到 4%:保本到成本(比 87.3 近)
t11c, _ = _imp_mk([86.6] * 12 + [86.5 - i * 0.02 for i in range(28)], code="6269"); t11c.ref_of = lambda c: 90.0; t11c.on_tick("6269", 86.0)
t11c.force_enter("6269", -1, 1, mode="imp"); p11c = t11c.positions["6269"]; t11c.on_report(51, "A0001", 0, 1000, 86.0)
at(10, 1); t11c.on_tick("6269", 83.8); at(10, 3); t11c.on_tick("6269", 87.2); ok(p11c["state"] == HOLDING); t11c.on_tick("6269", 87.3); ok(p11c["state"] == EXITING, p11c["state"])   # 反彈到 87.3 → 出
t11d, _ = _imp_mk([105.0] * 40, code="2330"); t11d.ref_of = lambda c: 100.0; t11d.on_tick("2330", 100.0)
t11d.force_enter("2330", 1, 1, mode="imp"); p11d = t11d.positions["2330"]; t11d.on_report(51, "A0001", 0, 1000, 100.0)
at(10, 1); t11d.on_tick("2330", 103.0); ok(not p11d.get("ts_on"), p11d.get("sl"))   # 做多不套
t11c.save_state(); _js = t11c.load_state(); ok(any(v.get("ts_on") for v in (_js.get("forced") or {}).values()), _js.get("forced"))   # 存檔有 ts_on
print("A11b 做空到 2.5% 停損縮到成本 +1.5% OK")
# A11e) 2026-12-28 13:59 使用者「改」:浮平後同方向的改進版新倉不進;反方向、App 手動強制進場照進
t11e, _ = _imp_mk([86.6] * 40, code="6269"); t11e.ref_of = lambda c: 90.0; t11e.on_tick("6269", 86.0); t11e.zp_blk = {-1}
r = t11e.force_enter("6269", -1, 1, mode="imp"); ok(not r[0] and "浮平" in r[1] and "6269" not in t11e.positions, r)
r = t11e.force_enter("6269", 1, 1, mode="imp"); ok(r[0], r)   # 反方向照進
t11f, _ = _imp_mk([86.6] * 40, code="6269"); t11f.ref_of = lambda c: 90.0; t11f.on_tick("6269", 86.0); t11f.zp_blk = {-1}
r = t11f.force_enter("6269", -1, 1); ok(r[0], r)   # 手動強制進場不擋
print("A11e 浮平後同方向不進 OK")
# A12) 2026-12-20 00:17 使用者「改」:新空 10 分警訊(比大盤強 ≥0.5%、OBV−Oc >−2、Ob 往上)→ 回到進場價就出;速空 / 原空不套
t12, g12 = _imp_mk([86.6] * 12 + [86.5 - i * 0.02 for i in range(28)], code="6269"); t12.ref_of = lambda c: 90.0; t12.on_tick("6269", 86.0)
t12.force_enter("6269", -1, 1, mode="imp", nl=1, sig_t="10:00"); p12 = t12.positions["6269"]; t12.on_report(51, "A0001", 0, 1000, 86.0)
ok(p12.get("impns") and not p12.get("nwr_wf"), p12)
t12b, _ = _imp_mk([86.6] * 40, code="6269"); t12b.force_enter("6269", -1, 1, mode="imp", nl=1, fast=True); ok(not t12b.positions["6269"].get("impns"))   # 速空不標
t12c, _ = _imp_mk([86.6] * 40, code="6269"); t12c.force_enter("6269", -1, 1, mode="imp"); ok(not t12c.positions["6269"].get("impns"))   # 原空不標
at(10, 11); t12.on_tick("6269", 86.5); ok(p12["state"] == HOLDING)   # 沒警訊:回到進場價不出
p12["nwr_chk"] = True; p12["nwr_wf"] = True; p12["nwr_e"] = 86.0
t12.on_tick("6269", 86.3); ok(p12["state"] == HOLDING); t12.on_tick("6269", 86.0); ok(p12["state"] == HOLDING, p12["state"])   # 2026-12-21:有警訊但沒浮贏過 1% → 回到 86.0 不出
t12.on_tick("6269", 85.1); ok(p12["state"] == HOLDING); t12.on_tick("6269", 85.8); ok(p12["state"] == HOLDING); t12.on_tick("6269", 86.0); ok(p12["state"] == EXITING, p12["state"])   # 曾到 85.1(浮贏 1.05%)後漲回 86.0 → 出
_tb = []
for k in range(60):
    _p = 100.5 - 0.015 * k if k <= 35 else (99.98 + 0.08 * (k - 35) if k <= 45 else 100.78 - 0.08 * (k - 45))
    _tb.append([f"09:{k:02d}", round(_p, 2), round(_p + 0.05, 2), round(_p - 0.05, 2), round(_p, 2), 1000 if k <= 35 else 3000])
_ix = ([f"09:{k:02d}" for k in range(60)], {f"09:{k:02d}": 0.0 for k in range(60)})
_w = _VL.imp_ns_warn(_tb, _ix, "09:35"); ok(_w and _w[0] and _w[1] == _tb[35][4], _w)
_ix2 = ([f"09:{k:02d}" for k in range(60)], {f"09:{k:02d}": (0.0 if k <= 35 else 1.0) for k in range(60)}); ok(not _VL.imp_ns_warn(_tb, _ix2, "09:35")[0])   # 大盤一起漲 → 不算比大盤強
_o = _VL.imp_ix; _VL.imp_ix = lambda day: _ix
_g0 = _VL.IMP_NS_WARN_GAIN; _VL.IMP_NS_WARN_GAIN = None; ok(_VL.imp_sim(_tb, 35, -1, _tb[35][4], "2026-12-21", None, ns=True)[2] == "10分警訊回本出"); _VL.IMP_NS_WARN_GAIN = _g0   # 舊版:跌回進場價就出
ok(_VL.imp_sim(_tb, 35, -1, _tb[35][4], "2026-12-21", None, ns=True)[2] != "10分警訊回本出")   # 2026-12-21:沒浮贏過 1% → 不回本出
ok(_VL.imp_sim(_tb, 35, -1, _tb[35][4], "2026-12-21", None, ns=False)[2] != "10分警訊回本出")
_VL.imp_ix = _o
print("A12 新空 10 分警訊回本出 OK")

# A13) 2026-12-20 10:33 使用者「改」:突破開盤路新多 15 分比大盤弱 ≥1% 且 OBV−Oc <−1 → 馬上出;寬度路新多 / 速多 / 原多不套
t13, _ = _imp_mk([59.3] * 40, code="1802"); t13.ref_of = lambda c: 58.0; t13.on_tick("1802", 59.3)
t13.force_enter("1802", 1, 1, mode="imp", nl=1, ob=1, sig_t="09:23"); p13 = t13.positions["1802"]; t13.on_report(51, "A0001", 0, 1000, 59.3)
ok(p13.get("impnlob") and p13.get("impn"), p13)
t13b, _ = _imp_mk([59.3] * 40, code="1802"); t13b.force_enter("1802", 1, 1, mode="imp", nl=1); ok(not t13b.positions["1802"].get("impnlob"))   # 寬度路新多不標
t13c, _ = _imp_mk([59.3] * 40, code="1802"); t13c.force_enter("1802", 1, 1, mode="imp", nl=1, ob=1, fast=True); ok(not t13c.positions["1802"].get("impnlob"))   # 速多不標
t13d, _ = _imp_mk([59.3] * 40, code="1802"); t13d.force_enter("1802", 1, 1, mode="imp", ob=1); ok(not t13d.positions["1802"].get("impnlob"))   # 原多不標
at(9, 40); t13.on_tick("1802", 59.0); ok(p13["state"] == HOLDING)
p13["nlw_chk"] = True; p13["nlw_x"] = True; t13.on_tick("1802", 58.8); ok(p13["state"] == EXITING, p13["state"])
_tb = []
for k in range(60):
    _p = 100.0 + 0.01 * k if k <= 35 else 100.35 - 0.12 * (k - 35)
    _tb.append([f"09:{k:02d}", round(_p, 2), round(_p + 0.05, 2), round(_p - 0.05, 2), round(_p, 2), 1000 if k <= 35 else 3000])
_ixu = ([f"09:{k:02d}" for k in range(60)], {f"09:{k:02d}": (0.0 if k <= 35 else 0.02 * (k - 35)) for k in range(60)})
ok(_VL.imp_nl_obw(_tb, _ixu, "09:35") is True, "應轉弱")
_ixd = ([f"09:{k:02d}" for k in range(60)], {f"09:{k:02d}": (0.0 if k <= 35 else -0.12 * (k - 35)) for k in range(60)})
ok(_VL.imp_nl_obw(_tb, _ixd, "09:35") is False, "大盤一起跌 → 不算比大盤弱")
ok(_VL.imp_nl_obw(_tb[:45], _ixu, "09:35") is None, "第 15 分還沒收")
_o = _VL.imp_ix; _VL.imp_ix = lambda day: _ixu
ok(_VL.imp_sim_fix(_tb, 35, 1, _tb[35][4], None, "2026-12-21", True)[2] == "新多15分轉弱出")
ok(_VL.imp_sim_fix(_tb, 35, 1, _tb[35][4], None, "2026-12-21", False)[2] != "新多15分轉弱出")
_VL.imp_ix = _o
print("A13 突破開盤路新多 15 分轉弱出 OK")

# A14) 2026-12-20 11:50 使用者「改 8分鐘那個」:等破低新空 第 8 分收盤反彈 ≥0.4% → 馬上出;馬上空的新空 / 速空 / 原空不套
t14, _ = _imp_mk([183.0] * 40, code="2313"); t14.ref_of = lambda c: 185.0; t14.on_tick("2313", 183.0)
t14.force_enter("2313", -1, 1, mode="imp", nl=1, dly=1, sig_t="09:22"); p14 = t14.positions["2313"]; t14.on_report(51, "A0001", 0, 1000, 183.0)
ok(p14.get("impnsdl") and p14.get("impns"), p14)
t14b, _ = _imp_mk([183.0] * 40, code="2313"); t14b.force_enter("2313", -1, 1, mode="imp", nl=1); ok(not t14b.positions["2313"].get("impnsdl"))   # 馬上空不標
t14c, _ = _imp_mk([183.0] * 40, code="2313"); t14c.force_enter("2313", -1, 1, mode="imp", nl=1, dly=1, fast=True); ok(not t14c.positions["2313"].get("impnsdl"))   # 速空不標
at(9, 31); t14.on_tick("2313", 184.0); ok(p14["state"] == HOLDING)
p14["nfb_chk"] = True; p14["nfb_x"] = True; t14.on_tick("2313", 184.0); ok(p14["state"] == EXITING, p14["state"])
_tb = [[f"09:{k:02d}", 100, 100.2, 99.8, 100.0 if k <= 20 else (100.5 if k == 28 else 100.1), 1000] for k in range(40)]
ok(_VL.imp_ns_fb(_tb, "09:20") is True)
_tb2 = [list(r) for r in _tb]; _tb2[28][4] = 100.3; ok(_VL.imp_ns_fb(_tb2, "09:20") is False)   # 反彈 0.3% 不出
ok(_VL.imp_ns_fb(_tb[:27], "09:20") is None)   # 第 8 分還沒收
ok(_VL.imp_sim(_tb, 20, -1, 100.0, "2026-12-21", None, dl=True)[2] == "等破低假跌破出")
ok(_VL.imp_sim(_tb, 20, -1, 100.0, "2026-12-21", None, dl=False)[2] != "等破低假跌破出")
print("A14 等破低新空 8 分假跌破出 OK")

# A15) 2026-12-20 12:56 使用者「改」:馬上空新空 第 10 分 5 項全轉不利 → 馬上出;等破低新空 / 速空不套
t15, _ = _imp_mk([137.0] * 40, code="8069"); t15.ref_of = lambda c: 140.0; t15.on_tick("8069", 137.0)
t15.force_enter("8069", -1, 1, mode="imp", nl=1, sig_t="09:47"); p15 = t15.positions["8069"]; t15.on_report(51, "A0001", 0, 1000, 137.0)
ok(p15.get("impns") and not p15.get("impnsdl"), p15)
at(9, 58); t15.on_tick("8069", 138.0); ok(p15["state"] == HOLDING)
p15["nrv_chk"] = True; p15["nrv_x"] = True; t15.on_tick("8069", 138.0); ok(p15["state"] == EXITING, p15["state"])
_pb = [[f"13:{k:02d}", 100, 100, 100, 100.0 - 0.02 * k, 1000] for k in range(40)]
_tb = [[f"09:{k:02d}", 99.2, 99.3, 99.1, 99.2 - 0.02 * k, 1000] for k in range(31)] + [[f"09:{31 + k:02d}", 98.6, 99.5, 98.5, 98.6 + 0.12 * k, 3000] for k in range(15)]
_ixr = ([f"09:{k:02d}" for k in range(46)], {f"09:{k:02d}": (0.0 if k <= 31 else 0.05 * (k - 31)) for k in range(46)})
ok(_VL.imp_ns_rev(_tb, _pb, _ixr, "09:31") is True, "應轉強")
_ixf = ([f"09:{k:02d}" for k in range(46)], {f"09:{k:02d}": 0.0 for k in range(46)})
ok(_VL.imp_ns_rev(_tb, _pb, _ixf, "09:31") is False, "加權沒漲 → 不算")
ok(_VL.imp_ns_rev(_tb[:40], _pb, _ixr, "09:31") is None, "第 10 分還沒收")
_o = _VL.imp_ix; _VL.imp_ix = lambda day: _ixr
_pu0 = _VL.IMP_NS_PU; _VL.IMP_NS_PU = None   # 這題只測 10 分轉強出
ok(_VL.imp_sim(_tb, 31, -1, _tb[31][4], "2026-12-21", None, ns=True, pbr=_pb)[2] == "新空10分轉強出")
_VL.IMP_NS_PU = _pu0
ok(_VL.imp_sim(_tb, 31, -1, _tb[31][4], "2026-12-21", None, ns=True, dl=True, pbr=_pb)[2] != "新空10分轉強出")   # 等破低不套
ok(_VL.imp_sim(_tb, 31, -1, _tb[31][4], "2026-12-21", None, osr=True, pbr=_pb)[2] == "原空10分轉強出")   # 2026-12-21 原空也套
ok(_VL.imp_sim(_tb, 31, -1, _tb[31][4], "2026-12-21", None, pbr=_pb)[2] != "原空10分轉強出")   # 沒標 osr 不套
_VL.imp_ix = _o
print("A15 馬上空新空 10 分轉強出 OK")

# A16) 2026-12-20 13:32 使用者「改」:新多曾漲 ≥0.8% 後回到進場價 → 回本加碼同張數(出場照原單)
t16, g16 = _imp_mk([50.0] * 40, code="2313"); t16.ref_of = lambda c: 49.0; t16.on_tick("2313", 50.0)
t16.force_enter("2313", 1, 2, mode="imp", nl=1, sig_t="10:00"); p16 = t16.positions["2313"]; t16.on_report(51, "A0001", 0, 2000, 50.0)
ok(p16["state"] == HOLDING and p16.get("impn"), p16)
tp0, sl0 = p16["tp"], p16["sl"]
at(10, 3); t16.on_tick("2313", 50.3); ok(not p16.get("pba_go"))            # +0.6% 還不夠
t16.on_tick("2313", 50.45); ok(not p16.get("pba_go"))                       # +0.9%,還沒回本
t16.on_tick("2313", 50.0); ok(p16.get("pba_go"), p16)                        # 回到進場價 → 要加碼
r16 = t16.imp_add("2313", 1, 2, nl=1, sig=50.0, sig_t=p16.get("imp_t0"), pb=True); ok(r16[0], r16)
ok(p16.get("add_pb") and p16["add_tag"])
t16.on_report(51, "A0002", 0, 2000, 50.0, basket=p16["add_tag"], code="2313")
ok(p16["qty"] == 4 and abs(p16["entry"] - 50.0) < 1e-9, p16)
ok(abs(p16["tp"] - tp0) < 1e-9 and abs(p16["sl"] - sl0) < 1e-9, (p16["tp"], tp0, p16["sl"], sl0))   # 出場照原單
t16b, _ = _imp_mk([50.0] * 40, code="2313"); t16b.on_tick("2313", 50.0); t16b.force_enter("2313", 1, 2, mode="imp"); p16b = t16b.positions["2313"]; t16b.on_report(51, "A0001", 0, 2000, 50.0)
ok(t16b.imp_add("2313", 1, 2, pb=True)[0] is False)                          # 原多不做回本加碼
t16b.on_tick("2313", 50.5); t16b.on_tick("2313", 50.0); ok(not p16b.get("pba_go"))
print("A16 新多回本加碼 OK")

# A17) 2026-12-20 15:21 使用者「改」:新空抱著、同檔原空訊號來了 → 加碼(出場照新空,停利 / 停損照新空原進場價)
t17, g17 = _imp_mk([50.0] * 40, code="2313"); t17.ref_of = lambda c: 51.0; t17.on_tick("2313", 50.0)
t17.force_enter("2313", -1, 2, mode="imp", nl=1, sig_t="10:00"); p17 = t17.positions["2313"]; t17.on_report(51, "A0001", 0, 2000, 50.0)
ok(p17["state"] == HOLDING and p17.get("impns"), p17)
tp17, sl17 = p17["tp"], p17["sl"]
at(10, 20); t17.on_tick("2313", 49.5)
ok(t17.imp_add("2313", -1, 2, sig=49.5, sig_t="10:19")[0] is False)          # 沒有 gg:新空(一般單)不給一般訊號加碼
r17 = t17.imp_add("2313", -1, 2, sig=49.5, sig_t="10:19", gg=True); ok(r17[0], r17)
ok(p17.get("add_gg") and p17["add_tag"] and abs(p17["gg_e0"] - 50.0) < 1e-9, p17)
t17.on_report(51, "A0002", 0, 2000, 49.5, basket=p17["add_tag"], code="2313")
ok(p17["qty"] == 4 and abs(p17["entry"] - 49.75) < 1e-9 and p17.get("impns"), p17)   # 新空標記留著(10 分轉強 / 警訊照判)
ok(abs(p17["tp"] - tp17) < 1e-9 and abs(p17["sl"] - sl17) < 1e-9, (p17["tp"], tp17, p17["sl"], sl17))   # 停利 / 停損照新空原進場價
ok(t17.imp_add("2313", -1, 2, sig=49.5, gg=True)[0] is False)                 # 每筆只加一次
t17b, _ = _imp_mk([50.0] * 40, code="2313"); t17b.on_tick("2313", 50.0); t17b.force_enter("2313", -1, 2, mode="imp"); p17b = t17b.positions["2313"]; t17b.on_report(51, "A0001", 0, 2000, 50.0)
ok(t17b.imp_add("2313", -1, 2, gg=True)[0] is False)                          # 原空抱著不做
print("A17 原空加碼新空 OK")

# A18) 2026-12-20 16:15 使用者「改」:寬度路新多第 10 根沒漲過且對昨收 < 3.5% → 回到進場價就出;突破開盤路 / 強勢股不套
_tz = [[f"10:{k:02d}", 50.0, 50.0, 49.6, 49.7, 1000] for k in range(12)] + [[f"10:{12 + k:02d}", 49.8, 50.05, 49.7, 50.0, 1000] for k in range(5)]
_tz[0] = ["10:00", 50.0, 50.0, 50.0, 50.0, 1000]
ok(_VL.imp_nl_zb(_tz, "10:00", 49.0) == (True, 50.0), _VL.imp_nl_zb(_tz, "10:00", 49.0))   # +2.0%、沒漲過 → 判定
ok(_VL.imp_nl_zb(_tz, "10:00", 48.0)[0] is False)                 # +4.2% 強勢股 → 不判
ok(_VL.imp_nl_zb(_tz[:8], "10:00", 49.0) is None)                 # 第 10 根還沒收
ok(_VL.imp_sim_fix(_tz, 0, 1, 50.0, 49.0, "2026-12-21")[1:] == (50.0, "新多沒漲回本出"), _VL.imp_sim_fix(_tz, 0, 1, 50.0, 49.0, "2026-12-21"))
ok(_VL.imp_sim_fix(_tz, 0, 1, 50.0, 49.0, "2026-12-21", ob=True)[2] != "新多沒漲回本出")   # 突破開盤路不套
ok(_VL.imp_sim_fix(_tz, 0, 1, 50.0, 49.0, "2026-12-21", zb=False)[2] != "新多沒漲回本出")
t18, _ = _imp_mk([50.0] * 40, code="2317"); t18.ref_of = lambda c: 49.0; t18.on_tick("2317", 50.0)
t18.force_enter("2317", 1, 2, mode="imp", nl=1, sig_t="10:00"); p18 = t18.positions["2317"]; t18.on_report(51, "A0001", 0, 2000, 50.0)
at(10, 12); p18["nzb_chk"] = True; p18["nzb_wf"] = True; p18["nzb_e"] = 50.0
t18.on_tick("2317", 49.7); ok(p18["state"] == HOLDING)
t18.on_tick("2317", 50.0); ok(p18["state"] == EXITING, p18["state"])
print("A18 寬度路新多 10 分沒漲回本出 OK")

# A19) 2026-12-20 17:40 使用者「改」:突破開盤路新多回本加碼那刻量價背離(OBV−Oc ≥ 3 均量)→ 不加碼、回本出
_pbo = [[f"13:{k:02d}", 50, 50, 50, 50.0, 100] for k in range(40)]
_tbo = [[f"10:{k:02d}", 50, 50, 50, 50.0, 100] for k in range(5)] + [[f"10:{5 + k:02d}", 50, 50.6, 50, 50.0 + 0.1 * (k + 1), 2000] for k in range(5)] + [["10:10", 50.4, 50.4, 50.0, 50.0, 100]]
_ov = _VL.imp_pba_obv(_tbo, _pbo, "10:00", "10:10"); ok(_ov is not None and _ov > 3, _ov)
ok(_VL.imp_pba_obv(_tbo, [], "10:00", "10:10") is None)   # 資料不夠
t19, _ = _imp_mk([50.0] * 40, code="3704"); t19.ref_of = lambda c: 48.0; t19.on_tick("3704", 50.0)
t19.force_enter("3704", 1, 2, mode="imp", nl=1, ob=1, sig_t="10:46"); p19 = t19.positions["3704"]; t19.on_report(51, "A0001", 0, 2000, 50.0)
ok(p19.get("impnlob"), p19)
p19["pbo_x"] = True; t19.on_tick("3704", 50.0); ok(p19["state"] == EXITING, p19["state"])
print("A19 突破開盤路新多 量價背離回本出 OK")

# A20) 2026-12-20 17:58 使用者「改」:等破低新空 第 4 根比大盤強 > 0.4% → 回到進場價就出;馬上空不套
_tq = [["09:36", 50.0, 50.0, 50.0, 50.0, 1000]] + [[f"09:{37 + k:02d}", 50.1, 50.4, 50.1, 50.3, 1000] for k in range(4)] + [["09:41", 50.3, 50.3, 49.9, 50.0, 1000], ["09:42", 50.0, 50.0, 49.8, 49.8, 1000]]
_ixq = ([f"09:{k:02d}" for k in range(36, 43)], {f"09:{k:02d}": 0.0 for k in range(36, 43)})
ok(_VL.imp_ns_drs(_tq, _ixq, "09:36") == (True, 50.0), _VL.imp_ns_drs(_tq, _ixq, "09:36"))
ok(_VL.imp_ns_drs(_tq[:3], _ixq, "09:36") is None)
_ixu = ([f"09:{k:02d}" for k in range(36, 43)], {f"09:{k:02d}": (0.0 if k == 36 else 0.5) for k in range(36, 43)})
ok(_VL.imp_ns_drs(_tq, _ixu, "09:36")[0] is False)   # 大盤也漲 → 不算比大盤強
_tq5 = [list(r) for r in _tq]; _tq5[4][4] = 50.25; ok(_VL.imp_ns_drs(_tq5, _ixq, "09:36")[0] is False, "比大盤強 0.5% < 0.55 → 不註記")   # 2026-12-21 14:40 0.4 → 0.55
_o = _VL._ixc; _VL._ixc = lambda day: _ixq
ok(_VL.imp_sim(_tq, 0, -1, 50.0, "2026-12-21", None, ns=True, dl=True)[1:] == (50.0, "等破低比大盤強回本出"), _VL.imp_sim(_tq, 0, -1, 50.0, "2026-12-21", None, ns=True, dl=True))
ok(_VL.imp_sim(_tq, 0, -1, 50.0, "2026-12-21", None, ns=True, dl=False)[2] != "等破低比大盤強回本出")   # 馬上空不套
_VL._ixc = _o
t20, _ = _imp_mk([50.0] * 40, code="2468"); t20.ref_of = lambda c: 51.0; t20.on_tick("2468", 50.0)
t20.force_enter("2468", -1, 2, mode="imp", nl=1, dly=1, sig_t="09:36"); p20 = t20.positions["2468"]; t20.on_report(51, "A0001", 0, 2000, 50.0)
ok(p20.get("impnsdl"), p20)
at(9, 41); p20["ndz_chk"] = True; p20["ndz_wf"] = True; p20["ndz_e"] = 50.0
t20.on_tick("2468", 50.3); ok(p20["state"] == HOLDING)
t20.on_tick("2468", 50.0); ok(p20["state"] == EXITING, p20["state"])
print("A20 等破低新空 比大盤強回本出 OK")

# A21) 2026-12-20 19:44 使用者「開放」:改進版指定價(現價 + 追價 2 檔)多留 0.5%;現價本身照舊要在範圍內
t21, _ = _imp_mk([128.5] * 40, code="1815"); t21.ref_of = lambda c: 120.5; t21.on_tick("1815", 128.5)   # 新多 +6.6%,指定價 129.5 = +7.47%(12/03 富喬)
r21 = t21.force_enter("1815", 1, 1, mode="imp", nl=1, sig_t="10:14"); ok(r21[0], r21)
t21d, _ = _imp_mk([170.5] * 40, code="3715"); t21d.ref_of = lambda c: 159.5; t21d.on_tick("3715", 170.5)   # +6.9%,指定價 171.5 = +7.52% → 超過 +7.5% 照擋
ok(t21d.force_enter("3715", 1, 1, mode="imp", nl=1, sig_t="09:34")[0] is False)
t21b, _ = _imp_mk([171.0] * 40, code="3715"); t21b.ref_of = lambda c: 159.5; t21b.on_tick("3715", 171.0)   # 現價 +7.2% → 照舊不行
ok(t21b.force_enter("3715", 1, 1, mode="imp", nl=1, sig_t="09:34")[0] is False)
t21c, _ = _imp_mk([56.4] * 40, code="2374"); t21c.ref_of = lambda c: 53.8; t21c.on_tick("2374", 56.4)   # 原多 +4.8%,指定價 56.6 = +5.2%
ok(t21c.force_enter("2374", 1, 1, mode="imp", sig_t="09:34")[0])
print("A21 改進版指定價留追價 0.5% OK")

# A22) 2026-12-20 21:00 使用者「你去處理就好」(回測 vs 實盤逐筆重播 12/02 2002):速空抱著、加的是新空 → 出場照新空(10 分警訊回本出、回到均價就出,不套 10 分轉強出);加的是原空 → 照舊速空
t22, _ = _imp_mk([17.65] * 40, code="2002"); t22.ref_of = lambda c: 17.9; t22.on_tick("2002", 17.65)
t22.force_enter("2002", -1, 3, mode="imp", fast=True, sig_t="09:15"); p22 = t22.positions["2002"]; t22.on_report(51, "A0001", 0, 3000, 17.65)
ok(p22.get("imp_fast") and not p22.get("impns"), p22)
at(9, 25); t22.on_tick("2002", 17.6)
r22 = t22.imp_add("2002", -1, 3, nl=1, sig=17.6, sig_t="09:24"); ok(r22[0], r22)
ok(p22.get("add_ns"), p22)
t22.on_report(51, "A0002", 0, 3000, 17.6, basket=p22["add_tag"], code="2002")
ok(p22["qty"] == 6 and p22.get("impns") and p22.get("nrv_chk") and p22.get("imp_t0") == "09:24", p22)   # 改照新空、轉強出不判、10 分從加碼訊號算
p22["nwr_chk"] = True; p22["nwr_wf"] = True; p22["nwr_e"] = p22["entry"]
at(9, 36); t22.on_tick("2002", 17.65); ok(p22["state"] == HOLDING)
t22.on_tick("2002", 17.6); ok(p22["state"] == HOLDING, p22["state"])   # 2026-12-21:沒浮贏過 1% → 跌回均價不出
t22.on_tick("2002", 17.4); ok(p22["state"] == HOLDING); t22.on_tick("2002", 17.63); ok(p22["state"] == EXITING, p22["state"])   # 曾到 17.4(浮贏 > 1%)後漲回均價 → 出
t22b, _ = _imp_mk([17.65] * 40, code="2002"); t22b.ref_of = lambda c: 17.9; t22b.on_tick("2002", 17.65)
t22b.force_enter("2002", -1, 3, mode="imp", fast=True, sig_t="09:15"); p22b = t22b.positions["2002"]; t22b.on_report(51, "A0001", 0, 3000, 17.65)
at(9, 25); t22b.on_tick("2002", 17.6); ok(t22b.imp_add("2002", -1, 3, sig=17.6, sig_t="09:24")[0])   # 加的是原空(沒帶 nl)
t22b.on_report(51, "A0002", 0, 3000, 17.6, basket=p22b["add_tag"], code="2002")
ok(p22b["qty"] == 6 and not p22b.get("impns"), p22b)
print("A22 速空加碼新空 出場照新空 OK")

# A23) 2026-12-21 12:56 使用者「改」:馬上空新空 進場後第 5 分加權漲 > 0.2 且 第 15 分台指期漲 > 0.3 → 第 15 分出
t23, _ = _imp_mk([47.5] * 40, code="6770"); t23.ref_of = lambda c: 46.0; t23.on_tick("6770", 47.5)
t23.force_enter("6770", -1, 1, mode="imp", nl=1, sig_t="09:29"); p23 = t23.positions["6770"]; t23.on_report(51, "A0001", 0, 1000, 47.5)
ok(p23.get("impns") and not p23.get("impnsdl"), p23)
at(9, 40); t23.on_tick("6770", 47.8); ok(p23["state"] == HOLDING)
p23["nmk_chk"] = True; p23["nmk_x"] = True; t23.on_tick("6770", 47.8); ok(p23["state"] == EXITING, p23["state"])
_sv = (_VL.imp_ix, _VL.imp_txf)
_VL.imp_ix = lambda d: ([f"09:{k:02d}" for k in range(60)], {f"09:{k:02d}": 1.0 + (0.05 * (k - 29) if k > 29 else 0) for k in range(60)})
_VL.imp_txf = lambda d: (20000.0, {f"09:{k:02d}": 20200.0 + (20 * (k - 29) if k > 29 else 0) for k in range(60)})
ok(_VL.imp_ns_mkt("2026-12-21", "09:29") is True, "加權 5 分 +0.25、台指期 15 分 +1.5% → 出")
_VL.imp_txf = lambda d: (20000.0, {f"09:{k:02d}": 20200.0 for k in range(60)})
ok(_VL.imp_ns_mkt("2026-12-21", "09:29") is False, "台指期沒漲 → 不出")
ok(_VL.imp_ns_mkt("2026-12-21", "09:29", upto="09:40") is None, "還沒到第 15 分")
_VL.imp_txf = lambda d: None; ok(_VL.imp_ns_mkt("2026-12-21", "09:29") is None, "沒台指期資料")
_VL.imp_ix, _VL.imp_txf = _sv
print("A23 新空大盤轉強出 OK")

# A24) 2026-12-21 16:30 / 16:45 使用者「改」:開高走低 前 30 根跌 ≥ 1.2% → 這檔當天不再開新的做多倉;開低不套
_pbL = [[f"13:{k:02d}", 100, 100, 100, 100.0, 1000] for k in range(30)]
_tbL = [["09:00", 101.0, 101, 101, 101.0, 1000]] + [[f"09:{k:02d}", 100, 100, 98, 99.0 - 0.05 * k, 1000] for k in range(1, 40)]
ok(_VL.imp_l_p30x(_tbL, _pbL, "09:30") is True)
_tbO = [list(r) for r in _tbL]; _tbO[0][1] = 99.0; ok(_VL.imp_l_p30x(_tbO, _pbL, "09:30") is False)   # 開低 → 不套
_tbF = [list(r) for r in _tbL]
for r in _tbF[1:]: r[4] = 100.9
ok(_VL.imp_l_p30x(_tbF, _pbL, "09:30") is False)   # 只跌 0.1% → 不套
print("A24 開高走低 前 30 根跌不做多 OK")

# A25) 2026-12-21 18:13 使用者「改」:追空 第 20 根轉弱(貼 Kb、Ka 拐頭向上、比大盤強 > 0.65%)→ 之後回到進場價就出
_pbC = [[f"13:{k:02d}", 101, 101, 101, 101.0, 1000] for k in range(30)]
_tbC = [[f"09:{k:02d}", 100.5, 100.6, 100.4, 100.5 - 0.02 * k, 1000] for k in range(30)] + [[f"09:{30 + k:02d}", 100, 101, 99.9, 99.9 + 0.04 * k, 1000] for k in range(25)]
_ixC = ([f"09:{k:02d}" for k in range(55)], {f"09:{k:02d}": 0.0 for k in range(55)})
ok(_VL.IMP_NS_CS is None)   # 2026-12-21 18:36 撤掉,下面用原設定測函式本身
_csv = _VL.IMP_NS_CS; _VL.IMP_NS_CS = (20, 0.25, 0.0, -0.65)
_rC = _VL.imp_ns_cs(_tbC, _pbC, _ixC, "09:30"); ok(_rC[0] is True, _rC)
ok(_VL.imp_ns_cs(_tbC[:45], _pbC, _ixC, "09:30") is None)   # 第 20 根還沒收
_ixU = ([f"09:{k:02d}" for k in range(55)], {f"09:{k:02d}": (0.0 if k <= 30 else 1.0) for k in range(55)})
ok(_VL.imp_ns_cs(_tbC, _pbC, _ixU, "09:30")[0] is False)   # 大盤也漲 → 不算比大盤強
_VL.IMP_NS_CS = _csv
t25, _ = _imp_mk([100.0] * 40, code="3704"); t25.ref_of = lambda c: 101.0; t25.on_tick("3704", 100.0)
t25.force_enter("3704", -1, 1, mode="imp", nl=1, sig_t="09:30"); p25 = t25.positions["3704"]; t25.on_report(51, "A0001", 0, 1000, 100.0)
p25.update(ncs_chk=True, ncs_wf=True, ncs_e=100.0, ncs_up=True); at(9, 55); t25.on_tick("3704", 100.4); ok(p25["state"] == HOLDING)
t25.on_tick("3704", 100.0); ok(p25["state"] == EXITING, p25["state"])
print("A25 追空轉弱回本出 OK")

# A26) 2026-12-21 19:29 使用者「改」:追空 大盤漲 + 個股帶量自己往上推 連 2 根 → 回到進場價就出
_pbP = [[f"13:{k:02d}", 101, 101, 101, 101.0, 1000] for k in range(30)]
_tbP = [[f"09:{k:02d}", 100.5, 100.6, 100.4, 100.5 - 0.02 * k, 1000] for k in range(31)] + [[f"09:{31 + k:02d}", 100, 101.5, 99.9, 99.9 + 0.15 * k, 3000] for k in range(10)]
_ixP = ([f"09:{k:02d}" for k in range(41)], {f"09:{k:02d}": (0.0 if k <= 30 else 0.3) for k in range(41)})
ok(_VL.imp_ns_pu(_tbP, _pbP, _ixP, "09:30", 38) is True, _VL.imp_ns_pu(_tbP, _pbP, _ixP, "09:30", 38))
_ixP0 = ([f"09:{k:02d}" for k in range(41)], {f"09:{k:02d}": 0.0 for k in range(41)})
ok(_VL.imp_ns_pu(_tbP, _pbP, _ixP0, "09:30", 38) is False)   # 加權沒漲 → 不算
_pbN = [[f"13:{k:02d}", 99, 99, 99, 99.0, 1000] for k in range(30)]
_tbN = [list(r) for r in _tbP]
for r in _tbN[:31]: r[4] = 99.0
ok(_VL.imp_ns_pu(_tbN, _pbN, _ixP, "09:30", 38) is None)   # 進場前 30 根沒跌 → 不是追空
t26, _ = _imp_mk([100.0] * 40, code="1802"); t26.ref_of = lambda c: 101.0; t26.on_tick("1802", 100.0)
t26.force_enter("1802", -1, 1, mode="imp", nl=1, sig_t="09:30"); p26 = t26.positions["1802"]; t26.on_report(51, "A0001", 0, 1000, 100.0)
p26.update(npu_wf=True, npu_e=100.0, npu_up=True); at(9, 45); t26.on_tick("1802", 100.8); ok(p26["state"] == HOLDING)
t26.on_tick("1802", 100.0); ok(p26["state"] == EXITING, p26["state"])
print("A26 追空帶量轉強回本出 OK")

# A27) 2026-12-21 20:22 使用者「改」:速多 跌回 Kb 下 + OBV 在 Oc 下 + 台指從進場跌 > 0.1% 連 3 根 → 回到進場價就出
_pbW = [[f"13:{k:02d}", 99, 99, 99, 99.0, 1000] for k in range(30)]
_tbW = [[f"09:{k:02d}", 100, 100.2, 99.8, 100.0 + 0.02 * k, 1000] for k in range(31)] + [[f"09:{31 + k:02d}", 100, 100.1, 98.5, 100.0 - 0.1 * k, 3000] for k in range(15)]
_txW = (20000.0, {f"09:{k:02d}": (20200.0 if k <= 30 else 20200.0 - 10 * (k - 30)) for k in range(46)})
ok(_VL.imp_fast_wk(_tbW, _pbW, _txW, "09:30", 40) is True, "速多轉弱")
_txF = (20000.0, {f"09:{k:02d}": 20200.0 for k in range(46)})
ok(_VL.imp_fast_wk(_tbW, _pbW, _txF, "09:30", 40) is False, "台指沒跌 → 不算")
t27, _ = _imp_mk([100.0] * 40, code="2337"); t27.ref_of = lambda c: 99.0; t27.on_tick("2337", 100.0)
t27.force_enter("2337", 1, 1, mode="imp", sig_t="09:30", fast=True); p27 = t27.positions["2337"]; t27.on_report(51, "A0001", 0, 1000, 100.0)
p27.update(fwk_wf=True, fwk_e=100.0, fwk_up=True); at(9, 45); t27.on_tick("2337", 99.5); ok(p27["state"] == HOLDING)
t27.on_tick("2337", 100.0); ok(p27["state"] == EXITING, p27["state"])
print("A27 速多轉弱回本出 OK")

# A28) 2026-12-21 21:15 使用者「改」:突破開盤路新多 寬度近 15 分暴衝 ≥ 28 點 且 前 10 根漲 ≥ 0.9% → 不做;之後加權近 15 分 > 0.45 才放行
_BRb = {f"09:{k:02d}": (0.30 if k <= 10 else 0.70) for k in range(30)}
_pbB = [[f"13:{k:02d}", 100, 100, 100, 100.0, 1000] for k in range(30)]
_tbB = [[f"09:{k:02d}", 100, 101, 99, 100.0 + 0.15 * k, 1000] for k in range(30)]
ok(_VL.imp_nl_obbr(_BRb, _pbB, _tbB, "09:25") is True)
_tbC2 = [[f"09:{k:02d}", 100, 101, 99, 100.0 + 0.02 * k, 1000] for k in range(30)]
ok(_VL.imp_nl_obbr(_BRb, _pbB, _tbC2, "09:25") is False)   # 個股前 10 根沒急拉 → 照做
_BRf = {f"09:{k:02d}": 0.5 for k in range(30)}
ok(_VL.imp_nl_obbr(_BRf, _pbB, _tbB, "09:25") is False)   # 寬度沒暴衝 → 照做
_ixG = ([f"09:{k:02d}" for k in range(40)], {f"09:{k:02d}": 0.04 * k for k in range(40)})
ok(_VL.imp_nl_obgo(_ixG, "09:36") is True)   # 加權 15 分 +0.6 → 放行
_tbS = [[f"09:{k:02d}", 100, 101, 99, 100.0 + (0.25 * (k - 21) if k > 21 else 0), 1000] for k in range(40)]
ok(_VL.imp_nl_obgo(_ixG, "09:36", _pbB, _tbS) is True)   # 個股 15 分 +3.75% − 加權 0.6 > 2 → 放行
_tbW2 = [[f"09:{k:02d}", 100, 101, 99, 100.0 + 0.05 * k, 1000] for k in range(40)]
ok(_VL.imp_nl_obgo(_ixG, "09:36", _pbB, _tbW2) is False)   # 個股只跟大盤 → 不放行
_ixS = ([f"09:{k:02d}" for k in range(40)], {f"09:{k:02d}": 0.5 for k in range(40)})
ok(_VL.imp_nl_obgo(_ixS, "09:36") is False)   # 大盤停了 → 不放行
print("A28 寬度暴衝追高不做多 OK")

# A29) 2026-12-21 23:15 使用者「改」:馬上空新空 對昨收已跌 > 2% 但近 10 根跌不到 0.6% → 空在低點,不做
_pbS = [[f"13:{k:02d}", 100, 100, 100, 100.0, 1000] for k in range(30)]
_tbS2 = [[f"09:{k:02d}", 97, 97, 96, 97.0, 1000] for k in range(40)]
ok(_VL.imp_ns_low(_tbS2, _pbS, "09:30", 97.0) is True)   # 對昨收 −3%、近 10 根 0% → 擋
ok(_VL.imp_ns_low(_tbS2, _pbS, "09:30", 98.5) is False)   # 對昨收只跌 1.5% → 不擋
_tbS3 = [list(r) for r in _tbS2]
for k, r in enumerate(_tbS3): r[4] = 99.0 - 0.1 * k
ok(_VL.imp_ns_low(_tbS3, _pbS, "09:30", 96.0) is False)   # 近 10 根還在跌 ~1% → 不擋
_sv = _VL.IMP_NS_LOW; _VL.IMP_NS_LOW = None; ok(_VL.imp_ns_low(_tbS2, _pbS, "09:30", 97.0) is False); _VL.IMP_NS_LOW = _sv
print("A29 空在低點不空 OK")

# A30) 2026-12-21 23:40 使用者「改」:等破低新空 大盤漲 > 0.1% 且 跌破沒帶量(OBV − Oc ÷ 均量 > −3.5)→ 假跌破,不做
_pbD = [[f"13:{k:02d}", 100, 100, 100, 100.0, 1000] for k in range(30)]
_tbD = [[f"09:{k:02d}", 99, 99, 99, 99.0, 1000] for k in range(30)]
_ixU = ([f"09:{k:02d}" for k in range(30)], {f"09:{k:02d}": 0.5 for k in range(30)})
_ixDn = ([f"09:{k:02d}" for k in range(30)], {f"09:{k:02d}": -0.5 for k in range(30)})
ok(_VL.imp_ns_dlb(_ixU, _tbD, _pbD, "09:20") is True)   # 大盤 +0.5、量平(OBV−Oc ≈ 0)→ 擋
ok(_VL.imp_ns_dlb(_ixDn, _tbD, _pbD, "09:20") is False)   # 大盤跌 → 不擋
_tbV = [list(r) for r in _tbD]
for k in range(15, 21): _tbV[k][4] = 99.0 - 0.2 * (k - 14); _tbV[k][5] = 5000
ok(_VL.imp_ns_dlb(_ixU, _tbV, _pbD, "09:20") is False)   # 帶量跌破(OBV 遠低於 Oc)→ 不擋
_sv = _VL.IMP_NS_DLB; _VL.IMP_NS_DLB = None; ok(_VL.imp_ns_dlb(_ixU, _tbD, _pbD, "09:20") is False); _VL.IMP_NS_DLB = _sv
print("A30 等破低假跌破不空 OK")

# A31) 2026-12-22 00:01 使用者「改」:原多 前 30 根漲 < 1.3% 且 近 15 分比加權 < 0.62% → 沒力道,不做
_pbW = [[f"13:{k:02d}", 100, 100, 100, 100.0, 1000] for k in range(30)]
_tbW = [[f"09:{k:02d}", 100, 100, 100, 100.0 + 0.02 * k, 1000] for k in range(40)]
_ixW = ([f"09:{k:02d}" for k in range(40)], {f"09:{k:02d}": 0.02 * k for k in range(40)})
ok(_VL.imp_ol_weak(_ixW, _pbW, _tbW, "09:30") is True)   # 前 30 根 +0.6%、跟大盤一樣 → 擋
_tbK = [[f"09:{k:02d}", 100, 100, 100, 100.0 + 0.1 * k, 1000] for k in range(40)]
ok(_VL.imp_ol_weak(_ixW, _pbW, _tbK, "09:30") is False)   # 前 30 根 +3% → 有力道
_tbR = [[f"09:{k:02d}", 100, 100, 100, 100.0 + (0.1 * (k - 15) if k > 15 else 0), 1000] for k in range(40)]
ok(_VL.imp_ol_weak(_ixW, _pbW, _tbR, "09:30") is False)   # 近 15 分漲 1.5% 比加權強 → 不擋
_sv = _VL.IMP_OL_WEAK; _VL.IMP_OL_WEAK = None; ok(_VL.imp_ol_weak(_ixW, _pbW, _tbW, "09:30") is False); _VL.IMP_OL_WEAK = _sv
print("A31 原多沒力道不做 OK")

# A32) 2026-12-22 00:30 使用者「改」:馬上空 Ka 拐頭往上 + OBV 站上 Oc + 加權從進場漲 連 5 根 → 回到進場價就出
_pbU = [[f"13:{k:02d}", 100, 100, 100, 100.0, 1000] for k in range(30)]
_tbU = [[f"09:{k:02d}", 100, 100, 100, 100.0, 1000] for k in range(10)] + [[f"09:{k:02d}", 100, 101, 100, 100.0 + 0.1 * (k - 9), 3000] for k in range(10, 40)]
_ixU2 = ([f"09:{k:02d}" for k in range(40)], {f"09:{k:02d}": 0.05 * k for k in range(40)})
ok(_VL.imp_ns_up2(_tbU, _pbU, _ixU2, "09:05", 30) is True)   # Ka 往上、帶量上漲、加權 +1.25 → 成立
_ixF = ([f"09:{k:02d}" for k in range(40)], {f"09:{k:02d}": 0.0 for k in range(40)})
ok(_VL.imp_ns_up2(_tbU, _pbU, _ixF, "09:05", 30) is False)   # 大盤沒漲 → 不成立
_tbD2 = [[f"09:{k:02d}", 100, 100, 99, 100.0 - 0.05 * k, 1000] for k in range(40)]
ok(_VL.imp_ns_up2(_tbD2, _pbU, _ixU2, "09:05", 30) is False)   # 個股往下 → 不成立
_sv = _VL.IMP_NS_UP2; _VL.IMP_NS_UP2 = None; ok(_VL.imp_ns_up2(_tbU, _pbU, _ixU2, "09:05", 30) is False); _VL.IMP_NS_UP2 = _sv
print("A32 新空逆勢轉強回本出 OK")

# A33) 2026-12-22 07:34 使用者「改」:沒漲回本出 第 10 根 加權從進場漲 > 0 且 Ka 往上 → 不判
_pbZ = [[f"13:{k:02d}", 100, 100, 100, 99.0 + 0.02 * k, 1000] for k in range(30)]
_tbZ = [[f"10:{k:02d}", 100, 100, 99.9, 100.0, 1000] for k in range(20)]
_ixZu = ([f"10:{k:02d}" for k in range(20)], {f"10:{k:02d}": 1.0 + 0.03 * k for k in range(20)})
_ixZd = ([f"10:{k:02d}" for k in range(20)], {f"10:{k:02d}": 1.0 - 0.03 * k for k in range(20)})
ok(_VL.imp_nl_zb(_tbZ, "10:02", 98.0) == (True, 100.0))   # 沒給 pb / 加權 → 照舊判
ok(_VL.imp_nl_zb(_tbZ, "10:02", 98.0, _pbZ, _ixZd) == (True, 100.0))   # 大盤跌 → 照舊判
ok(_VL.imp_nl_zb(_tbZ, "10:02", 98.0, _pbZ, _ixZu) == (False, 100.0))   # 大盤漲 + Ka 往上(昨天 K 往上墊)→ 不判
_sv = _VL.IMP_NL_ZB_GO; _VL.IMP_NL_ZB_GO = None; ok(_VL.imp_nl_zb(_tbZ, "10:02", 98.0, _pbZ, _ixZu) == (True, 100.0)); _VL.IMP_NL_ZB_GO = _sv
print("A33 沒漲回本出 大盤還在推不判 OK")

# A34) 2026-12-22 08:09 使用者「改」:加碼後轉弱(速多加碼原多 / 突破開盤路回本加碼)
_pbW2 = [[f"13:{k:02d}", 100, 100, 100, 100.0, 1000] for k in range(30)]
_tbW2 = [[f"10:{k:02d}", 100, 100, 99, 100.0 - 0.1 * k, 1000] for k in range(30)]
_ixW2 = ([f"10:{k:02d}" for k in range(30)], {f"10:{k:02d}": 0.0 for k in range(30)})
ok(_VL.imp_add_wk(_tbW2, _pbW2, _ixW2, None, "10:05", 99.5, 15, _VL.IMP_FA_WK, 'fa') is True)   # 跌破 Kb、Ka 往下、比加權弱 → 成立
ok(_VL.imp_add_wk(_tbW2, _pbW2, _ixW2, None, "10:05", 99.5, 15, None, 'fa') is False)
_tx2 = (100.0, {f"10:{k:02d}": 100.0 - 0.02 * k for k in range(30)})
ok(_VL.imp_add_wk(_tbW2, _pbW2, _ixW2, _tx2, "10:05", 99.5, 15, _VL.IMP_PBA_WK, 'pba') is True)   # 台指也跌 → 成立
ok(_VL.imp_add_wk(_tbW2, _pbW2, _ixW2, (100.0, {f"10:{k:02d}": 100.0 for k in range(30)}), "10:05", 99.5, 15, _VL.IMP_PBA_WK, 'pba') is False)   # 台指沒跌 → 不成立
print("A34 加碼後轉弱 OK")

# A35) 2026-12-22 10:03 使用者「改」:新空大盤轉強出 還要個股比大盤強才出
_svf = (_VL.imp_ix, _VL.imp_txf)
_VL.imp_ix = lambda d: ([f"09:{k:02d}" for k in range(60)], {f"09:{k:02d}": -0.7 + 0.05 * k for k in range(60)})
_VL.imp_txf = lambda d: (100.0, {f"09:{k:02d}": 99.3 + 0.05 * k for k in range(60)})
_tbS = [[f"09:{k:02d}", 72.4, 72.4, 72.4, 72.4 + (0.001 * (k - 37) if k > 37 else 0), 1000] for k in range(60)]   # 個股幾乎沒漲,大盤漲 0.75
_tbB = [[f"09:{k:02d}", 72.4, 72.4, 72.4, 72.4 * (1 + 0.001 * max(0, k - 37)), 1000] for k in range(60)]   # 個股漲 ~1.5%
ok(_VL.imp_ns_mkt("2026-12-22", "09:37") is True)   # 沒給 K 線 → 只看大盤(舊)
ok(_VL.imp_ns_mkt("2026-12-22", "09:37", tb=_tbS) is False)   # 個股比大盤弱 → 不出
ok(_VL.imp_ns_mkt("2026-12-22", "09:37", tb=_tbB) is True)   # 個股比大盤強 → 出
_VL.imp_ix, _VL.imp_txf = _svf
_tbK = [[f"09:{k:02d}", 72.4, 72.4, 72.4, (72.4 * (1 + 0.001 * max(0, k - 37))) if k <= 50 else 72.4 * 1.013 - 0.05 * (k - 50), 1000] for k in range(60)]   # 漲上去但最後幾根往下拉、Ka 轉下
_VL.imp_ix = lambda d: ([f"09:{k:02d}" for k in range(60)], {f"09:{k:02d}": -0.7 + 0.05 * k for k in range(60)})
_VL.imp_txf = lambda d: (100.0, {f"09:{k:02d}": 99.3 + 0.05 * k for k in range(60)})
ok(_VL.imp_ns_mkt("2026-12-22", "09:37", tb=_tbB) is True)   # 比大盤強 + Ka 往上 → 出
_svk = _VL.IMP_NS_MKT_KA; _VL.IMP_NS_MKT_KA = 0.5; ok(_VL.imp_ns_mkt("2026-12-22", "09:37", tb=_tbB) is False); _VL.IMP_NS_MKT_KA = _svk   # Ka 不夠往上 → 不出
_VL.imp_ix, _VL.imp_txf = _svf
print("A35 新空大盤轉強出 個股比大盤強才出 OK")

# A36) 2026-12-22 14:58 使用者「改」:強勢股不空(比加權強 > 3% 且 站在 VWAP 上)
_pbG = [[f"13:{k:02d}", 58.2, 58.2, 58.2, 58.2, 1000] for k in range(30)]
_tbG = [[f"10:{k:02d}", 61, 61, 61, 59.0 + 0.1 * k, 1000] for k in range(30)]   # 一路漲,最後 61.9(+6.4%)、VWAP 約 60.5
_ixG = ([f"10:{k:02d}" for k in range(30)], {f"10:{k:02d}": -0.88 for k in range(30)})
ok(_VL.imp_ns_strong(_ixG, _tbG, _pbG, "10:29") is True)   # 比加權強 7%+、站在 VWAP 上 → 不空
ok(_VL.imp_ns_strong(_ixG, _tbG, _pbG, "10:01") is False)   # 10:01 才漲 1.5%、比加權強 2.4% → 照空
_tbG2 = [[f"10:{k:02d}", 61, 61, 61, 62.0 - 0.05 * k, 1000] for k in range(30)]   # 漲多但一路往下、跌破 VWAP
ok(_VL.imp_ns_strong(_ixG, _tbG2, _pbG, "10:29") is False)   # 跌破 VWAP → 照空
_svs = _VL.IMP_NS_STRONG; _VL.IMP_NS_STRONG = None; ok(_VL.imp_ns_strong(_ixG, _tbG, _pbG, "10:29") is False); _VL.IMP_NS_STRONG = _svs
print("A36 強勢股不空 OK")

# A37) 2026-12-23 使用者「改」:強勢股高檔小回不空(離今低 > 2.5%、近 15 分沒比大盤弱、比加權今 > 1%)
_tbH = [[f"10:{k:02d}", 0, 0, (58.0 if k == 0 else 58.0 + 0.1 * k - 0.1), 58.0 + 0.1 * k, 1000] for k in range(30)]   # 低 58、一路漲到 60.9
ok(_VL.imp_ns_high(_ixG, _tbH, "10:29", _pbG) is True)    # 離今低 +5%、近 15 分 +2.5%、比加權強 5.5% → 不空
_tbH2 = [[f"10:{k:02d}", 0, 0, 58.0 if k == 0 else 58.5, (58.0 + 0.2 * k) if k <= 14 else 61.0 - 0.1 * (k - 14), 1000] for k in range(30)]
ok(_VL.imp_ns_high(_ixG, _tbH2, "10:29", _pbG) is False)  # 近 15 分跌 2.5%(轉弱)→ 照空
ok(_VL.imp_ns_high(_ixG, _tbH, "10:29", [[0, 0, 0, 0, 61.0]]) is False)   # 比加權今只強 0.7% → 照空
ok(_VL.imp_ns_high(_ixG, _tbH, "10:10", _pbG) is False)   # 不到 15 根 → 不判
_svh = _VL.IMP_NS_HIGH; _VL.IMP_NS_HIGH = None; ok(_VL.imp_ns_high(_ixG, _tbH, "10:29", _pbG) is False); _VL.IMP_NS_HIGH = _svh
print("A37 強勢股高檔小回不空 OK")
# A38 2026-12-24 IMP_GG_RED:原空加碼新空 —— 加碼那根黑 K ≤ −0.45% 且 寬度近 30 分跌 ≥ 10 點 → 不加碼
_BRg = {"09:30": 0.60, "10:00": 0.45, "10:18": 0.42}
_tbg = [("10:18", 154.0, 154.5, 150.0, 152.5, 100000)]          # 黑 K −0.97%
ok(_VL.imp_gg_red(_tbg, _BRg, "10:18") is True)                  # 寬度 30 分 60 → 42(−18)
ok(_VL.imp_gg_red([("10:18", 154.0, 154.5, 153.5, 153.5, 1)], _BRg, "10:18") is False)   # 黑 K 只 −0.32%
ok(_VL.imp_gg_red(_tbg, {"09:48": 0.47, "10:18": 0.42}, "10:18") is False)               # 寬度只跌 5
ok(_VL.imp_gg_red([("10:18", 150.0, 152.5, 150.0, 152.0, 1)], _BRg, "10:18") is False)   # 紅 K
_svg = _VL.IMP_GG_RED; _VL.IMP_GG_RED = None; ok(_VL.imp_gg_red(_tbg, _BRg, "10:18") is False); _VL.IMP_GG_RED = _svg
print("A38 原空加碼新空 長黑 + 寬度已崩 不加碼 OK")
# A39 2026-12-24 IMP_NL_OBBR_RS:寬度暴衝 + 前 10 根急拉 還要 個股近 15 分比加權多漲 ≥ 0.5% 才擋
_svW, _svR = _VL.IMP_NL_OBBR, _VL.IMP_NL_OBBR_RS; _VL.IMP_NL_OBBR = (28.0, 0.9, 0.45, 2.0); _VL.IMP_NL_OBBR_RS = 0.5
_BR9 = {f"09:{k:02d}": (0.30 if k <= 10 else 0.70) for k in range(30)}
_pb9 = [[f"13:{k:02d}", 100, 100, 100, 100.0, 1000] for k in range(30)]
_tb9 = [[f"09:{k:02d}", 100, 101, 99, 100.0 + 0.15 * k, 1000] for k in range(30)]
_ixR = ([f"09:{k:02d}" for k in range(30)], {f"09:{k:02d}": 0.0 for k in range(30)})          # 加權 15 分不動
ok(_VL.imp_nl_obbr(_BR9, _pb9, _tb9, "09:25", _ixR) is True)                                     # 個股 15 分 +2.2% − 0 ≥ 0.5 → 擋
_ixU = ([f"09:{k:02d}" for k in range(30)], {f"09:{k:02d}": 0.2 * k for k in range(30)})        # 加權 15 分 +3.0
ok(_VL.imp_nl_obbr(_BR9, _pb9, _tb9, "09:25", _ixU) is False)                                    # 個股沒比加權衝(中磊型)→ 放行
_VL.IMP_NL_OBBR_RS = None; ok(_VL.imp_nl_obbr(_BR9, _pb9, _tb9, "09:25", _ixU) is True)
_VL.IMP_NL_OBBR, _VL.IMP_NL_OBBR_RS = _svW, _svR
print("A39 寬度暴衝追高 加 比加權15 OK")
# 2026-12-26 IMP_NS_MKT_EARLY:新空大盤轉強出 第 10~15 分提早
import inspect as _ins2
assert 'IMP_NS_MKT_EARLY <= mn(T[q]) - mn(T[i]) < IMP_NS_MKT[2]' in _ins2.getsource(_VL.imp_sim)
assert "tq=None" in _ins2.signature(_VL.imp_ns_mkt).__str__()
print("新空大盤轉強出 第 10~15 分提早 OK")
