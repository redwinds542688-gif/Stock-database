# 2026-12-31 00:13 改進版 IMP_OL_VTOP / IMP_S_NARROW(擋啟碁 / 景碩 / 華星光)
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import v1zk_live as Z
assert Z.IMP_OL_VTOP == (5, 0.07) and Z.IMP_S_NARROW == (0.0, 0.45)
ix = {"09:00": 0.0}
for i, v in enumerate([-0.1, -0.2, -0.3, -0.4, -0.5]): ix["09:%02d" % (20 + i)] = v
ix["09:47"] = 0.2; ix["09:48"] = 0.18
Z.imp_ix = lambda d: ((), ix)
assert Z.imp_ol_vtop("d", "09:48") is True
ix["09:48"] = 0.0; assert Z.imp_ol_vtop("d", "09:48") is False   # 離今高 0.2 > 0.07
m = {"09:00": 0.0, "09:30": 0.1, "10:00": 0.2, "10:06": 0.25}; Z.imp_ix = lambda d: ((), m)
br = {"09:30": 0.40, "10:00": 0.41}
Z._prev_close = lambda d, c: 100.0
assert Z.imp_s_narrow("d", "3189", 97.3, "10:06", True, br) is True     # 新空 個股跌 → 擋
assert Z.imp_s_narrow("d", "3189", 103.0, "10:06", True, br) is False   # 新空 個股漲 → 照做
assert Z.imp_s_narrow("d", "4979", 106.0, "10:06", False, br) is True   # 原空 不看漲跌
assert Z.imp_s_narrow("d", "4979", 106.0, "10:06", False, {"09:30": 0.5}) is False   # 寬度有轉強
src = (H / "yuanta_bridge.py").read_text(encoding="utf-8")
assert 'getattr(_ZL, "IMP_OL_VTOP", None)' in src and 'getattr(_ZL, "IMP_S_NARROW", None)' in src
print("test_a_vtop_narrow OK")
