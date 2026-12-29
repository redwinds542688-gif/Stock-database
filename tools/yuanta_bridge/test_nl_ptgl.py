# 2026-12-30 IMP_NL_PTGL(新多 個股 PT 高、GL 低 → 不做)
import pathlib
import v1zk_live as Z
R = [["09:%02d" % (i % 60) if i < 60 else "10:%02d" % (i - 60), 50, 50, 50, 50, 100] for i in range(80)]
gl, pt = Z._glpt(R, 0); assert gl == 0 and (pt is None or abs(pt) < 1e-9), "平盤無量變化 → GL 0、PT 0"
old = Z._glpt
Z._glpt = lambda R, n0: (0.1, 0.6); Z._NLPB[("D", "X")] = []
assert Z.imp_nl_ptgl("D", "X", {"X": [["09:30", 1, 1, 1, 1, 1]]}, "09:30") is True, "PT 0.6 GL 0.1 → 擋"
Z._glpt = lambda R, n0: (0.8, 0.6)
assert Z.imp_nl_ptgl("D", "X", {"X": [["09:30", 1, 1, 1, 1, 1]]}, "09:30") is False, "GL 0.8 → 不擋"
Z._glpt = lambda R, n0: (0.1, 0.3)
assert Z.imp_nl_ptgl("D", "X", {"X": [["09:30", 1, 1, 1, 1, 1]]}, "09:30") is False, "PT 0.3 → 不擋"
Z._glpt = old
src = pathlib.Path(__file__).with_name("yuanta_bridge.py").read_text(encoding="utf-8")
assert "imp_nl_ptgl(day, code" in src
print("test_nl_ptgl ok")
