"""2026-12-13 15:01 改進版做多大盤條件 imp_long_ok:A(加權 60 分漲 > 0.2% 且強過加權 ≥ 1%)/ B(大跌日止跌)/ 缺資料擋"""
import v1zk_live as Z


def ix(vals):
    ts = [f"{9 + k // 60:02d}:{k % 60:02d}" for k in range(len(vals))]; return ts, dict(zip(ts, vals))


pb = [("13:30", 100, 100, 100, 100.0, 1)]
# A:加權 09:00 0% → 10:00 +0.5%,個股 +2% → 強過 1.5%
I = ix([0.5 * k / 60 for k in range(61)])
assert Z.imp_long_ok(I, pb, "10:00", 102.0)[0]
assert not Z.imp_long_ok(I, pb, "10:00", 101.0)[0]           # 強過只有 0.5%
assert not Z.imp_long_ok(None, pb, "10:00", 102.0)[0]        # 加權缺 → 擋
# B:加權一路跌到 −5.5% 再彈到 −4.7%(近 15 分轉漲、離今低 0.8),個股近 30 分 +2%
vals = [-0.1375 * k for k in range(41)] + [-5.5 + 0.04 * k for k in range(1, 21)]
I = ix(vals); t = I[0][-1]
tb = [(x, 90, 90, 90, 90.0, 1) for x in I[0][:-1]] + [(t, 91.8, 91.8, 91.8, 91.8, 1)]
ok, why = Z.imp_long_ok(I, pb, t, 91.8, tb); assert ok and why.startswith("B"), why
assert not Z.imp_long_ok(I, pb, t, 91.8)[0]                   # 沒給 tb → 不算 B
I2 = ix([v + 4 for v in vals])                                # 加權只有 −1%:不是大跌日
assert not Z.imp_long_ok(I2, pb, t, 91.8, tb)[0]
print("改進版做多大盤條件 imp_long_ok OK")

# 2026-12-13 15:07 做多兩級:爆量 ≥ 5 倍 → A;大跌止跌 → A;其他 B
pb2 = [(f"12:{k:02d}", 50, 50, 50, 50.0, 100) for k in range(40)]
tb2 = [(f"09:{k:02d}", 50, 50, 50, 50.0, 100) for k in range(10)] + [("09:10", 50, 51, 50, 51.0, 600)]
g = Z.imp_grade(pb2, tb2, "09:10", 1); assert g[0] == "A" and g[1] and g[3] == 6.0, g
g = Z.imp_grade(pb2, tb2, "09:09", 1); assert g[0] == "B" and not g[1], g
g = Z.imp_grade(pb2, tb2, "09:09", 1, True); assert g[0] == "A" and g[2], g
print("改進版做多等級 imp_grade OK")

# 2026-12-13 18:48 找漏洞 2:加權最後一筆離訊號 > 3 分鐘 = 加權斷,不做多;7:大跌止跌獨立判
I = ix([0.5 * k / 60 for k in range(61)])
ok_, why_ = Z.imp_long_ok(I, pb, "10:05", 102.0); assert not ok_ and "加權斷" in why_, why_
assert Z.imp_long_ok(I, pb, "10:03", 102.0)[0]
I3 = ix(vals); assert Z.imp_dn(I3, pb, t, 91.8, tb) and not Z.imp_dn(I3, pb, t, 91.8, None)
print("改進版 加權斷 / 大跌止跌獨立判 OK")

