# 2026-12-30 IMP_FA_LOWVOL(量縮日 速空不加碼一般空單)
import pathlib
import v1zk_live as Z
old = Z.imp_mkt_cumr
Z.imp_mkt_cumr = lambda d, t: 0.5; assert Z.imp_fa_lowvol("D", "09:39") is True, "累量比 0.5 → 不加碼"
Z.imp_mkt_cumr = lambda d, t: 0.9; assert Z.imp_fa_lowvol("D", "09:39") is False, "累量比 0.9 → 照加"
Z.imp_mkt_cumr = lambda d, t: None; assert Z.imp_fa_lowvol("D", "09:39") is False, "沒資料 → 照加"
Z.imp_mkt_cumr = old
src = pathlib.Path(__file__).with_name("yuanta_bridge.py").read_text(encoding="utf-8")
assert "imp_fa_lowvol(day" in src, "中繼要有同一條"
lv = pathlib.Path(__file__).with_name("v1zk_live.py").read_text(encoding="utf-8")
assert "imp_fa_lowvol(day, x[\"t\"])" in lv, "回測加碼分支要有"
print("test_fa_lowvol ok")
