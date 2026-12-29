# 2026-12-30 IMP_FL_SOLO(速多 族群沒跟、自己獨衝 → 不做)
import pathlib
import v1zk_live as Z
from industry_map import IND
g = IND["7777"]; peers = [c for c, v in IND.items() if v == g and c != "7777"][:3]
def tb(me_up, peer_up):
    def s(up): return [["09:%02d" % i, 10, 10, 10, 10 * (1 + up / 100 * (i >= 15)), 1] for i in range(16)]
    D = {"7777": s(me_up)}
    for c in peers: D[c] = s(peer_up)
    return D
assert Z.imp_fl_solo("7777", tb(3.0, -0.5), "09:15") is True, "獨衝 + 族群沒漲 → 擋"
assert Z.imp_fl_solo("7777", tb(3.0, 1.0), "09:15") is False, "族群也在漲 → 不擋"
assert Z.imp_fl_solo("7777", tb(0.5, -0.2), "09:15") is False, "比族群強不到 1% → 不擋"
assert Z.imp_fl_solo("7777", {"7777": tb(3.0, -0.5)["7777"]}, "09:15") is False, "族群不足 2 檔 → 不擋"
src = pathlib.Path(__file__).with_name("yuanta_bridge.py").read_text(encoding="utf-8")
assert "imp_fl_solo(code" in src, "中繼要有同一條"
print("test_fl_solo ok")