# 2026-12-13 19:15 贏單邊際:做空收盤離 Ka(往下)%
pb4 = [(f"13:{k:02d}", 100, 100, 100, 100.0, 1) for k in range(10)]
tb4 = [("09:00", 100, 100, 99, 99.0, 1)]
assert abs(Z.imp_ska(pb4, tb4, "09:00", 99.0) - 0.9009) < 0.01            # Ka 99.9、收 99 → 離 0.9%
assert Z.imp_ska(pb4, [("09:00", 100, 101, 100, 101.0, 1)], "09:00", 101.0) < 0   # 收在 Ka 上方 → 負的(做空擋)
assert Z.IMP_LONG_END == "11:17" and Z.IMP_SKA == 1.7
print("改進版 贏單邊際 OK")
# 2026-12-14 16:53 做空量加速度:近 5 根平均量 ≥ 前 10 根平均量 × 1.3 才算真跌
tb5 = [(f"09:{k:02d}", 100, 100, 100, 100.0, 100) for k in range(20)]
assert Z.imp_sacc_ok(tb5, "09:19") is False                         # 量平 → 1.0 倍 → 擋
tb6 = tb5[:15] + [(f"09:{k:02d}", 100, 100, 100, 100.0, 140) for k in range(15, 20)]
assert Z.imp_sacc_ok(tb6, "09:19") and Z.imp_sacc_ok(tb5, "09:10")   # 1.4 倍 → 過;不到 15 根 → 放行
assert Z.IMP_SACC == 1.3
print("改進版 做空量加速度 OK")
# 2026-12-14 17:54 做多離今低 ≥ 4% 不追
tb7 = [("09:00", 100, 100, 96, 98.0, 1), ("09:01", 98, 101, 98, 100.0, 1)]
assert abs(Z.imp_fromlo(tb7, "09:01", 100.0) - 4.1667) < 0.01 and Z.imp_fromlo(tb7, "09:00", 98.0) < 4 and Z.IMP_LFL == 4.0
print("改進版 做多離今低 OK")
# 2026-12-14 22:04 做多 Ka 走平不進 / 做空加權 60 根漲 ≥ 0.55% 不空
pb8 = [("13:%02d" % k, 100, 100, 100, 100.0, 1) for k in range(15)]
tb8 = [("09:00", 100, 100, 100, 100.0, 1), ("09:01", 100, 101, 100, 101.0, 1)]
assert abs(Z.imp_ka_slope(pb8, tb8, "09:00")) < 1e-9 and Z.imp_ka_slope(pb8, tb8, "09:01") > 0.04 and Z.imp_ka_slope([], tb8, "09:00") == 99.0
I8 = ix([0.01 * k for k in range(61)])
assert abs(Z.imp_ix_ch(I8, "10:00") - 0.6) < 1e-9 and Z.imp_ix_ch(None, "10:00") == -99.0 and (Z.IMP_LKA, Z.IMP_SI60) == (0.04, 0.55)
print("改進版 Ka 走平 / 大盤 60 分漲 OK")
# 2026-12-14 22:33 做空近 30 根已跌 ≥ 2.1% 不追
tb9 = [("09:%02d" % k, 100, 100, 100, 100.0 - 0.1 * k, 1) for k in range(31)]
assert abs(Z.imp_mv([], tb9, "09:30", 30) + 3.0) < 1e-9 and Z.imp_mv([], tb9, "09:10", 30) == 0.0 and Z.IMP_S30 == 2.1
print("改進版 做空不追 OK")
# 2026-12-14 22:43 做空只在 Ka 往下拉開才空(×2)
tbA = [("09:%02d" % k, 100, 100, 100, 100.0, 1) for k in range(40)]
tbB = tbA[:35] + [("09:%02d" % k, 100, 100, 100, 100.0 - 0.5 * (k - 34), 1) for k in range(35, 40)]
assert abs(Z.imp_kakb_wide([], tbA, "09:39")) < 1e-9 and Z.imp_kakb_wide([], tbB, "09:39") > 0.2 and Z.imp_kakb_wide([], tbA, "09:20") == 99.0
assert (Z.IMP_SKW, Z.IMP_SMUL) == (0.2, 2)
print("改進版 做空 Ka 拉開 OK")
# 2026-12-15 00:00 近 5 分成交金額 / 停損離漲跌停檔數
tbC = [("09:%02d" % k, 100, 100, 100, 100.0, 20000) for k in range(10)]
assert Z.imp_amt5(tbC, "09:09") == 10_000_000 and Z.imp_amt5(tbC, "09:02") == 6_000_000
pbC = [("13:30", 100, 100, 100, 100.0, 1)]
assert Z.imp_lim_gap(pbC, 92.0, 1) == 2 and Z.imp_lim_gap(pbC, 93.0, 1) >= 3 and Z.imp_lim_gap(pbC, 108.0, -1) < 3 and Z.imp_lim_gap(pbC, 105.0, -1) >= 3 and Z.imp_lim_gap([], 92.0, 1) == 99
assert (Z.IMP_AMT5, Z.IMP_LGAP) == (10_000_000, 3)
print("改進版 成交金額 / 離漲跌停 OK")
# 2026-12-15 01:24 做空 OBV 近 15 根往下力道
tbD = [("09:%02d" % k, 100, 100, 100, 100.0 - 0.1 * k, 10) for k in range(40)]
tbE = [("09:%02d" % k, 100, 100, 100, 100.0 + 0.1 * (k % 2), 10) for k in range(40)]
assert abs(Z.imp_obv15([], tbD, "09:39") - 15.0) < 1e-9 and Z.imp_obv15([], tbE, "09:39") < 1 and Z.imp_obv15([], tbD, "09:20") == 99.0 and Z.IMP_SOBV == 1.0
print("改進版 做空 OBV 力道 OK")
# 2026-12-15 01:45 做多:短線彈、整段沒比大盤強不進
assert (Z.IMP_LPOP, Z.IMP_LRS60) == (0.5, 0.5)
tbF = [("09:%02d" % k if k < 60 else "10:%02d" % (k - 60), 100, 100, 100, 100.0 + (0.06 * (k - 59) if k >= 60 else 0), 1) for k in range(71)]
assert abs(Z.imp_mv([], tbF, "10:10", 10) - 0.6) < 0.01 and Z.imp_mv([], tbF, "10:10", 60) < 0.7
print("改進版 做多短線彈 OK")

# 2026-12-15 20:23 做多量能轉弱(Oa < Ob、Oa < Oc、Oc 往下)不進
up = [("09:%02d" % k, 100, 100, 100, 100.0 + 0.1 * k, 1000) for k in range(40)]                                   # 一路漲:OBV 往上 → 不擋
assert Z.IMP_LOCK == 5 and not Z.imp_obvdn([], up, "09:39")
dn = [("09:%02d" % k if k < 60 else "10:%02d" % (k - 60), 100, 100, 100, 100.0 - 0.1 * k, 1000) for k in range(45)]  # 一路跌:Oa < Ob < Oc、Oc 往下 → 擋
assert Z.imp_obvdn([], dn, "09:44") and not Z.imp_obvdn([], dn[:20], "09:19")                                        # 資料不夠 → 不擋
print("改進版 做多量能轉弱 OK")

# 2026-12-15 20:39 做空不利組合(imp_sunf)
flat = [("09:%02d" % k if k < 60 else "10:%02d" % (k - 60), 100, 100.2, 99.8, 100.0, 1000) for k in range(50)]
assert Z.imp_sunf([], flat[:20], "09:19") == ""                                                    # 資料不夠 → 不擋
up = [("09:%02d" % k, 100 + 0.1 * k, 100.1 + 0.1 * k, 99.9 + 0.1 * k, 100.05 + 0.1 * k, 1000) for k in range(50)]   # 一路漲:Ka 轉上、碰 Kb → A
assert Z.imp_sunf([], up, "09:49") == "Ka轉上+碰Kb"
dn = [("09:%02d" % k, 100 - 0.1 * k, 100.05 - 0.1 * k, 99.9 - 0.1 * k, 99.95 - 0.1 * k, 1000) for k in range(50)]   # 一路跌:做空順勢 → 不擋
assert Z.imp_sunf([], dn, "09:49") == ""
print("改進版 做空不利組合 OK")

