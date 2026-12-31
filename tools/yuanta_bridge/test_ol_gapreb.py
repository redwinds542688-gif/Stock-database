# 2026-12-31 13:17 改進版 IMP_OL_GAPREB(開盤急拉反彈 原多不做)
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import v1zk_live as Z
assert Z.IMP_OL_GAPREB == (0.40, -0.7)
br = {"09:00": 0.177, "09:15": 0.4, "09:26": 0.638, "09:29": 0.624}
tx = (39198.0, {"09:26": 38904.0, "09:29": 38870.0})
assert Z.imp_ol_gapreb("d", "09:29", br, tx) is True        # 寬度 +0.447、台指 −0.84%
assert Z.imp_ol_gapreb("d", "09:29", br, (39198.0, {"09:29": 39000.0})) is False   # 台指只 −0.5%
assert Z.imp_ol_gapreb("d", "09:29", {"09:00": 0.3, "09:29": 0.62}, tx) is False   # 寬度只 +0.32
src = (H / "yuanta_bridge.py").read_text(encoding="utf-8")
assert 'getattr(_ZL, "IMP_OL_GAPREB", None)' in src
print("test_ol_gapreb OK")
