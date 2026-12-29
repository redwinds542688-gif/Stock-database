# 2026-12-30 IMP_NL_VSPIKE / IMP_NL_PTHI(新多 爆量單根 / 壓力太大 → 不做)
import pathlib
import v1zk_live as Z
def bars(n, last_vol):
    r = [["09:%02d" % i if i < 60 else "10:%02d" % (i - 60), 50, 50, 50, 50, 100] for i in range(n)]
    r[-1][5] = last_vol; return r
Z._NLPB[("D", "V")] = []
assert "爆量" in Z.imp_nl_vspt("D", "V", {"V": bars(40, 1200)}, "09:39"), "12 倍量 → 擋"
assert Z.imp_nl_vspt("D", "V", {"V": bars(40, 500)}, "09:39") == "", "5 倍量、PT 0 → 不擋"
old = Z._glpt; Z._glpt = lambda R, n0: (1.0, 0.7)
assert "PT" in Z.imp_nl_vspt("D", "V", {"V": bars(40, 100)}, "09:39"), "PT 0.7 → 擋"
Z._glpt = old
src = pathlib.Path(__file__).with_name("yuanta_bridge.py").read_text(encoding="utf-8")
assert "imp_nl_vspt(day, code" in src
print("test_nl_vspt ok")
