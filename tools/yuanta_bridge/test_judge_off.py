# 判一~判十盤中關掉(2027-01-02):不算、只開 1 個工作行程、不預判;回放照算;ENGINE_JUDGE=1 可再開;主導$ / 虛擬ABC 靠的名單、寬度、加權、心跳照舊
import os, sys, pathlib, re
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H)); os.environ.pop("ENGINE_JUDGE", None)
import engine as E
E.CFG.pop("ENGINE_JUDGE", None)
assert E.judge_off() and not E.judge_off(dry=True)
E.CFG["ENGINE_JUDGE"] = "1"; assert not E.judge_off(); E.CFG.pop("ENGINE_JUDGE")
e = E.Engine.__new__(E.Engine); e.judge_off = True
it, n = e.compute(stream=True); assert list(it) == [] and n == 0
assert e.compute() == ([], 0.0, 0) and e.compute(only={("三", "2409")}) == ([], 0.0, 0)
e.codes = ["2409"]; e.rounds = []; assert list(e.order12(iter(()), "09:30")) == []
s = (H / "engine.py").read_text(encoding="utf-8"); L = s[s.index("\ndef live():"):s.index("\ndef replay(")]
for k in ("build_universe(", "set_universe(", "breadth_cached(day)", "eng.write_ix()", "eng.heartbeat(healthy", "v1zk_live.run", "write_today(", "eng.apply_refs()", "eng.sync_cloud"): assert k in L, k   # 這些照舊每分鐘做
assert "judge_off" not in L.replace("not judge_off()", "").replace("if judge_off(): log(", "")   # live 裡只影響預判和一行 log
print("OK test_judge_off")
