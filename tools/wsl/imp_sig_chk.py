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
FL = lambda r: (bool(r.get("nw")), bool(r.get("ob")), str(r.get("dly") or ""))
try: BF = json.load(open(os.path.join(APP, "bt_fill.json"), encoding="utf-8"))
except Exception: BF = {}
DISP = os.environ.get("DISP_ONLY") == "1"   # 只查顯示(App 虛擬卡 vs 現行回測)
for day in sys.argv[3:]:
    t0 = time.time(); full = [] if DISP else Z.imp_day(day, {})
    G = lambda L: {k: sorted((round(r["e"], 4), FL(r), str(r.get("sig"))) for r in L if (r["code"], r["sd"], r["t"]) == k) for k in {(r["code"], r["sd"], r["t"]) for r in L}}
    F = G(full)   # 同一檔同一分鐘可能兩則(例:等破低等到的 + 當分鐘新訊號)→ 整組比
    first = {}; extra = []
    for m in ([] if DISP else range(9 * 60 + 1, 13 * 60 + 31)):
        cur = G(Z.imp_day(day, {}, upto=hm(m)))
        for k, v in cur.items():
            if k in first: continue
            first[k] = hm(m)
            if F.get(k) != v: extra.append((hm(m), k, v, F.get(k)))
    late = [(k, first[k]) for k in F if k in first and Z.mn(first[k]) - Z.mn(k[2]) != 1]
    miss = [(k, F[k]) for k in F if k not in first]
    print(f"\n==== {day} 訊號:收盤後 {len(full)} 則({len(F)} 組) · 盤中逐分鐘 {len(first)} 則 · 費時 {time.time() - t0:.0f} 秒")
    print(f"  盤中有、收盤後不同或沒有:{len(extra)}"); [print("   !!", m, k, v, "| 收盤後", f) for m, k, v, f in extra[:12]]
    print(f"  不是下一分鐘就出現:{len(late)}"); [print("   !!", x) for x in late[:12]]
    print(f"  收盤後有、盤中沒出現:{len(miss)}"); [print("   !!", r) for r in miss[:12]]
    try:
        bt = Z.imp_bt_day(day, {}) or {}
        cards = [c for c in (BF.get(day) or []) if c.get("bt") and c.get("vnet") is not None]
        s_app = sum(int(c["vnet"]) for c in cards)
        print(f"  顯示:App 虛擬 {len(cards)} 張出場卡 合計 {s_app:+,} · 現行規則回測 {bt.get('total', 0):+,}" + ("" if s_app == bt.get("total", 0) else "  !! 不一樣"))
        if s_app != bt.get("total", 0):   # 列出哪幾張不一樣(用賺賠金額比)
            from collections import Counter
            a_ = Counter(int(c["vnet"]) for c in cards); b_ = Counter(int(r["vnet"]) for r in bt.get("bt") or [])
            for c in cards:
                if (a_ - b_).get(int(c["vnet"])): print("   !! App 有、回測沒有:", c.get("t"), c.get("title"), c["vnet"])
            for r in bt.get("bt") or []:
                if (b_ - a_).get(int(r["vnet"])): print("   !! 回測有、App 沒有:", {k: r.get(k) for k in ("t", "code", "name", "sd", "e", "x", "lots", "why", "vnet") if k in r})
    except Exception as e: print("  顯示 檢查出錯:", repr(e))
