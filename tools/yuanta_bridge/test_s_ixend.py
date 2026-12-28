"""2026-12-28 17:18 使用者「改」IMP_S_IXEND:空單開新倉 加權離今高已跌 ≥ 2%、近 30 分跌 ≥ 0.8 → 不做。python3 test_s_ixend.py"""
import sys, os, inspect; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1zk_live as Z
f_ = lambda k: f"{k // 60:02d}:{k % 60:02d}"
ix = {f_(540 + i): 0.3 - i * 0.08 for i in range(31)}      # 09:00 +0.3% → 09:30 −2.1%(離今高 2.4、近 30 分跌 2.4)
assert Z.imp_s_ixend(ix, "09:30")
assert not Z.imp_s_ixend(ix, "09:20")                        # 09:20 −1.3%:離今高 1.6 < 2 → 不擋
slow = {f_(540 + i): 0.0 - i * 0.04 for i in range(61)}      # 慢慢跌:60 分跌 2.4,但近 30 分只跌 1.2 → 擋(≥0.8)
assert Z.imp_s_ixend(slow, "10:00")
flat = dict(ix); flat.update({f_(571 + i): -2.1 for i in range(40)})   # 殺到 −2.1 後盤 40 分:近 30 分沒跌 → 不擋
assert not Z.imp_s_ixend(flat, "10:10")
assert not Z.imp_s_ixend({}, "09:30")
_o = Z.IMP_S_IXEND; Z.IMP_S_IXEND = None; assert not Z.imp_s_ixend(ix, "09:30"); Z.IMP_S_IXEND = _o
assert "imp_s_ixend(" in inspect.getsource(Z._imp_pick)
import yuanta_bridge as YB
cls = [v for v in vars(YB).values() if isinstance(v, type) and hasattr(v, "imp_auto_tick")][0]
assert "IMP_S_IXEND" in inspect.getsource(cls.imp_auto_tick)
print("IMP_S_IXEND 殺盤末段不追空 OK")
