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
# 虛擬G:影子單佔位但不算成績、影子單停損不算停損
A["bt"][1]["title"] = "✅ 名 2 出場"; M.MIX_PASS = {("A", "2", -1, "09:40"), ("A", "3", -1, "09:39")}; M.MIX_STOP_DIR = True
assert n() == ["2", "3"]                                   # 1 被過濾(影子)→ 它的停損不擋 2;4 被過濾
big = {"bt": [c("%d" % i, "空", "09:%d" % (20 + i), 190, "13:24", 189, 10, "13:24") for i in range(16)]}
M.MIX_PASS = None; M.MIX_STOP_DIR = False; full = len(M.mix_day(big, {}, {})[1]); assert full == 12   # 同時 12 檔滿
M.MIX_PASS = {("A", str(i), -1, "09:%d" % (20 + i)) for i in range(2, 16)}
assert len(M.mix_day(big, {}, {})[1]) == 10                # 擋掉 2 筆、空位不補人(會補位的話還是 12)
M.MIX_PASS = None; import virt_g as G; assert snap() == s0 and "virt_g.py" in (H / "FILES").read_text().split()
# 開行程:盤中不開、13:26 起 F → G 一個一個來、收工推雲端
Z.HERE = pathlib.Path(tempfile.mkdtemp()); ML = Z.HERE / "engine_data" / "mix_log"; ML.mkdir(parents=True); D = "2027-01-04"; op = []; sent = []; bad = []; T = [0.0]
class P:
    returncode = 0
    def __init__(s, a, **k): op.append(a); s.a = a; s.done = False; assert sum(1 for _ in [s]) == 1
    def poll(s): return 0 if s.done else None
    def fin(s):
        s.done = True; t = "_virt_f" if "virt_f.py" in s.a[3] else "_virt_g"; (ML / f"{D}{t}.json").write_text(json.dumps({"d": D, "log": [], "bt": [], "total": 5 if t == "_virt_f" else 7}))
    def wait(s, timeout=0): s.fin()
    def kill(s): s.done = True
kw = dict(popen=P, push=lambda q, v: sent.append((q, v["total"])) or {"ok": 1}, now=lambda: T[0]); lg = lambda *a: bad.append(a) if "算完" not in str(a) else None
for h in ("09:15", "10:00", "12:00", "13:24", "13:25"): Z.vf_tick(D, h, {}, lg, **kw)
assert not op                                             # 盤中完全不算
Z.vf_tick(D, "13:26", {}, lg, **kw); Z.vf_tick(D, "13:27", {}, lg, **kw); assert len(op) == 1 and op[0][3].endswith("virt_f.py")   # F 還沒好,G 不開
Z._VF["p"].fin(); Z.vf_tick(D, "13:28", {}, lg, **kw); assert len(op) == 2 and op[1][3].endswith("virt_g.py") and sent == [("vmxf=push", 5)]
Z.vf_tick(D, "13:31", {}, lg, final=True, **kw); assert sent == [("vmxf=push", 5), ("vmxg=push", 7)] and Z._VF["p"] is None
Z.vf_tick(D, "13:31", {}, lg, final=True, **kw); assert len(op) == 2 and len(sent) == 2 and not bad, (op, sent, bad)
Z._VF.update(p=None, done={}); Z.vf_tick(D, "13:26", {"ENGINE_VF": "0"}, lg, **kw); assert len(op) == 2
# 凍結設定(放最後:會改這個行程的設定)
F.setup(Z, S, M); assert Z.IMP_NL_FUTK is None and Z.IMP_NS_MKT is None and Z.IMP_BAO_A16 and S.VIRT_BAO_B1 and Z.IMP_BT_AMT == 5000000 and Z.IMP_SSM_X2 == 1 and M.MIX_STOP_DIR
print("OK test_virt_f")
