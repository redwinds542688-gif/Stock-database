# 2026-12-30 IMP_S_MKTLOW(加權在今低 + 大盤 PT 很深且回升 → 空單不做)
import pathlib
import v1zk_live as Z
oi, op = Z.imp_ix, Z.imp_mkt_pt
Z.imp_ix = lambda d: (["09:00", "09:10", "09:26"], {"09:00": -0.5, "09:10": -0.7, "09:26": -0.93})
Z.imp_mkt_pt = lambda d, t: {"09:26": -0.375, "09:23": -0.399}.get(t)
assert Z.imp_s_mktlow("D", "09:26") is True, "正文:在今低、PT −0.375 回升 → 擋"
Z.imp_mkt_pt = lambda d, t: {"09:26": -0.375, "09:23": -0.35}.get(t)
assert Z.imp_s_mktlow("D", "09:26") is False, "PT 還在往下 → 不擋"
Z.imp_mkt_pt = lambda d, t: {"09:26": -0.11, "09:23": -0.13}.get(t)
assert Z.imp_s_mktlow("D", "09:26") is False, "PT 不夠深 → 不擋"
Z.imp_ix = lambda d: (["09:00", "09:10", "09:26"], {"09:00": -0.5, "09:10": -1.2, "09:26": -0.6})
Z.imp_mkt_pt = lambda d, t: {"09:26": -0.375, "09:23": -0.399}.get(t)
assert Z.imp_s_mktlow("D", "09:26") is False, "離今低 0.6 → 不擋"
Z.imp_ix, Z.imp_mkt_pt = oi, op
src = pathlib.Path(__file__).with_name("yuanta_bridge.py").read_text(encoding="utf-8")
assert "imp_s_mktlow(day" in src
ss = pathlib.Path(__file__).with_name("ssm_live.py").read_text(encoding="utf-8")
assert "Z.imp_s_mktlow(day, c['t'])" in ss
print("test_s_mktlow ok")