# 2026-12-16 寬度切換 / 新進場多出場
TBb = {"A": [("09:00", 0, 0, 0, 11.0, 1), ("09:01", 0, 0, 0, 9.0, 1)], "B": [("09:00", 0, 0, 0, 11.0, 1), ("09:01", 0, 0, 0, 12.0, 1)]}
bb = Z.imp_brd(TBb, {"A": 10.0, "B": 10.0}); assert bb == {"09:00": 1.0, "09:01": 0.5}, bb
assert (Z.IMP_BRL, Z.IMP_BRHI, Z.IMP_BRP) == (0.85, 0.93, 4.0)
tbx = [("09:%02d" % k, 100, 100.5, 99.5, 100, 1) for k in range(10)] + [("09:10", 100, 104.5, 100, 104, 1)]
assert Z.imp_sim_fix(tbx, 0, 1, 100.0)[2] == "停利4%" and Z.imp_sim_fix(tbx, 0, -1, 100.0)[2] == "停損3%"
print("改進版 寬度 / 新進場多出場 OK")

# 2026-12-16 14:01 開高沒再往上(IMP_EQTH 0.6):09:00 等權 > 0 且 09:15 − 09:00 < 0.6 → 不套寬度切換
_tb = lambda a, b: {"A": [("09:00", 0, 0, 0, a, 1), ("09:15", 0, 0, 0, b, 1)]}
assert Z.IMP_EQTH == 0.6
assert Z.imp_eqoff(_tb(103.84, 103.38), {"A": 100.0})          # 12/10 型:開高後回落
assert Z.imp_eqoff(_tb(102.92, 103.43), {"A": 100.0})          # 11/13 型:只再漲 0.51
assert not Z.imp_eqoff(_tb(103.74, 104.69), {"A": 100.0})      # 11/30 型:再漲 0.95
assert not Z.imp_eqoff(_tb(98.95, 95.74), {"A": 100.0})        # 開低:不管
print("開高沒再往上 imp_eqoff OK")

# 2026-12-16 14:26 V 翻轉(IMP_VUP 2.5):加權離今低 ≥ 2.5 → 不做新進場空
_I = ix([-1.2, -3.47, -2.0, -0.97])
assert Z.IMP_VUP == 2.5
assert not Z.imp_vup(_I, "09:02") and Z.imp_vup(_I, "09:03") and not Z.imp_vup(None, "09:03")
print("V 翻轉 imp_vup OK")

# 2026-12-16 16:08 突破開盤(IMP_OPN_TOL 0.05 / IMP_OPN_DIP 0.3)
assert (Z.IMP_OPN_TOL, Z.IMP_OPN_DIP) == (0.05, 0.3)
_I = ix([-1.2, -3.47, -1.3, -1.1])
assert not Z.imp_opbrk(_I, "09:02") and Z.imp_opbrk(_I, "09:03") and not Z.imp_opbrk(None, "09:03")
assert not Z.imp_opbrk(ix([0.0, -0.2, 0.3]), "09:02")         # 沒跌到開盤下 0.3:不算
print("突破開盤 imp_opbrk OK")

# 2026-12-16 20:50 台指期強過加權(IMP_TXD 0.3 / IMP_TXBNL 0.03)
assert (Z.IMP_TXD, Z.IMP_TXBNL) == (0.3, 0.03)
_I = ix([-1.0, -1.2, -1.1]); _tx = (100.0, {"09:00": 99.2, "09:01": 99.1, "09:02": 99.3})
_BR = {"09:05": 0.20, "09:06": 0.30}
assert Z.imp_txstrong(_tx, _I, _BR, "09:06")                          # 期 −0.7 − 加權 −1.1 = 0.4、寬度離低 10 點
assert not Z.imp_txstrong(_tx, _I, {"09:05": 0.30, "09:06": 0.31}, "09:06")   # 寬度貼今低
assert not Z.imp_txstrong((100.0, {"09:00": 98.9}), _I, _BR, "09:06")  # 期 −1.1:沒強過
assert not Z.imp_txstrong(None, _I, _BR, "09:06")
print("台指期強過加權 imp_txstrong OK")

# 2026-12-16 21:01 突破開盤防呆:加權第一筆晚於 09:01 不判
_I2 = (["09:30", "09:31", "09:32", "09:33"], dict(zip(["09:30", "09:31", "09:32", "09:33"], [-1.2, -3.47, -1.3, -1.1])))
assert not Z.imp_opbrk(_I2, "09:33")
print("突破開盤防呆 OK")

# 2026-12-16 22:52 個股離今高跌 ≥5% 不做新空(IMP_SHI)
assert Z.IMP_SHI == 5.0
_tb = [("09:00", 100, 100, 99, 99.0, 1), ("09:01", 99, 99, 95, 95.0, 1)]
assert Z.imp_shi(_tb, "09:01", 95.0) and not Z.imp_shi(_tb, "09:01", 95.1) and not Z.imp_shi([], "09:01", 95.0)
print("離今高跌 imp_shi OK")

