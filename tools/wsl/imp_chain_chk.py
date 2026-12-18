"""2026-12-18 使用者「檢查最新規則 進出場 通知 有沒有問題」:改進版實盤一天的進場 / 出場 / 通知對帳(只讀,不推、不下單)。
用法:python3 imp_chain_chk.py <中繼資料夾> <日期...>
① 每則改進版通知:實際元大進出(trades.jsonl)vs 規則模擬出場(imp_sim,和 trader 同一套)→ 列出場時間差 >1 分或價差 >1 檔的
② 通知:notes 有 card 的(成交後才推)vs 中繼紀錄「推監控區通知」、推失敗、通知出錯
③ 中繼紀錄裡的錯誤 / Traceback / !! 行"""
import json, sys, os, re, glob
B = sys.argv[1]; sys.path.insert(0, B); os.chdir(B)
import v1zk_live as Z
def jl(f):
    try: return [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
    except Exception: return []
for day in sys.argv[2:]:
    D = os.path.join(B, "engine_data", "imp_log"); notes = jl(f"{D}/{day}_notes.jsonl")
    print(f"\n======== {day} 改進版:通知 {len(notes)} 則(有 card {sum(1 for n in notes if n.get('card'))})")
    try: rows, txt = Z.imp_review(day, {})
    except Exception as e: rows, txt = [], f"imp_review 出錯 {e!r}"
    print(" ", txt)
    bad = 0
    for r in rows:
        s, re_ = r.get("sim") or {}, r.get("real") or {}
        tag = f"{r['t']} {r['code']} {'空' if int(r['sd']) < 0 else '多'} {r['e']}"
        if not r["did"]: continue
        if re_.get("pending"): print(f"  ? {tag} 有進場、找不到出場紀錄"); bad += 1; continue
        x_r = re_.get("x"); why_r = re_.get("why", "")
        dx = abs(float(x_r) - float(s.get("x", 0))) if x_r and s else 99
        tk = Z.tick(float(r["e"]))
        flag = "" if dx <= tk + 1e-9 else "  ← 出場價和規則模擬不同"
        if flag: bad += 1
        print(f"  {tag} | 實際 進 {re_.get('e')} 出 {x_r} {why_r} {re_.get('lots')}張 {re_.get('net'):+,} | 規則模擬 出 {s.get('xt')} {s.get('x')} {s.get('why')}{flag}")
    print(f"  出場和規則不同 / 缺出場:{bad} 筆(手動預掛平倉、滑價會造成差異,另看中繼紀錄)")
    L = sorted(set(glob.glob(f"{B}/**/bridge_{day}.log", recursive=True) + glob.glob(f"/mnt/c/Yuanta/**/bridge_{day}.log", recursive=True)))
    if not L: print("  中繼紀錄找不到"); continue
    lines = [l.rstrip() for l in open(L[0], encoding="utf-8", errors="ignore")]
    pushed = [l for l in lines if "改進版進場成交" in l]; fail = [l for l in lines if "改進版成交通知推手機失敗" in l or "改進版成交通知出錯" in l]
    print(f"  通知:進場成交後推監控區 {len(pushed)} 則 · 推失敗 / 出錯 {len(fail)} 行")
    for l in fail[:10]: print("   !", l[:200])
    ex = [l for l in lines if re.search(r"\[交易\].*(平倉成交|出場成交|已平倉)", l)]
    print(f"  中繼平倉相關 {len(ex)} 行(前 25)"); [print("   ", l[:190]) for l in ex[:25]]
    err = [l for l in lines if re.search(r"Traceback|Error|錯誤|出錯|!!", l) and not re.search(r"\[扎空|\[v1", l)]
    print(f"  中繼錯誤 / !! 行 {len(err)}(前 25)"); [print("   ", l[:190]) for l in err[:25]]
