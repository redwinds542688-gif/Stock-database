# 2026-12-29 IMP_L_EXH(個股拉抬衰竭 → 這檔今天不再做多)
import pathlib
import v1zk_live as Z
def bars(pump_vol, now_vol, now_up):
    tb = []; c = 100.0; m = 9 * 60
    for i in range(30): tb.append(["%02d:%02d" % divmod(m, 60), c, c, c, c, 100]); m += 1
    for i in range(10): c *= 1.003; tb.append(["%02d:%02d" % divmod(m, 60), c, c, c, c, pump_vol]); m += 1
    for i in range(10): c *= (1 + now_up / 1000); tb.append(["%02d:%02d" % divmod(m, 60), c, c, c, c, now_vol]); m += 1
    return {"X": tb}, tb[-1][0]
tb, t = bars(300, 60, 0.0); assert Z.imp_l_exh("X", tb, t) is True, "放量急拉後量縮 + 不漲 → 擋"
tb, t = bars(300, 300, 0.0); assert Z.imp_l_exh("X", tb, t) is False, "量沒縮 → 不擋"
tb, t = bars(110, 60, 0.0); assert Z.imp_l_exh("X", tb, t) is False, "急拉沒放量 → 不擋"
tb, t = bars(300, 60, 3.0); assert Z.imp_l_exh("X", tb, t) is False, "還在漲(超過一半)→ 不擋"
old = Z.IMP_L_EXH; Z.IMP_L_EXH = None
tb, t = bars(300, 60, 0.0); assert Z.imp_l_exh("X", tb, t) is False, "關掉 → 不擋"
Z.IMP_L_EXH = old
src = pathlib.Path(__file__).with_name("yuanta_bridge.py").read_text(encoding="utf-8")
assert "imp_l_exh(code" in src and "_lexh" in src
lv = pathlib.Path(__file__).with_name("v1zk_live.py").read_text(encoding="utf-8")
assert '_exb.add(x["code"])' in lv
print("test_l_exh ok")