# 2026-12-16 23:42 逆勢強股不做空(IMP_RSO / IMP_RSD = 2 / 2)
assert (Z.IMP_RSO, Z.IMP_RSD) == (1.0, 2.5)
_pb = [("13:30", 73.5, 73.5, 73.5, 73.5, 1)]; _tb = [("09:00", 71.6, 74.1, 71.5, 73.9, 1)]
_I = (["09:00", "09:19"], {"09:00": -3.81, "09:19": -4.26})
assert Z.imp_rso(_tb, _pb, _I, "09:19")                                         # 華經 12/11:開 +0.54、加權 −3.81 → 強 4.35
assert not Z.imp_rso(_tb, _pb, (["09:00", "09:19"], {"09:00": -1.0, "09:19": -1.5}), "09:19")   # 加權沒跌到 −2%
assert not Z.imp_rso([("09:00", 70, 70, 70, 70.0, 1)], _pb, _I, "09:19")       # 開盤 −4.76:沒強過 2
assert not Z.imp_rso(_tb, _pb, None, "09:19")
print("逆勢強股 imp_rso OK")

# 2026-12-17 00:05 門檻 1:12/16 華經 09:20 −1.78%、加權 −2.97%(強 1.19)→ 不空
assert Z.imp_rso([("09:20", 71.5, 71.7, 71.4, 71.7, 1)], [("13:30", 73.0, 73.0, 73.0, 73.0, 1)], (["09:20", "09:25"], {"09:20": -2.97, "09:25": -3.19}), "09:25")
assert not Z.imp_rso(_tb, _pb, (["09:00", "09:19"], {"09:00": -3.81, "09:19": -2.3}), "09:19")   # 加權只跌 2.3%:門檻 2.5 不擋
print("逆勢強股 門檻 1 OK")

# 2026-12-17 04:46 11:30 以後不做改進版新進場
assert Z.IMP_END == "11:30"
print("11:30 後不進場 常數 OK")

# 2026-12-17 15:16 原多固定停利 4.5%(imp_sim 做多碰到就出)
import v1zk_live as _V
assert _V.IMP_LTP == 4.5
_tb = [(f"10:{m:02d}", 100, 100.5, 99.8, 100.2, 1000) for m in range(0, 5)] + [("10:05", 100.2, 104.6, 100.1, 104.0, 1000)] + [(f"10:{m:02d}", 104, 104.2, 103.8, 104, 1000) for m in range(6, 30)]
_r = _V.imp_sim(_tb, 0, 1, 100.0)
assert _r[0] == "10:05" and _r[1] == 104.5 and _r[2] == "停利4.5%", _r
print("原多停利 4.5% 回測 OK")

# 2026-12-17 15:43 原空寬度 ≥ 90% 不做(開高沒再往上 09:15 起照關)
assert _V.IMP_BRS == 0.90
assert _V.imp_obr(0.97, False, "10:10") and _V.imp_obr(0.90, False, "10:10")
assert not _V.imp_obr(0.88, False, "10:10") and not _V.imp_obr(None, False, "10:10")
assert not _V.imp_obr(0.97, True, "09:20") and _V.imp_obr(0.97, True, "09:10")
print("原空寬度 90% OK")

# 2026-12-17 19:08 新空延到 12:00(其他照 11:30)
assert _V.IMP_END == "11:30" and _V.IMP_END_NS == "12:00"
import inspect
_src = inspect.getsource(_V.imp_day)
assert 'IMP_END_NS if (sd < 0 and nw) else IMP_END' in _src
print("新空到 12:00 OK")

# 2026-12-20 03:03 新多:台指期比加權弱 ≥0.2% 時只做 Ka 離 Kb ≥0.9%
assert _V.IMP_NL_TXW == (-0.2, 0.9)
_pb = [("13:%02d" % i, 100, 100, 100, 100.0, 1) for i in range(30)]
_flat = [("09:%02d" % i, 100, 100, 100, 100.0, 1) for i in range(20)]
_up = [("09:%02d" % i, 100, 103, 100, 100.0 + i * 0.3, 1) for i in range(20)]
_ixw = (["09:00", "09:19"], {"09:00": 0.5, "09:19": 1.5})
_txw = (100.0, {"09:00": 100.5, "09:19": 101.0})   # 台指 +1.0%、加權 +1.5% → 弱 0.5
_txs = (100.0, {"09:00": 100.5, "09:19": 101.6})   # 台指 +1.6% → 不弱
assert _V.imp_nl_txw(_txw, _ixw, _pb, _flat, "09:19")          # 台指弱 + Ka 貼 Kb → 不做
assert not _V.imp_nl_txw(_txw, _ixw, _pb, _up, "09:19")        # 台指弱 + Ka 拉開 Kb → 照做
assert not _V.imp_nl_txw(_txs, _ixw, _pb, _flat, "09:19")      # 台指沒弱 → 照做
assert not _V.imp_nl_txw(None, _ixw, _pb, _flat, "09:19")      # 缺台指 → 照做
assert 'if _d and not imp_nl_txw(TX, ix, pb, tb, _d[0])' in inspect.getsource(_V.imp_day)
print("新多台指弱只做強勢 OK")
# 2026-12-20 18:19 速多:寬度近 15 分掉 ≥10 點不做
assert _V.IMP_FAST_BR15 == 10.0
assert 'not (IMP_FAST_BR15 and _b15 <= -IMP_FAST_BR15)' in inspect.getsource(_V.imp_fast_day)
print("速多寬度急掉不做 OK")

