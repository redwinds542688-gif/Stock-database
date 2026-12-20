"""2026-12-20 使用者「測 新規則 進出場 訊號 速度 同步 顯示 是否正確」(只讀):
① 訊號同步:改進版 imp_day(原多 / 原空 / 新多 / 新空,含 ob / dly 旗標)盤中逐分鐘(upto = 現在分鐘)算 vs 收盤後整天算:檔、方向、分鐘、價、旗標要一樣,且在訊號 K 收完的下一分鐘就出現。
② 顯示:App 虛擬卡(app/bt_fill.json,bt=1 出場卡)每天合計 vs 現行規則 imp_bt_day 合計。用法:python3 imp_sig_chk.py <中繼資料夾> <repo app 資料夾> <日期...>"""
import sys, os, json, time, shutil, tempfile, glob
B = os.path.abspath(sys.argv[1]); APP = os.path.abspath(sys.argv[2]); SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "yuanta_bridge")
W = tempfile.mkdtemp(prefix="impsig_")   # 程式 = repo 最新版(週一要跑的),資料 = 中繼資料夾(唯讀連結)
for f in glob.glob(os.path.join(SRC, "*.py")): shutil.copy(f, W)
os.makedirs(os.path.join(W, "engine_data", "imp_log"))
for d in ("bars_yuanta", "kline_futures"): os.symlink(os.path.join(B, d), os.path.join(W, d))
for d in os.listdir(os.path.join(B, "engine_data")):
    if d != "imp_log" and os.path.isdir(os.path.join(B, "engine_data", d)): os.symlink(os.path.join(B, "engine_data", d), os.path.join(W, "engine_data", d))
for f in glob.glob(os.path.join(B, "engine_data", "codes_*.json")) + glob.glob(os.path.join(B, "engine_data", "iron_flags.json")): os.symlink(f, os.path.join(W, "engine_data", os.path.basename(f)))
sys.path.insert(0, W); os.chdir(W)
import v1zk_live as Z
def hm(m): return f"{m // 60:02d}:{m % 60:02d}"
FL = lambda r: (bool(r.get("nw")), bool(r.get("ob")), r.get("dly") or None)
try: BF = json.load(open(os.path.join(APP, "bt_fill.json"), encoding="utf-8"))
except Exception: BF = {}
for day in sys.argv[3:]:
    t0 = time.time(); full = Z.imp_day(day, {})
    F = {(r["code"], r["sd"], r["t"]): r for r in full}
    first = {}; extra = []
    for m in range(9 * 60 + 1, 13 * 60 + 31):
        for r in Z.imp_day(day, {}, upto=hm(m)):
            k = (r["code"], r["sd"], r["t"])
            if k in first: continue
            first[k] = hm(m)
            if k not in F or abs(F[k]["e"] - r["e"]) > 1e-9 or FL(F[k]) != FL(r): extra.append((hm(m), r, F.get(k)))
    late = [(k, first[k]) for k in F if k in first and Z.mn(first[k]) - Z.mn(k[2]) != 1]
    miss = [F[k] for k in F if k not in first]
    print(f"\n==== {day} 訊號:收盤後 {len(full)} 則 · 盤中逐分鐘 {len(first)} 則 · 費時 {time.time() - t0:.0f} 秒")
    print(f"  盤中有、收盤後不同或沒有:{len(extra)}"); [print("   !!", m, r, "| 收盤後", f) for m, r, f in extra[:12]]
    print(f"  不是下一分鐘就出現:{len(late)}"); [print("   !!", x) for x in late[:12]]
    print(f"  收盤後有、盤中沒出現:{len(miss)}"); [print("   !!", r) for r in miss[:12]]
    try:
        bt = Z.imp_bt_day(day, {}) or {}
        cards = [c for c in (BF.get(day) or []) if c.get("bt") and c.get("vnet") is not None]
        s_app = sum(int(c["vnet"]) for c in cards)
        print(f"  顯示:App 虛擬 {len(cards)} 張出場卡 合計 {s_app:+,} · 現行規則回測 {bt.get('total', 0):+,}" + ("" if s_app == bt.get("total", 0) else "  !! 不一樣"))
    except Exception as e: print("  顯示 檢查出錯:", repr(e))
