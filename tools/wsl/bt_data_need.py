"""2026-12-05 使用者「電腦回測需要什麼資料 也一併補齊 存放在電腦裡」:
盤點回測(bt29 / sim_day / allsig / phone_sim_cmp / engine_share_cmp)要用的每一類資料,在電腦三個地方各有哪幾天:
  GitHub 那份(~/bt/Stock-database,回測預設 STOCKDB)、中繼資料夾(/mnt/c/Yuanta/bridge)、資料主庫(~/data)
→ 中繼有、GitHub 那份沒有 / 比較少的 → 複製到 ~/data/fill/<類別>/(只加不刪,不動 git 的檔),報告寫清楚哪幾天可補、哪幾天三邊都沒有(補不回來)。
另外檢查:phone_sim 要的 chromium、凍結資料 d25、寬度來源、休市表。結果:~/data/fill/REPORT.txt + 印出(bt_jobd 收進 done 摘要)。
只讀 + 複製,不下單、不連元大、不推 GitHub。用法:python3 bt_data_need.py [起日,預設 2026-10-06]"""
import csv, datetime, glob, json, os, shutil, sys

HOME = os.path.expanduser("~"); SD = os.environ.get("STOCKDB", os.path.join(HOME, "bt", "Stock-database"))
SL = os.environ.get("BT_LOGIC", os.path.join(HOME, "bt", "stock-logic")); BR = os.environ.get("BT_BRIDGE", "/mnt/c/Yuanta/bridge")
DATA = os.environ.get("BT_DATA", os.path.join(HOME, "data")); FILL = os.path.join(DATA, "fill")
D0 = sys.argv[1] if len(sys.argv) > 1 else "2026-10-06"
TODAY = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)).date().isoformat()
out = []
def P(*a): s = " ".join(str(x) for x in a); out.append(s); print(s, flush=True)


