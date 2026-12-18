"""2026-12-19 使用者「檢查最新規則 進出場 通知」:改進版速多 / 速空(imp_fast_day)盤中逐分鐘算 vs 收盤後算是否一致(只讀)。
盤中引擎每輪用 upto = 現在分鐘、只看已收完的 K;收盤後回測 / 虛擬用整天。兩邊的訊號(檔、方向、分鐘、價)要一樣、且盤中在訊號那根收完的下一分鐘就出現。
另外跑 imp_bt_day 列出當天主導$ 選到的單(含加碼)。用法:python3 imp_fast_chk.py <中繼資料夾> <日期...>"""
import sys, os, json, time
B = sys.argv[1]; sys.path.insert(0, B); os.chdir(B)
import v1zk_live as Z
def hm(m): return f"{m // 60:02d}:{m % 60:02d}"
for day in sys.argv[2:]:
    t0 = time.time()
    full = Z.imp_fast_day(day, {})
    F = {(r["code"], r["sd"]): r for r in full}
    first = {}; extra = []
    for m in range(9 * 60 + 16, 12 * 60 + 1):
        for r in Z.imp_fast_day(day, {}, upto=hm(m)):
            k = (r["code"], r["sd"])
            if k in first: continue
            first[k] = (hm(m), r)
            if k not in F or F[k]["t"] != r["t"] or abs(F[k]["e"] - r["e"]) > 1e-9: extra.append((hm(m), r))
    late = [(k, first[k][0], F[k]["t"]) for k in F if k in first and Z.mn(first[k][0]) - Z.mn(F[k]["t"]) != 1]
    miss = [k for k in F if k not in first and F[k]["t"] < "11:59"]
    print(f"\n==== {day} 速單:收盤後 {len(full)} 則(多 {sum(1 for r in full if r['sd'] > 0)} 空 {sum(1 for r in full if r['sd'] < 0)})· 盤中逐分鐘 {len(first)} 則 · 耗時 {time.time() - t0:.0f} 秒")
    print(f"  盤中有、收盤後不同或沒有:{len(extra)}"); [print("   !", m, r) for m, r in extra[:15]]
    print(f"  不是下一分鐘就出現:{len(late)}"); [print("   !", x) for x in late[:15]]
    print(f"  收盤後有、盤中沒出現:{len(miss)}"); [print("   !", F[k]) for k in miss[:15]]
    for r in sorted(full, key=lambda r: r["t"]): print(f"   {r['t']} {r['code']} {'速多' if r['sd'] > 0 else '速空'} {r['e']}" + (f"(訊號 {r['sig']})" if r.get("sig") != r["t"] else ""))
    try:
        bt = Z.imp_bt_day(day, {})
        if bt:
            print(f"  主導$ 選單(imp_bt_day)合計 {bt.get('total', 0):+,}")
            for c in sorted([c for c in bt["log"] if c["kind"] in ("long", "short")], key=lambda c: c["t"]): print("   ", c["t"], c["title"], "|", c["body"])
    except Exception as e: print("  imp_bt_day 出錯", repr(e))
