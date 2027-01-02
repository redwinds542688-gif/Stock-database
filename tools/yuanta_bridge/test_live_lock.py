# 即時成績鎖:收盤後第一份鎖住、重開不蓋;tools/live_final.py 已有的不動、太晚更新的不收、現價 0 標壞
import sys, pathlib, tempfile, datetime, json
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H)); sys.path.insert(0, str(H.parent))
import v1zk_live as Z, ssm_live as S, mix_live as M, live_final as L
Z.HERE = pathlib.Path(tempfile.mkdtemp()); D = "2027-01-04"; at = lambda h: datetime.datetime.fromisoformat(f"{D}T{h}:00")
f = lambda h, n, k="A": Z.live_lock(D, k, {"total": n}, at(h))
assert f("13:20", 1) == ({"total": 1}, False) and f("13:31", 2) == ({"total": 2}, False)      # 盤中不動
assert not (Z.HERE / "engine_data" / "live_log").exists()
assert f("13:32", 3) == ({"total": 3}, False)                                                # 收盤第一份:鎖
assert f("13:33", 4) == ({"total": 3}, True) and f("20:00", 5) == ({"total": 3}, True)        # 之後都回鎖住那份
assert f("20:00", 6, "B") == ({"total": 6}, False) and not (Z.HERE / "engine_data/live_log" / f"{D}_B.json").exists()   # 太晚才第一次算:不鎖
assert Z.live_lock("2026-12-31", "A", {"total": 7}, at("20:00")) == ({"total": 7}, False)     # 回放舊日子不受影響
assert Z.live_lock(D, "A", None, at("13:33")) == (None, False)
# 三個推送函式:重開後(鎖過)不再推
class N(datetime.datetime):
    cur = at("13:32")
    @classmethod
    def now(cls, tz=None): return cls.cur
real = Z.datetime; Z.datetime = type("X", (), {"datetime": N, "timedelta": datetime.timedelta, "date": datetime.date})
sent = []; Z.PUSH = lambda q, d: sent.append((q, d.get("total"))) or {"ok": 1}; val = [10]
Z.HERE = pathlib.Path(tempfile.mkdtemp())
for s_ in ("imp_log", "ssm_log"): (Z.HERE / "engine_data" / s_).mkdir(parents=True)
Z.imp_virt = lambda *a, **k: {"total": val[0], "log": [], "bt": []}; S.ssm_virt = lambda *a, **k: {"total": val[0], "log": [], "bt": []}
Z.imp_tri_ctx = lambda *a: [0] * 5; Z.read_bars = lambda *a, **k: {}; bad = []
lg = lambda *a: bad.append(a)
def rnd():
    a = Z.imp_virt_push(D, "13:31", {}, lg); b = S.ssm_virt_push(D, "13:31", {}, lg); M.mix_virt_push(D, "13:31", a, b, lg); return a, b
rnd(); assert [q for q, _ in sent] == ["vimp=push", "vssm=push", "vmix=push"] and not bad, (sent, bad)
assert len(list((Z.HERE / "engine_data/live_log").glob("*.json"))) == 3
val[0] = 99; N.cur = at("21:00"); Z._VIMP.update(d=None, sig=None); S._VSSM.update(d=None, sig=None); M._VMIX.update(d=None, sig=None)
a, b = rnd(); assert len(sent) == 3 and a["total"] == b["total"] == 10 and not bad, (sent, bad)
Z.datetime = real
# live_final
db = {"A": {}, "B": {}, "C": {}}; c = lambda v, x="現價 9": {"vnet": v, "body": f"13:24 做空 09:17 進 10 → {x} · 1張", "title": "t"}
assert L.add(db, "A", D, [c(5), c(-3)], D + " 13:25") and {k: db["A"][D][k] for k in ("net", "n", "w", "gp", "gl")} == dict(net=2, n=2, w=1, gp=5, gl=3)
assert not L.add(db, "A", D, [c(999)], D + " 13:25") and db["A"][D]["net"] == 2
assert not L.add(db, "B", D, [c(1)], D + " 20:00") and not L.add(db, "B", D, [c(1)], "2027-01-05 13:25")
assert L.add(db, "B", D, [c(1, "現價 0")], D + " 12:20") and db["B"][D]["bad"]
print("OK test_live_lock")
