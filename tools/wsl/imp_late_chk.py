"""2026-12-18 使用者「檢查一下 今天進場是否有延遲 或是因延遲太久而沒有進場的」:
在電腦中繼資料夾用收盤後的 K 重算改進版訊號,和盤中通知檔 / 自動進場紀錄 / 引擎狀態 / 中繼紀錄比對。只讀,不推、不下單。
用法:python3 imp_late_chk.py <中繼資料夾> <日期>"""
import json, sys, glob, os, re
B, day = sys.argv[1], sys.argv[2]
sys.path.insert(0, B); os.chdir(B)
import v1zk_live as Z
D = os.path.join(B, "engine_data", "imp_log")
def jl(f):
    try: return [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
    except Exception as e: print("讀不到", f, e); return []
notes = jl(f"{D}/{day}_notes.jsonl"); auto = jl(f"{D}/{day}_auto.jsonl"); trades = jl(f"{D}/{day}_trades.jsonl")
try: st = json.load(open(os.path.join(B, "engine_data", f"zk_{day}.json"), encoding="utf-8"))
except Exception as e: st = {}; print("引擎狀態讀不到", e)
S = {k: v for k, v in (st.get("sig") or {}).items() if k.startswith("改進版|")}
print(f"=== 引擎狀態 改進版 {len(S)} 則(不是 rk = 沒推的原因)")
for k, v in sorted(S.items(), key=lambda x: x[0].split("|")[2]):
    if "rk" not in v or v.get("late"): print(" ", k, v)
try: codes = json.load(open(os.path.join(B, "engine_data", f"codes_{day}.json"), encoding="utf-8"))["codes"]
except Exception: codes = None
sig = Z.imp_day(day, {}, upto="13:31", codes=codes)
print(f"=== 收盤後重算 {len(sig)} 則 vs 盤中通知 {len(notes)} 則")
nk = {(n["code"], n["sd"]): n for n in notes}; ak = {a["code"]: a for a in auto}
seen = set()
for r in sorted(sig, key=lambda r: r["t"]):
    key = (r["code"], r["sd"])
    if key in seen: continue
    seen.add(key); n = nk.get(key); a = ak.get(r["code"])
    sk = [(k, v) for k, v in S.items() if k.split("|")[1] == r["code"]]
    print(f"  {r['t']} {r['code']} {'空' if r['sd'] < 0 else '多'} {r['e']} | 盤中:" + (f"通知 t={n['t']} sent={n['sent']}" if n else "沒通知") + (f" | 自動 at={a['at']} ok={a.get('ok')} {a.get('why') or a.get('msg','')}" if a else "") + ("" if n else f" | 引擎狀態 {sk[:3]}"))
for key, n in nk.items():
    if key not in seen: print(f"  盤中有通知、收盤重算沒有:{n['t']} {n['code']} sd={n['sd']} e={n['e']}")
print(f"=== 中繼改進版委託紀錄 {len(trades)} 則"); [print(" ", json.dumps(t, ensure_ascii=False)[:160]) for t in trades[:30]]
L = sorted(glob.glob(f"/mnt/c/**/bridge_{day}.log", recursive=True))[:2] if False else sorted(set(glob.glob(f"{B}/**/bridge_{day}.log", recursive=True) + glob.glob(f"/mnt/c/Yuanta/**/bridge_{day}.log", recursive=True) + glob.glob(f"/mnt/c/Users/*/Desktop/**/bridge_{day}.log", recursive=True)))
print("=== 中繼紀錄", L)
pat = re.compile(r"秒沒成交|沒成交|改進版進場成交|進場單成交|等確認|強制進場 ")
out = []
for f in L[:1]:
    for l in open(f, encoding="utf-8", errors="ignore"):
        if pat.search(l) and not re.search(r"\[扎空|\[v1", l): out.append(l.rstrip()[:200])
print(f"  共 {len(out)} 行,列前 60"); [print(" ", l) for l in out[:60]]