# 2026-12-20 22:49 突破開盤路新多 進場擋單(IMP_NL_OBIX / IMP_NL_OBVR)
import inspect as _ins, v1zk_live as _V
assert _V.IMP_NL_OBIX == -1.5 and _V.IMP_NL_OBVR == 4.0
assert 'imp_nl_obk(ix, pb, tb, _d[0])' in _ins.getsource(_V.imp_day)
_pb = [("13:%02d" % k, 10, 10, 10, 10.0, 100) for k in range(40)]
_tb = [("09:%02d" % k, 10, 10, 10, 10.0, 100) for k in range(20)]
_ixok = (["09:%02d" % k for k in range(20)], {"09:%02d" % k: -1.0 for k in range(20)})
_ixdn = (["09:%02d" % k for k in range(20)], {"09:%02d" % k: -1.6 for k in range(20)})
assert _V.imp_nl_obk(_ixok, _pb, _tb, "09:15") is False
assert _V.imp_nl_obk(_ixdn, _pb, _tb, "09:15") is True          # 加權跌 ≥ 1.5% 不做
_tb2 = _tb[:15] + [("09:15", 10, 10, 10, 10.0, 500)] + _tb[16:]
assert _V.imp_nl_obk(_ixok, _pb, _tb2, "09:15") is True         # 進場那根 5 倍量不做
_tb3 = _tb[:15] + [("09:15", 10, 10, 10, 10.0, 300)] + _tb[16:]
assert _V.imp_nl_obk(_ixok, _pb, _tb3, "09:15") is False        # 3 倍量照做
print("NL_OBK ok")

