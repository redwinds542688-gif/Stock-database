"""2026-12-23 使用者「查今天時時監控版實盤進出場有沒有問題 速度 今天有一筆沒有買到」(只讀):
列 ssm_log 引擎指令(notes / acts)、中繼結果(auto)、bridge log 裡時時監控版 / 該檔的交易紀錄,算 K 收盤 → 指令 → 送單 → 成交 各段秒數。用法:python3 ssm_live_chk.py <中繼資料夾> <日期>"""
import json, sys, os, re, glob
B, day = sys.argv[1], sys.argv[2]
jl = lambda f: [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()] if os.path.exists(f) else []
D = os.path.join(B, "engine_data", "ssm_log")
N, A, R = jl(f"{D}/{day}_notes.jsonl"), jl(f"{D}/{day}_acts.jsonl"), jl(f"{D}/{day}_auto.jsonl")
print(f"== 引擎進場指令 {len(N)} 則"); [print("  ", json.dumps(n, ensure_ascii=False)) for n in N]
print(f"== 引擎出場 / 加碼指令 {len(A)} 則"); [print("  ", json.dumps(a, ensure_ascii=False)) for a in A]
print(f"== 中繼處理結果 {len(R)} 則"); [print("  ", json.dumps(r, ensure_ascii=False)[:300]) for r in R]
L = sorted(set(glob.glob(f"{B}/**/bridge_{day}.log", recursive=True)))
print("== bridge log:", L)
codes = {str(n.get("code")) for n in N} | {str(a.get("code")) for a in A}
if L:
    for l in open(L[0], encoding="utf-8", errors="ignore"):
        l = l.rstrip()
        if "時時監控" in l or any(c and c in l for c in codes) and ("[交易]" in l or "成交" in l or "委託" in l or "拒" in l or "失敗" in l):
            print("  ", l[:260])
