# 2026-12-29 IMP_OS_VWAP(原空在今天 VWAP 上 ≥ 0.2% 不做)
import pathlib
import v1zk_live as Z
def tb(last):
    r = [["09:%02d" % i, 50, 50, 50, 50, 1000] for i in range(10)] + [["09:10", last, last, last, last, 1]]
    return {"X": r}
assert Z.imp_os_vwap("X", tb(50.2), "09:10") is True, "VWAP 上 0.4% → 擋"
assert Z.imp_os_vwap("X", tb(50.05), "09:10") is False, "VWAP 上 0.1% → 不擋"
assert Z.imp_os_vwap("X", tb(49.5), "09:10") is False, "VWAP 下 → 不擋"
assert Z.imp_os_vwap("X", {}, "09:10") is False, "缺資料 → 不擋"
old = Z.IMP_OS_VWAP; Z.IMP_OS_VWAP = None
assert Z.imp_os_vwap("X", tb(50.2), "09:10") is False, "關掉 → 不擋"
Z.IMP_OS_VWAP = old
src = pathlib.Path(__file__).with_name("yuanta_bridge.py").read_text(encoding="utf-8")
assert "imp_os_vwap(code" in src, "中繼要有同一條"
print("test_os_vwap ok")
