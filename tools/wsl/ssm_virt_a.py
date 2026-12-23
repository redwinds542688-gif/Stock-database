"""2026-12-23 18:57 使用者「改」:虛擬A = 時時監控版 20 萬分級 虛假交易,11/27 起用歷史資料重寫紀錄(只讀中繼資料)。
程式 = 本 repo 最新版 ssm_live.ssm_virt(和盤中每分鐘推 ?vssm 同一套),資料 = 電腦中繼資料夾(ZK_HERE)。
輸出 app/log_backfill_a.json(通知卡)+ app/bt_fill_a.json(明細),格式同 app/log_backfill.json / bt_fill.json(虛擬B = 改進版)。
用法:python3 ssm_virt_a.py <中繼資料夾> [起日 2026-11-27] [迄日 今天]"""
import sys, os, json, datetime as dt
B = os.path.abspath(sys.argv[1]); os.environ["ZK_HERE"] = B
R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(R, "tools", "yuanta_bridge"))
import v1zk_live as Z
import ssm_live as SS
d0 = sys.argv[2] if len(sys.argv) > 2 else "2026-11-27"
d1 = sys.argv[3] if len(sys.argv) > 3 else dt.date.today().isoformat()
fL, fB = os.path.join(R, "app", "log_backfill_a.json"), os.path.join(R, "app", "bt_fill_a.json")
L = json.load(open(fL, encoding="utf-8")) if os.path.exists(fL) else {}
BT = json.load(open(fB, encoding="utf-8")) if os.path.exists(fB) else {}
d = dt.date.fromisoformat(d0); tot = 0; n = 0
while d.isoformat() <= d1:
    day = d.isoformat(); d += dt.timedelta(days=1)
    if not (Z._bars_dir({}) / f"{day}.csv").exists(): continue
    try: v = SS.ssm_virt(day, "13:31", {}, names=Z._names(day))
    except Exception as e: print(day, "出錯", repr(e)[:200], flush=True); continue
    L[day] = v["log"]; BT[day] = v["bt"]; tot += v["total"]; n += 1
    w = sum(1 for r in v["bt"] if r["vnet"] >= 0)
    print(day, f"進場 {sum(1 for r in v['log'] if r['kind'] in ('long', 'short'))} 筆、出場 {len(v['bt'])} 筆(贏 {w})",
          f"{v['total']:+,}", "停進" + v["stop_new"] if v["stop_new"] else "", "全平" + v["close_all"] if v["close_all"] else "", flush=True)
srt = lambda o: {k: o[k] for k in sorted(o)}
json.dump(srt(L), open(fL, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
json.dump(srt(BT), open(fB, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(f"共 {n} 天 合計 {tot:+,}")
