"""2026-12-27 查回測 _imp_pick 某檔某時間的訊號走到哪一行被擋(只讀):python3 pick_trace.py <中繼資料夾> <日期> <代號> [時間]"""
import sys, os, shutil, tempfile, glob, linecache
B = os.path.abspath(sys.argv[1]); SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "yuanta_bridge")
W = tempfile.mkdtemp(prefix="trc_")
for f in glob.glob(os.path.join(SRC, "*.py")) + [os.path.join(SRC, "VERSION")]:
    if os.path.exists(f): shutil.copy(f, W)
os.makedirs(os.path.join(W, "engine_data"))
for d in ("bars_yuanta", "kline_futures"):
    if os.path.exists(os.path.join(B, d)): os.symlink(os.path.join(B, d), os.path.join(W, d))
for d in os.listdir(os.path.join(B, "engine_data")):
    if os.path.isdir(os.path.join(B, "engine_data", d)) and d not in ("imp_log", "ssm_log"): os.symlink(os.path.join(B, "engine_data", d), os.path.join(W, "engine_data", d))
for f in glob.glob(os.path.join(B, "engine_data", "codes_*.json")) + glob.glob(os.path.join(B, "engine_data", "iron_flags.json")): os.symlink(f, os.path.join(W, "engine_data", os.path.basename(f)))
sys.path.insert(0, W); os.chdir(W)
import v1zk_live as Z
day, code = sys.argv[2], sys.argv[3]; T0 = sys.argv[4] if len(sys.argv) > 4 else None
FN = Z._imp_pick.__code__; FILE = FN.co_filename; TR = []
import inspect as _I
_src, _l0 = _I.getsourcelines(Z._imp_pick); LOOP = [_l0 + next(i for i, l in enumerate(_src) if "while ci < len(cand)" in l)]
def tr(frame, ev, arg):
    if frame.f_code is not FN: return None
    def ln(fr, ev2, a2):
        if ev2 == "line":
            x = fr.f_locals.get("x")
            if isinstance(x, dict) and str(x.get("code")) == code and (T0 is None or x.get("t") == T0) and fr.f_locals.get("_xid") != ("done", id(x)):
                TR.append((x.get("t"), x.get("sd"), bool(x.get("fast")), bool(x.get("nw")), fr.f_lineno, id(x)))
        return ln
    return ln
cand_all = []
_orig = Z._imp_pick
def wrap(day_, cand, TB, names):
    cand_all.extend(c for c in cand if str(c["code"]) == code); return _orig(day_, cand, TB, names)
Z._imp_pick = wrap
sys.settrace(tr); r = Z.imp_bt_day(day, {}); sys.settrace(None)
print("候選(進 _imp_pick 的訊號):", [(c["t"], c["sd"], c.get("e"), "速" if c.get("fast") else "新" if c.get("nw") else "原") for c in cand_all])
seen = {}
for k in TR:   # 每則訊號:從被拿出來那行開始,到迴圈回頭(下一則)為止
    L = seen.setdefault(k[5], [k[:4], [], False])
    if L[2]: continue
    if L[1] and k[4] == LOOP[0]: L[2] = True; continue
    L[1].append(k[4])
for (t, sd, f, nw), lines, _ in seen.values():
    lines = [l for l in lines if l > LOOP[0]]
    print(f"\n== {code} {t} {'多' if sd > 0 else '空'} {'速' if f else '新' if nw else '原'}:這則走過 {len(lines)} 行,最後 6 行(最後一行 = 被擋 / 選上的地方):")
    for l in lines[-6:]: print(f"   {l}: {linecache.getline(FILE, l).strip()[:170]}")
sel = [o for o in (r or {}).get("bt", []) if str(o.get("code")) == code]
print("\n回測結果這檔:", [(o.get("t"), o.get("kind"), o.get("vnet")) for o in sel][:6])
shutil.rmtree(W, ignore_errors=True)
