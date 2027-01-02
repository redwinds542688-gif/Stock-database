# 虛擬F:import 不改任何設定、setup 只留凍結那套、停損一檔後不追同方向(虛擬C 預設不變)、盤中不開行程、13:26 開一次、收工推雲端
import sys, pathlib, tempfile, json, datetime
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H)); sys.path.insert(0, str(H.parent))
import v1zk_live as Z, ssm_live as S, mix_live as M
snap = lambda: {(m.__name__, k): repr(getattr(m, k)) for m in (Z, S, M) for k in dir(m) if k.split("_")[0] in ("IMP", "SSM", "VIRT", "MIX") and not callable(getattr(m, k))}
s0 = snap(); import virt_f as F; assert snap() == s0 and M.MIX_STOP_DIR is False                 # import 不動實盤設定
src = (H / "virt_f.py").read_text(encoding="utf-8"); assert "PUSH" not in src and "trader" not in src
for f in ("engine.py", "yuanta_bridge.py", "trader.py", "v1zk_live.py", "ssm_live.py", "mix_live.py"): assert "import virt_f" not in (H / f).read_text(encoding="utf-8"), f   # 只能獨立行程
assert "virt_f.py" in (H / "FILES").read_text().split()
# 停損一檔後不追同方向
c = lambda code, sd, t, e, xt, xp, v, why: {"t": xt, "title": f"✅ 名 {code} 出場", "body": f"{xt} 做{sd} {t} 進 {e} → 現價 {xp} · 1張 · 改進版", "kind": "profit" if v > 0 else "loss", "bt": 1, "vnet": v, "why": why, "typ": "新空"}
A = {"bt": [c("1", "空", "09:20", 50, "09:40", 51.5, -1600, "停損3%"), c("2", "空", "09:40", 50, "13:24", 49, 900, "13:24"), c("3", "空", "09:39", 50, "13:24", 49, 900, "13:24"), c("4", "多", "10:00", 50, "13:24", 49, -1100, "13:24")]}
n = lambda: sorted(b["title"].split()[2] for b in M.mix_day(A, {}, {})[1])
assert n() == ["1", "2", "3", "4"]                       # 虛擬C / 實盤不變
M.MIX_STOP_DIR = True; assert n() == ["1", "3", "4"]; M.MIX_STOP_DIR = False   # 09:40 停損 → 同一分鐘起不再空;反方向照做
# 開行程
Z.HERE = pathlib.Path(tempfile.mkdtemp()); (Z.HERE / "engine_data" / "mix_log").mkdir(parents=True); D = "2027-01-04"; op = []; sent = []; bad = []
class P:
    returncode = 0; done = False
    def __init__(s, a, **k): op.append((a, k))
    def poll(s): return 0 if s.done else None
    def wait(s, timeout=0): s.done = True
kw = dict(popen=P, push=lambda q, v: sent.append((q, v["total"])) or {"ok": 1}); lg = lambda *a: bad.append(a)
for h in ("09:15", "10:00", "12:00", "13:24", "13:25"): Z.vf_tick(D, h, {}, lg, **kw)
assert not op                                             # 盤中完全不算
Z.vf_tick(D, "13:26", {}, lg, **kw); Z.vf_tick(D, "13:27", {}, lg, **kw); assert len(op) == 1 and op[0][0][-2:] == [D, "13:26"]
(Z.HERE / "engine_data" / "mix_log" / f"{D}_virt_f.json").write_text(json.dumps({"d": D, "log": [], "bt": [], "total": 5}))
Z.vf_tick(D, "13:31", {}, lg, final=True, **kw); Z.vf_tick(D, "13:31", {}, lg, final=True, **kw)
assert sent == [("vmxf=push", 5)] and len(op) == 1 and not bad, (sent, bad)
Z._VF.update(p=None, hm=None); Z.vf_tick(D, "13:26", {"ENGINE_VF": "0"}, lg, **kw); assert len(op) == 1
# 凍結設定(放最後:會改這個行程的設定)
F.setup(Z, S, M); assert Z.IMP_NL_FUTK is None and Z.IMP_NS_MKT is None and Z.IMP_BAO_A16 and S.VIRT_BAO_B1 and Z.IMP_BT_AMT == 5000000 and Z.IMP_SSM_X2 == 1 and M.MIX_STOP_DIR
print("OK test_virt_f")
