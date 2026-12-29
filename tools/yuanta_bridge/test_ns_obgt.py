# 2026-12-30 IMP_NS_OBDUMP / IMP_NS_GTUP(新空 OBV 已崩 / GT 還在升 → 不做)
import pathlib
import v1zk_live as Z
def bars(seq, vol=100):
    return [["09:%02d" % (i % 60) if i < 60 else "10:%02d" % (i - 60), c, c, c, c, vol] for i, c in enumerate(seq)]
up = [100 + i * 0.3 for i in range(45)]
Z._NLPB[("D", "U")] = bars([100] * 30); assert "GT" in Z.imp_ns_obgt("D", "U", {"U": bars(up)}, "09:44"), "一路漲 → GT 高 → 擋"
dn = [100 - i * 0.05 for i in range(45)]
Z._NLPB[("D", "N")] = bars([100] * 30); assert "OBV" in Z.imp_ns_obgt("D", "N", {"N": bars(dn, 300)}, "09:44"), "一路帶量跌 → OBV 崩 → 擋"
flat = [100, 100.05] * 22
Z._NLPB[("D", "F")] = bars([100] * 30); assert Z.imp_ns_obgt("D", "F", {"F": bars(flat)}, "09:43") == "", "盤整 → 不擋"
src = pathlib.Path(__file__).with_name("yuanta_bridge.py").read_text(encoding="utf-8")
assert "imp_ns_obgt(day, code" in src
print("test_ns_obgt ok")