# 2026-12-21 01:01 突破開盤路新多 開盤跳空 ≥ 2% 不做(IMP_NL_OBGAP)
assert _V.IMP_NL_OBGAP == 2.0
_tbg = [("09:00", 10.25, 10.3, 10.2, 10.25, 100)] + [("09:%02d" % k, 10.25, 10.3, 10.2, 10.25, 100) for k in range(1, 20)]
assert _V.imp_nl_obk(_ixok, _pb, _tbg, "09:15") is True          # 開盤 +2.5% 不做
_tbh = [("09:00", 10.15, 10.2, 10.1, 10.15, 100)] + [("09:%02d" % k, 10.15, 10.2, 10.1, 10.15, 100) for k in range(1, 20)]
assert _V.imp_nl_obk(_ixok, _pb, _tbh, "09:15") is False         # 開盤 +1.5% 照做
print("NL_OBGAP ok")
# 2026-12-26 IMP_OL_BRUP:原多 寬度 5 分內急拉 ≥ 9 點 → 開新倉不做(加碼照常)
_brw = {"09:10": 0.40, "09:15": 0.52}
assert _V.imp_ol_brup(_brw, "09:15")                     # +12 點 → 擋
assert not _V.imp_ol_brup({"09:10": 0.40, "09:15": 0.45}, "09:15")   # +5 點 → 照做
assert not _V.imp_ol_brup({}, "09:15")                   # 缺寬度 → 照做
assert 'if x.get("brup") and x["sd"] > 0 and not x.get("fast") and not x.get("nw"): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NS_KAUP:新空 訊號前一根 Ka 往上加速 + 前 10 根漲 → 不做
_pbk = [("13:%02d" % i, 100, 100, 100, 100, 1000) for i in range(40)]
_up = [("09:%02d" % (i + 1), 0, 0, 0, 100 + (i * i) * 0.02, 1000) for i in range(30)] + [("09:31", 0, 0, 0, 100, 1000)]
assert _V.imp_ns_kaup(_up, _pbk, "09:31")                 # 前一根 Ka 加速往上、前 10 根漲 → 擋
_flat = [("09:%02d" % (i + 1), 0, 0, 0, 100, 1000) for i in range(31)]
assert not _V.imp_ns_kaup(_flat, _pbk, "09:31")           # 走平 → 照做
assert 'imp_ns_kaup(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_OS_LOWOB:原空 前一根已跌破 Ka + 量能轉弱 → 不做
_pbo = [("13:%02d" % i, 100, 100, 100, 100 + (i % 2), 1000) for i in range(40)]
_dn = [("09:%02d" % (i + 1), 0, 0, 0, 100 - i * 0.15, 3000) for i in range(25)] + [("09:26", 0, 0, 0, 96, 1000)]
assert _V.imp_os_lowob(_dn, _pbo, "09:26")                 # 一路帶量跌、收在 Ka 下 → 擋
assert not _V.imp_os_lowob([("09:%02d" % (i + 1), 0, 0, 0, 100.5, 1000) for i in range(26)], _pbo, "09:26")   # 沒跌 → 照做
assert 'imp_os_lowob(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_OL_VWUP:原多 前一根 VWAP 比 5 根前漲 ≥ 0.5% → 不做
_vwu = [("09:%02d" % (i + 1), 0, 0, 0, 100 + (2 if i >= 5 else 0) * (i - 4), 1000 * (10 if i >= 5 else 1)) for i in range(12)]
assert _V.imp_ol_vwup(_vwu, "09:12")
assert not _V.imp_ol_vwup([("09:%02d" % (i + 1), 0, 0, 0, 100, 1000) for i in range(12)], "09:12")
assert 'imp_ol_vwup(TB.get(x["code"]) or [], x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NS_OBLO:新空 前一根 OBV 急崩 + 比加權弱 → 不做
_pbn = [("13:%02d" % i, 100, 100, 100, 100 + (i % 2) * 0.1, 1000) for i in range(40)]
_crash = [("09:%02d" % (i + 1), 0, 0, 0, 100 - i * 0.1, 1000 if i < 25 else 20000) for i in range(31)]
_ixn = ([], {("09:%02d" % (i + 1)): 0.0 for i in range(31)})
assert _V.imp_ns_oblo(_ixn, _crash, _pbn, "09:31")
assert not _V.imp_ns_oblo(_ixn, [("09:%02d" % (i + 1), 0, 0, 0, 100, 1000) for i in range(31)], _pbn, "09:31")
assert 'imp_ns_oblo(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_FL_WIDE:速多 前一根 K 沒力 + Ka/Kb 開口 5 根擴大 → 不做
_pbw = [("13:%02d" % i, 100, 100, 100, 100, 1000) for i in range(40)]
_wide = [("09:%02d" % (i + 1), 0, 100 + i * i * 0.02 + 0.05, 100 + i * i * 0.02, 100 + i * i * 0.02, 1000) for i in range(31)]
assert _V.imp_fl_wide(_wide, _pbw, "09:31")
assert not _V.imp_fl_wide([("09:%02d" % (i + 1), 0, 101, 99, 100, 1000) for i in range(31)], _pbw, "09:31")
assert 'imp_fl_wide(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_OS_HIKB:原空 前一根離今高 ≥ 3.83% + Kb 翻上 → 不做
_pbh = [("13:%02d" % i, 100, 100, 100, 100 - i * 0.2, 1000) for i in range(40)]
_hk = [("09:%02d" % (i + 1), 0, 100 if i == 0 else 95, 90, 93 + max(0, i - 20) * 0.3, 1000) for i in range(31)]
assert _V.imp_os_hikb(_hk, _pbh, "09:31")
assert not _V.imp_os_hikb([("09:%02d" % (i + 1), 0, 100, 99, 99.5, 1000) for i in range(31)], _pbh, "09:31")
assert 'imp_os_hikb(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NL_FUTK:新多 前一根 期貨比現貨 15 分擴大 + K 沒力 → 不做
_tbf = [("09:%02d" % (i + 1), 0, 101, 99, 100, 1000) for i in range(25)] + [("09:26", 0, 100.05, 100, 100, 1000), ("09:27", 0, 100.1, 99.9, 100, 1000)]
_txf = (100.0, {**{("09:%02d" % (i + 1)): 100.0 for i in range(20)}, **{("09:%02d" % (i + 1)): 100.5 for i in range(20, 27)}})
_ixf = ([], {("09:%02d" % (i + 1)): 0.0 for i in range(27)})
assert _V.imp_nl_futk(_txf, _ixf, _tbf, [("13:30", 0, 0, 0, 100, 1000)], "09:27")
assert not _V.imp_nl_futk((100.0, {("09:%02d" % (i + 1)): 100.0 for i in range(27)}), _ixf, _tbf, [("13:30", 0, 0, 0, 100, 1000)], "09:27")
assert 'imp_nl_futk(_txk, _dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NL_TOPOC:新多 前一根 大盤在今天高點 + Oc 沒往上 → 不做
_pbt = [("13:%02d" % i, 100, 100, 100, 100 + (i % 2) * 0.1, 1000) for i in range(40)]
_tbt = [("09:%02d" % (i + 1), 0, 0, 0, 100 + (i % 2) * 0.1, 1000) for i in range(31)]
_ixt = ([], {("09:%02d" % (i + 1)): i * 0.01 for i in range(31)})
assert _V.imp_nl_topoc(_ixt, _tbt, _pbt, "09:31")
assert not _V.imp_nl_topoc(([], {**{("09:%02d" % (i + 1)): 1.0 for i in range(10)}, **{("09:%02d" % (i + 1)): 0.5 for i in range(10, 31)}}), _tbt, _pbt, "09:31")
assert 'imp_nl_topoc(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_FS_NOSV:速空 前一根 K 小 + 沒賣壓 → 不做
_pbs = [("13:%02d" % i, 100, 100, 100, 100 + (i % 2) * 0.1, 1000) for i in range(40)]
assert _V.imp_fs_nosv([("09:%02d" % (i + 1), 0, 100.05, 100, 100 + 0.01 * i, 1000) for i in range(31)], _pbs, "09:31")
assert not _V.imp_fs_nosv([("09:%02d" % (i + 1), 0, 101, 99, 100 - 0.2 * i, 5000) for i in range(31)], _pbs, "09:31")
assert 'imp_fs_nosv(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_OL_NORS:原多 前一根站上 Ka 但近 5 根沒比大盤強 → 不做
_pbr = [("13:%02d" % i, 100, 100, 100, 100, 1000) for i in range(40)]
_tbr = [("09:%02d" % (i + 1), 0, 0, 0, 100 + i * 0.1, 1000) for i in range(31)]
_ixr = ([], {("09:%02d" % (i + 1)): i * 0.1 for i in range(31)})
assert _V.imp_ol_nors(_ixr, _tbr, _pbr, "09:31")
assert not _V.imp_ol_nors(([], {("09:%02d" % (i + 1)): 0.0 for i in range(31)}), [("09:%02d" % (i + 1), 0, 0, 0, 100 + i * 0.1, 1000) for i in range(31)], _pbr, "09:31")
assert 'imp_ol_nors(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NL_OBVW:新多 前一根 OBV 跌破長線 + 股價在 VWAP 下 → 不做
_pbw = [("13:%02d" % i, 100, 100, 100, 100 + (i % 2) * 0.1, 1000) for i in range(40)]
_tbw = [("09:%02d" % (i + 1), 0, 0, 0, 100 - i * 0.1, 1000) for i in range(31)]
assert _V.imp_nl_obvw(_tbw, _pbw, "09:31")
assert not _V.imp_nl_obvw([("09:%02d" % (i + 1), 0, 0, 0, 100 + i * 0.1, 1000) for i in range(31)], _pbw, "09:31")
assert 'imp_nl_obvw(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NL_OCTX:新多 前一根 長線 OBV 往下 + 台指期連線斜率小 → 不做
_tbx = [("09:%02d" % (i + 1), 0, 0, 0, 100 - i * 0.1, 1000) for i in range(40)]
_ixx = ([], {("09:%02d" % (i + 1)): 0.0 for i in range(40)})
assert _V.imp_nl_octx((100.0, {("09:%02d" % (i + 1)): 100.0 for i in range(40)}), _ixx, _tbx, _pbw, "09:40")
assert not _V.imp_nl_octx((100.0, {("09:%02d" % (i + 1)): 100.0 + i for i in range(40)}), _ixx, _tbx, _pbw, "09:40")
assert not _V.imp_nl_octx((100.0, {("09:%02d" % (i + 1)): 100.0 for i in range(40)}), _ixx, [("09:%02d" % (i + 1), 0, 0, 0, 100 + i * 0.1, 1000) for i in range(40)], _pbw, "09:40")
assert 'imp_nl_octx(_txk, _dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NS_BODY:新空 前一根 前 5 根漲 ≥ 0.41% + 整根實體 → 不做
_tbb = [("09:%02d" % (i + 1), 100 + i * 0.2, 100 + i * 0.2 + 0.2, 100 + i * 0.2, 100 + i * 0.2 + 0.2, 1000) for i in range(10)]
assert _V.imp_ns_body(_tbb, _pbw, "09:10")
assert not _V.imp_ns_body([(r[0], r[1], r[2] + 0.3, r[3], r[4], r[5]) for r in _tbb], _pbw, "09:10")
assert not _V.imp_ns_body(_tbb[:8] + [("09:09", 101.8, 101.8, 101.6, 101.6, 1000), _tbb[9]], _pbw, "09:10")   # 2026-12-27 整根黑 K 不擋
assert 'imp_ns_body(TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_FS_KIX:速空 前一根 K 很短 + 加權沒在跌 → 不做
_tbk = [("09:%02d" % (i + 1), 0, 101, 99, 100, 1000) for i in range(9)] + [("09:10", 0, 100.05, 100, 100, 1000), ("09:11", 0, 100, 99, 99.5, 1000)]
assert _V.imp_fs_kix(([], {"09:10": 0.1}), _tbk, _pbw, "09:11")
assert not _V.imp_fs_kix(([], {"09:10": -0.5}), _tbk, _pbw, "09:11")
assert not _V.imp_fs_kix(([], {"09:10": 0.1}), _tbk[:9] + [("09:10", 0, 101, 99, 100, 1000), _tbk[-1]], _pbw, "09:11")
assert 'imp_fs_kix(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NS_HIBW:新空 前一根 個股在今天高點附近 + 寬度比開盤 / 60 / 30 / 10 分前都低 → 不做
_brh = {"%02d:%02d" % divmod(540 + i, 60): 0.8 - i * 0.005 for i in range(1, 80)}
_tbh = [("%02d:%02d" % divmod(540 + i, 60), 0, 100.5, 99.5, 100, 1000) for i in range(1, 80)]
assert _V.IMP_NS_HIBW is None and not _V.imp_ns_hibw(_brh, _tbh, "10:19")   # 2026-12-26 21:29 使用者「B 關」
_hibw0 = _V.IMP_NS_HIBW; _V.IMP_NS_HIBW = (1.209, -4)
assert _V.imp_ns_hibw(_brh, _tbh, "10:19")
assert not _V.imp_ns_hibw({k: 0.2 + i * 0.005 for i, k in enumerate(sorted(_brh))}, _tbh, "10:19")
assert not _V.imp_ns_hibw(_brh, [(r[0], 0, 105, r[3], r[4], r[5]) if r[0] == "09:05" else r for r in _tbh], "10:19")
_V.IMP_NS_HIBW = _hibw0
assert 'imp_ns_hibw(_brk, TB.get(x["code"]) or [], x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NL_GAPTX:新多 跳空開低 + 前一根 台指減加權 5 分變化轉弱 → 不做
_pbg = [("13:%02d" % i, 100, 100, 100, 100, 1000) for i in range(40)]
_tbg = [("09:%02d" % (i + 1), 99, 99.5, 98.5, 99, 1000) for i in range(12)]
_ixg = ([], {("09:%02d" % (i + 1)): 0.0 for i in range(12)})
assert _V.imp_nl_gaptx((100.0, {**{("09:%02d" % (i + 1)): 100.0 for i in range(6)}, **{("09:%02d" % (i + 1)): 99.5 for i in range(6, 12)}}), _ixg, _tbg, _pbg, "09:12")
assert not _V.imp_nl_gaptx((100.0, {("09:%02d" % (i + 1)): 100.0 for i in range(12)}), _ixg, _tbg, _pbg, "09:12")
assert not _V.imp_nl_gaptx((100.0, {**{("09:%02d" % (i + 1)): 100.0 for i in range(6)}, **{("09:%02d" % (i + 1)): 99.5 for i in range(6, 12)}}), _ixg, [(r[0], 100, r[2] + 1, r[3], r[4], r[5]) for r in _tbg], _pbg, "09:12")
assert 'imp_nl_gaptx(_txk, _dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_FL_KBIX:速多 前一根 離 Kb 遠 + 加權 10 分內急拉 → 不做
_tbq = [("09:%02d" % (i + 1), 0, 0, 0, 104, 1000) for i in range(15)]
assert _V.imp_fl_kbix(([], {**{("09:%02d" % (i + 1)): 0.0 for i in range(5)}, **{("09:%02d" % (i + 1)): 1.5 for i in range(5, 15)}}), _tbq, _pbg, "09:15")
assert not _V.imp_fl_kbix(([], {("09:%02d" % (i + 1)): 0.0 for i in range(15)}), _tbq, _pbg, "09:15")
assert not _V.imp_fl_kbix(([], {**{("09:%02d" % (i + 1)): 0.0 for i in range(5)}, **{("09:%02d" % (i + 1)): 1.5 for i in range(5, 15)}}), [(r[0], 0, 0, 0, 100.2, 1000) for r in _tbq], _pbg, "09:15")
assert 'imp_fl_kbix(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NS_VOLHI:新空 前一根 個股沒量 + 加權在今天最高點 → 不做
_tbv = [("09:%02d" % (i + 1), 0, 0, 0, 100, 10) for i in range(12)]
assert _V.imp_ns_volhi(([], {("09:%02d" % (i + 1)): i * 0.1 for i in range(12)}), _tbv, _pbw, "09:12")
assert not _V.imp_ns_volhi(([], {("09:%02d" % (i + 1)): 1.0 - i * 0.05 for i in range(12)}), _tbv, _pbw, "09:12")
assert not _V.imp_ns_volhi(([], {("09:%02d" % (i + 1)): i * 0.1 for i in range(12)}), [(r[0], 0, 0, 0, 100, 5000) for r in _tbv], _pbw, "09:12")
assert 'imp_ns_volhi(_dix, TB.get(x["code"]) or [], _pbar(day, x["code"]), x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-26 IMP_NS_TXEND / IMP_NL_TXEND:新空 / 新多 追在台指期末端 → 不做
_ixe = ([], {("09:%02d" % (i + 1)): 0.0 for i in range(30)})
_tbe = [("09:%02d" % (i + 1), 0, 0, 0, 100, 1000) for i in range(30)]
assert _V.imp_ns_txend((100.0, {("09:%02d" % (i + 1)): 100.0 - (0.08 * (i - 15) if i > 15 else 0) for i in range(30)}), _ixe, _tbe, "09:30")
assert not _V.imp_ns_txend((100.0, {("09:%02d" % (i + 1)): 100.0 for i in range(30)}), _ixe, _tbe, "09:30")
_txn = {("09:%02d" % (i + 1)): 100.0 + (0.25 * i if i <= 22 else 5.5 + 0.01 * (i - 22)) for i in range(30)}
assert _V.imp_nl_txend((100.0, _txn), _ixe, _tbe, "09:30")
assert not _V.imp_nl_txend((100.0, {k: 100.0 + 0.25 * i for i, k in enumerate(sorted(_txn))}), _ixe, _tbe, "09:30")
assert 'imp_ns_txend(_txk, _dix, TB.get(x["code"]) or [], x["t"]): continue' in inspect.getsource(_V._imp_pick)
assert 'imp_nl_txend(_txk, _dix, TB.get(x["code"]) or [], x["t"]): continue' in inspect.getsource(_V._imp_pick)
# 2026-12-27 IMP_SSM_X2:時時監控版 30 分內已進同一檔、同方向 → 改進版張數 × 2
import tempfile as _tf, json as _js, os as _os
_dx = _tf.mkdtemp(); _js.dump([{"code": "2330", "sd": 1, "t": "09:40"}], open(_os.path.join(_dx, "ssm_full_2026-01-05.json"), "w"))
_os.environ["SSM_X2_DIR"] = _dx; _V._SSMX.clear()
assert _V.IMP_SSM_X2 == 2
assert _V.imp_ssm_agree("2026-01-05", "2330", 1, "09:40") and _V.imp_ssm_agree("2026-01-05", "2330", 1, "10:10")
assert not _V.imp_ssm_agree("2026-01-05", "2330", 1, "10:11") and not _V.imp_ssm_agree("2026-01-05", "2330", 1, "09:39")
assert not _V.imp_ssm_agree("2026-01-05", "2330", -1, "09:45") and not _V.imp_ssm_agree("2026-01-05", "2317", 1, "09:45")
del _os.environ["SSM_X2_DIR"]; _V._SSMX.clear()
assert '_sx = bool(IMP_SSM_X2 and not ov and imp_ssm_agree(day, x["code"], x["sd"], x["t"]))' in inspect.getsource(_V._imp_pick)
# 2026-12-27 13:52 IMP_SSM_ADD:時時監控版後到同向 → 加碼一次(離進場有利 ≤ 1.0%、非 ×2 / 超額 / 已加碼),中繼 imp_sxa_tick + trader.imp_add(sxa=True)
assert _V.IMP_SSM_ADD == 1.0 and 'sx_add=True' in inspect.getsource(_V._imp_pick) and 'not o.get("added")' in inspect.getsource(_V._imp_pick)
_os.environ["SSM_X2_DIR"] = _dx; _V._SSMX.clear()
assert _V.imp_ssm_rows("2026-01-05")[0][:3] == ("2330", 1, "09:40")
del _os.environ["SSM_X2_DIR"]; _V._SSMX.clear()
import yuanta_bridge as _YB, trader as _TR
assert hasattr(_YB.Bridge if hasattr(_YB, "Bridge") else object, "imp_sxa_tick") or "def imp_sxa_tick" in open(_YB.__file__, encoding="utf-8").read()
assert "sxa=False" in inspect.getsource(_TR.Trader.imp_add) and "add_sxa" in inspect.getsource(_TR.Trader.imp_add_fill)
print("SSM_ADD 時時監控版後到加碼 OK")
