# 2026-12-28 23:21 IMP_L_IXREB 急拉反彈還沒過今高不追多
import v1zk_live as Z
assert Z.IMP_L_IXREB == (1.9, 0.3)
ix = {"09:00": 0.5, "09:37": -2.15, "10:31": -0.12}
assert Z.imp_l_ixreb(ix, "10:31")                  # 離今低 2.03、離今高 0.62 → 擋
assert not Z.imp_l_ixreb(ix, "09:37")              # 在低點 → 不擋
ix2 = {"09:00": -3.0, "09:30": -3.2, "10:20": -1.2}
assert not Z.imp_l_ixreb(ix2, "10:20")             # 離今低 2.0 但就在今高(創新高)→ 不擋
assert not Z.imp_l_ixreb({}, "10:00")
src = open("yuanta_bridge.py", encoding="utf-8").read(); assert "imp_l_ixreb(_ixd" in src
assert Z.IMP_L_IXHI == 2.0
assert Z.imp_l_ixhi({"09:00": -0.3, "10:33": -3.4, "10:52": -2.66}, "10:52")       # 離今高 2.36 → 擋
assert not Z.imp_l_ixhi({"09:00": -0.3, "10:48": -1.89}, "10:48")                 # 1.59 → 不擋
assert "imp_l_ixhi(_ixd" in src and "not fast and code not in t.positions and getattr(_ZL, \"IMP_L_IXHI\"" in src
print("急拉反彈還沒過今高不追多 / 重挫日不開原多新多 OK")
# 2026-12-29 09:12 回歸:imp_auto_tick 裡第一次用 _ZL 之前一定要先 import(不然 UnboundLocalError)
import ast
_t = ast.parse(open("yuanta_bridge.py", encoding="utf-8").read())
for _n in ast.walk(_t):
    if isinstance(_n, ast.FunctionDef) and _n.name == "imp_auto_tick":
        _u = min(x.lineno for x in ast.walk(_n) if isinstance(x, ast.Name) and x.id == "_ZL")
        _i = min(x.lineno for x in ast.walk(_n) if isinstance(x, ast.Import) and any((a.asname or a.name) == "_ZL" for a in x.names))
        assert _i < _u, (_i, _u)
print("imp_auto_tick _ZL 先 import OK")
# 2026-12-29 11:08 IMP_L_PULLBACK
assert Z.IMP_L_PULLBACK is True
Z.prev_bars = lambda pd, codes: {c: [] for c in codes}
def _mk(cls):
    return {"X": [("%02d:%02d" % (9 + i // 60, i % 60), c, c, c, c, 1000 + 10 * i) for i, c in enumerate(cls)]}
up = [100 + i * 0.5 for i in range(45)]
tb = _mk(up + [120, 118, 116, 114, 112])   # 急拉後回落:收在 Ka 下、Ka 往下、OBV 在 Ob 下
t_ = tb["X"][-1][0]; assert Z.imp_l_pullback("2099-01-01", "X", tb, t_)
tb2 = _mk(up + [123, 124, 125]); assert not Z.imp_l_pullback("2099-01-01", "X", tb2, tb2["X"][-1][0])   # 一路漲 → 不擋
assert "imp_l_pullback(day, code" in open("yuanta_bridge.py", encoding="utf-8").read()
print("回檔還在走不做原多新多 OK")
# 2026-12-29 12:27 IMP_OV_BRL
assert Z.IMP_OV_BRL == (0.80, 5) and Z.imp_ov_lim(1, 0.85) == 5 and Z.imp_ov_lim(1, 0.79) == 4 and Z.imp_ov_lim(-1, 0.10) == 4 and Z.imp_ov_lim(1, None) == 4
assert "imp_ov_lim(sd" in open("yuanta_bridge.py", encoding="utf-8").read()
print("寬度 ≥ 80% 做多超額放寬 OK")
