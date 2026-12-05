"""2026-11-03 使用者「那就放在開放的空間」:每天收盤後把當天盤中真的發過的進場訊息存一份到公開庫(live_entries.json),
   給事後重算的虛擬交易(額度版)對照「盤中有沒有發進場訊息」。
   只存 股票代號|多空|判別式,不存時間、價格(外人看不出判別式規則)。金鑰 YT_PUSH_KEY 只從環境變數讀(GitHub Secrets),不印出來。
   沒存過的日子(最近 45 天的平日)會一起補;今天每次都重抓。"""
import datetime, json, os, re, sys, urllib.request

URL = "https://twse-proxy.redwinds542688.workers.dev/?log=get&d="
KEY = os.environ.get("YT_PUSH_KEY", "")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "live_entries.json")
if not KEY: print("沒有 YT_PUSH_KEY,略過"); sys.exit(0)

def get(d):
    req = urllib.request.Request(URL + d, headers={"X-Push-Key": KEY, "User-Agent": "live-entries"})
    with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read().decode("utf-8"))

try: DB = json.load(open(OUT, encoding="utf-8"))
except Exception: DB = {}
# 2026-12-05 使用者「這種資料遺漏是很嚴重的缺失」:原本用白名單(判一~九)篩舊紀錄 → 新判別式(11/07 判五、12/05 判十)沒同步就被整批刪掉。
#   改成:舊紀錄只拿掉明確的 強三 / 元三(真實交易不公開),其他一律保留;判別式名稱不再列舉
DB = {d: [k for k in v if not re.search(r"\|(強三|元三)$", str(k))] for d, v in DB.items()}
OLD_N = {d: len(v) for d, v in DB.items()}   # 下面寫檔前檢查:已存的日子筆數不可以變少     # 2026-11-04 舊紀錄裡的強三 / 元三拿掉   # 2026-11-07 00:30 判五也要留(原本只留判一~四,每次排程把重算放進來的判五全部刪掉 → 明細少算判五)
now = datetime.datetime.utcnow() + datetime.timedelta(hours=8); today = now.strftime("%Y-%m-%d")
days = [(now - datetime.timedelta(days=k)).strftime("%Y-%m-%d") for k in range(45)]
# 2026-11-05 00:28 存過的日子(含今天)不再覆蓋:收盤後第一次存的就定案,之後改用現行判別式重算的(手動放進來的)不會被下一次排程用盤中舊通知蓋掉
days = [d for d in days if datetime.date.fromisoformat(d).weekday() < 5 and d not in DB and d >= "2026-10-01"]
if now.hour < 13 or (now.hour == 13 and now.minute < 35): days = [d for d in days if d != today]   # 收盤後才存今天
for d in sorted(days):
    try: items = get(d)
    except Exception as e: print(d, "讀不到:", str(e)[:80]); continue
    if isinstance(items, dict): items = items.get("items") or []
    if not isinstance(items, list): continue
    s = set()
    for x in items:
        if not isinstance(x, dict) or x.get("kind") not in ("long", "short"): continue
        m = re.search(r"\b(\d{4,6}[A-Z]?)\b", str(x.get("title", "")))
        if not m: continue
        # 2026-11-04 使用者「開盤版只能看到虛擬進場跟虛擬平倉 不可以看強三跟元三的資訊」:這個檔在公開庫,只存判一~四的訊號,強三 / 元三(元大真實交易)不存
        rs = (re.search(r"· (判[^\s·]{1,3})\s*$", str(x.get("body", ""))) or [None, ""])[1]   # 2026-12-05 不再列舉判一~十:新判別式(判十一 …)自動收
        if not rs: continue
        s.add(f"{m.group(1)}|{x['kind']}|{rs}")
    if not s and not items: print(d, "沒有通知(休市或沒存),不寫"); continue
    DB[d] = sorted(s); print(d, len(s), "筆進場")
# 2026-12-05 保險:已存的日子筆數只能變多不能變少(強三 / 元三除外)→ 少了就不寫、排程失敗(GitHub 會寄信 / Actions 紅燈),不默默刪資料
lost = {d: (n, len(DB.get(d) or [])) for d, n in OLD_N.items() if len(DB.get(d) or []) < n}
if lost: print("!! 已存的進場紀錄會變少,不寫:", lost); sys.exit(1)
json.dump(dict(sorted(DB.items())), open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
