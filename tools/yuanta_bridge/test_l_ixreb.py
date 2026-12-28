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
print("急拉反彈還沒過今高不追多 OK")
