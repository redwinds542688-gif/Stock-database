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
src = inspect.getsource(Z._imp_pick); assert 'why="浮贏消退"' in src and Z.IMP_ZP_SMALL == (10000, 7000) and 'why="浮贏回落平最賺"' in src and Z.IMP_ZP_MID == (15000, 12000)
print("虛擬A 賺平 / 浮平 / 縮停損 / 大盤極端條件 / 浮贏消退 OK")