def tally(d, by_code=False):
    """資料夾裡所有 csv:{日期: 列數}(by_code → {日期: 檔數});檔名有日期就用檔名,否則讀 date 欄"""
    R = {}
    if not os.path.isdir(d): return None
    for f in glob.glob(os.path.join(d, "**", "*.csv"), recursive=True):
        b = os.path.basename(f)[:-4]
        try:
            if len(b) >= 10 and b[4] == "-" and b[7] == "-":
                n = sum(1 for _ in open(f, encoding="utf-8", errors="ignore")) - 1
                if by_code:
                    codes = {r.get("code") for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore"))}; n = len(codes)
                R[b[:10]] = R.get(b[:10], 0) + max(n, 0)
            else:
                seen = set()
                for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
                    dd = (r.get("date") or "")[:10]
                    if not dd: continue
                    if by_code:
                        if dd not in seen: seen.add(dd); R[dd] = R.get(dd, 0) + 1
                    else: R[dd] = R.get(dd, 0) + 1
        except Exception: pass
    return R


def files_by_day(d, pat="*"):
    if not os.path.isdir(d): return None
    R = {}
    for f in glob.glob(os.path.join(d, "**", pat), recursive=True):
        b = os.path.basename(f)
        for i in range(len(b) - 9):
            s = b[i:i + 10]
            if s[4:5] == "-" and s[7:8] == "-" and s[:4].isdigit(): R[s] = R.get(s, 0) + 1; break
    return R


# 交易日:休市表 + 加權有資料的日子
try: H = json.load(open(os.path.join(SL, "backtest", "tools", "breadth_src", "holidays.json")))
except Exception: H = {}
ix = tally(os.path.join(SD, "kline_index", "TAIEX")) or {}
days = []; dd = datetime.date.fromisoformat(D0)
while dd.isoformat() <= TODAY:
    k = dd.isoformat()
    if dd.weekday() < 5 and k not in H and (k < TODAY or k in ix): days.append(k)
    dd += datetime.timedelta(days=1)
P(f"== 回測資料盤點 {D0}~{days[-1] if days else '-'}:{len(days)} 個交易日(休市表 {len(H)} 天)==")

# (類別, GitHub 那份, 中繼, 門檻, by_code, 說明)
KINDS = [
    ("台指期 1 分 K", os.path.join(SD, "kline_futures", "TXF"), os.path.join(BR, "kline_futures", "TXF"), 280, False, "⑧ / 判十量比 / ⑨ 量能"),
    ("加權 1 分 K", os.path.join(SD, "kline_index", "TAIEX"), None, 260, False, "⑧ 備援 / 六4 / 七2 / 七3"),
    ("大盤每分鐘量", os.path.join(SD, "kline_index", "MKTVOL"), os.path.join(BR, "kline_mktvol"), 260, False, "七2 大盤量比"),
    ("個股元大 1 分 K(檔數)", os.path.join(SD, "kline_yuanta"), os.path.join(BR, "kline_yuanta"), 100, True, "所有判別式"),
    ("個股擴大範圍 1 分 K(檔數)", None, os.path.join(BR, "kline_yuanta_wide"), 500, True, "名單外樣本(只在電腦)"),
]
fills = {}
for name, g, b, th, bc, why in KINDS:
    G = tally(g, bc) if g else None; B = tally(b, bc) if b else None
    miss, can, short = [], [], []
    for d in days:
        gv = (G or {}).get(d, 0); bv = (B or {}).get(d, 0)
        if gv >= th: continue
        if bv >= th or bv > gv: can.append(f"{d}(GitHub {gv} / 中繼 {bv})")
        elif gv or bv: short.append(f"{d}({max(gv, bv)})")
        else: miss.append(d)
    if g is None and B is not None:   # 只在電腦的資料:報缺哪天就好
        miss = [d for d in days if (B or {}).get(d, 0) < th and d >= min(B or {TODAY: 0})]; can = []
    P(f"- {name}【{why}】GitHub {'無' if G is None else len(G)} 天、中繼 {'無' if B is None else len(B)} 天;"
      + ("全部齊" if not (miss or can or short) else f"中繼可補 {len(can)}、不足 {len(short)}、都沒有 {len(miss)}"))
    for lab, L in (("  中繼可補", can), ("  不足", short), ("  都沒有", miss)):
        if L: P(lab + ":" + "、".join(L[:40]) + (" …" if len(L) > 40 else ""))
    if can and b: fills[name] = (b, [c[:10] for c in can])

# 名單 / 寬度 / 盤中寬度 / 元大參考價 / 加權元大版
def have(path_fmt, lab, since=None):
    m = [d for d in days if (since is None or d >= since) and not os.path.exists(path_fmt.format(d=d))]
    P(f"- {lab}:" + ("全部齊" if not m else f"缺 {len(m)} 天:" + "、".join(m[:30])))
have(os.path.join(SL, "backtest", "tools", "cache", "pool_{d}.json"), "名單(cache/pool)")
have(os.path.join(SD, "worker_archive", "breadth", "{d}.json"), "盤中寬度 worker_archive(回測寬度 11/02 起)", "2026-11-02")
for nm in ("breadth_yuanta.json", "mktavg_yuanta.json"):
    try: S = json.load(open(os.path.join(SL, "backtest", "tools", "breadth_src", nm)))
    except Exception: S = {}
    m = [d for d in days if d < "2026-11-02" and not S.get(d)]
    P(f"- {nm}(11/02 以前的寬度):" + ("全部齊" if not m else f"缺 {len(m)} 天:" + "、".join(m)))
rb = files_by_day(os.path.join(BR, "engine_data"), "ref_*.json") or {}
rg = files_by_day(os.path.join(SD, "kline_yuanta", "_ref")) or {}
P(f"- 元大參考價(中繼 engine_data/ref_、GitHub kline_yuanta/_ref):中繼 {len(rb)} 天、GitHub {len(rg)} 天(12/05 查到從來沒存成功,週一 12/07 修)")
ixb = files_by_day(os.path.join(BR, "engine_data"), "ix*") or {}
P(f"- 加權元大版(中繼 engine_data/ix*):{len(ixb)} 天" + (f",最早 {min(ixb)}" if ixb else ""))
tk = files_by_day(os.path.join(BR, "ticks_yuanta")) or {}
P(f"- 逐筆 ticks_yuanta:{len(tk)} 天" + (f"({min(tk)}~{max(tk)})" if tk else "") + ";缺:" + ("、".join(d for d in days if tk and d >= min(tk) and d not in tk) or "無"))

# 比對要的環境
d25 = os.path.join(SL, "backtest", "data_frozen", "d25", "kline_days")
P(f"- 凍結資料 d25(phone_sim):{len(glob.glob(os.path.join(d25, '*.tar.gz')))} 天")
ch = glob.glob(os.path.join(HOME, ".cache", "ms-playwright", "chromium*"))
P(f"- phone_sim 用的 chromium:{'有 ' + os.path.basename(ch[0]) if ch else '沒有 → 要 ~/bt/venv/bin/python -m playwright install --with-deps chromium'}")
P(f"- 資料主庫 ~/data:" + ", ".join(f"{x} {'有' if os.path.isdir(os.path.join(DATA, x)) else '沒有'}" for x in ("github", "stock-logic", "bridge", "daily")))

# 補:中繼有、GitHub 那份沒有的那幾天 → ~/data/fill/<類別>/(只加不刪)
n = 0
for name, (b, ds) in fills.items():
    dst = os.path.join(FILL, name.split("(")[0].replace(" ", "_")); os.makedirs(dst, exist_ok=True)
    for f in glob.glob(os.path.join(b, "**", "*.csv"), recursive=True):
        rel = os.path.relpath(f, b); bn = os.path.basename(f)
        hit = any(d in bn for d in ds)
        if not hit and not (bn[:4].isdigit() and bn[4] == "-"):   # 週檔 / 代號檔:裡面有那幾天才複製
            try: hit = any((r.get("date") or "")[:10] in ds for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")))
            except Exception: hit = False
        if hit:
            t = os.path.join(dst, rel); os.makedirs(os.path.dirname(t), exist_ok=True)
            if not os.path.exists(t) or os.path.getsize(t) < os.path.getsize(f): shutil.copy2(f, t); n += 1
P(f"== 已補進 ~/data/fill:{n} 個檔({', '.join(fills) or '沒有要補的'})==")
os.makedirs(FILL, exist_ok=True)
open(os.path.join(FILL, "REPORT.txt"), "w", encoding="utf-8").write("\n".join(out) + "\n")
