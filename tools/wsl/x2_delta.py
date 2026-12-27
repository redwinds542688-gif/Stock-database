"""2026-12-27 進場速度:改進版先算的話,IMP_SSM_X2(時時監控版 30 分內含同一分已進同檔同方向 → 加倍)裡「同一分鐘」的有幾筆(只讀)
回測每天 _imp_pick 選到的新倉(非超額、非加碼),找時時監控版同檔同方向、0~30 分前的進場,列 分鐘差。用法:python3 x2_delta.py <中繼資料夾> <日期...>"""
import sys, os, shutil, tempfile, glob
from collections import Counter
B = os.path.abspath(sys.argv[1]); SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "yuanta_bridge")
W = tempfile.mkdtemp(prefix="x2d_")
for f in glob.glob(os.path.join(SRC, "*.py")) + [os.path.join(SRC, "VERSION")]:
    if os.path.exists(f): shutil.copy(f, W)
os.makedirs(os.path.join(W, "engine_data"))
for d in ("bars_yuanta", "kline_futures"):
    if os.path.exists(os.path.join(B, d)): os.symlink(os.path.join(B, d), os.path.join(W, d))
for d in os.listdir(os.path.join(B, "engine_data")):
    if os.path.isdir(os.path.join(B, "engine_data", d)) and d not in ("imp_log", "ssm_log"): os.symlink(os.path.join(B, "engine_data", d), os.path.join(W, "engine_data", d))
for f in glob.glob(os.path.join(B, "engine_data", "codes_*.json")) + glob.glob(os.path.join(B, "engine_data", "iron_flags.json")): os.symlink(f, os.path.join(W, "engine_data", os.path.basename(f)))
sys.path.insert(0, W); os.chdir(W)
import v1zk_live as Z, ssm_live as SS
src = __import__("inspect").getsource(Z._imp_pick).replace('return {"d": day,', 'return {"sel": sel, "d": day,', 1)
exec(compile(src, "pick_sel", "exec"), Z.__dict__)
TOT = Counter(); ROWS = []
for day in sys.argv[2:]:
    r = Z.imp_bt_day(day, {}) or {}; sel = r.get("sel") or []
    C = [(str(c["code"]), int(c["sd"]), c["t"]) for c in (SS.compute(day, "13:31") or [])]
    n = 0
    for o in sel:
        if o.get("add") or o.get("pb_add") or o.get("ov"): continue
        ds = [Z.mn(o["t"]) - Z.mn(t_) for c, s_, t_ in C if c == str(o["code"]) and s_ == o["sd"] and 0 <= Z.mn(o["t"]) - Z.mn(t_) <= 30]
        if not ds: continue
        d0 = min(ds); n += 1; TOT[d0] += 1; ROWS.append((day, o["t"], o["code"], o["sd"], d0, o.get("lots")))
    print(day, "加倍", n, "筆;同一分鐘", sum(1 for x in ROWS if x[0] == day and x[4] == 0), flush=True)
print("\n== 合計 加倍", sum(TOT.values()), "筆;時時監控版比改進版早幾分鐘:", " ".join(f"{k}分 {v}" for k, v in sorted(TOT.items())))
print("同一分鐘(改進版先算就趕不上加倍)的:")
for x in ROWS:
    if x[4] == 0: print("  ", x)
shutil.rmtree(W, ignore_errors=True)
