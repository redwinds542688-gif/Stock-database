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
