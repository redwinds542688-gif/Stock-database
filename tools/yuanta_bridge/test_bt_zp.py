"""2026-12-28 14:14 使用者「改」:虛擬A(v1zk_live._imp_pick)也套賺平 / 浮平 / 浮平後同方向不進 / 做空縮停損。python3 test_bt_zp.py"""
import sys, os, inspect; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1zk_live as Z
# 縮停損:空 100,先跌到 97.4(賺 2.6%)、再漲到 101.5 → 101.5 出(原本 103 停損在 10:20)
tb = [["10:00", 100, 100, 100, 100, 1], ["10:01", 99, 99, 97.4, 98, 1], ["10:02", 99, 101.5, 99, 101, 1], ["10:20", 103, 103, 103, 103, 1]]
assert Z._imp_ts(tb, "10:00", 100.0, ("10:20", 103.0, "停損")) == ("10:02", 101.5, "停損縮小")
# 沒賺到 2.5% → 不變
tb2 = [["10:00", 100, 100, 100, 100, 1], ["10:01", 99, 99, 97.6, 98, 1], ["10:02", 99, 101.5, 99, 101, 1]]
assert Z._imp_ts(tb2, "10:00", 100.0, ("10:20", 103.0, "停損")) == ("10:20", 103.0, "停損")
# 原出場在前 → 不變
assert Z._imp_ts(tb, "10:00", 100.0, ("10:01", 98.0, "出場")) == ("10:01", 98.0, "出場")
src = inspect.getsource(Z._imp_pick)
assert 'why="賺平"' in src and 'why="浮平"' in src and "_zpb.update" in src and 'x["sd"] in _zpb' in src and "_imp_ts(" in src
assert (Z.IMP_BT_ZP, Z.IMP_BT_ZP_FADE, Z.IMP_BT_ZP_BLOCK, Z.IMP_BT_TS_S) == (20000, 0.25, True, (2.5, 1.5))
f_ = lambda k: f"{k // 60:02d}:{k % 60:02d}"
ix = {f_(540 + i): 0.5 - i * 0.1 for i in range(31)}; br = {f_(540 + i): 0.6 - i * 0.017 for i in range(31)}   # 09:30 離今高 3.0、寬度 9%
assert Z.imp_zp_gate(ix, br, "09:30", -3) and not Z.imp_zp_gate(ix, br, "09:30", 2) and not Z.imp_zp_gate(ix, br, "09:10", -3)
assert "imp_zp_gate(" in inspect.getsource(Z._imp_pick)
src = inspect.getsource(Z._imp_pick); assert 'why="浮贏消退"' in src and Z.IMP_ZP_SMALL == (10000, 7000) and 'why="浮贏回落平最賺"' in src and Z.IMP_ZP_MID == (15000, 12000) and Z.IMP_ZP_NOZP is False
print("虛擬A 賺平 / 浮平 / 縮停損 / 大盤極端條件 / 浮贏消退 OK")
# 2026-12-28 20:35 IMP_ZP_CONF
_c = Z.IMP_ZP_CONF; assert _c == (0.10, 2.0, 30)
ixd = {"09:00": 0.0, "09:20": -1.0, "09:30": -0.9}; brd = {"09:10": 0.30, "09:20": 0.20, "09:30": 0.25}
assert not Z.imp_zp_conf(ixd, brd, "09:30", -1)            # 空:寬度只回升 5%、離今高 0.9 → 先不平
brd["09:30"] = 0.31; assert Z.imp_zp_conf(ixd, brd, "09:30", -1)   # 寬度回升 11% → 平
ixd2 = {"09:00": 0.5, "09:20": -2.0, "09:30": -1.9}; assert Z.imp_zp_conf(ixd2, {"09:30": 0.2, "09:20": 0.2}, "09:30", -1)   # 離今高 2.4 → 馬上平
assert Z.imp_zp_conf({}, {}, "09:30", -1) and Z.imp_zp_conf(ixd, brd, "09:30", 0)
assert not Z.imp_zp_conf({"09:00": 0.0, "09:30": 1.0}, {"09:10": 0.80, "09:30": 0.75}, "09:30", 1)   # 多:寬度只降 5% → 先不平
print("回落平倉先看大盤(虛擬A)OK")
# 2026-12-28 22:19 IMP_ZP_PT
assert Z.IMP_ZP_PT == 3
TB = {"X": [("%02d:%02d" % (9 + (i // 60), i % 60), 0, 0, 0, 100 + (i if i < 60 else 120 - i) * 0.5, 1000 + (5000 if i % 7 == 0 else 0)) for i in range(100)]}
Z.prev_bars = lambda pd, codes: {c: [] for c in codes}
P = Z.imp_press("2099-01-01", "X", TB); ks = sorted(k for k in P if P[k][1] is not None); assert ks, "壓力圖要算得出 PT"
up = [k for k in ks if Z.imp_press_ok("2099-01-01", "X", TB, k, 1) is False]; assert up   # 漲段:做多 PT 往上 → 不平
assert Z.imp_press_ok("2099-01-01", "Y", TB, "10:00", 1)   # 沒資料 → 照平
print("個股 PT 轉向才平(虛擬A)OK")
assert Z.IMP_ZP_FADE_BLK2 is True and "w0 = True" in open(Z.__file__, encoding="utf-8").read()
print("浮平條件成立就擋 OK")
assert Z.IMP_ZP_LOWB == 0.06 and Z.IMP_ZP_NOREV is True
assert Z.imp_zp_lowb({"10:00": 0.04, "10:10": 0.05, "10:18": 0.03}, "10:18", 1)
assert not Z.imp_zp_lowb({"10:00": 0.04, "10:10": 0.08}, "10:18", 1)
assert Z.imp_zp_lowb({"10:00": 0.97, "10:10": 0.95}, "10:18", -1)
print("寬度一面倒(虛擬A)OK")
