"""公式在電腦(2026-10-29 使用者:「如果 程式給別人用 但我要控制判123在手上」→「先做1.2.3」第 2 項)

判一 / 判二 / 判三(2026-10-31 加判四)的訊號改由電腦算:每分鐘用模擬器 sim_day.py(和手機 App 對照 0 差異的那份)對今天名單每一檔重跑一次,
新出現的進場 / 平倉就照手機通知的格式推上 Worker(?log=add);手機看到電腦的心跳(?engine)就不自己發通知,只收雲端的;
中繼程式(yuanta_bridge.py)照舊讀雲端通知下單。電腦當機 → 心跳停 → 手機 3 分鐘後自動回到自己算。

資料:前幾天的 1 分 K 從 GitHub 抓(kline/、kline_yuanta/ 各兩週),今天的從 Worker ?ybars=today(中繼每分鐘推上去的元大 K);
      名單 = GitHub 的 pool.json(資格複檢後的最新一份;抓不到才用中繼早上存的 pool_<日期>.json),照手機 buildPool / scan / tradable 篩過;
      判二的大盤寬度 ?breadth=today(每分鐘更新)。
參數:私人庫 Stock-logic 的 backtest/chk/rs_env.py,模擬器 backtest/sim_day.py;開工抓一次,之後每 30 分鐘重抓(ENGINE_RULES_MIN)。

2026-10-29 稽核修正(隔天 09:00 真錢上線前;原則:不確定就不發新進場,平倉照發):
  · 寬度每分鐘抓;判二一律帶 BRMISSING=block(今天沒有寬度 → 模擬器不進);寬度抓不到 / 過期 → 判二新進場先不發
  · 每輪拿模擬器「現在」的交易清單對帳:已推的進場在重算裡不見了 → 推平倉「訊號重算消失,平倉」;已推的部位一定等到平倉通知(不再因為太舊就默默丟掉)
  · 名單照手機篩(處置 / 注意 / 價格範圍 / 振幅 / 金融 / 一檔跳動 / 可當沖 + 可先賣);今天通知過但被篩掉的股票照算平倉、不發新進場;不能先賣的帶 CANSHORT=0
  · 心跳:錯誤太多 / 名單空 / K 過期 / K 連續晚到 → on=0(手機接手),原因寫在 msg 和 log
  · 規則版本(內容雜湊)寫進心跳和 log;抓不到 → 大聲 log + 心跳 msg「⚠規則舊」(stale=1);不再退回公開庫 tools/backtest/
  · 算之前等 hm-1 那根 K 上來(最多 15 秒);沒等到照算但不發新進場、不判定「訊號消失」
  · 進場以 (判別式, 代碼, 訊號 K 時間) 去重並存檔;開工 / 每輪讀雲端通知,手機或上一個 engine 發過的不重發、還開著的接回來管平倉
  · 單一執行個體鎖(engine_data/engine.lock);狀態檔先寫暫存再 os.replace
  · 名單每 5 分鐘看一次雲端(generated / elig_checked_at 變了就重讀),09:06 後一定重讀一次(資格複檢後)

用法(桌機 C:\\Yuanta\\bridge;要先 pip install pandas numpy):
  python engine.py                          # 盤中每分鐘跑到 13:31(中繼 bridge.env ENGINE=1 會自己啟動)
  python engine.py --replay 2026-10-29 [代碼,…] [--dry]   # 用那天的資料逐分鐘回放,印出會發的通知(--dry 不推);和雲端紀錄對照用
                                            # 盤中引擎在跑時要回放:另外設 ENGINE_DIR=別的資料夾(同一個資料夾有鎖,兩個不能同時跑)
"""
import os, sys, io, re, json, time, csv, glob, hashlib, math, urllib.request, urllib.error, datetime as dt, runpy, contextlib, threading
from pathlib import Path
from multiprocessing import Pool

HERE = Path(__file__).resolve().parent
try:   # 2026-10-29 時區一律 Asia/Taipei(Windows 沒裝 tzdata 時 ZoneInfo 會失敗 → 用固定 +8,台灣沒有日光節約,結果一樣)
    from zoneinfo import ZoneInfo
    TW = ZoneInfo("Asia/Taipei")
except Exception:
    TW = dt.timezone(dt.timedelta(hours=8), "Asia/Taipei")
now_tw = lambda: dt.datetime.now(TW)
RAW = "https://raw.githubusercontent.com/redwinds542688-gif/Stock-database/main/"
DATA = Path(os.environ.get("ENGINE_DIR", HERE / "engine_data"))
SIMD = DATA / "sim"
RS_ALL = ["一", "一2", "二", "三", "四", "五", "六", "六3", "七", "八", "九", "十", "三2", "七2", "七3", "六4", "六5", "六6", "六7", "十2"]   # 2026-12-05 加 十2(判十第二套「開高走低」09:01~09:29 做空,MODE=gh9;判別式任務 #49)   # 2026-11-28 #36 加 六5(判六第五套「強勢股回檔做多」,MODE=pullv;鐵律照一般多單)   # 2026-11-25 22:34 加 六4(判六第四套「恐慌反轉翻紅做多」,MODE=rev;⑥ ⑧ 不套)   # 2026-11-25 加 七3(判七第三套「大跌日順勢空」,MODE=ext EXDIR=-1;⑧ ⑨ 照套)   # 2026-11-24 加 三2(判三第二套「判新」,MODE=nj)/ 七2(判七第二套「極端日做空」,MODE=ext);開關跟判三 / 判七,通知尾巴「· 判三」「· 判七」,內文「判新」「空 極端」分辨
#   # 2026-11-21 判一急彈空(一2,模擬器 MODE=j11;原候選判十一,使用者「把判十一加在判一裡面」→「解鎖 改」):通知 / 部位名稱一樣寫「判一」   # 2026-11-18 23:35 判十上線   # 2026-11-14 15:14 判八上線(使用者「判八 100% 先加入修改好」)   # 2026-11-12 23:40 使用者「併入判六」:「六3」= 判六做空(判六3,模擬器 MODE=j63),通知 / 部位名稱一樣寫「判六」
# 2026-11-10 14:03(實際時間)使用者「同時被選 以勝率決定誰進場」:同一分鐘同一檔被兩個以上判別式選中 → 勝率高的先算、先發通知(中繼照先到的進場,後面的「這檔已經有部位」不進);
#   22 天(10/06~11/09)不限額度勝率:判五 91%、判七 88%、判一 86%、判三 83%、判四 81%、判二 70%;判六觀察版放最後。私人庫 rs_env.RS_PRIORITY 有設就用它
RS_PRIORITY = ["六", "五", "七", "一", "三", "四", "二"]   # 2026-11-11 00:20 判六上線(23 天 23 筆全勝,勝率最高排第一)   # 2026-11-10 23:05 判六改成午盤 Ka 穿 VWAP 追多(觀察版)   # 2026-11-10 02:30 加觀察版判六(超賣急彈做多,只發通知,中繼不下單;使用者「改 +3%」)   # 2026-11-09 加觀察版判七(只發通知,中繼不下單); 2026-11-05 加判五(使用者「先加 在公式 增加判五」→「完整上線」;模擬器 MODE=fail5)
_RS_ALL_OLD = ["一", "二", "三", "四"]   # 2026-10-31 使用者「現在把新轉折 直接改名為 判四 加在公式 裡面 燈號啟動 真正的下單也啟動 自動平倉機制也啟動」:判四 = 新轉折做空(模擬器 MODE=turn4)
JUDGE = {"一": "判一", "一2": "判一", "二": "判二", "三": "判三", "四": "判四", "五": "判五", "六": "判六", "六3": "判六", "七": "判七", "八": "判八", "九": "判九", "十": "判十", "十2": "判十", "三2": "判三", "七2": "判七", "七3": "判七", "六4": "判六", "六5": "判六", "六6": "判六", "六7": "判六"}
J5MAX = 6   # 2026-11-05 判五一天最多 6 筆(17:15 使用者「改限6筆」)(全部股票合計、照出現先後;超額的不算);實際用私人庫 rs_env.J5MAX
T4MAX = 10   # 判四一天最多幾筆的預設;實際用私人庫 rs_env.py 的 T4MAX(全部股票合計、照出現先後;超額的不算)
RS_OF = {v: k for k, v in JUDGE.items() if k not in ("六3", "一2", "三2", "七2", "七3", "六4", "六5", "六6", "六7", "十2")}   # 「判六」對回「六」(六3 是判六的做空那一半)
J9MAX = 5   # 2026-11-14 17:58 判九一天最多 5 檔(實際用私人庫 rs_env.J9MAX)
J8MAX = 5   # 2026-11-14 15:14 判八一天最多 5 檔(實際用私人庫 rs_env.J8MAX)
J12MAX = 5   # 2026-11-21 判一急彈空(一2)一天最多 5 檔;同一輪多檔時量比大的先(order12);實際用私人庫 rs_env.J12MAX
J66MAX = 5; J66SYS = 5   # 2026-11-29 #45 六6(強勢股做多・補空檔)一天最多 5 檔;現行判別式今天已進 > J66SYS 筆就不做(私人庫 rs_env.JRSMAX / JRS_SYSMAX)
J65MAX = 5   # 2026-11-28 #36 六5(強回)一天最多 5 檔、先到先做;實際用私人庫 rs_env.JPVMAX
J64MAX = 5   # 2026-11-27 使用者「解鎖 改」:六4(恐慌翻紅做多)一天最多 5 檔、先到先做;實際用私人庫 rs_env.J64MAX
J63MAX = 5   # 2026-11-12 23:40 使用者選「只限一天最多5筆」:判六做空(判六3)一天最多 5 檔;實際用私人庫 rs_env.J63MAX
TAKE = 2.5
RULE_FILES = (("backtest/sim_day.py", "sys.argv"), ("backtest/chk/rs_env.py", "def env_of"))   # 2026-10-29 只從私人庫 Stock-logic 抓(公開庫 tools/backtest/ 已刪,不再退回);第二欄 = 內容一定要有的字(擋 Worker 回錯誤頁)



def lot_tier_qty(px, cap=250000):   # 2026-11-17 23:45 🔓→🔒 鐵律 ⑤(使用者「依照多空上限金額 能買幾張算幾張」→「解鎖改」):每筆照多空上限(cap,最多 25 萬)能買幾張就買幾張;一張就超過上限 = 超額另外管
    """2026-11-11 16:43 使用者「股價10-80元最多一筆買3張且金額不超過16萬 80到250最多不超過2張且金額不超過25萬」→「改」(和中繼 trader.lot_tier_qty 同一套):
       ≤ 80 元 最多 3 張且 ≤ 16 萬;80~250 元 最多 2 張且 ≤ 25 萬;至少 1 張"""
    px = float(px or 0)
    if px <= 0: return 1
    cap = min(float(cap or 250000), 250000.0)
    return max(1, int(cap // (px * 1000)))   # 2026-11-14 00:55 🔓→🔒 鐵律 ⑤ 改「不分級」(使用者「如果購買不分級呢」→「解鎖 改」):每筆 25 萬能買幾張就買幾張(原 ≤80 元最多 3 張 ≤16 萬、80~250 元最多 2 張);超過 250 元一張 > 25 萬 = 超額,另外管

TIER_MAX_PX = 250.0   # 2026-12-04 14:44 照比例:超額線 = 多空上限(最多 25 萬)   # 2026-12-04 14:31 🔓→🔒 使用者「解鎖 改」(6 檔、200 元;報酬風險比 / 資金使用率最好):150 → 200 元
def tier321(px, cap=150000):   # 2026-11-30 16:37 🔓→🔒 使用者「解鎖 改」鐵律 ⑤ 15 萬分級(主導機張數按鈕「分級縮」lot_mode 3;中繼 trader.tier321 / 模擬器 alloc NEW / 手機同一套)
    """≤ 50 元 3 張、50~75 元 2 張、75~150 元 1 張;> 150 元 = 超額(回 0);多空上限比較小時縮到上限內"""
    px = float(px or 0)
    if px <= 0: return 1
    if px > TIER_MAX_PX or (cap and px * 1000 > float(cap) + 1e-6): return 0
    c = float(cap) if cap else 150000.0   # 2026-12-04 14:44 🔓→🔒 使用者「解鎖 改 照比例」:分級照多空上限比例 —— 一張 × 3 ≤ 上限 → 3 張、× 2 ≤ 上限 → 2 張、× 1 ≤ 上限 → 1 張、一張 > 上限 = 超額(15 萬 = 50/75/150 元;20 萬 = 66.7/100/200 元;25 萬 = 83.3/125/250 元)
    n = 3 if px * 3000 <= c + 1e-6 else 2 if px * 2000 <= c + 1e-6 else 1   # 原:3 if px <= 50 else 2 if px <= 75 else 1(固定 15 萬)
    return max(1, min(n, int(float(cap) // (px * 1000)))) if cap else n


def lots_mode(px, cap):
    """通知上的張數 / 超額:照主導機的張數按鈕(CLOUD_SET lot_mode:1 能買幾張 / 2 只買 1 張 / 3 分級縮);回 (張數, 超額?)"""
    try: lm = int(float(CLOUD_SET.get("lot_mode") or 1))
    except Exception: lm = 1
    px = float(px or 0)
    if lm == 3:
        n = tier321(px, cap); return max(1, n), n == 0
    over = px * 1000 > cap
    return (1 if lm == 2 else lot_tier_qty(px, cap)), over


def load_env():
    cfg = {}
    f = Path(os.environ.get("BRIDGE_ENV", HERE / "bridge.env"))
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); cfg[k.strip()] = re.split(r"\s+#", v, 1)[0].strip()
    for k in ("ENGINE_JUDGE", "ENGINE_PRE", "ENGINE_PRE_SEC", "ENGINE_PRE_MAXSEC", "ENGINE_START_SEC", "DRAG_ON", "DRAG_MIN", "DRAG_MFE", "DRAG_MKT", "QUOTE_PORT", "WORKER_URL", "PUSH_KEY", "ENGINE_WORKERS", "ENGINE_CAP", "LOG_DIR", "ENGINE_SIM_SRC", "ENGINE_MAX_CODES", "ENGINE_LO", "ENGINE_HI", "ENGINE_AMP",
              "ENGINE_ERR_MAX", "ENGINE_RULES_MIN", "ENGINE_BAR_WAIT"):
        if os.environ.get(k): cfg[k] = os.environ[k]
    return cfg


CFG = load_env()
LOGF = None
RULES = {"ver": "", "stale": False, "at": 0.0, "why": ""}   # 2026-10-29 模擬器 / 參數的版本(兩個檔內容的 sha256 前 8 碼)、是不是抓不到最新的
# 2026-11-22 使用者「全部做」(E10):背景執行緒(可能拖輸提示、進場結果等待)和主程式會同時寫 live_<日>.jsonl / log 檔 → Windows 上兩行可能交錯成一行壞掉;寫檔一律先拿鎖
_LIVE_LOCK = threading.Lock()
_LOG_LOCK = threading.Lock()


_BLK_WHY = threading.local()   # 2026-11-28 使用者「兩個都做」:⑧ 擋單原因(最後一則「→ 不發」)→ note_tx_block 寫進 blocked(雲端看得到)


def log(*a):
    s = now_tw().strftime("%H:%M:%S") + " " + " ".join(str(x) for x in a)
    if s.endswith("→ 不發"): _BLK_WHY.last = s
    print(s, flush=True)
    try:
        global LOGF
        d = Path(CFG.get("LOG_DIR", HERE / "log")); d.mkdir(parents=True, exist_ok=True)
        with _LOG_LOCK, open(d / f"engine_{now_tw():%Y-%m-%d}.log", "a", encoding="utf-8") as f: f.write(s + "\n")   # 2026-11-22 使用者「全部做」(E10):多執行緒寫同一個 log 檔先拿鎖
    except Exception: pass


def _msec():
    """2026-11-20 使用者「改1,4」:現在是整分後第幾秒(台灣時間,含小數)"""
    n = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))); return n.second + n.microsecond / 1e6

def hm_add(hm, k):
    m = int(hm[:2]) * 60 + int(hm[3:5]) + k; return f"{m // 60:02d}:{m % 60:02d}"


def write_atomic(p, text):
    """2026-10-29 先寫暫存檔再 os.replace(寫到一半當機不會留下半個檔);Windows 目標檔剛好被讀時 replace 會失敗 → 重試幾次"""
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    with open(tmp, "w", encoding="utf-8", newline="") as f: f.write(text)
    for k in range(5):
        try: os.replace(tmp, p); return
        except PermissionError:
            if k == 4: raise
            time.sleep(0.2)


# 2026-11-20 使用者「改1234」 2:雲端斷路器 —— 雲端連不上 / 太慢(逾時一次、或連續失敗兩次)→ 60 秒內所有雲端請求直接跳過(不再每個卡 20 秒拖慢整輪);
#   通知已經先寫本機檔給中繼下單,雲端那份排隊(cloud_queue_<日>.jsonl),恢復後背景補送
_CB = {"until": 0.0, "fails": 0, "noted": 0.0}
def cloud_up(): return time.time() >= _CB["until"]
def _is_cloud(url):
    w = CFG.get("WORKER_URL") or ""; return bool(w) and str(url).startswith(w.rstrip("/"))
def _cb_fail(e):
    _CB["fails"] += 1
    slow = "timed out" in str(e).lower() or isinstance(e, TimeoutError)
    if slow or _CB["fails"] >= 2:
        _CB["until"] = time.time() + 60
        if time.time() - _CB["noted"] > 300: _CB["noted"] = time.time(); log(f"!! 雲端{'太慢' if slow else '連不上'}({str(e)[:80]})→ 60 秒內先不連雲端(下單照常,通知排隊補送)")
def _cb_ok(): _CB["fails"] = 0


def http(url, data=None, key=False, timeout=20):
    h = {"Content-Type": "application/json", "User-Agent": "mysh-engine/1"}   # Cloudflare 會擋 Python-urllib 這個 UA(2026-10-29 測試 403)
    if key: h["X-Push-Key"] = CFG.get("PUSH_KEY", "")
    cl = _is_cloud(url)
    if cl and not cloud_up(): raise ConnectionError("雲端暫停中(連不上 / 太慢,稍後自動再試)")
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, method="POST" if data is not None else "GET", headers=h)
    try: raw = urllib.request.urlopen(req, timeout=timeout).read()
    except urllib.error.HTTPError as e:
        if cl and e.code >= 500: _cb_fail(e)
        raise
    except Exception as e:
        if cl: _cb_fail(e)
        raise
    if cl: _cb_ok()
    return json.loads(raw.decode("utf-8"))


def worker_url(q):
    return CFG["WORKER_URL"].rstrip("/") + "/?" + q


CLOUD_SET = {}   # 2026-11-07 主導機的整組設定(cap=get 的 set);目前用到 lots / bars / days


def cloud_cap(cur):
    """2026-11-02 多空上限主控:5861 主導機設定的每筆上限(元);讀不到 / 沒設過 → 原值 cur"""
    f = DATA / "cloud_cap_last.json"   # 2026-11-20 使用者「改1234」 4:讀到就存一份,雲端讀不到用最後一次的(不是設定檔的預設)
    try:
        j = http(worker_url(f"cap=get&_={int(time.time())}"), key=True, timeout=8)
        try: write_atomic(f, json.dumps({"cap": j.get("cap"), "set": j.get("set"), "at": now_tw().strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False))
        except Exception: pass
    except Exception:
        try: j = json.loads(f.read_text(encoding="utf-8")); log(f"多空上限:雲端讀不到,用電腦存的最後一次({j.get('at', '')})")
        except Exception: return cur
    if isinstance(j.get("set"), dict): CLOUD_SET.clear(); CLOUD_SET.update(j["set"])
    try: v = int(j.get("cap") or 0)
    except Exception: return cur
    return min(v, 250000) if 50000 <= v <= 500000 else cur   # 2026-11-11 22:46 使用者「最多上限改25萬」:最多 25 萬(和中繼一樣,超額標記才對得上)


def iso_week(d):
    y, w, _ = dt.date.fromisoformat(d).isocalendar(); return f"{y}-W{w:02d}"


def weeks_back(d, n=3):
    out = []; x = dt.date.fromisoformat(d)
    for i in range(n):
        y, w, _ = (x - dt.timedelta(days=7 * i)).isocalendar(); out.append(f"{y}-W{w:02d}")
    return out


def fetch_raw(path, dest, retry=2, repo=""):
    """GitHub 的檔案:有 PUSH_KEY 就經 Worker 代讀(?gh=raw;repo 改私人也讀得到),沒有就直接抓 raw;repo="logic" = 私人庫 Stock-logic(模擬器在那裡)
       2026-11-20 使用者「改1234」 1:雲端讀不到(或斷路器開著)→ 公開庫 Stock-database 的檔(名單、K 線)改直接從 GitHub 讀;私人庫只能經雲端,讀不到就沿用本機舊的"""
    def _save(b):
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + f".dl{os.getpid()}"); tmp.write_bytes(b); os.replace(tmp, dest)   # 2026-10-29 先寫暫存再換(模擬器不會讀到半個檔)
    if not repo and path != "pool.json":   # 2026-12-04 使用者「這樣會不會影響訊號」:GitHub 公開檔有 5 分鐘快取,名單 pool.json 盤前 / 開盤會被複檢改 → pool.json 照舊經 Worker(60 秒快取),不走直接拿;
    #   2026-12-04 使用者「再看看那些要從 worker 到 github 拿資料 浪費額度的做法」:公開庫 Stock-database 的檔先直接向 GitHub 拿(不經 Worker 轉一手),拿不到才照舊問 Worker;私人庫(repo=logic)照舊只走 Worker
        try:
            b = urllib.request.urlopen(urllib.request.Request(RAW + path + f"?t={int(time.time())}", headers={"User-Agent": "mysh-engine/1"}), timeout=20).read()
            fetch_raw._rawok = True; _save(b); return True
        except urllib.error.HTTPError as e:
            if e.code == 404 and getattr(fetch_raw, "_rawok", False): return False   # 直接拿成功過 = 庫是公開的 → 404 就是真的沒這個檔
        except Exception: pass
    if CFG.get("PUSH_KEY") and CFG.get("WORKER_URL"):
        for k in range(retry + 1):
            if not cloud_up(): break
            try:
                req = urllib.request.Request(worker_url("gh=raw&path=" + path + ("&repo=" + repo if repo else "") + f"&_={int(time.time())}"), headers={"X-Push-Key": CFG["PUSH_KEY"], "User-Agent": "mysh-engine/1"})
                b = urllib.request.urlopen(req, timeout=30).read(); _cb_ok(); _save(b); return True
            except urllib.error.HTTPError as e:
                if e.code == 404: return False
                if e.code >= 500: _cb_fail(e)
                time.sleep(1)
            except Exception as e:
                _cb_fail(e); time.sleep(1)
        if repo: return False
        if not getattr(fetch_raw, "_noted", False): fetch_raw._noted = True; log(f"!! 雲端讀不到 {path} → 公開庫的檔改直接從 GitHub 讀")
    for k in range(retry + 1):
        try:
            req = urllib.request.Request(RAW.replace("Stock-database", "Stock-logic") + path + f"?t={int(time.time())}" if repo else RAW + path + f"?t={int(time.time())}", headers={"User-Agent": "mysh-engine/1"})
            _save(urllib.request.urlopen(req, timeout=30).read()); return True
        except urllib.error.HTTPError as e:
            if e.code == 404: return False
            time.sleep(1)
        except Exception:
            time.sleep(1)
    return False


def rules_hash():
    h = hashlib.sha256()
    for f, _ in RULE_FILES:
        p = SIMD / Path(f).name
        h.update(p.read_bytes() if p.exists() else b"")
    return h.hexdigest()[:8]


def rules_miss(day):
    """2026-11-26 缺資料改擋:規則抓不到最新的(stale)而且本機那份不是今天抓的 → 回「缺資料:規則(…)」;今天抓成功過(或測試用本機來源)回空字串"""
    try:
        if not RULES.get("stale"): return ""
        mt = max((SIMD / Path(f).name).stat().st_mtime for f, _ in RULE_FILES)
        d0 = dt.datetime.fromtimestamp(mt, dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d")
        return "" if d0 >= day else f"缺資料:規則(私人庫抓不到,本機是 {d0} 的;{RULES.get('why', '')})"[:120]
    except Exception as e: return f"缺資料:規則(本機檔讀不到 {e!r})"[:120]


def fetch_rules():
    """2026-10-29 抓模擬器 + 參數(私人庫 Stock-logic):兩個都抓到、內容對才換上;抓不到 → 大聲 log、RULES.stale = True、沿用本機上一份;本機也沒有 → 不開工。
       回傳 True = 版本變了(呼叫的人要重新載入參數)"""
    SIMD.mkdir(parents=True, exist_ok=True); old = RULES["ver"]
    if CFG.get("ENGINE_SIM_SRC"):   # 測試用:直接拿本機 Stock-logic 的 clone(2026-10-29 不再退回公開庫舊位置)
        import shutil; src = Path(CFG["ENGINE_SIM_SRC"])
        for f, _ in RULE_FILES:
            s = src / f if (src / f).exists() else src / Path(f).relative_to("backtest")
            shutil.copyfile(s, SIMD / Path(f).name)
        RULES.update(stale=False, why="", at=time.time(), ver=rules_hash())
    else:
        ok = True; why = ""
        for f, must in RULE_FILES:
            nf = SIMD / (Path(f).name + ".new")
            if not fetch_raw(f, nf, repo="logic"):
                ok = False; why = f"抓不到 {f}"; break
            try:
                txt = nf.read_text(encoding="utf-8")
                if must not in txt: raise ValueError(f"內容不像 {Path(f).name}(沒有「{must}」)")
                compile(txt, f, "exec")
            except Exception as e:
                ok = False; why = f"{f} 內容不對:{e}"; break
        if ok:
            for f, _ in RULE_FILES: os.replace(SIMD / (Path(f).name + ".new"), SIMD / Path(f).name)
            RULES.update(stale=False, why="", at=time.time(), ver=rules_hash())
        else:
            for f, _ in RULE_FILES:
                try: (SIMD / (Path(f).name + ".new")).unlink()
                except Exception: pass
            if not all((SIMD / Path(f).name).exists() for f, _ in RULE_FILES):
                raise SystemExit(f"!!!! {why},本機也沒有模擬器 → 不開工(私人庫 Stock-logic;bridge.env 要有 PUSH_KEY,Worker 的 GH_TOKEN 要能讀 Stock-logic)")
            RULES.update(stale=True, why=why, at=time.time(), ver=rules_hash())
            log(f"!!!!!!!! 規則抓不到最新的:{why} → 沿用本機舊的 {RULES['ver']}(心跳標 ⚠規則舊,手機會看到);30 分鐘後再試")
    if RULES["ver"] != old:
        log(f"規則版本 {old or '(開工)'} → {RULES['ver']}{'(⚠ 舊的)' if RULES['stale'] else ''}")
    return bool(old) and RULES["ver"] != old


def prep_k(day, codes):
    """每檔前幾週的 K(kline + kline_yuanta);2026-10-29 抓不到的要 log(原本靜靜跳過,模擬器少了跨日資料也不知道)"""
    for k in [k for k in _WT_OLD if any(f"{os.sep}{c}{os.sep}" in k[0] or f"/{c}/" in k[0] for c in codes)]: _WT_OLD.pop(k, None)   # 2026-11-07 重抓歷史 → 記憶體裡前幾天的列作廢
    wk = weeks_back(day, 3); n = 0; miss = []; nohist = []
    for c in codes:
        have_prev = False
        for src in ("kline", "kline_yuanta"):
            for w in wk:
                p = DATA / src / c / f"{w}.csv"
                if p.exists() and w != iso_week(day):   # 以前的週不會再變
                    have_prev = True; continue
                if fetch_raw(f"{src}/{c}/{w}.csv", p): n += 1
                elif not p.exists(): miss.append(f"{src}/{c}/{w}")
                if p.exists() and w != iso_week(day): have_prev = True
        if not have_prev: nohist.append(c)
    if miss: log(f"前 3 週 K 抓不到 {len(miss)} 個(本週 / 新股可能本來就沒有):{', '.join(miss[:12])}{' …' if len(miss) > 12 else ''}")
    if nohist: log(f"!! 這些股票前幾週的 K 一個都沒有(Ka / OBV 跨日會不準):{', '.join(nohist)}")
    return n


def prep_day(day, codes):
    """開工:抓 sim_day.py / rs_env.py、pool.json、每檔前幾週的 K(kline + kline_yuanta)"""
    fetch_rules()
    if not fetch_raw("pool.json", DATA / "pool.json") and not (DATA / "pool.json").exists():   # 模擬器一定要讀 REPO_DIR/pool.json(抓不到就拿今天的名單當)
        import shutil; shutil.copyfile(DATA / "pool_today.json", DATA / "pool.json"); log("!! pool.json 抓不到,模擬器改用今天名單那份")
    n = prep_k(day, codes)
    log(f"開工:{len(codes)} 檔,抓了 {n} 個 K 檔(前 3 週),模擬器 {SIMD},規則 {RULES['ver']}{' ⚠舊' if RULES['stale'] else ''}")


def today_bars(day, since="", timeout=None):
    """Worker ?ybars=<day> → {code: [[hm, o, h, l, c, v], …]}(量 = 股)
       2026-11-20 使用者「改1234」(雲端掛了電腦還能跑):雲端讀不到 / 斷路器開著 → 改讀中繼每分鐘存在本機的 bars_yuanta/<日>.csv(中繼推雲端之前先存的,同一份)"""
    # 2026-11-22 使用者「全部做」(E11):原本一律等 40 秒 → 雲端第一次逾時整輪卡 40 秒才改讀本機 K。
    #   每分鐘的增量(since)只等 ENGINE_BARS_TO(7)秒;整天重抓(盤中每 10 分鐘一次,today_bars_fast 傳 ENGINE_BARS_FULL_TO 20 秒)才等久一點;回放整天照舊 40 秒。
    #   逾時一次斷路器就開(_cb_fail:timed out = 太慢),之後 60 秒內直接讀本機,不再每輪等
    if timeout is None: timeout = _f(CFG.get("ENGINE_BARS_TO"), 7) if since else 40
    if cloud_up():
        try:
            j = http(worker_url(f"ybars={day}" + (f"&since={since}" if since else "")), timeout=timeout)
            if getattr(today_bars, "_local", False): today_bars._local = False; log("雲端 K 恢復,改回讀雲端")
            return j.get("bars", {}), j.get("last", "")
        except Exception as e:
            log("雲端 K 抓不到 → 改讀中繼本機 K", repr(e)[:100])
    if not getattr(today_bars, "_local", False): today_bars._local = True; log("!! 今天的 K 改讀中繼本機檔(雲端連不上 / 太慢)")
    return today_bars_local(day, since)


def today_bars_local(day, since=""):
    """中繼本機的今天 1 分 K:BARS_DIR(預設 bars_yuanta)/<日>.csv,欄位 code,date,time,open,high,low,close,volume(量 = 股,和雲端 ybars 同一份)"""
    f = Path(CFG.get("BARS_DIR") or (HERE / "bars_yuanta")) / f"{day}.csv"
    out = {}; last = ""
    with open(f, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            t = r.get("time") or ""
            if r.get("date") != day or (since and t < since): continue
            try: out.setdefault(str(r["code"]), []).append([t, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]), int(float(r["volume"]))])
            except Exception: continue
            if t > last: last = t
    for c in out: out[c].sort(key=lambda x: x[0])
    return out, last


_TB = {"d": "", "rows": {}, "last": "", "full_at": 0.0}
def today_bars_fast(day):
    """2026-11-07 13:25 使用者「看看還有什麼會拖慢速度的」:原本每分鐘(等 K 時每秒)整天的 K 全部重抓一次(下午 ~90 檔 × 260 根,上百 KB);
       改成只抓最近 3 分鐘(since,晚到成交整分鐘重送也抓得到)併進手上那份,每 10 分鐘(或換日、出錯)整天重抓一次對齊。回傳格式和 today_bars 一樣"""
    full = _TB["d"] != day or not _TB["last"] or time.time() - _TB["full_at"] > 600 or CFG.get("ENGINE_BARS_INC", "1") != "1"
    try:
        if full:
            bars, last = today_bars(day, timeout=_f(CFG.get("ENGINE_BARS_FULL_TO"), 20)); _TB.update(d=day, rows={c: {r[0]: r for r in rows} for c, rows in bars.items()}, last=last or latest_bar(bars), full_at=time.time())
        else:
            bars, last = today_bars(day, since=hm_add(_TB["last"], -3))
            for c, rows in bars.items():
                dc = _TB["rows"].setdefault(c, {})
                for r in rows: dc[r[0]] = r
            lb = last or latest_bar(bars)
            if lb and lb > _TB["last"]: _TB["last"] = lb
    except Exception:
        _TB["full_at"] = 0.0; raise
    return {c: [d[m] for m in sorted(d)] for c, d in _TB["rows"].items()}, _TB["last"]


def latest_bar(bars, last=""):
    xs = [r[0] for rows in bars.values() for r in rows]
    return max(xs + ([last] if last else [])) if (xs or last) else ""


_WT_OLD = {}
_TC = {}   # 2026-11-30 相關度排序用:代碼 → {分鐘: 收盤}(今天、已收完的 K;write_today 順手記)


def corr60(code, t, ix):
    """2026-11-30 14:14 🔓→🔒 使用者「解鎖 改」:同一分鐘多檔訊號 → 和加權走勢相關度高的先發 / 先拿額度(Stock-logic backtest/tools/alloc.py corr60 同一套):
       訊號那分鐘之前(09:00 起)最近 60 根 1 分 K 收盤報酬 vs 加權 1 分報酬 的皮爾森相關;少於 15 根 / 缺資料 = 0;取到小數 2 位"""
    m = _TC.get(str(code)) or {}
    ts = sorted(x for x in ix if "09:00" <= x < str(t)[:5] and x in m)[-61:]
    a = [m[y] / m[x] - 1 for x, y in zip(ts, ts[1:]) if m[x] > 0 and ix[x] > 0]; b = [ix[y] / ix[x] - 1 for x, y in zip(ts, ts[1:]) if m[x] > 0 and ix[x] > 0]
    n = len(a)
    if n < 15 or n != len(b): return 0.0
    ma = sum(a) / n; mb = sum(b) / n; sa = math.sqrt(sum((x - ma) ** 2 for x in a)); sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    return round(sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb), 2) if sa and sb else 0.0


def write_today(day, bars, upto=None, forming=None):
    """把今天的 K 併進 kline_yuanta/<code>/<本週>.csv(前幾天的列保留、今天的整段換掉);upto = 只到這分鐘(不含);
       forming = {code: [hm, o, h, l, c, v]} 正在形成的這一分鐘(即時價):模擬器要看到下一根才會判定前一根的訊號,手機用的就是正在形成的那根(2026-10-29 回放發現)"""
    wk = iso_week(day)
    for c, rows in bars.items():
        if forming and c in forming: rows = [r for r in rows if r[0] != forming[c][0]] + [forming[c]]
        p = DATA / "kline_yuanta" / c / f"{wk}.csv"
        # 2026-11-07 使用者「再檢查」:前幾天的列盤中不會變 → 一檔只讀一次存在記憶體(原本每分鐘 90 個檔都重讀一遍),今天的照舊整段換
        ck = (str(p), day); prev = _WT_OLD.get(ck)
        if prev is None:
            old = []
            if p.exists():
                with open(p, encoding="utf-8") as f:
                    old = [r for r in csv.DictReader(f) if r["date"] != day]
            prev = "".join(f"{r['date']},{r['time']},{r['open']},{r['high']},{r['low']},{r['close']},{r['volume']}\n" for r in old)
            if prev: _WT_OLD[ck] = prev   # 檔案還沒有前幾天的(還沒抓歷史)不記,下次重讀
        out = ["date,time,open,high,low,close,volume\n", prev]
        _TC[str(c)] = {r_[0]: float(r_[4]) for r_ in rows if not upto or r_[0] < upto}   # 2026-11-30 相關度排序(只用收完的 K)
        for hm, o, h, l, cl, v in sorted(rows):
            if upto and hm > upto: continue   # upto 那分鐘 = 正在形成的(forming),之後的不要
            if upto and hm == upto and not (forming and c in forming): continue
            out.append(f"{day},{hm},{o},{h},{l},{cl},{int(v)}\n")
        write_atomic(p, "".join(out))


def live_forming(codes, mkts, hm, bars):
    """Worker ?codes=(走元大通道或證交所)→ 每檔正在形成的這一分鐘:開高低收都用最新價、量 = 今天累計量 − 已完成分鐘的量(股)
       2026-11-07 使用者「看看還有什麼會拖慢速度的 再檢查」:每 40 檔一批原本一批一批輪流問(90 檔 = 3 趟),改成同時問"""
    out = {}
    def one(cs):
        try:
            ms = [mkts.get(c, "tse") for c in cs]
            return http(worker_url("codes=" + ",".join(cs) + "&mkt=" + ",".join(ms)), timeout=15).get("msgArray", [])
        except Exception as e:
            log("即時價抓不到(這批這分鐘沒有形成中的 K)", e); return []
    groups = [codes[i:i + 40] for i in range(0, len(codes), 40)]
    res = [None] * len(groups)
    def run(k): res[k] = one(groups[k])
    ths = [threading.Thread(target=run, args=(k,), daemon=True) for k in range(len(groups))]
    for t in ths: t.start()
    for t in ths: t.join(20)
    for arr in res:
        for q in arr or []:
            c = q.get("c") or q.get("ch", "").split(".")[0]; z = q.get("z") or q.get("pz") or ""
            try: z = float(z)
            except Exception: continue
            if not (z > 0): continue
            try: tv = float(q.get("v") or 0) * 1000
            except Exception: tv = 0
            done = sum(r[5] for r in bars.get(c, []) if r[0] < hm)
            out[c] = [hm, z, z, z, z, max(0, tv - done)]
    return out


def local_bars():
    """2026-10-30 預判:中繼本機服務 127.0.0.1:QUOTE_PORT/bars(元大逐筆組的 1 分 K,含正在形成的這分鐘);拿不到回 None"""
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{CFG.get('QUOTE_PORT', '8787')}/bars", headers={"X-Quote-Key": CFG.get("PUSH_KEY", "")})
        j = json.loads(urllib.request.urlopen(req, timeout=3).read().decode("utf-8"))
        b = j.get("bars")
        return b if isinstance(b, dict) and b else None
    except Exception as e:
        log("預判:本機 K 拿不到", e); return None


def pre_frame(bars, upto, codes=None, base=None):
    """2026-10-30 預判用的 K:base = 上一輪整輪用的 Worker K(已收完的分鐘以它為準),base 沒有的最新分鐘才用本機 K
       (中繼盤中重開過,本機只有重開後的 K,不能拿來蓋整天);upto 前一分鐘可能還在形成 = 假設用現在的價收;
       upto 那分鐘當成正在形成的那根(開高低收 = 最新價、量 = 那分鐘到目前的量;和盤中 live_forming 同一種做法)"""
    bs, fm = {}, {}
    for c, rows in bars.items():
        if codes is not None and c not in codes: continue
        if base is not None:
            b0 = base.get(c) or []
            if not b0: continue   # 這檔 Worker 今天還沒有 K → 不預判(整輪會處理)
            last0 = max(r[0] for r in b0); rows = sorted(b0) + [r for r in rows if r[0] > last0]
        done = [r for r in rows if r[0] < upto]
        if not done: continue
        cur = [r for r in rows if r[0] == upto]; z = cur[-1][4] if cur else done[-1][4]
        bs[c] = done; fm[c] = [upto, z, z, z, z, cur[-1][5] if cur else 0]
    return bs, fm


_BR_LAST = {"d": "", "br": {}, "av": {}, "at": 0.0}   # 2026-11-21 使用者「改」(3 寬度先用電腦算的):最近一次抓到的雲端寬度 / 名單平均

def breadth_fetch(day):
    """只抓雲端 ?breadth(不寫檔),記進 _BR_LAST"""
    j = http(worker_url(f"breadth={day}"), timeout=30)
    if isinstance(j, dict) and j.get("br"):   # 雲端回空的 / 錯誤內容:不蓋掉上一次好的
        # 2026-11-21 使用者「全改」(檢查 E4):合併不整份取代 —— 邊緣快取的舊整份 / 上一輪晚回來的背景抓取,不會把剛用 since 問到的新分鐘蓋掉
        same = _BR_LAST.get("d") == day
        _BR_LAST.update(d=day, br={**(_BR_LAST["br"] if same else {}), **(j.get("br") or {})}, av={**(_BR_LAST["av"] if same else {}), **(j.get("av") or {})}, at=time.time())
    return j if isinstance(j, dict) else {}

_BR_FILLV = {}   # 2026-11-25 電腦補的寬度值(分鐘 → 值),雲端有了再比對
_BR_FILLED = set()   # 2026-11-21 使用者「B」:最近一次寫的寬度 / 名單平均裡,哪幾分鐘是電腦自己補的(雲端還沒有)

def breadth_apply(day, br, av):
    """雲端寬度 / 名單平均(缺的分鐘用電腦元大 K 補)寫成模擬器讀的檔;回傳 (有沒有寬度, 幾分鐘, 最後一分鐘)"""
    f = DATA / "breadth.json"
    av0 = set(av or {}); br0 = set(br or {})
    av = av_fill(day, av or {})   # 2026-11-20 使用者「改1234」 3:雲端缺的分鐘用電腦自己算的補
    if av: write_atomic(DATA / "mktavg.json", json.dumps({day: av}))   # 2026-11-05 判五:名單平均(Worker ?breadth 的 av)
    elif not (DATA / "mktavg.json").exists(): write_atomic(DATA / "mktavg.json", "{}")
    try:   # 2026-11-25 之前電腦補過、現在雲端有了的分鐘:比對差多少(看縮短等雲端寬度有沒有影響)
        _cmp = [(k, _BR_FILLV[k], (br or {})[k]) for k in list(_BR_FILLV) if k in (br or {})]
        for k, a, b in _cmp: _BR_FILLV.pop(k, None)
        _bad = [(k, a, b) for k, a, b in _cmp if abs(float(a) - float(b)) > 1e-6]
        if _bad: log(f"寬度電腦補 vs 雲端:{len(_bad)}/{len(_cmp)} 分鐘不同 " + " ".join(f"{k} {a}→{b}" for k, a, b in _bad[:5]))
    except Exception: pass
    br = br_fill(day, br or {})
    if br_yuanta():   # 2026-11-27 使用者「要全部都用元大」(判別式任務 #25):電腦元大 1 分 K 算的寬度 / 名單平均是唯一正版,蓋過雲端證交所那份;推回 Worker 當存檔
        try:
            _lb, _la = br_local(day), av_local(day)
            if _lb: br = dict(sorted({**br, **_lb}.items()))
            if _la: av = dict(sorted({**(av or {}), **_la}.items())); write_atomic(DATA / "mktavg.json", json.dumps({day: av}))
            br_push(day, _lb, _la)
        except Exception as e_: log("寬度(元大)失敗", repr(e_)[:100])
    _BR_FILLED.clear(); _BR_FILLED.update((set(br) - br0) | (set(av or {}) - av0))
    for k in set(br) - br0: _BR_FILLV.setdefault(k, br[k])
    if br:
        write_atomic(f, json.dumps({day: br})); return True, len(br), max(br)
    if not f.exists(): write_atomic(f, "{}")
    return False, 0, ""

def br_yuanta():
    """2026-11-27 #25:ENGINE_BR_SRC=yuanta(預設)= 寬度一律用電腦元大 K 算的;=cloud 照舊(先等雲端、缺的才補)"""
    return CFG.get("ENGINE_BR_SRC", "yuanta").lower() != "cloud"

_BR_PUSHED = {"d": "", "br": {}, "av": {}, "th": None}
def br_push(day, br, av):
    """已收完的分鐘(< 現在這分鐘)有新的 / 變了才推 Worker ?breadth=push(背景,不等);Worker 存 bry:<日期>,?breadth 回傳時蓋過證交所那份"""
    if CFG.get("ENGINE_BR_PUSH", "1") != "1" or not CFG.get("PUSH_KEY"): return
    if _BR_PUSHED["d"] != day: _BR_PUSHED.update(d=day, br={}, av={})
    cur = now_tw().strftime("%H:%M")
    nb = {k: v for k, v in (br or {}).items() if k < cur and _BR_PUSHED["br"].get(k) != v}
    na = {k: v for k, v in (av or {}).items() if k < cur and _BR_PUSHED["av"].get(k) != v}
    if not nb and not na: return
    th = _BR_PUSHED.get("th")
    if th is not None and th.is_alive(): return   # 上一次還沒推完,下一輪再推(沒推到的會留著)
    def run():
        try:
            j = http(worker_url("breadth=push"), {"d": day, "br": nb, "av": na}, key=True, timeout=8)
            if isinstance(j, dict) and j.get("ok"): _BR_PUSHED["br"].update(nb); _BR_PUSHED["av"].update(na)
        except Exception as e: log("寬度推雲端失敗", repr(e)[:100])
    _BR_PUSHED["th"] = threading.Thread(target=run, daemon=True); _BR_PUSHED["th"].start()

def breadth_since(day, since, timeout=10):
    """2026-11-21:只抓 since 之後幾分鐘的雲端寬度(Worker 邊緣快取 50 秒是照 since 分開存的,換沒用過的 since 才拿得到新的),併進 _BR_LAST"""
    j = http(worker_url(f"breadth={day}&since={since}"), timeout=timeout)
    if not isinstance(j, dict): return False
    if _BR_LAST.get("d") != day: _BR_LAST.update(d=day, br={}, av={}, at=0.0)   # 2026-11-21(檢查):今天整份還沒抓到過也收(原本直接丟掉,每輪白等)
    if j.get("br"): _BR_LAST["br"] = {**_BR_LAST["br"], **j["br"]}
    if j.get("av"): _BR_LAST["av"] = {**_BR_LAST["av"], **j["av"]}
    return True

def breadth_wait(day, hm, want, th, cloud_ok):
    """2026-11-21 使用者「改 2b」:雲端正常時等雲端寬度有 want(hm-1)這分鐘;最多 ENGINE_BR_MAXWAIT(4)秒、不超過這分鐘第 15 秒。
       背景那次(th)還在跑就先等它;回來了還沒有 → 換沒用過的 since(hm-1、hm-2…)再問,避開 Worker 50 秒邊緣快取。回傳 True = 雲端有這分鐘了"""
    have = lambda: _BR_LAST.get("d") == day and want in (_BR_LAST.get("br") or {})
    if br_yuanta():   # 2026-11-27 #25:用電腦元大 K 算的,不等雲端(電腦的 K 有這分鐘就好)
        try:
            if want in br_local(day): return True
        except Exception: pass
    if have() or not cloud_ok or not cloud_up() or hm >= "13:26": return have()
    # 2026-11-25 使用者「都改」(加快通知):最多 4 秒 / 第 15 秒 → 2 秒 / 第 8 秒(等不到照舊電腦補;補的跟雲端差多少記在 log「寬度電腦補 vs 雲端」)
    t_end = min(time.time() + _f(CFG.get("ENGINE_BR_MAXWAIT"), 2), time.time() + max(0.0, _f(CFG.get("ENGINE_BR_MAXSEC"), 8) - _msec())); k = 0
    while time.time() < t_end and not have():
        if th is not None and th.is_alive(): th.join(min(0.3, max(0.0, t_end - time.time()))); continue
        k += 1
        if k > 15: break
        try: breadth_since(day, hm_add(hm, -k), timeout=max(0.5, min(3.0, t_end - time.time())))   # 2026-11-21(檢查):單次查詢不超過剩下的等待時間
        except Exception as e: log("寬度等雲端:抓不到", repr(e)[:100]); break
        if not have(): time.sleep(min(0.4, max(0.0, t_end - time.time())))
    return have()

def breadth_cached(day):
    """雲端這輪還沒回 / 抓不到:用上一次抓到的雲端寬度 + 新的分鐘電腦自己補(和雲端慢 1~2 分鐘時本來的做法一樣);今天還沒抓到過 = 全部電腦自己算"""
    same = _BR_LAST.get("d") == day
    return breadth_apply(day, _BR_LAST["br"] if same else {}, _BR_LAST["av"] if same else {})

def write_breadth(day):
    """2026-10-29 每分鐘抓;回傳 (抓到沒, 今天幾分鐘, 最後一分鐘)。抓不到 / 今天沒資料:不覆蓋已經有的檔(歷史不變,已推的判二部位不會因為重算變了被誤平),
       檔案不存在就寫 {}(模擬器不會因為沒有檔當掉;判二帶 BRMISSING=block → 今天沒資料就不進)"""
    try:
        j = breadth_fetch(day)
    except Exception as e:
        log("寬度抓不到", e)
        try: return breadth_cached(day)   # 2026-11-21 原本雲端掛了整天電腦自己算;改成上一次雲端 + 新的分鐘電腦補(今天沒抓到過才全部自己算)
        except Exception as e2: log("寬度自己算失敗", e2); return False, 0, ""
    return breadth_apply(day, j.get("br") or {}, j.get("av") or {})


_BR_PREV = {}
_BR_POOL = {}   # 2026-11-22 使用者「全部做」(檢查):整份名單(pool.json)每檔的昨收 —— 雲端寬度 / 名單平均是整份名單算的,電腦補的也照整份名單

def br_pool_prev(j, day):
    """名單(pool.json)每檔的昨收,和 Worker poolPrev 同一套:名單日期 = 今天用 prev、比今天早用 close"""
    out = {}
    pool = (j.get("pool") if isinstance(j, dict) else j) or []
    jd = str(j.get("date", "")) if isinstance(j, dict) else ""
    for s_ in pool:
        try:
            sd = str(s_.get("date") or jd); y = _f(s_.get("prev") if sd == day else s_.get("close") if sd < day else 0, 0)
            if y > 0: out[str(s_["code"])] = y
        except Exception: continue
    return out

def _br_ser(day):
    """寬度 / 名單平均電腦自己算用的股票:{代碼: (昨收, 今天的 K)}。
       2026-11-22 使用者「全部做」(檢查):原本只用監控的股票(_BR_PREV = 監控名單的昨收,~90 檔),雲端是整份名單(108~145 檔)→ 補的那幾分鐘和雲端差很多。
       改成整份名單(_BR_POOL)裡今天有 K 的股票;昨收有元大參考價的(監控股,_BR_PREV)用參考價(和雲端快照的 y 同一個);名單讀不到才照舊只用監控股。ENGINE_BR_POOL=0 照舊"""
    if _TB.get("d") != day or not _TB.get("rows"): return {}
    allp = _BR_POOL if (_BR_POOL and CFG.get("ENGINE_BR_POOL", "1") == "1") else None
    if not allp and not _BR_PREV: return {}
    ser = {}
    for c, dc in _TB["rows"].items():
        if allp is not None and c not in allp: continue   # 雲端只算名單上的股票(名單外手動加的不算)
        y = float(_BR_PREV.get(c) or (allp or {}).get(c) or 0)
        if y > 0 and dc: ser[c] = (y, sorted(dc.items()))
    return ser

def br_local(day):
    """2026-11-13 12:15 使用者「改」(雲端寬度 12:05 少一分鐘 → 「電腦資料停住」、總停損那幾分鐘判斷不到):
       用電腦手上的元大 1 分 K(_TB,Worker ?ybars 每分鐘併進來的)+ 昨收(元大參考價)自己算每分鐘的寬度(收盤價 > 昨收 的比例,和 Worker 同一套)"""
    ser = _br_ser(day)
    if not ser: return {}
    last = _TB.get("last") or ""
    out = {}; idx = {c: 0 for c in ser}; cur = {}
    t = "09:00"
    while t <= last and t <= "13:30":
        u = dn = 0
        for c, (y, rows) in ser.items():
            i = idx[c]
            while i < len(rows) and rows[i][0] <= t: cur[c] = float(rows[i][1][4]); i += 1
            idx[c] = i
            z = cur.get(c)
            if z is None: continue
            if z > y: u += 1
            elif z < y: dn += 1
        if u + dn: out[t] = round(u / (u + dn), 3)
        t = hm_add(t, 1)
    return out


def av_local(day):
    """2026-11-20 使用者「改1234」 3:判五的名單平均(每檔對昨收漲跌 % 的平均,和 Worker ?breadth 的 av 同一套)用電腦的元大 1 分 K 自己算(和 br_local 同一批資料)"""
    ser = _br_ser(day)   # 2026-11-22 使用者「全部做」(檢查):和 br_local 同一批股票(整份名單)
    if not ser: return {}
    last = _TB.get("last") or ""
    out = {}; idx = {c: 0 for c in ser}; cur = {}
    t = "09:00"
    while t <= last and t <= "13:30":
        sp = 0.0; npn = 0
        for c, (y, rows) in ser.items():
            i = idx[c]
            while i < len(rows) and rows[i][0] <= t: cur[c] = float(rows[i][1][4]); i += 1
            idx[c] = i
            z = cur.get(c)
            if z is None or z <= 0: continue
            sp += (z / y - 1) * 100; npn += 1
        if npn: out[t] = round(sp / npn, 3)
        t = hm_add(t, 1)
    return out


def av_fill(day, av):
    """雲端名單平均缺的分鐘(或整個抓不到)→ 用電腦自己算的補上;雲端有的照雲端"""
    try:
        loc = av_local(day)
        if not loc: return av
        add = {k: v for k, v in loc.items() if k not in av}
        if add:
            if not av: log(f"名單平均:雲端沒有,用電腦元大 K 自己算({len(add)} 分鐘)")
            av = dict(av); av.update(add); av = dict(sorted(av.items()))
    except Exception as e: log("名單平均自己算失敗", repr(e))
    return av


def br_fill(day, br):
    """雲端寬度缺的分鐘(或整個抓不到)→ 用電腦自己算的補上;雲端有的照雲端"""
    try:
        loc = br_local(day)
        if not loc: return br
        add = {k: v for k, v in loc.items() if k not in br}
        if add:
            log(f"寬度:雲端缺 {len(add)} 分鐘({min(add)}~{max(add)}),用電腦元大 K 補上")
            br = dict(br); br.update(add); br = dict(sorted(br.items()))
    except Exception as e: log("寬度自己算失敗", repr(e))
    return br


# ── 模擬器:每個工作行程只載入一次 pandas,之後用 runpy 一檔一檔跑 ──
BASE_ENV = dict(os.environ)   # 每次跑模擬器前把環境變數還原(判一的 OBVCROSS / GAPMIN… 不能留給判二;2026-10-29 回放抓到的 bug)
_CSV = {}
def _csv_cache_on():
    """2026-11-06 加速:工作行程裡 pandas.read_csv 依(檔案, 修改時間, 大小, 參數)快取,前幾週的 K 不每次重讀;回傳複本(模擬器改了也不影響快取)"""
    import pandas as pd
    if getattr(pd.read_csv, "_cached", False): return
    raw = pd.read_csv
    def rc(f, *a, **kw):
        try:
            st = os.stat(f); key = (str(f), st.st_mtime_ns, st.st_size, repr(a), repr(sorted(kw.items())))
        except Exception:
            return raw(f, *a, **kw)
        df = _CSV.get(key)
        if df is None:
            if len(_CSV) > 4000: _CSV.clear()
            df = _CSV[key] = raw(f, *a, **kw)
        return df.copy()
    rc._cached = True; pd.read_csv = rc

_SIM_CO = {"key": None, "co": None}
def _sim_code():
    """2026-11-06 13:21 使用者「分秒必爭」:sim_day.py(1,800 行)每個工作都重新讀檔、編譯一次 → 每個工作行程只編譯一次;檔案改了(規則每 30 分鐘重抓)才重編"""
    f = SIMD / "sim_day.py"; st = f.stat(); key = (st.st_mtime_ns, st.st_size)
    if _SIM_CO["key"] != key:
        _SIM_CO["co"] = compile(f.read_bytes(), str(f), "exec"); _SIM_CO["key"] = key
    return _SIM_CO["co"]

_SIMD_MODS = {"key": None}
def _simd_fresh():
    """2026-11-22 使用者「全部做」(E5):工作行程的 sys.modules 會留著第一次 import 的 rs_env(sim_day.py 裡 import rs_env 拿到的是快取的舊模組)→
       盤中重抓規則(fetch_rules)後,主程式 reload_envs 用新的 rs_env(tx_ok / txsync…),工作行程裡的模擬器卻還用舊的,要重開才一致。
       每次跑模擬器前看 SIMD 裡 .py 檔(rs_env.py…)的修改時間 / 大小;和上次不同(含這個工作行程第一次跑)→ 把從 SIMD 載入的模組從 sys.modules 拿掉,
       模擬器下次 import 就讀新的。sim_day.py 本身的快取(_sim_code / _ss_split)本來就照檔案修改時間 / 大小重編;read_csv 快取也照檔案修改時間"""
    try: key = tuple(sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in SIMD.glob("*.py")))
    except Exception: key = None
    if key == _SIMD_MODS["key"]: return False
    first = _SIMD_MODS["key"] is None; _SIMD_MODS["key"] = key; d = str(SIMD.resolve()) if SIMD.exists() else str(SIMD)
    for nm, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None) or ""
        try:
            if f and os.path.dirname(os.path.abspath(f)) in (d, str(SIMD)): sys.modules.pop(nm, None)
        except Exception: pass
    return not first

def _sim_one(args):
    code, name, rs, env, day = args
    _simd_fresh()   # 2026-11-22 使用者「全部做」(E5)
    sys.path.insert(0, str(SIMD))
    os.environ.clear(); os.environ.update(BASE_ENV)
    os.environ.update(env); os.environ["DAY"] = day; os.environ["REPO_DIR"] = str(DATA); os.environ["SIM_DIR"] = str(SIMD)
    os.environ["POOL"] = str(DATA / "pool_today.json")
    for k in ("TRACESTOP", "TRACEF", "TRACEX", "TRACET", "TRACES", "TRACELC", "TRACED", "TRACEG", "TRACE", "OBCTRACE"): os.environ.pop(k, None)
    buf = io.StringIO(); sys.argv = ["sim_day.py", code, name, "10", "10"]
    try:
        co = _sim_code()
        if CFG.get("ENGINE_CSV_CACHE", "1") == "1": _csv_cache_on()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            exec(co, {"__name__": "__main__", "__file__": str(SIMD / "sim_day.py"), "__builtins__": __builtins__})   # 2026-11-06 加速:同 runpy.run_path(每次全新的變數空間),但程式只編譯一次
    except SystemExit:
        pass
    except Exception as e:
        return (code, rs, "", f"{type(e).__name__}: {e}")
    return (code, rs, buf.getvalue(), "")



# ── 2026-11-20 20:40 使用者「改1,2」① 前段共用:同一檔股票的各判別式,sim_day.py 前段(讀 K、算指標,到 MODE 分流前)只跑一次 ──
#   原本每檔每個判別式都從頭跑(讀前三週 K、算 Ka / OBV…),前段約佔每次的 60%,11 個判別式重複 11 遍。
#   做法:前段一句一句跑、記下每句讀到哪些設定;在「這組判別式設定不一樣的句子」(Ka 跨日 / OBV 跨日…)前面存一份(存檔點);
#   下一個判別式找最後一個「之前讀到的設定都和自己一樣」的存檔點,複製一份(資料深拷貝,前段定義的函式改指向新的變數空間),
#   先把純常數句(ENTRYMAX = float(os.environ.get(...)) 這種)換成自己的設定重跑,再接著往下跑、跑後段。
#   2026-11-20 雲端驗證:11/18~11/20 每檔 × 11 個判別式的模擬器輸出和原本逐字相同。共用這條路出任何錯 → 這個判別式改用原本整支重跑(結果和以前一樣)。
#   ENGINE_PREFIX_SHARE=0 關掉(照原本一檔一判)
import ast as _ast, copy as _copy, types as _types
from collections.abc import MutableMapping as _MM
_SS_MARK = "if os.environ.get('MODE','one') == 'rf':"
_SS = {"key": None}
_SS_OKCALL = {"float", "int", "str", "bool", "abs", "min", "max", "round", "len"}
_SS_OKATTR = ("environ", "argv", "get", "lower", "strip", "split", "upper")

def _ss_names(node, store=False):
    return {n.id for n in _ast.walk(node) if isinstance(n, _ast.Name) and isinstance(n.ctx, _ast.Store if store else _ast.Load)}

def _ss_is_env(x):
    return isinstance(x, _ast.Attribute) and x.attr == "environ" and isinstance(x.value, _ast.Name) and x.value.id == "os"

def _ss_pure_expr(e):
    """只用設定 / 字面值 / float()… 算出來的式子(重跑很便宜、不改任何資料)
       2026-11-21 收緊(檢查抓到的理論漏洞):.get 只認 os.environ.get;不可以有 [] {} 這種可變的值(之後被改內容會被重跑清掉)"""
    for n in _ast.walk(e):
        if isinstance(n, _ast.Call):
            f = n.func
            if isinstance(f, _ast.Name) and f.id in _SS_OKCALL: continue
            if isinstance(f, _ast.Attribute) and f.attr == "get" and _ss_is_env(f.value): continue
            if isinstance(f, _ast.Attribute) and f.attr in ("lower", "strip", "split", "upper"): continue
            return False
        if isinstance(n, (_ast.Lambda, _ast.NamedExpr, _ast.Await, _ast.Yield, _ast.YieldFrom, _ast.ListComp, _ast.DictComp, _ast.SetComp, _ast.GeneratorExp, _ast.List, _ast.Dict, _ast.Set)): return False
        if isinstance(n, _ast.Attribute) and n.attr not in _SS_OKATTR: return False
        if isinstance(n, _ast.Attribute) and n.attr == "environ" and not _ss_is_env(n): return False
    return True

def _ss_uses(tree):
    """名字 → 在哪裡被用到(非區域變數):top-level 句號集合;在函式裡 / globals()['名字'] 用到的記 -1"""
    out = {}
    def add(nm, k): out.setdefault(nm, set()).add(k)
    def visit(node, k, locs):
        if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.Lambda)):
            a = node.args; mine = {x.arg for x in a.args + a.kwonlyargs + getattr(a, "posonlyargs", [])} | ({a.vararg.arg} if a.vararg else set()) | ({a.kwarg.arg} if a.kwarg else set())
            body = node.body if isinstance(node.body, list) else [node.body]
            glb = {n for b in body for x in _ast.walk(b) if isinstance(x, (_ast.Global, _ast.Nonlocal)) for n in x.names}
            mine |= {x.id for b in body for x in _ast.walk(b) if isinstance(x, _ast.Name) and isinstance(x.ctx, _ast.Store)} - glb
            for d in getattr(node, "decorator_list", []) + list(a.defaults) + [x for x in a.kw_defaults if x is not None]: visit(d, k, locs)
            for b in body: visit(b, -1, locs | mine)
            return
        if isinstance(node, _ast.Name) and node.id not in locs: add(node.id, k)
        if isinstance(node, _ast.Constant) and isinstance(node.value, str): add(node.value, -1 if k == -1 else k)   # globals()['P'] 這種
        for ch in _ast.iter_child_nodes(node): visit(ch, k, locs)
    for k, st in enumerate(tree.body): visit(st, k, frozenset())
    return out

def _ss_split():
    """sim_day.py → 前段一句一句的程式 + 後段(檔案改了才重做)"""
    f = SIMD / "sim_day.py"; st = f.stat(); key = (st.st_mtime_ns, st.st_size)
    if _SS["key"] == key: return _SS
    src = f.read_bytes().decode("utf-8"); lines = src.split("\n"); path = str(f)
    i = next((k for k, l in enumerate(lines) if l.startswith(_SS_MARK)), None)
    _SS.update(key=key, pre=None, suf=None)
    if i is None: return _SS
    if re.search(r"from\s+os\s+import|(?<!os\.)\benviron\b|\bimport\s+os\s+as\b", "\n".join(lines[:i])): return _SS   # 前段不是用 os.environ 讀設定(記不到讀了哪些)→ 不共用,照原本一檔一判
    body = _ast.parse("\n".join(lines[:i]), path).body
    later_w = [set() for _ in body]; acc = set()
    for k in range(len(body) - 1, -1, -1):
        later_w[k] = set(acc); acc |= _ss_names(body[k], True) | {n.name for n in _ast.walk(body[k]) if isinstance(n, (_ast.FunctionDef, _ast.ClassDef))}
    stm = []
    for k, s_ in enumerate(body):
        tg = _ss_names(s_, True)
        pure = (isinstance(s_, _ast.Assign) and all(isinstance(x, (_ast.Name, _ast.Tuple, _ast.Store, _ast.Load)) for t in s_.targets for x in _ast.walk(t))
                and _ss_pure_expr(s_.value) and not (tg & later_w[k]))
        stm.append({"co": compile(_ast.Module(body=[s_], type_ignores=[]), path, "exec"), "pure": pure, "w": tg, "r": _ss_names(s_),
                    "strs": {n.value for n in _ast.walk(s_) if isinstance(n, _ast.Constant) and isinstance(n.value, str)}})
    # 2026-11-20 使用者「改B」:名單這類大資料(P / P2)只在前段一開始組好、之後沒人再碰 → 不用每個判別式深拷貝一份
    #   條件(程式自己檢查,模擬器改了會重算):名字只出現在前段 top-level 句子(不在任何函式裡、不在後段、沒有 globals()['名字']),記下最後出現的句號
    pre_u = _ss_uses(_ast.Module(body=body, type_ignores=[])); suf_u = _ss_uses(_ast.parse("\n" * i + "\n".join(lines[i:]), path))
    last = {nm: max(ks) for nm, ks in pre_u.items() if -1 not in ks and nm not in suf_u}
    _SS.update(pre=stm, suf=compile("\n" * i + "\n".join(lines[i:]), path, "exec"), last=last)
    return _SS

class _SSRec(_MM):
    """前段跑的時候暫時換掉 os.environ:照常讀寫真的環境變數,另外記下讀了哪些"""
    def __init__(self, real): self.real = real; self.seen = set()
    def __getitem__(self, k): self.seen.add(k); return self.real[k]
    def get(self, k, d=None): self.seen.add(k); return self.real.get(k, d)
    def __contains__(self, k): self.seen.add(k); return k in self.real
    def __setitem__(self, k, v): self.real[k] = v
    def __delitem__(self, k): del self.real[k]
    def __iter__(self): return iter(self.real)
    def __len__(self): return len(self.real)

_SS_SKIP = (_types.ModuleType, type, _types.BuiltinFunctionType, _types.CodeType)
def _ss_clone(g, share=()):
    """前段的變數空間複製一份:資料深拷貝,前段定義的函式改指向新的空間;share = 之後沒人會碰的名字(直接共用,不拷貝)"""
    ng = {}; memo = {id(g): ng}
    for k, v in g.items():
        if k == "__builtins__" or k in share or isinstance(v, _SS_SKIP) or isinstance(v, _types.FunctionType): ng[k] = v
        else: ng[k] = _copy.deepcopy(v, memo)
    for k, v in g.items():
        if isinstance(v, _types.FunctionType) and v.__globals__ is g:
            f = _types.FunctionType(v.__code__, ng, v.__name__, _copy.deepcopy(v.__defaults__, memo), v.__closure__)
            f.__kwdefaults__ = v.__kwdefaults__; f.__dict__.update(v.__dict__); ng[k] = f
    return ng

def _ss_deps(stm, k, envk):
    """前 k 句:非純常數句讀到的設定 + 它們(直接或間接)用到的純常數句讀到的設定"""
    need = set(); keys = set()
    for j in range(k):
        if not stm[j]["pure"]: keys |= envk[j]; need |= stm[j]["r"]
    for j in range(k - 1, -1, -1):
        if stm[j]["pure"] and stm[j]["w"] & need: keys |= envk[j]; need |= stm[j]["r"]
    return keys

def _sim_env(env, day):
    os.environ.clear(); os.environ.update(BASE_ENV)
    os.environ.update(env); os.environ["DAY"] = day; os.environ["REPO_DIR"] = str(DATA); os.environ["SIM_DIR"] = str(SIMD)
    os.environ["POOL"] = str(DATA / "pool_today.json")
    for k in ("TRACESTOP", "TRACEF", "TRACEX", "TRACET", "TRACES", "TRACELC", "TRACED", "TRACEG", "TRACE", "OBCTRACE"): os.environ.pop(k, None)

def _sim_group(args):
    """一檔股票、多個判別式(照傳進來的順序)→ [(代碼, 判別式, 輸出, 錯誤)]"""
    code, name, envs, day = args
    if CFG.get("ENGINE_PREFIX_SHARE", "1") != "1": return [_sim_one((code, name, rs, env, day)) for rs, env in envs]
    _simd_fresh()   # 2026-11-22 使用者「全部做」(E5):規則檔換了 → 工作行程丟掉舊的 rs_env
    sys.path.insert(0, str(SIMD)); out = []
    try:
        C = _ss_split(); stm = C["pre"]
        if CFG.get("ENGINE_CSV_CACHE", "1") == "1": _csv_cache_on()
    except Exception as e:
        log("前段共用準備失敗 → 照原本一檔一判", repr(e)); stm = None
    if stm is None: return [_sim_one((code, name, rs, env, day)) for rs, env in envs]
    n = len(stm); path = str(SIMD / "sim_day.py")
    vary = {k for k in set().union(*[set(e) for _, e in envs]) if len({str(e.get(k)) for _, e in envs}) > 1}
    pn = {}
    for s_ in stm:
        if s_["pure"]:
            for w in s_["w"]: pn[w] = s_["strs"]
    cut = {k for k, s_ in enumerate(stm) if not s_["pure"] and ((s_["strs"] & vary) or any(pn.get(r, set()) & vary for r in s_["r"]))}
    _c0 = min(cut) if cut else n
    share = {nm for nm, k in (C.get("last") or {}).items() if k < _c0} if CFG.get("ENGINE_SHARE_RO", "1") == "1" else set()   # 最後一次出現在第一個存檔點之前 → 存檔後沒人碰
    cps = []   # 存檔點 [(句號, ((設定, 值)…), 變數空間, 到這裡的輸出, 每句讀到的設定)]
    for rs, env in envs:
        _sim_env(env, day); sys.argv = ["sim_day.py", code, name, "10", "10"]; buf = io.StringIO(); err = ""; real = os.environ
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                cp = None
                for c in cps:
                    if (cp is None or c[0] > cp[0]) and all(real.get(k) == v for k, v in c[1]): cp = c
                if cp is None:
                    k0 = 0; g = {"__name__": "__main__", "__file__": path, "__builtins__": __builtins__}; envk = [set() for _ in stm]; ptxt = ""
                else:
                    k0, _, g0, ptxt, envk0 = cp; g = _ss_clone(g0, share); envk = [set(x) for x in envk0]
                    for j in range(k0):
                        if stm[j]["pure"]: exec(stm[j]["co"], g)   # 純常數句換成這個判別式的設定
                print(ptxt, end=""); pbuf = io.StringIO()
                try:
                    with contextlib.redirect_stdout(pbuf):
                        for k in range(k0, n):
                            if k in cut and k > k0:
                                ks = _ss_deps(stm, k, envk)
                                cps.append((k, tuple((x, real.get(x)) for x in sorted(ks)), _ss_clone(g, share), ptxt + pbuf.getvalue(), [set(x) for x in envk]))
                            rec = _SSRec(real); os.environ = rec
                            try: exec(stm[k]["co"], g)
                            finally: os.environ = real; envk[k] = rec.seen
                finally: print(pbuf.getvalue(), end="")
                ks = tuple((x, real.get(x)) for x in sorted(_ss_deps(stm, n, envk)))
                if not any(c[0] == n and c[1] == ks for c in cps): cps.append((n, ks, _ss_clone(g, share), ptxt + pbuf.getvalue(), [set(x) for x in envk]))
                exec(C["suf"], g)
        except SystemExit:
            pass
        except Exception:
            os.environ = real; out.append(_sim_one((code, name, rs, env, day))); continue   # 共用這條路出錯(含模擬器本身的錯)→ 這個判別式照原本整支重跑,結果和以前一樣
        finally:
            os.environ = real
        out.append((code, rs, buf.getvalue(), err))
    return out


RE_ENTRY = re.compile(r"^\s*(\d\d:\d\d) (強)?(多|空)(✓)?[✓✕]* 價 ([\d.]+) .*→ 進場 ([\d.]+) ×(\d+)張")
RE_FB = re.compile(r"^\s*(\d\d:\d\d) 假突破跌破 Ka.*→ 進場空 ([\d.]+) ×(\d+)張,停損 ([\d.]+)")
RE_T4 = re.compile(r"^\s*(\d\d:\d\d) 判四 .*→ 進場空 ([\d.]+) ×(\d+)張,停損 ([\d.]+)")
RE_T8 = re.compile(r"^\s*(\d\d:\d\d) 判[八九十] .*→ 進場空 ([\d.]+) ×(\d+)張,停損 ([\d.]+)")   # 2026-11-18 23:35 加判十   # 2026-11-14 判八(新低帶量做空)進場
RE_T5 = re.compile(r"^\s*(\d\d:\d\d) 判五 .*→ 進場空 ([\d.]+) ×(\d+)張,停損 ([\d.]+)")   # 2026-11-05 判五(衝高失敗、回頭跌破做空)進場   # 2026-10-31 判四(新轉折做空)進場,停損價由模擬器算好
RE_T7 = re.compile(r"^\s*(\d\d:\d\d) 判七 .*?量縮 ([\d.]+) 離今高 ([\d.]+)% 今高離VWAP ([-\d.]+)% → 進場空 ([\d.]+) ×(\d+)張,停損 ([\d.]+)")   # 2026-11-09 觀察版判七進場(帶量縮 / 離今高 / 今高離 VWAP,12/06 驗證用)
RE_T6 = re.compile(r"^\s*(\d\d:\d\d) 判六 超賣急彈 低 ([\d.]+).*?彈 ([\d.]+)% RSI ([\d.]+) 跳空 ([-+\d.]+)% → 進場多 ([\d.]+) ×(\d+)張 停損 ([\d.]+)")   # 2026-11-10 觀察版判六(超賣急彈做多)進場
RE_T6K = re.compile(r"^\s*(\d\d:\d\d) 判六 午盤Ka穿VWAP 離低 ([\d.]+)% Oa−Ob ([-\d.]+)% RSI ([\d.]+) → 進場多 ([\d.]+) ×(\d+)張 停利 ([\d.]+) 停損 ([\d.]+)")   # 2026-11-10 23:05 判六改成「午盤 Ka 穿 VWAP 追多」(使用者「改為判六 原判六封存」;觀察版,中繼不下單)
RE_T12 = re.compile(r"^\s*(\d\d:\d\d) 判一急彈空 回Kb 寬度 ([-+\d.]+)/([-+\d.]+) 量比 ([\d.]+) → 進場空 ([\d.]+) ×(\d+)張 停利 ([\d.]+) 停損 ([\d.]+)")   # 2026-11-21 判一急彈空(一2)
RE_T63 = re.compile(r"^\s*(\d\d:\d\d) 判六3 Ka跌破VWAP 離高 ([\d.]+)% RSI ([\d.]+) → 進場空 ([\d.]+) ×(\d+)張 停利 ([\d.]+) 停損 ([\d.]+)")   # 2026-11-12 23:40 判六做空(判六3)併入判六
RE_T32 = re.compile(r"^\s*(\d\d:\d\d) 判三2(空|多) (相似 .*?) → 進場(空|多) ([\d.]+) ×(\d+)張")   # 2026-11-24 三2(判新)進場:模擬器 MODE=nj
RE_T72 = re.compile(r"^\s*(\d\d:\d\d) 判七2\(極端日\) (.*?) → 進場空 ([\d.]+) ×(\d+)張")   # 2026-11-24 七2(極端日做空)進場:模擬器 MODE=ext
RE_T64 = re.compile(r"^\s*(\d\d:\d\d) 判六4\(恐慌翻紅\) (.*?) → 進場多 ([\d.]+) ×(\d+)張")   # 2026-11-25 六4(恐慌反轉翻紅做多)進場:模擬器 MODE=rev
RE_T67 = re.compile(r"^\s*(\d\d:\d\d) 強者恆強 (.*?) → 進場多 ([\d.]+) ×(\d+)張,停損 ([\d.]+) 停利 ([\d.]+)")   # 2026-12-01 六7「強者恆強」進場:模擬器 MODE=mom(內文「多 強者」)
RE_T66 = re.compile(r"^\s*(\d\d:\d\d) 強勢多 (.*?) → 進場多 ([\d.]+) ×(\d+)張,停損 ([\d.]+) 停利 ([\d.]+)")   # 2026-11-29 #45 六6 進場:模擬器 MODE=rsx
RE_T65 = re.compile(r"^\s*(\d\d:\d\d) 強回 (.*?) → 進場多 ([\d.]+) ×(\d+)張,停損 ([\d.]+) 停利 ([\d.]+)")   # 2026-11-28 #36 六5(強勢股回檔做多)進場:模擬器 MODE=pullv
RE_T102 = re.compile(r"^\s*(\d\d:\d\d) 十2 開高走低 (.*?) → 進場空 ([\d.]+) ×(\d+)張,停損 ([\d.]+) 停利 ([\d.]+)")   # 2026-12-05 十2「開高走低」進場:模擬器 MODE=gh9(內文「空 開高走低」)
RE_T73 = re.compile(r"^\s*(\d\d:\d\d) 判七3\(大跌日\) (.*?) → 進場空 ([\d.]+) ×(\d+)張")   # 2026-11-25 七3(大跌日順勢空)進場:模擬器 MODE=ext EXDIR=-1
RE_EXIT = re.compile(r"^\s*(\d\d:\d\d) (.+?) 出 ([\d.]+)\s*$")
RE_REV = re.compile(r"^\s*(\d\d:\d\d) .*→ (反向確認點|逆勢單遇反向點) 平倉 ([\d.]+)")
# 2026-11-29 假盤回放抓到(11/26 六5 台郡 6269):停損加量能(rs_env IRON_SL_VOL)—— 模擬器先記「11:23 停損 1.5% 出 63.80」,
#   之後 close_trade → _slvol 才判斷「台指期量不夠 → 無量反彈先不停」續抱,真正的出場只在交易結果行([…(無量續抱)→ 13:20] / 硬停 / 量回來 …)。
#   引擎原本照第一行就發「停損 立即平倉」(手機通知錯、虛擬部位提早平;中繼對有訊號停損的部位本來就不理這則、自己照量判斷)
RE_SLV = re.compile(r"^\s*(\d\d:\d\d) (.+?) → 台指期近 \d+ 分量不到前 10 天平均 [\d.]+ 倍,無量反彈先不停")
RE_SUM = re.compile(r"^\s*做[多空] (\d\d:\d\d) 進 [\d.]+ ×\d+張 → (\d\d:\d\d) 出 ([\d.]+) \[(.+)\]")
# 2026-11-04 22:40 漏洞修正(使用者「找 判一二三四 漏洞」):判二 11/04 起晚 2 根進場(ENTRYDELAY=2),模擬器的訊號那行改成「→ 2 分鐘後進場(模擬通知延遲)」、
#   真正進場是後面另一行「延遲進場 35.30 ×9張(訊號 11:30)」,RE_ENTRY 兩行都對不上 → 11/04 電腦判二一筆進場都沒發。訊號行記下方向,延遲進場那行才算進場(時間 = 進場那根,和手機「空進」同一根)
RE_DSIG = re.compile(r"^\s*(\d\d:\d\d) (強)?(多|空)(✓)?[✓✕]* 價 ([\d.]+) .*→ \d+ 分鐘後進場")
RE_DLY = re.compile(r"^\s*(\d\d:\d\d) 延遲進場 ([\d.]+) ×(\d+)張")


CUSTOM_EXIT_RS = {"四", "五", "六", "六3", "七", "八", "九", "十", "一2", "三2", "七2", "七3", "六4", "六5", "六6", "六7", "十2"}   # 2026-11-22 自訂模式:出場行 = 上一根收盤判斷、這根開盤出(見 _now_ok)
def parse_events(out, rs=None):
    """模擬器輸出 → [(tm, 'entry'|'exit', dict)] 依時間順序;rs = 判別式(自訂模式的出場行標 custom,盤中形成中那根也算,見 _now_ok)"""
    ev = []; dsig = None; cx = rs in CUSTOM_EXIT_RS; slv = set(); resort = False
    for line in out.splitlines():
        m = RE_DSIG.match(line)
        if m: dsig = {"side": 1 if m.group(3) == "多" else -1, "strong": bool(m.group(2)), "sig": float(m.group(5))}; continue
        m = RE_DLY.match(line)
        if m:
            if dsig: ev.append((m.group(1), "entry", {"side": dsig["side"], "strong": dsig["strong"], "sig": dsig["sig"], "px": float(m.group(2)), "lots": int(m.group(3)), "text": ("多" if dsig["side"] > 0 else "空") + "進"}))
            dsig = None; continue
        m = RE_ENTRY.match(line)
        if m:
            ev.append((m.group(1), "entry", {"side": 1 if m.group(3) == "多" else -1, "strong": bool(m.group(2)), "sig": float(m.group(5)), "px": float(m.group(6)), "lots": int(m.group(7)), "text": ("強" if m.group(2) else "") + m.group(3) + (m.group(4) or "")})); continue   # text 和手機 m.text 一樣:空✓ / 多✓ / 強空…
        m = RE_FB.match(line)
        if m:
            ev.append((m.group(1), "entry", {"side": -1, "strong": False, "sig": float(m.group(2)), "px": float(m.group(2)), "lots": int(m.group(3)), "text": "空✓破", "sl": float(m.group(4))})); continue
        m = RE_T12.match(line)
        if m:
            ev.append((m.group(1), "entry", {"side": -1, "strong": False, "sig": float(m.group(5)), "px": float(m.group(5)), "lots": int(m.group(6)), "text": "空", "tp": float(m.group(7)), "sl": float(m.group(8)),
                                             "vr": float(m.group(4)), "note": f"急彈空 寬度 3分 {m.group(2)} / 30分 {m.group(3)} 量比 {m.group(4)}"})); continue
        m = RE_T32.match(line)
        if m:
            sd_ = 1 if m.group(4) == "多" else -1
            ev.append((m.group(1), "entry", {"side": sd_, "strong": False, "sig": float(m.group(5)), "px": float(m.group(5)), "lots": int(m.group(6)), "text": "多" if sd_ > 0 else "空",
                                             "note": "判新 " + re.sub(r"[{}']", "", m.group(3)).replace(":", "")})); continue
        m = RE_T72.match(line)
        if m:
            ev.append((m.group(1), "entry", {"side": -1, "strong": False, "sig": float(m.group(3)), "px": float(m.group(3)), "lots": int(m.group(4)), "text": "空 極端",
                                             "note": f"極端日 {m.group(2)}"})); continue
        m = RE_T64.match(line)
        if m:   # 2026-11-25 六4:內文「多 恐慌翻紅」(手機靠它辨認六4,帳本鍵 六4|代碼)
            ev.append((m.group(1), "entry", {"side": 1, "strong": False, "sig": float(m.group(3)), "px": float(m.group(3)), "lots": int(m.group(4)), "text": "多 恐慌翻紅",
                                             "note": f"恐慌翻紅 {m.group(2)}"})); continue
        m = RE_T67.match(line)
        if m:   # 2026-12-01 六7「強者恆強」:內文「多 強者」(手機 judge.js 靠「多 強者」辨認六7,帳本鍵 六7|代碼);停損 1.5% / 停利 5% 由模擬器算好
            ev.append((m.group(1), "entry", {"side": 1, "strong": False, "sig": float(m.group(3)), "px": float(m.group(3)), "lots": int(m.group(4)), "text": "多 強者",
                                             "sl": float(m.group(5)), "tp": float(m.group(6)), "note": f"強者恆強 {m.group(2)}"})); continue
        m = RE_T66.match(line)
        if m:   # 2026-11-29 #45 六6:內文「多 強勢」(手機 judge.js 靠「多 強勢」辨認六6,帳本鍵 六6|代碼);停損 / 停利由模擬器算好
            ev.append((m.group(1), "entry", {"side": 1, "strong": False, "sig": float(m.group(3)), "px": float(m.group(3)), "lots": int(m.group(4)), "text": "多 強勢",
                                             "sl": float(m.group(5)), "tp": float(m.group(6)), "note": f"強勢 {m.group(2)}"})); continue
        m = RE_T65.match(line)
        if m:   # 2026-11-28 #36 六5:內文「多 強回」(手機 judge.js 靠「強回」辨認六5,帳本鍵 六5|代碼);停損 PVSL 1.5% / 停利 PVTP 3% 由模擬器算好
            ev.append((m.group(1), "entry", {"side": 1, "strong": False, "sig": float(m.group(3)), "px": float(m.group(3)), "lots": int(m.group(4)), "text": "多 強回",
                                             "sl": float(m.group(5)), "tp": float(m.group(6)), "note": f"強回 {m.group(2)}"})); continue
        m = RE_T102.match(line)
        if m:   # 2026-12-05 十2「開高走低」:內文「空 開高走低」(手機 judge.js / trader 靠「開高走低」辨認十2,帳本鍵 十2|代碼);停損 2.5% / 停利 5% 由模擬器算好
            ev.append((m.group(1), "entry", {"side": -1, "strong": False, "sig": float(m.group(3)), "px": float(m.group(3)), "lots": int(m.group(4)), "text": "空 開高走低",
                                             "sl": float(m.group(5)), "tp": float(m.group(6)), "note": f"開高走低 {m.group(2)}"})); continue
        m = RE_T73.match(line)
        if m:   # 2026-11-25 七3:內文「空 大跌」(手機靠它辨認七3,帳本鍵 七3|代碼)
            ev.append((m.group(1), "entry", {"side": -1, "strong": False, "sig": float(m.group(3)), "px": float(m.group(3)), "lots": int(m.group(4)), "text": "空 大跌",
                                             "note": f"大跌日 {m.group(2)}"})); continue
        m = RE_T63.match(line)
        if m:
            ev.append((m.group(1), "entry", {"side": -1, "strong": False, "sig": float(m.group(4)), "px": float(m.group(4)), "lots": int(m.group(5)), "text": "空", "tp": float(m.group(6)), "sl": float(m.group(7)),
                                             "note": f"午盤Ka跌破VWAP 離高 {m.group(2)}% RSI {m.group(3)}"})); continue
        m = RE_T6K.match(line)
        if m:
            ev.append((m.group(1), "entry", {"side": 1, "strong": False, "sig": float(m.group(5)), "px": float(m.group(5)), "lots": int(m.group(6)), "text": "多", "tp": float(m.group(7)), "sl": float(m.group(8)),
                                             "note": f"午盤Ka穿VWAP 離低 {m.group(2)}% Oa−Ob {m.group(3)}% RSI {m.group(4)}"})); continue
        m = RE_T6.match(line)
        if m:
            ev.append((m.group(1), "entry", {"side": 1, "strong": False, "sig": float(m.group(6)), "px": float(m.group(6)), "lots": int(m.group(7)), "text": "多", "sl": float(m.group(8)),
                                             "tp": round(float(m.group(2)) * (1 + float(os.environ.get("T6RTPL_SHOW", "3")) / 100), 2), "note": f"低 {m.group(2)} 彈 {m.group(3)}% RSI {m.group(4)} 跳空 {m.group(5)}%"})); continue
        m = RE_T7.match(line)
        if m:
            ev.append((m.group(1), "entry", {"side": -1, "strong": False, "sig": float(m.group(5)), "px": float(m.group(5)), "lots": int(m.group(6)), "text": "空", "sl": float(m.group(7)),
                                             "note": f"量縮 {m.group(2)} 離今高 {m.group(3)}% 今高離VWAP {m.group(4)}%"})); continue
        m = RE_T4.match(line) or RE_T5.match(line) or RE_T8.match(line)
        if m:
            ev.append((m.group(1), "entry", {"side": -1, "strong": False, "sig": float(m.group(2)), "px": float(m.group(2)), "lots": int(m.group(3)), "text": "空", "sl": float(m.group(4))})); continue
        m = RE_SLV.match(line)
        if m:   # 無量續抱:拿掉剛剛那則同一根的停損出場(還抱著),真正出場看交易結果行
            for i in range(len(ev) - 1, -1, -1):
                if ev[i][1] == "exit" and ev[i][0] == m.group(1): ev.pop(i); slv.add(m.group(1)); break
                if ev[i][1] == "entry": break
            continue
        m = RE_SUM.match(line)
        if m:
            w = m.group(4)
            if ("無量續抱" in w or "量回來" in w) and not w.endswith("→ 收盤"):   # → 收盤 = 資料到這根還抱著(回放 / 盤中最後一根),不是出場
                ev.append((m.group(2), "exit", {"why": w, "px": float(m.group(3)), "custom": cx})); resort = True
            continue
        m = RE_REV.match(line)
        if m:
            ev.append((m.group(1), "exit", {"why": m.group(2), "px": float(m.group(3)), "custom": cx})); continue
        m = RE_EXIT.match(line)
        if m and not line.startswith("  [") and "進場" not in line:
            ev.append((m.group(1), "exit", {"why": m.group(2), "px": float(m.group(3)), "custom": cx}))
    if resort: ev.sort(key=lambda e: e[0])   # 交易結果行在事件後面印 → 照時間排回去(sort 穩定:同一分鐘照原順序)
    return ev


def _now_ok(tm, kind, d, upto):
    """2026-11-22 隔壁檢查轉達、使用者「確實存在、對我們不利的你就解決」:出場晚 1 分鐘。
    自訂模式(判四 五 六 六3 七 八 九 十 一2)的出場行 = 用上一根(已收完)收盤判斷、這一根開盤出場,寫在「這一根」的時間;
    盤中這一根就是正在形成那根(時間 = upto),原本 tm >= upto 一律丟掉 → 晚整整 1 分鐘才推。
    → 這種出場行在 tm == upto 也算(這根的開盤價已知;同一根盤中碰到停損 / 停利價 = 真的碰到了,也照算;判斷用的都是收完的上一根,下一輪重算不會消失)。
    一般流程(判一 / 二 / 三)的出場是用這根自己的收盤判斷,形成中那根的收盤還不算數 → 照舊等收完。
    判一 / 二的延遲進場行照舊等收完:做多前要看「這一分鐘」的大盤寬度(LONGBRMAX),形成中那分鐘的寬度還沒到,先發的話下一輪可能變成取消 → 會被當成訊號消失平倉。
    回測不受影響(模擬器算法沒變)"""
    if tm < upto: return True
    if tm > upto: return False
    return kind == "exit" and bool(d.get("custom"))


def sim_trades(ev, upto):
    """2026-10-29 事件 → 模擬器現在的交易清單 {進場 K 時間: (進場 dict, 出場 (tm, dict) 或 None)} + 最後還開著的那筆的進場時間"""
    trades = {}; cur = None
    for tm, kind, d in ev:
        if not _now_ok(tm, kind, d, upto): continue
        if kind == "entry":
            if cur is None: cur = tm; trades[tm] = (d, None)
        elif cur is not None:
            trades[cur] = (trades[cur][0], (tm, d)); cur = None
    return trades, cur


def exit_text(why):
    if why.startswith("浮平"): return "浮平 保本"   # 2026-11-30 13:30 七2 / 六4 浮平 1:100(浮贏曾 ≥ 1% 後回到進場價)
    if why.startswith("創高平"): return "創高平"
    if why.startswith("創低平"): return "創低平"   # 2026-11-30 18:28 六4 加權跌破訊號前今低 → 下一根開盤平(創高平的鏡像)   # 2026-11-30 16:37 七2 加權突破訊號前今高 → 下一根開盤平
    if "無量續抱)→ 13:20" in why: return "出"   # 2026-11-29 停損加量能續抱到 13:20(和一般 13:20 出場同一種)
    if why.startswith("硬停"): return "硬停"   # 2026-11-29 停損加量能續抱中虧到硬停
    if why.startswith("停利"): return "停利"
    if "總停損" in why: return "總平"           # 2026-11-11 22:47 使用者「總停損 =總平 移動停損利=移平」:通知標題用短名(原「總停損」)   # 2026-11-11 22:35 使用者「改 1 2 3 4 5」 5:鐵律出場照原名寫進通知標題,中繼才認得(有權取消預掛立即平)
    if "移動停損利" in why: return "移平"
    if "反轉平" in why: return "反轉平"   # 2026-11-23 🔒 鐵律 ⑨ V 型反轉空單平倉(使用者「解鎖 改」;rs_env.vrv_hit)
    if "急彈贏單" in why: return "急彈平"   # 2026-11-18 16:53 ⑧ 急彈贏單平倉
    if "急殺贏單" in why: return "急殺平"   # 2026-11-18 17:12 ⑧ 急殺贏單平倉
    if "停損" in why: return "停損"
    if why.startswith("OBV"): return "OBV"
    if "量縮轉折" in why: return "量縮轉折"   # 2026-11-06 判四第十九次修改:反向量縮轉折出場
    if why.startswith("超過"): return "超" + why.replace("超過", "").strip()
    if why.endswith("強制平倉"): return "出"
    if "反向" in why: return "反向"
    if "沒走" in why: return "沒走"
    if "保本" in why: return "保本"
    if "Kb" in why: return "破Kb"
    if "大盤起" in why: return why.strip()[:6]   # 2026-11-25 假盤回放:判三2 大盤起跌 / 起漲出場原本寫「出」,看起來和 13:20 一樣   # 2026-10-30 判一 / 判二 zoneHold:量縮回到 Ka~Kb 續抱後收盤越過 Kb 0.3% 出場
    return "出"


# ── 名單:照手機 buildPool / scan / tradable 篩(2026-10-29 稽核 #3;原本整份名單都算)──
FIN_FALLBACK = {"5820", "5871", "5876", "5878", "5880", "6005", "6024", "2820"}


def tick_pct(p):
    t = 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5
    return t / p * 100 if p > 0 else 99


def _f(v, d):
    try: return float(v) if v not in (None, "") else float(d)
    except Exception: return float(d)


CNT_ALL = 10 ** 6   # 2026-11-20 使用者「改」:監控檔數「不限」(主導機滾輪存「不限」;9999 以上也算不限)
def _cnt_of(v, cfgv):
    """監控檔數:主導機設定 → bridge.env ENGINE_MAX_CODES → 99;「不限」或 ≥ 9999 → CNT_ALL(不截斷)"""
    for x in (v, cfgv):
        if x is None or str(x).strip() == "": continue
        if "不限" in str(x): return CNT_ALL
        try: n = float(re.sub(r"[^\d.]", "", str(x)))
        except Exception: continue
        if n > 0: return CNT_ALL if n >= 9999 else int(n)
    return 99


def pool_rules(j, cap):
    r = (j.get("rules") or {}) if isinstance(j, dict) else {}
    # 2026-11-07 19:16 使用者「這裡面的設定 程式要照設定走」:監控低價 / 高價 / 最低振幅 / 監控檔數 改跟主導機的設定(cap=get 的 set);讀不到才用 bridge.env 的 ENGINE_*
    cs = lambda k, d: _f(re.sub(r"[^\d.]", "", str(CLOUD_SET.get(k, ""))) or d, d)
    return {"lo": max(_f(r.get("lo"), 10), cs("lo", _f(CFG.get("ENGINE_LO"), 10))),           # 滾輪「監控低價」(名單底線 10 元以下不會有)
            "hi": min(_f(r.get("hi"), 500), cs("hi", _f(CFG.get("ENGINE_HI"), 500))),           # 滾輪「監控高價」
            "amp": max(_f(r.get("min_amp"), 3.0), cs("amp", _f(CFG.get("ENGINE_AMP"), 3.0))),   # 滾輪「最低振幅」
            "size": int(_f(r.get("size"), 130)), "cnt": CNT_ALL,   # 2026-12-04 使用者「監控檔數 一律改為 不限」(原 _cnt_of(CLOUD_SET.get("cnt"), CFG.get("ENGINE_MAX_CODES")))
              # 滾輪「監控檔數」(2026-11-20 加「不限」)
            "tick": _f(r.get("tick_max_pct"), 0.5), "excl": [str(x) for x in (r.get("exclude_industry") or ["17"])],
            "a5": _f(r.get("avg5_min_amp"), 3.0), "hits": r.get("avg5_min_hits"),
            # 2026-11-07 16:15 使用者加手機滾輪「最低張數 / 成交K棒 / 連續天數」(初始 6000 / 250 / 1):跟主導機設定,讀不到用初始值
            "lots": _f(CLOUD_SET.get("lots"), 6000), "bars": _f(CLOUD_SET.get("bars"), 250), "days": int(_f(re.sub(r"\D", "", str(CLOUD_SET.get("days", "1"))) or 1, 1))}   # 2026-11-07 20:23 使用者「改回1」:讀不到用 1


def vnet(sd, e, x, q):
    """2026-11-13 虛擬一筆的淨輸贏(檢討 / 雲端虛擬明細同一個算法)"""
    buy, sell = (e, x) if sd > 0 else (x, e); b = buy * q * 1000; s_ = sell * q * 1000; fr, tx = cost_rates(); fee = lambda a: max(20, int(a * fr + 1e-6))
    return round(s_ - b - fee(b) - fee(s_) - int(s_ * tx + 1e-6))


def cost_rates():
    """2026-11-07 19:16 手續費跟主導機的設定(手機 cost() 同一套):單邊 = 證商費 × 手續折扣 + 證手費;證交稅只算賣出那邊"""
    p = lambda k, d: _f(re.sub(r"[^\d.]", "", str(CLOUD_SET.get(k, ""))) or d, d) / 100
    return p("broker", 0.1425) * p("disc", 25) + p("exch", 0), p("tax", 0.15)


LIMBARS = 10   # 2026-12-14 09:12 使用者「改」(臻鼎 4958 12/11 收跌停、有成交的 1 分 K 248 根 < 250 被排除)→ 選「漲跌停鎖住的分鐘不扣」:前一天收漲停 / 跌停 → K 棒門檻少 10 根


def days_ok(s, R):
    """手機 daysOk 同一套:連續 R["days"] 天,每天 成交張數 ≥ lots、有成交的 1 分K ≥ bars、振幅 ≥ amp(d3 = [[日期, 張數, K棒, 振幅], …] 新到舊)
       2026-12-14:前一天收漲停 / 跌停(名單 limit_up / limit_hit = 1,鎖住的分鐘沒有 K)→ 那一天 K 棒門檻少 LIMBARS 根(250 → 240)"""
    d3 = s.get("d3")
    b0 = R["bars"] - (LIMBARS if (s.get("limit_hit") == 1 or s.get("limit_up") == 1) else 0)
    if not isinstance(d3, list):   # 舊名單沒有 d3:只看前一天
        if s.get("lots") is not None and _f(s.get("lots"), 0) < R["lots"]: return False
        if s.get("bars") is not None and _f(s.get("bars"), 0) < b0: return False
        return True
    for i in range(R["days"]):
        if i >= len(d3) or not d3[i]: return False
        _, lo, br, am = (list(d3[i]) + [None] * 4)[:4]
        if lo is not None and lo < R["lots"]: return False
        if br is not None and br < (b0 if i == 0 else R["bars"]): return False
        if am is not None and am < R["amp"]: return False
    return True


def stock_ok(s, j, R):
    """手機 loadRemotePool 的 filter + buildPool 的 filter + scan 的價格 / 振幅 + tradable();回傳 None = 可以,否則是原因"""
    c = str(s.get("code", ""))
    if not re.fullmatch(r"[1-9]\d{3}", c): return "非普通股"
    if s.get("market") not in ("twse", "tpex"): return "市場"
    if c in set(map(str, j.get("disposed", []))) or s.get("disposed") is True: return "處置股"
    if c in set(map(str, j.get("attention", []))): return "注意股"
    try:   # 2026-10-30 11:08(實際時間)電腦開盤前複檢(elig.py)的結果也套上:名單檔漏的(10/30 東台)這裡擋
        import elig; eb = elig.blocked(c, "short")
        if eb: return eb
    except Exception: pass
    try: close = float(s.get("close"))
    except Exception: return "沒有收盤價"
    if not (R["lo"] <= close <= R["hi"]): return "價格範圍"
    if s.get("amp") is None or float(s["amp"]) < R["amp"]: return "振幅"
    # 2026-10-31 使用者選 B:昨收跌停也放行(和手機 tradable 一樣拿掉)
    if (str(s["industry"]) in R["excl"]) if s.get("industry") else (c.startswith("28") or c in FIN_FALLBACK): return "金融保險"
    if s.get("amp5") is not None and float(s["amp5"]) < R["a5"]: return "5 日振幅"
    if s.get("amp_hits") is not None and R["hits"] is not None and float(s["amp_hits"]) < float(R["hits"]): return "5 日振幅天數"
    if (float(s["tick_pct"]) if s.get("tick_pct") is not None else tick_pct(close)) > R["tick"]: return "一檔跳動"
    if s.get("daytrade") != 1: return "不可當沖"
    if s.get("short_first") != 1: return "不可先賣"   # 手機 tradable():dt && dtShort 才列入(沒標記 = 不可)
    return None


def set_desc(j, cap):
    """2026-11-11 17:02 使用者「主導機 明明設6000 成交K 明明設250 怎麼電腦自己變了」→ 開工 / 重選時把實際用的選股設定寫進紀錄(讀沒讀到主導機一看就知道)"""
    try:
        R = pool_rules(j if isinstance(j, dict) else {"pool": j}, cap); src = "主導機" if CLOUD_SET else "讀不到主導機,用預設"
        return f"選股設定({src}):{R['lo']:g}~{R['hi']:g} 元、振幅 ≥{R['amp']:g}%、張數 ≥{R['lots']:g}、成交K棒 ≥{R['bars']:g}、連續 {R['days']} 天、監控 {'不限' if R['cnt'] >= CNT_ALL else R['cnt']} 檔、多空上限 {cap:,}"
    except Exception as e: return f"選股設定(寫紀錄失敗 {e!r})"

def build_universe(j, day, cap, held=(), noted=(), old_src=None):
    """名單 → 今天要算的股票。held = 已推進場還開著的;noted = 今天推過通知的(和手機 scan 一樣不受篩選、不佔檔數)
       回傳 dict:codes / names / prev / mkts / canshort / no_new(今天通知過但現在不合格 → 只算平倉、不發新進場)/ src / stamp / why"""
    pool = j.get("pool", j if isinstance(j, list) else []) if isinstance(j, (dict, list)) else []
    if isinstance(j, list): j = {"pool": j}
    R = pool_rules(j, cap)
    src = {str(s["code"]): s for s in pool if "code" in s}
    # 2026-11-06 名單外手動成交的股票(中繼 extra_add 寫 engine_data/extra_codes.json):當成名單股照算判一~五,不篩、不佔檔數
    ex = [s for s in extra_codes(day) if str(s.get("code")) not in src]
    for s in ex: src[str(s["code"])] = s
    held = list(held) + [str(s["code"]) for s in ex]
    for c, s in (old_src or {}).items():
        if c not in src and (c in held or c in noted): src[c] = s   # 換名單後不見的、今天有通知的:用舊資料照算(平倉要靠它)
    carried = [c for c in list(held) + list(noted) if c in src]
    carried = list(dict.fromkeys(carried))
    stage1 = sorted([s for s in pool if str(s.get("code")) not in carried and re.fullmatch(r"[1-9]\d{3}", str(s.get("code", ""))) and s.get("market") in ("twse", "tpex")
                     and str(s.get("code")) not in set(map(str, j.get("disposed", []))) and R["lo"] <= _f(s.get("close"), 0) <= R["hi"] and s.get("amp") is not None and _f(s.get("amp"), 0) >= R["amp"] and days_ok(s, R)],
                    key=lambda s: -_f(s.get("lots"), 0))[: R["size"]]   # buildPool:成交張數大到小,前 size 名
    # 2026-11-03 20:50 使用者「查 味全」:11/02 最低價改 10 元時這裡還寫死 15 元 → 味全 13.65、彩晶 13.45 在名單裡卻沒算(電腦只算 60 檔),改成和手機 buildPool 一樣用 BASE.lo / hi / amp
    why = {}; rest = []
    for s in stage1:
        w = stock_ok(s, j, R)
        if w: why[w] = why.get(w, 0) + 1
        else: rest.append(str(s["code"]))
    n_held = len([c for c in held if c in src])
    codes = carried + rest[: max(0, R["cnt"] - n_held)]
    # 2026-11-22 使用者(判別式聊天轉達)「改:引擎計算迴圈的股票順序」:原本 carried(在手 / 今天通知過,set 轉 list 順序不固定)排最前面,
    #   09:06 重建、名單更新、名單外股票加入時會重排 → 同一分鐘同一判別式多檔新進場誰先拿額度不固定,回測總表對不上。
    #   改成固定照名單成交張數(pool 的 lots)大到小、同張數照代碼小到大;沒有張數的(名單外手動成交)排最後、照代碼。carried 只保證留在監控名單裡
    def _ord(c):
        lt = src.get(c, {}).get("lots")
        try: lt = float(lt) if lt is not None and not src[c].get("extra") else None
        except Exception: lt = None
        return (0, -lt, c) if lt is not None else (1, 0.0, c)
    codes = sorted(codes, key=_ord)
    no_new = {c for c in carried if not src[c].get("extra") and stock_ok(src[c], j, R)}
    names, prev, mkts, canshort = {}, {}, {}, {}
    for c in codes:
        s = src[c]; names[c] = s.get("name", "")
        prev[c] = s.get("close") if str(s.get("date") or j.get("date", "")) < day else s.get("prev")
        mkts[c] = "otc" if str(s.get("market", "")).lower() in ("otc", "tpex") else "tse"
        canshort[c] = s.get("daytrade") == 1 and s.get("short_first") == 1   # 2026-10-29 不能當沖 / 不能先賣 → 模擬器帶 CANSHORT=0(空單只記錄)
    out = dict(j); out["pool"] = [src[c] for c in src]
    out["built"] = {"day": day, "hm": now_tw().strftime("%H:%M:%S"), "estamp": elig_stamp(day), "carried": list(carried)}   # 2026-12-04 開盤前核實:中繼看引擎這份監控名單是什麼時候、照哪份複檢選的   # 模擬器用代碼查昨收,換名單後不見的股票也要在裡面
    # 2026-11-17 15:10 使用者「不合選股邏輯的也一預掛就取消,合乎的才補進監控」→「好」:中繼看手動單要知道每檔為什麼沒在監控
    #   sel[代碼] = 不合選股邏輯的原因;"" = 合乎選股邏輯(只是名額 / 排名沒排到);mon = 現在監控的代碼;R = 價格範圍 / 一檔跳動 / 排除產業
    try:
        sel = {}
        for s_ in pool:
            c_ = str(s_.get("code", ""))
            if not c_ or c_ in codes: continue
            w_ = stock_ok(s_, j, R)
            if not w_ and not (R["lo"] <= _f(s_.get("close"), 0) <= R["hi"]): w_ = "價格範圍"
            if not w_ and (s_.get("amp") is None or _f(s_.get("amp"), 0) < R["amp"]): w_ = "振幅"
            if not w_ and not days_ok(s_, R): w_ = "成交量 / K 棒 / 連續天數"
            sel[c_] = w_ or ""
        out["sel"] = sel; out["mon"] = list(codes); out["R"] = {"lo": R["lo"], "hi": R["hi"], "tick": R["tick"], "excl": R["excl"]}
    except Exception as e: log("選股原因表失敗", repr(e))
    write_atomic(DATA / "pool_today.json", json.dumps(out, ensure_ascii=False))
    return {"codes": codes, "names": names, "prev": prev, "mkts": mkts, "canshort": canshort, "no_new": no_new, "src": src,
            "stamp": f"{j.get('generated', '')}|{j.get('elig_checked_at', '')}", "why": why, "R": R, "j": j, "xstamp": extra_stamp(), "estamp": elig_stamp(day)}


def extra_codes(day):
    """2026-11-06 名單外股票(中繼盤中補好 K 才寫進來);不是今天的不算"""
    try:
        x = json.loads((DATA / "extra_codes.json").read_text(encoding="utf-8"))
        return [s for s in (x.get("codes") or []) if s.get("code")] if x.get("day") == day else []
    except Exception:
        return []


def elig_stamp(day):
    """2026-12-04 使用者「選股的機制 在開盤前也要一再核實才可以」:中繼資格複檢檔(engine_data/elig_<日>.json)的戳記;變了 = 有新的複檢結果 → 監控名單馬上重選"""
    try:
        st = (HERE / "engine_data" / f"elig_{day}.json").stat(); return f"{st.st_mtime_ns}|{st.st_size}"
    except Exception:
        return ""


def extra_stamp():
    try:
        st = (DATA / "extra_codes.json").stat(); return f"{st.st_mtime_ns}|{st.st_size}"
    except Exception:
        return ""


def fetch_pool_json(day):
    """GitHub 最新的 pool.json(資格複檢後會變);資料日期要比今天早(14:30 後換成明天的名單不能用)"""
    f = DATA / "pool_fetch.json"
    if not fetch_raw("pool.json", f): return None
    try:
        j = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(j, dict) or not j.get("pool"): return None
        if str(j.get("date", "")) >= day: log(f"雲端 pool.json 日期 {j.get('date')} 不早於今天 {day}(已換成下個交易日的名單)→ 不用"); return None
        return j
    except Exception as e:
        log("雲端 pool.json 讀不懂", e); return None


def load_pool(day, fresh=True):
    """2026-10-29 先用雲端最新的 pool.json(資格複檢後);抓不到才用中繼早上存的 pool_<day>.json、再不行用上次抓的"""
    DATA.mkdir(parents=True, exist_ok=True)   # 2026-10-29 桌機第一次跑:engine_data 還不存在(使用者截圖 FileNotFoundError)
    j = fetch_pool_json(day) if fresh else None
    if j is None:
        for p in (HERE / f"pool_{day}.json", DATA / "pool.json"):
            if p.exists():
                try: j = json.loads(p.read_text(encoding="utf-8")); log(f"名單用本機 {p.name}"); break
                except Exception: pass
    if j is None:
        fetch_raw("pool.json", DATA / "pool.json"); j = json.loads((DATA / "pool.json").read_text(encoding="utf-8"))
    return j


def judge_off(dry=False):
    """2027-01-02 14:13 使用者「這部分關掉」:判一~判十盤中不算(每分鐘省 9~25 秒、少開 12 個工作行程,電腦讓給主導$ 和虛擬ABC)。
       只有判別式模擬不跑;監控名單、昨收、寬度、加權檔、台指期、雲端對帳、心跳(亮著 → 手機不接手算)都照舊。回放(dry)不受影響。bridge.env ENGINE_JUDGE=1 可再打開"""
    return not dry and CFG.get("ENGINE_JUDGE", "0") != "1"


class Engine:
    def __init__(self, day, uni, dry=False, state=True):
        self.day, self.dry = day, dry
        self.pos = {}         # (rs, code) → {side, t, px, lots, text}:已推進場、還沒推平倉的
        self.emitted = set()  # (rs, code, 訊號 K 時間):已經處理過的進場(推了、或太舊 / 雲端已有),不再發(2026-10-29 稽核 #7,存檔)
        self.cloud_in = {}    # (rs, code, tm) → item:雲端今天的進場通知(手機 / 上一個 engine 發的)
        self.cloud_out = set()  # (rs, code, tm):雲端已經有平倉通知的部位
        self.fclosed = set()    # 2026-11-02 今天手機強平過的股票(雲端有「· 強平 ·」的平倉):這檔不再發任何判一~四的進場 / 平倉通知
        self.j12 = set()      # 2026-11-21 判一急彈空(一2)今天已進場的股票:一天最多 J12MAX 檔
        self.j63 = set()      # 2026-11-12 23:40 判六做空(判六3)今天已進場的股票:一天最多 J63MAX 檔
        self.j9 = set()       # 2026-11-14 判九今天已進場的股票:一天最多 J9MAX 檔
        self.j8 = set()       # 2026-11-14 判八今天已進場的股票:一天最多 J8MAX 檔
        self.j66 = set()      # 2026-11-29 #45 六6 今天已進場的股票
        self.entn = set()     # 2026-11-29 #45 現行判別式(六6 以外)今天已進場(不含超額)的 (rs, 代碼, 時間):六6 只在 ≤ J66SYS 筆時做;心跳 entN 給手機
        self.j65 = set()      # 2026-11-28 #36 六5 今天已進場的股票:一天最多 J65MAX 檔
        self.j64 = set()      # 2026-11-27 六4 今天已進場的股票:一天最多 J64MAX 檔
        self.j102 = set()     # 2026-12-05 十2 今天已進場的股票:一天最多 J102MAX(3)檔
        self.j72 = set()      # 2026-11-30 14:12 七2 今天已進場的股票:一天最多 J11MAX(8)檔
        self.j5 = set()       # 2026-11-05 判五今天已進場的股票:一天最多 J5MAX 檔
        self.j4 = set()       # 2026-10-31 判四今天已進場(推了、或雲端已有,超額的不算)的股票:一天最多 T4MAX 檔
        self._cq = []; self._cq_lock = threading.Lock(); self._cq_th = None   # 2026-11-20 雲端排隊(使用者「改1234」 2)
        try:
            qf = DATA / f"cloud_queue_{day}.jsonl"
            if not dry and qf.exists():
                self._cq = [json.loads(x) for x in qf.read_text(encoding="utf-8").splitlines() if x.strip()]
                if self._cq: self._cq_th = threading.Thread(target=self._cq_flush, daemon=True); self._cq_th.start(); log(f"雲端排隊:上次還有 {len(self._cq)} 則沒送,背景補送")
        except Exception as e: log("讀雲端排隊失敗", e)
        self.closed = []; self.lat = []; self.rounds = []   # 2026-11-07 收盤檢討(A):今天平倉的部位、進場通知晚幾秒、每輪幾秒
        self.drag = set()     # 2026-11-07 已發過「可能拖輸」提示的部位(判別式|代碼|進場時間)
        self.no_bar_note = set()   # 2026-11-10 今天還沒成交、先不算的股票(log 只寫一次)
        self.sent = []; self.px = {}; self.last_hm = {}; self.held_note = set()   # px / last_hm:每檔最新價、今天 K 到哪一分鐘(判定「訊號消失」前要確認這檔的 K 有到)
        self.last_done = {}   # 2026-11-22 使用者「全部做」(E8):每檔最後一根「收完」的 K 時間(不含形成中那根;判定「訊號消失」前要到 upto-1)
        self.state_f = DATA / f"engine_state_{day}.json" if state else None
        if self.state_f:
            try:
                j = json.loads(self.state_f.read_text(encoding="utf-8"))
                self.pos = {tuple(k.split("|")): v for k, v in j.get("pos", {}).items()}
                self.emitted = set(tuple(x) for x in j.get("emitted", []))
                self.j4 = set(j.get("j4", [])); self.j5 = set(j.get("j5", [])); self.j63 = set(j.get("j63", [])); self.j12 = set(j.get("j12", [])); self.j8 = set(j.get("j8", [])); self.j9 = set(j.get("j9", [])); self.j64 = set(j.get("j64", [])); self.j72 = set(j.get("j72", [])); self.j65 = set(j.get("j65", [])); self.j66 = set(j.get("j66", [])); self.j102 = set(j.get("j102", [])); self.entn = {tuple(x) for x in j.get("entn", [])}; self.vrv_at = j.get("vrv_at") or None
                self.drag = set(j.get("drag", []))
                self.closed = j.get("closed", []); self.lat = j.get("lat", [])
                self.emitted |= {(x[0], x[1], x[2]) for x in j.get("seen", []) if len(x) == 4 and x[3] == "entry"}   # 舊版狀態檔
                if self.pos or self.emitted: log(f"接回狀態:開著 {len(self.pos)} 筆、處理過的進場 {len(self.emitted)} 個")
            except FileNotFoundError: pass
            except Exception as e: log("!! 狀態檔讀不懂(當作沒有;雲端通知會再對一次)", e)
        if self.state_f and not dry:
            try: self.load_local_sent()   # 2026-11-22 使用者「全部做」(E9)
            except Exception as e: log("讀本機通知檔失敗", repr(e))
        self.cap = min(int(CFG.get("ENGINE_CAP", "250000")) if dry else cloud_cap(int(CFG.get("ENGINE_CAP", "250000"))), 250000)   # 2026-11-11 使用者「最多上限改25萬」   # 2026-11-02 跟 5861 主導機(回放 --dry 不讀雲端);手機的多空上限(通知裡的張數);2026-10-29 手機設 25 萬
        self.set_universe(uni)
        self.upto_hm = ""   # 2026-11-06 這輪算到幾點(compute 用來判斷判別式是不是已過進場時段)
        self.reload_envs()
        self.judge_off = judge_off(dry)
        self.pool = Pool(1 if self.judge_off else int(CFG.get("ENGINE_WORKERS", "12")))   # 2026-11-07 20:02 使用者「改」:8 → 12(記憶體 15.9 GB、平常用 7.9 GB;前 10 個吃實體核心,後 2 個用超執行緒)   # 2026-11-06 3 → 8(電腦 Xeon E5-2680 v2 10 核 20 緒;一輪 ~55 秒 → 目標 ~20 秒)

    def set_universe(self, uni):
        self.uni = uni; self.codes = uni["codes"]; self.names = uni["names"]; self.prev = uni["prev"]; self.mkts = uni["mkts"]
        global _BR_PREV; _BR_PREV = self.prev   # 2026-11-13 寬度自己算用(同一份,元大參考價更新也跟著)
        try:   # 2026-11-22 使用者「全部做」(檢查):寬度自己算改用整份名單(和雲端同一批股票)
            global _BR_POOL; _BR_POOL = br_pool_prev(uni.get("j") or {}, self.day)
        except Exception as e: log("整份名單昨收失敗(寬度自己算照舊只用監控股)", repr(e))
        self.canshort = uni["canshort"]; self.no_new = uni["no_new"]
        try: write_atomic(DATA / f"codes_{self.day}.json", json.dumps({"codes": list(self.codes), "names": {c: self.names.get(c, "") for c in self.codes}, "stamp": uni.get("stamp", ""), "R": uni.get("R")}, ensure_ascii=False, default=str))   # 2026-11-12 20:22 引擎實際監控的股票(中繼備份到雲端;11/12 回測名單對不上)
        except Exception as e: log("監控名單寫檔失敗", repr(e))
        try: self.apply_refs(force=True)
        except Exception as e: log("昨收對照失敗", repr(e))

    def apply_refs(self, force=False):
        """2026-11-10 17:26(實際時間)使用者「官方昨收 應該要有備用補齊通道」→「改」:今天每檔的昨收(=交易所參考價,除權息已扣)依序取
           ① 中繼寫的 ref_<日期>.json(元大清盤參考價)② Worker ?codes 的 y(證交所 / 櫃買即時報價的昨收,10 分鐘最多問一次)③ 名單昨收 ④ 模擬器自己的 K 線(最後備援)。
           ①② 拿到的寫進 pool_today.json(prev、date=今天、ref_src),所有判別式的模擬器、通知都用同一份;和名單昨收差 > 0.5% 的記 log、推一則提醒(一天一次)"""
        if not getattr(self, "codes", None): return
        R = self.__dict__.setdefault("_ref", {"map": {}, "src": {}, "w_at": 0.0, "warned": set()})
        try: yt = json.loads((DATA / f"ref_{self.day}.json").read_text(encoding="utf-8")) or {}
        except Exception: yt = {}
        for c, v in yt.items():
            try:
                if float(v) > 0: R["map"][c] = float(v); R["src"][c] = "元大"
            except Exception: pass
        miss = [c for c in self.codes if c not in R["map"]]
        if miss and (force or time.time() - R["w_at"] > 600):
            R["w_at"] = time.time()
            for i in range(0, len(miss), 40):
                cs = miss[i:i + 40]
                try:
                    for m in http(worker_url("codes=" + ",".join(cs) + "&mkt=" + ",".join(self.mkts.get(c, "tse") for c in cs)), timeout=15).get("msgArray", []):
                        c, y = str(m.get("c", "")), _f(m.get("y"), 0)
                        if c and y > 0 and R["src"].get(c) != "元大": R["map"][c] = y; R["src"][c] = "證交所"
                except Exception as e: log("昨收備援(證交所)抓不到", repr(e))
        if not R["map"]: return
        try: pj = json.loads((DATA / "pool_today.json").read_text(encoding="utf-8"))
        except Exception: return
        changed = False; diff = []
        for s_ in pj.get("pool", []):
            c = str(s_.get("code", "")); v = R["map"].get(c)
            if not v: continue
            p0 = s_.get("close") if str(s_.get("date") or pj.get("date", "")) < self.day else s_.get("prev")
            if s_.get("ref_src"): p0 = s_.get("pool_prev", p0)
            if p0 and abs(v / float(p0) - 1) > 0.005: diff.append((c, s_.get("name", ""), float(p0), v, R["src"][c]))
            if s_.get("prev") != v or s_.get("date") != self.day or s_.get("ref_src") != R["src"][c]:
                if not s_.get("ref_src"): s_["pool_prev"] = p0
                s_["prev"] = v; s_["date"] = self.day; s_["ref_src"] = R["src"][c]; changed = True
            if c in self.prev: self.prev[c] = v
        if changed: write_atomic(DATA / "pool_today.json", json.dumps(pj, ensure_ascii=False))
        new = [x for x in diff if x[0] not in R["warned"]]
        if new:
            for x in new: R["warned"].add(x[0])
            txt = "、".join(f"{n or c} {c} 名單 {p0:g} → 參考價 {v:g}({(v / p0 - 1) * 100:+.1f}%,{sr})" for c, n, p0, v, sr in new[:12])
            log(f"!! 昨收和名單不同 {len(new)} 檔(除權息或名單資料錯,判別式改用參考價):{txt}")
            if not self.dry:
                try: http(worker_url("log=add"), {"d": self.day, "t": now_tw().strftime("%H:%M"), "title": f"ℹ 今天昨收和名單不同 {len(new)} 檔", "body": txt + " · 元大中繼", "kind": "pc", "key": f"refdiff|{len(R['warned'])}"}, key=True)
                except Exception as e: log("昨收提醒推不上去", repr(e))

    def carried(self):
        held = {c for _, c in self.pos}
        return held, {c for _, c, _ in self.emitted} - held

    def reload_envs(self):
        sys.path.insert(0, str(SIMD))
        import importlib
        if "rs_env" in sys.modules: rs_env = importlib.reload(sys.modules["rs_env"])
        else: rs_env = importlib.import_module("rs_env")
        self.rs_pri = getattr(rs_env, "RS_PRIORITY", None)   # 2026-11-10 同一分鐘同一檔的判別式優先順序(勝率);私人庫沒設就用 engine 的 RS_PRIORITY
        _prev_envs = dict(getattr(self, "envs", None) or {})   # 2026-11-22 使用者「全部做」(E7):重載前的參數(盤中判別式被拿掉時,還開著的部位照舊參數算到平倉)
        self.envs = {}
        self.tx_req = tuple(getattr(rs_env, "IRON_TX_REQUIRE", ("八", "九")))   # 2026-11-14 18:35 使用者「改」:判八 / 判九拿不到台指期 / 加權指數 → 不進場
        self.txsync_fn = getattr(rs_env, "txsync", None)   # 2026-11-13 22:30 ⑧ 台指期同步進場(使用者「解鎖 改 全部套用」):判斷寫在私人庫 rs_env.txsync(模擬器同一份)
        self.txbounce_fn = getattr(rs_env, "txbounce", None)   # 2026-11-18 11:31 🔒 ⑧ 急彈不做空(使用者「解鎖 改」):台指期 15 分鐘內從低點急彈 > 0.8% 不做空(私人庫 rs_env.txbounce;env TXBOUNCE)
        self.txdrop_fn = getattr(rs_env, "txdrop", None)   # 2026-11-18 17:12 🔒 ⑧ 急殺不做多(使用者「解鎖 改」;私人庫 rs_env.txdrop;env TXDROP)
        self.txoffhi_fn = getattr(rs_env, "txoffhi", None)   # 2026-11-17 20:28 判九(使用者「改」):台指期離今高跌 > 2% 不追空(私人庫 rs_env.txoffhi;env TXOFFHI)
        self.txlonghi_fn = getattr(rs_env, "txlonghi", None)   # 2026-11-17 21:47 判一 / 二 / 六做多(使用者「解鎖 都改」):台指期離今高跌 > 1.5% 不做多(私人庫 rs_env.txlonghi;env TXLONGHI)
        self.txfromlo_fn = getattr(rs_env, "txfromlo", None); self.txlonglo_fn = getattr(rs_env, "txlonglo", None)   # 2026-11-25 ⑧ 空單離今低 / 判二做多離今低(假盤回放抓到引擎沒檢查)
        self.txrel_fn = getattr(rs_env, "txrel", None)   # 2026-11-17 18:58 ⑧ 台指期 vs 加權強弱(使用者「解鎖 改」0.7%;私人庫 rs_env.txrel,模擬器同一份;舊版 rs_env 沒有 = 不看)
        self.txcover_fn = getattr(rs_env, "txf_cover", None)   # 2026-11-16 14:38 使用者「改」:台指期缺一段 → ⑧ 改用加權指數(私人庫 rs_env.txf_cover;舊版 rs_env 沒有 = 照舊)
        self.j9max = int(getattr(rs_env, "J9MAX", J9MAX))   # 2026-11-14 判九
        self.j8max = int(getattr(rs_env, "J8MAX", J8MAX))   # 2026-11-14 判八
        self.vrv_noshort = bool(getattr(rs_env, "IRON_VRV_NOSHORT", False))   # 2026-11-27 ⑨ 觸發後不開新空單(私人庫有才生效)
        self.j66max = int(getattr(rs_env, "JRSMAX", 0) or 0); self.j66sys = int(getattr(rs_env, "JRS_SYSMAX", J66SYS) if getattr(rs_env, "JRS_SYSMAX", None) is not None else J66SYS)   # 2026-11-29 #45 六6
        self.j65max = int(getattr(rs_env, "JPVMAX", 0) or 0)   # 2026-11-28 #36 六5 一天上限(私人庫 rs_env.JPVMAX)
        self.j102max = int(getattr(rs_env, "J102MAX", 3) or 3)   # 2026-12-05 十2 一天最多 J102MAX(3)檔
        self.j72max = int(getattr(rs_env, "J11MAX", 0) or 0)   # 2026-11-30 14:12 七2 一天最多 J11MAX(8)檔(私人庫有才限制)
        self.j64max = int(getattr(rs_env, "J64MAX", 0) or 0)   # 2026-11-27 六4:私人庫 rs_env 有 J64MAX(判別式聊天合進 main 後)才限制;舊版 = 不限
        self.j5max = int(getattr(rs_env, "J5MAX", J5MAX))   # 2026-11-05 判五一天上限(私人庫 rs_env.J5MAX;apply 裡沒有 rs_env 這個名字)
        self.br_rs = {"一", "一2", "二", "五", "六", "六3", "八", "九", "十", "三2", "六5"}   # 2026-11-28 #36 六5 看寬度(PVBR)
        try:   # 2026-12-05 程式聊天室稽核(使用者「檢查 所有判別式的漏洞」):寫死的清單漏 三 / 四(rs_env 有 NSBR、DGBR=3)、多了 九 / 十(寬度只用在出場 ④)→ 照私人庫 rs_env 的 IRON_DG_BR + IRON_DG_AV
            _dgb = set(getattr(rs_env, "IRON_DG_BR", ()) or ()) | set(getattr(rs_env, "IRON_DG_AV", ()) or ())
            if _dgb: self.br_rs = _dgb
        except Exception: pass   # 2026-11-21 使用者「B」:看寬度 / 名單平均的判別式
        for rs in RS_ALL:
            try: self.envs[rs] = rs_env.env_of(rs, str(DATA / "breadth.json") if rs in ("一", "一2", "二", "五", "六", "六3", "八", "九", "十", "三2", "六4", "六5") else None)
            except Exception as e_:
                if rs in ("三2", "七2", "七3", "六4", "六5", "六6", "六7", "十2"): log(f"私人庫 rs_env 沒有 {rs}(舊版)→ {rs} 今天先不跑", repr(e_)[:80]); continue
                raise   # 判八要名單上漲比例(LBR)
        for _e in self.envs.values():
            if _e.get("TXSYNC") or _e.get("VRV") or _e.get("TXFROMLO") or _e.get("MODE") in ("nj", "ext", "rev", "mom"): _e["IXFDIR"] = str(HERE / "engine_data" / "ix")   # 2026-11-23 鐵律 ⑨ 反轉平(VRV)/ ⑧ 空單離今低(TXFROMLO,rs_env.txfromlo)要加權 + 台指期(判七這類沒有 TXSYNC 的也要)   # 2026-11-16 14:38 使用者「改」:模擬器台指期缺一段時改讀加權指數(引擎每輪把 Worker ixbars 寫成 engine_data/ix/<日期>.csv)
            if _e.get("TXSYNC") or _e.get("TXBOUNCE") or _e.get("TXBOUNCEW") or _e.get("TXDROP") or _e.get("TXDROPW") or _e.get("VRV") or _e.get("TXFROMLO") or _e.get("MODE") in ("nj", "ext", "rev", "mom"): _e["TXFDIR"] = str(HERE / "kline_futures" / "TXF")   # 2026-11-18 16:53 判七沒有 TXSYNC 也要台指期(⑧ 急彈 / 急彈贏單平倉)   # ⑧ 模擬器讀中繼存的台指期 1 分 K   # 2026-11-10 23:05 判六(午盤 Ka 穿 VWAP)要寬度 10 分鐘變化   # 判五:名單平均檔 DATA/mktavg.json(write_breadth 寫)
        if self.envs.get("六", {}).get("MODE") not in ("j6k", "j6r"):   # 2026-11-10 23:05 判六 = 午盤 Ka 穿 VWAP(j6k;舊超賣急彈 j6r 封存但還認得);私人庫沒有 → 判六先不跑
            self.envs.pop("六", None); log("!! 私人庫 rs_env.py 還沒有觀察版判六(J6 MODE=j6k),判六今天先不跑")
        if self.envs.get("六3", {}).get("MODE") != "j63" or "六" not in self.envs:   # 2026-11-12 23:40 判六做空(判六3):私人庫沒有 J63 / 判六沒開 → 不跑
            self.envs.pop("六3", None); log("!! 私人庫 rs_env.py 沒有判六3(J63)或判六沒開,判六做空今天先不跑")
        self.j63max = int(getattr(rs_env, "J63MAX", J63MAX))
        if any(_e.get("VRVVOL") for _e in self.envs.values()): self.vrv_vol_prep()
        try:   # 2026-11-27 使用者「解鎖 改 4%」:停損加量能 + 硬停 → 中繼(trader.slvol)讀這個檔:元大條件單改掛硬停價、碰到停損時量不夠先不停
            _sv = next((_e.get("SLVOL") for _e in self.envs.values() if _e.get("SLVOL")), "")
            _mv = next((_e.get("MT6VOL") for _e in self.envs.values() if _e.get("MT6VOL")), "")   # 2026-11-27 #20 使用者「解鎖 改」:⑥ 加量能
            _ff = Path(os.environ.get("ENGINE_DIR") or (HERE / "engine_data")) / "iron_flags.json"; _ff.parent.mkdir(parents=True, exist_ok=True)
            _fp = {rs_: str(self.envs[rs_].get("EXFP")) for rs_ in ("七2", "六4") if (self.envs.get(rs_) or {}).get("EXFP")}
            _nh = {rs_: k_ for rs_, k_ in (("七2", "EXNH"), ("六4", "EXNL")) if (self.envs.get(rs_) or {}).get(k_) not in (None, "")}   # 2026-11-30 創高平(七2)/ 創低平(六4):模擬器算、引擎發平倉通知(中繼照平);寫進 iron_flags 給中繼 / 對照用   # 2026-11-30 13:30 七2 / 六4 浮平 1:100(rs_env J11 / J64 EXFP)→ 中繼即時盯
            _old = _ff.read_text(encoding="utf-8") if _ff.exists() else ""; _new = json.dumps({"d": self.day, "slvol": _sv, "mt6vol": _mv, "fp": _fp, "nh": {k_: str(self.envs[k_].get(v_)) for k_, v_ in _nh.items()}, **self.rc_flags()}, ensure_ascii=False)
            if _old != _new: _ff.write_text(_new, encoding="utf-8"); log(f"停損加量能:{'開 ' + _sv if _sv else '關'};⑥ 加量能:{'開 ' + _mv if _mv else '關'};浮平:{_fp or '關'}(寫 iron_flags.json 給中繼)")
        except Exception as e_: log("!! 寫 iron_flags.json 失敗", repr(e_)[:80])   # 2026-11-27 ⑨ 量能:前 10 個交易日台指期量(本機沒有的從 Worker ?fbars 補)
        if self.envs.get("三2", {}).get("MODE") != "nj" or "三" not in self.envs:   # 2026-11-24 三2(判新):私人庫沒有 J32 / 判三沒開 → 不跑
            if "三2" in self.envs: log("!! 三2(判新)設定不對或判三沒開,今天先不跑")
            self.envs.pop("三2", None)
        if self.envs.get("七2", {}).get("MODE") != "ext" or "七" not in self.envs:   # 2026-11-24 七2(極端日):私人庫沒有 J11 / 判七沒開 → 不跑
            if "七2" in self.envs: log("!! 七2(極端日)設定不對或判七沒開,今天先不跑")
            self.envs.pop("七2", None)
        if self.envs.get("六4", {}).get("MODE") != "rev" or "六" not in self.envs:   # 2026-11-25 六4(恐慌翻紅):私人庫沒有 J64 / 判六沒開 → 不跑
            if "六4" in self.envs: log("!! 六4(恐慌翻紅)設定不對或判六沒開,今天先不跑")
            self.envs.pop("六4", None)
        if self.envs.get("六5", {}).get("MODE") != "pullv" or "六" not in self.envs:   # 2026-11-28 #36 六5(強回):私人庫沒有 JPV / 判六沒開 → 不跑
            if "六5" in self.envs: log("!! 六5(強回)設定不對或判六沒開,今天先不跑")
            self.envs.pop("六5", None)
        if "六7" in self.envs and (self.envs.get("六7", {}).get("MODE") != "mom" or "六" not in self.envs):   # 2026-12-01 六7(強者恆強):私人庫沒有 J67 MODE=mom / 判六沒開 → 不跑
            log("!! 六7(強者恆強)設定不對或判六沒開,今天先不跑"); self.envs.pop("六7", None)
        if "十2" in self.envs and (self.envs.get("十2", {}).get("MODE") != "gh9" or "十" not in self.envs):   # 2026-12-05 十2(開高走低):私人庫沒有 J102 MODE=gh9 / 判十沒開 → 不跑
            log("!! 十2(開高走低)設定不對或判十沒開,今天先不跑"); self.envs.pop("十2", None)
        if self.envs.get("六6", {}).get("MODE") != "rsx" or "六" not in self.envs:   # 2026-11-29 #45 六6(強勢多):私人庫沒有 JRS / 判六沒開 → 不跑
            if "六6" in self.envs: log("!! 六6(強勢多)設定不對或判六沒開,今天先不跑")
            self.envs.pop("六6", None)
        if self.envs.get("七3", {}).get("MODE") != "ext" or self.envs.get("七3", {}).get("EXDIR") != "-1" or "七" not in self.envs:   # 2026-11-25 七3(大跌日):私人庫沒有 J73 / 判七沒開 → 不跑
            if "七3" in self.envs: log("!! 七3(大跌日)設定不對或判七沒開,今天先不跑")
            self.envs.pop("七3", None)
        if self.envs.get("一2", {}).get("MODE") != "j11" or "一" not in self.envs:   # 2026-11-21 判一急彈空(一2):私人庫沒有 J12 / 判一沒開 → 不跑
            self.envs.pop("一2", None); log("!! 私人庫 rs_env.py 沒有判一急彈空(J12)或判一沒開,判一急彈空今天先不跑")
        self.j12max = int(getattr(rs_env, "J12MAX", J12MAX))
        if self.envs.get("七", {}).get("MODE") != "j7":   # 2026-11-09 私人庫 rs_env.py 還沒有觀察版判七(J7)→ 判七先不跑
            self.envs.pop("七", None); log("!! 私人庫 rs_env.py 還沒有判七(J7),判七今天先不跑")
        if self.envs.get("五", {}).get("MODE") != "fail5":   # 私人庫的 rs_env.py 還是舊版(沒有 J5)→ 判五先不跑(不然會拿判二的參數亂算)
            self.envs.pop("五", None); log("!! 私人庫 rs_env.py 還沒有判五(J5),判五今天先不跑")
        self.envs["二"]["BRMISSING"] = "block"   # 2026-10-29 稽核 #1:今天沒有寬度資料 → 判二不進(sim_day.py 已支援)
        # 2026-11-22 使用者「全部做」(E7):盤中重抓規則後某個判別式不見了(私人庫拿掉 / 改壞)→ 原本 compute 直接跳過它,還開著的部位永遠等不到平倉通知。
        #   每個判別式記最後一份參數(_env_last);被拿掉的判別式只算「還開著部位」的股票、用最後那份參數算到平倉,不發新進場(apply_one 擋)
        self._env_last = {**(getattr(self, "_env_last", None) or {}), **_prev_envs, **self.envs}
        _gone = sorted(r for r in _prev_envs if r not in self.envs and any(k_[0] == r for k_ in self.pos))
        if _gone: log(f"!! 規則重載後 {'、'.join(JUDGE.get(r, r) for r in _gone)} 不見了 → 還開著的部位照舊參數算到平倉,不發新進場")

    def save(self):
        self.vkill_check()   # 2026-11-30 虛擬虧 5 萬全平(每輪存檔前看一次;回放沒狀態檔也看)
        if not self.state_f: return
        try: write_atomic(self.state_f, json.dumps({"emitted": sorted(self.emitted), "j4": sorted(self.j4), "j5": sorted(self.j5), "j63": sorted(getattr(self, "j63", set())), "j12": sorted(getattr(self, "j12", set())), "j8": sorted(getattr(self, "j8", set())), "j9": sorted(getattr(self, "j9", set())), "j64": sorted(getattr(self, "j64", set())), "j72": sorted(getattr(self, "j72", set())), "j65": sorted(getattr(self, "j65", set())), "j66": sorted(getattr(self, "j66", set())), "j102": sorted(getattr(self, "j102", set())), "entn": sorted(getattr(self, "entn", set())), "vrv_at": getattr(self, "vrv_at", None), "drag": sorted(self.drag), "closed": self.closed, "lat": self.lat, "pos": {"|".join(k): v for k, v in self.pos.items()}, "ver": RULES["ver"]}, ensure_ascii=False))
        except Exception as e: log("!! 狀態檔寫不進去", e)

    def push(self, it):
        """回傳 True = 推上去了(dry 也算);失敗的進場不記,下一輪(10 分鐘內)再試;失敗的平倉部位留著,下一輪再推"""
        it.setdefault("ts", int(time.time() * 1000))
        if self.__dict__.get("t_first") is None and threading.current_thread() is threading.main_thread(): self.t_first = _msec()   # 背景執行緒(可能拖輸提示)推的不算   # 2026-11-20 使用者「改1,4」:這輪第一則通知在整分後第幾秒推出   # 2026-11-13 14:30 使用者「開始」(Cloudflare 第二輪 1 延遲紀錄):引擎推出的時間(毫秒),中繼 / 雲端各自記收到的時間
        self.sent.append(it)
        log(f"[通知] {it['kind']:6} {it['t']} {it['title']} | {it['body']}")
        if self.dry: return True
        # 2026-10-30 01:32 使用者「如何確保進場股票價格一出來的瞬間 交易可以成立」→ A「先做A」:同一台電腦的中繼不用等 Worker、不用每 3 秒輪詢 →
        #   推 Worker 之前先寫一行到本機 engine_data/live_<日期>.jsonl,中繼每秒讀(_k 和 Worker 存的鍵同一套,之後 Worker 那份讀到會被當成同一則,不會重複下單)
        kk = None
        try:
            kk = it["t"] + ":" + re.sub(r"[^A-Za-z0-9_\u4e00-\u9fff|:.\-]", "", str(it.get("key") or it["title"]))[:120]
            ln = json.dumps({**it, "_k": kk}, ensure_ascii=False) + "\n"
            with _LIVE_LOCK, open(DATA / f"live_{it.get('d') or self.day}.jsonl", "a", encoding="utf-8") as f:   # 2026-11-22 使用者「全部做」(E10):背景執行緒也會寫 → 先拿鎖,整行一次寫完
                f.write(ln); f.flush(); os.fsync(f.fileno())
        except Exception as e: log("!! 本機通知檔寫不進去(中繼改等 Worker)", e); kk = None
        if it.get("kind") in ("long", "short") and self.archived(it):
            # 2026-12-10 21:42 使用者「這十個判別式暫時不用再發通知 跟判別式一到十一樣 都封存 讓虛擬去做就好 現在通知 該 v1+扎空」:
            #   判一~判十的進場通知一律推成「未進場:封存」(自己的 App 不跳不響、進場欄不顯示;Worker 虛擬交易照常一進一出),之後的平倉通知也標「· 未進場」。
            #   本機通知檔照寫(中繼自動進場本來就關);不等中繼結果。ENGINE_ARCHIVE 留空 = 不封存
            t2 = it["title"].replace("進場", "未進場", 1)
            b2 = re.sub(r"(\s*·\s*判[一二三四五六七八九十])\s*$", " · 未進場:封存\\1", it["body"])
            self.noent_add(it); log(f"[通知] 封存判別式 → 推「{t2}」(不響)")
            return self._cloud_send({**it, "title": t2, "body": b2}, kk)
        if kk and it.get("kind") in ("long", "short"):
            # 2026-11-22 使用者「全部做」(E12):原本在主程式裡每則進場等中繼回報最多 3 秒(一個一個等),同一分鐘好幾檔進場、中繼沒回 → 主程式累積卡好幾秒,後面的通知 / 平倉都晚。
            #   本機通知檔已經寫好(中繼照它下單),等結果 + 推雲端改交給背景一條執行緒照順序做:每則的等待期限從寫好本機檔那一刻算(同一輪幾則一起等,總共最多等一次),
            #   推雲端的順序和以前一樣。ENGINE_VERDICT_ASYNC=0 照舊在主程式等
            if CFG.get("ENGINE_VERDICT_ASYNC", "1") == "1" and self._verdict_wait() > 0:
                self._vq_put(it, kk); return True
            it = self.verdict(it, kk)
        # 2026-11-20 使用者「改1234」 2:本機通知檔已經寫好(中繼照常下單)→ 雲端連不上 / 太慢就排隊,不在這裡重試卡住整輪;本機沒寫成才照舊重試 3 次
        return self._cloud_send(it, kk)

    def cq_add(self, it):
        """雲端排隊:先存本機 cloud_queue_<日>.jsonl,背景每 15 秒試補送(雲端恢復才送;送出或被拒就移掉)"""
        with self._cq_lock:
            self._cq.append(it); self._cq_save()
            log(f"[雲端排隊] {it.get('t', '')} {it.get('title', '')}(排隊 {len(self._cq)} 則)")
            if not self._cq_th or not self._cq_th.is_alive():
                self._cq_th = threading.Thread(target=self._cq_flush, daemon=True); self._cq_th.start()

    def _cq_save(self):
        try: write_atomic(DATA / f"cloud_queue_{self.day}.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in self._cq))
        except Exception as e: log("雲端排隊存檔失敗", e)

    def _cq_flush(self):
        while True:
            time.sleep(15)
            with self._cq_lock:
                if not self._cq: return
            if not cloud_up(): continue
            while True:
                with self._cq_lock:
                    if not self._cq: return
                    it = self._cq[0]
                try: r = http(worker_url("log=add"), it, key=True)
                except Exception as e: log("雲端補送失敗(稍後再試)", e); break
                with self._cq_lock:
                    if self._cq and self._cq[0] is it: self._cq.pop(0); self._cq_save()
                log(f"[雲端補送] {it.get('t', '')} {it.get('title', '')} → {'OK' if r.get('ok') else r}")

    def _cloud_send(self, it, kk):
        """推雲端(push 的後半段):本機檔寫好了(kk)→ 雲端連不上 / 太慢就排隊;本機沒寫成才重試 3 次。回傳 True = 推上 / 排隊了"""
        if kk and not cloud_up(): self.cq_add(it); return True
        for k in range(1 if kk else 3):
            try:
                r = http(worker_url("log=add"), it, key=True)
                if r.get("ok"): return True
                log("推通知被拒", r); return False
            except Exception as e:
                log(f"推通知失敗 第 {k + 1} 次", e)
                if kk: self.cq_add(it); return True
                time.sleep(2)
        return False

    def _verdict_wait(self):
        try: return float(CFG.get("ENGINE_VERDICT_WAIT", "3") or 0)
        except Exception: return 3.0

    def _vq_put(self, it, kk):
        """2026-11-22 使用者「全部做」(E12):進場通知交給背景執行緒(等中繼結果 → 推雲端,照放進來的順序);期限 = 現在 + 等待秒數(同一輪的幾則一起倒數)"""
        import queue
        with self.__dict__.setdefault("_vq_lock", threading.Lock()):
            if self.__dict__.get("_vq") is None: self._vq = queue.Queue()
            self._vq.put((it, kk, time.time() + min(self._verdict_wait(), 8)))
            th = self.__dict__.get("_vq_th")
            if th is None or not th.is_alive():
                self._vq_th = threading.Thread(target=self._vq_run, daemon=True); self._vq_th.start()

    def _vq_run(self):
        while True:
            it, kk, end = self._vq.get()
            try:
                try: it2 = self.verdict(it, kk, end=end)
                except Exception as e: log("等中繼進場結果出錯(照原樣推)", repr(e)); it2 = it
                if not self._cloud_send(it2, kk): log(f"[通知] 進場通知推雲端沒成功(本機檔已寫,中繼照常):{it.get('title', '')}")
            except Exception as e: log("背景推進場通知出錯", repr(e))
            finally: self._vq.task_done()

    def vq_join(self, timeout=12.0):
        """收工前等背景的進場通知推完(最多 timeout 秒)"""
        q = self.__dict__.get("_vq"); t_end = time.time() + timeout
        while q is not None and q.unfinished_tasks and time.time() < t_end: time.sleep(0.1)

    def verdict(self, it, kk, end=None):
        """2026-11-13 11:20 使用者選 A(和益在不管名單沒進場,手機卻跳「進場」):進場通知推雲端前,等中繼回報有沒有進場(engine_data/verdict_<日期>.jsonl,
           最多 ENGINE_VERDICT_WAIT 秒,預設 3);沒進場 → 標題「進場」改「未進場」、內容判別式前面加「未進場:原因」;等不到就照原樣推
           2026-11-22(E12):end = 期限(背景執行緒用;從寫好本機檔那一刻算)"""
        w = self._verdict_wait()
        if w <= 0: return it
        f = DATA / f"verdict_{it.get('d') or self.day}.jsonl"; end = end if end is not None else time.time() + min(w, 8)
        while True:
            try:
                if f.exists():
                    for ln in f.read_text(encoding="utf-8").splitlines():
                        if kk not in ln: continue
                        v = json.loads(ln)
                        if v.get("_k") != kk: continue
                        if v.get("ok"): return it
                        why = str(v.get("why") or "").strip()
                        t2 = it["title"].replace("進場", "未進場", 1)
                        b2 = re.sub(r"(\s*·\s*判[一二三四五六七八九十])\s*$", f" · 未進場{':' + why if why else ''}\\1", it["body"])
                        log(f"[通知] 中繼沒進場({why or '?'})→ 推「{t2}」")
                        self.noent_add(it)   # 2026-12-02 13:26 使用者「既然沒進場 哪來出場」→「修正 改」:這筆之後的出場通知也標「未進場」
                        return {**it, "title": t2, "body": b2}
            except Exception as e: log("讀進場結果檔失敗", e); return it
            if time.time() >= end:
                log(f"[通知] 等不到中繼的進場結果({w:g} 秒),照原樣推:{it['title']}")
                try: threading.Thread(target=self._late_verdict, args=(it, kk, f), daemon=True).start()   # 2026-12-02 13:38 晚到的結果:沒進場 → 之後的平倉通知照樣標「未進場」
                except Exception: pass
                return it
            time.sleep(0.2)

    def _late_verdict(self, it, kk, f, wait=90):
        """2026-12-02 13:38 使用者「都改 有真的進 才有出」:進場通知等中繼 3 秒沒結果先照原樣推了 → 背景再看 90 秒,中繼說沒進場就記下,這筆的平倉通知標「· 未進場」"""
        end = time.time() + wait
        while time.time() < end:
            try:
                if f.exists():
                    for ln in f.read_text(encoding="utf-8").splitlines():
                        if kk not in ln: continue
                        v = json.loads(ln)
                        if v.get("_k") != kk: continue
                        if not v.get("ok"): self.noent_add(it); log(f"[通知] 中繼晚到的結果:{it.get('title', '')} 沒進場({v.get('why') or '?'})→ 之後的平倉通知標未進場")
                        return
            except Exception: return
            time.sleep(1)

    def archived(self, it):
        """2026-12-10 21:42 判一~判十封存:通知內容最後是「· 判X」且 X 在 ENGINE_ARCHIVE(預設 一~十 全部)"""
        arch = {x.strip() for x in str(CFG.get("ENGINE_ARCHIVE", "一,二,三,四,五,六,七,八,九,十")).split(",") if x.strip()}
        m = re.search(r"·\s*判([一二三四五六七八九十])\s*$", str(it.get("body", "")))
        return bool(m and m.group(1) in arch)

    def noent_add(self, it):
        """2026-12-02 13:26 使用者「既然沒進場 哪來出場」→「修正 改」(資通 2471 判一 10:01 沒進場,13:20 出場又跳):
           中繼沒進場的那筆記下(判別式, 代碼, 訊號那根),push_exit 平倉通知內容判別式前加「 · 未進場」——
           自己的 App 不跳不響、進場欄不顯示(本來就擋「· 未進場」),Worker 給看盤版 / 夥伴時拿掉(NOENT_RE,虛擬交易照常一進一出)"""
        try:
            mj = re.search(r"·\s*(判[一二三四五六七八九十])\s*$", it.get("body", "")); mc = re.search(r"\b(\d{4,6}[A-Z]*)\b", it.get("title", "")); mt = re.match(r"\s*(\d\d:\d\d)", it.get("body", ""))
            if mj and mc and mt:
                if not hasattr(self, "noent"): self.noent = set()
                self.noent.add((mj.group(1), mc.group(1), mt.group(1)))
        except Exception: pass

    def key_of(self, code, title, rs):
        return code + "|" + re.sub(r"[0-9.,+−%↑↓\s⚠✅-]", "", title) + "|" + JUDGE[rs]

    def sync_cloud(self):
        """2026-10-29 稽核 #7:讀雲端今天的通知(手機 / 上一個 engine / 重開前的自己發的),同一個訊號不重發、還開著的接回來管平倉"""
        if self.dry or not CFG.get("WORKER_URL"): return False
        if not cloud_up(): return False   # 2026-11-20 斷路器開著:這輪不讀雲端
        try:
            r = urllib.request.urlopen(urllib.request.Request(worker_url(f"log=get&d={self.day}&_={int(time.time())}"), headers={"X-Push-Key": CFG.get("PUSH_KEY", ""), "User-Agent": "mysh-engine/1"}), timeout=10)
            arr = json.loads(r.read().decode("utf-8"))
        except Exception as e:
            _cb_fail(e); log("讀雲端通知失敗(這輪只靠本機狀態去重)", e); return False
        self._ingest(arr if isinstance(arr, list) else [])
        return True

    def _ingest(self, arr):
        """通知清單(雲端 ?log=get,或本機 live_<日>.jsonl / cloud_queue_<日>.jsonl)→ cloud_in / cloud_out / 一天上限 / 強平過的股票(原 sync_cloud 的迴圈,2026-11-22 拆出來共用)"""
        for it in arr:
            if not isinstance(it, dict): continue
            if re.search(r"·\s*強平\s*·", it.get("body", "")):   # 2026-11-02 10:23 使用者「這檔已經平倉者 就不用再通知顯示停利或其他了」
                mf = re.search(r"\b(\d{4,6})\b", it.get("title", ""))
                if mf and mf.group(1) not in self.fclosed: self.fclosed.add(mf.group(1)); log(f"{mf.group(1)} 手機強平過 → 今天這檔不再發通知")
            mj = re.search(r"判[一二三四五六七八九十]", it.get("body", "")); rs = RS_OF.get(mj.group(0)) if mj else None   # 2026-11-13 00:02 使用者「改 A B」 A:判六也對帳(原本漏掉,重開又沒狀態檔時判六會重發、做空一天 5 檔上限接不回來)
            if not rs: continue
            if rs == "六" and "恐慌翻紅" in it.get("body", ""): rs = "六4"
            if rs == "六" and "多 強勢" in it.get("body", ""): rs = "六6"
            if rs == "六" and "多 強者" in it.get("body", ""): rs = "六7"   # 2026-12-01 六7(進場內容帶「多 強者」)   # 2026-11-29 #45 六6(進場內容帶「多 強勢」)
            if rs == "六" and "強回" in it.get("body", ""): rs = "六5"   # 2026-11-28 #36 六5(進場內容帶「多 強回」)   # 2026-11-25 六4(進場內容帶「多 恐慌翻紅」)
            elif rs == "六" and (it.get("kind") == "short" or (it.get("kind") not in ("long", "short") and re.search(r"做空\s+\d\d:\d\d\s+進", it.get("body", "")))): rs = "六3"   # B:判六做空(進場 kind=short、平倉內容「做空 HH:MM 進」)對回 六3
            if rs == "一" and "急彈空" in it.get("body", ""): rs = "一2"   # 2026-11-21 判一急彈空(進場內容帶「急彈空」)對回 一2
            if rs == "三" and "判新" in it.get("body", ""): rs = "三2"   # 2026-11-24 三2(進場內容帶「判新」)
            if rs == "七" and "極端" in it.get("body", ""): rs = "七2"   # 2026-11-24 七2(進場內容帶「空 極端」)
            if rs == "十" and "開高走低" in it.get("body", ""): rs = "十2"   # 2026-12-05 十2(進場內容帶「空 開高走低」)
            if rs == "七" and "大跌" in it.get("body", ""): rs = "七3"   # 2026-11-25 七3(進場內容帶「空 大跌」)
            if "反轉平" in it.get("title", "") + it.get("body", ""):   # 2026-11-27 ⑨ 觸發後不開新空單:當天 ⑨ 第一次的時間從雲端接回(重開也記得)
                mt0 = re.search(r"(\d\d:\d\d)", it.get("body", "")) or re.match(r"(\d\d:\d\d)", str(it.get("t", "")))
                if mt0 and (not getattr(self, "vrv_at", None) or mt0.group(1) < self.vrv_at): self.vrv_at = mt0.group(1)
            if it.get("kind") in ("long", "short") and "未進場" in it.get("title", ""): self.noent_add(it)   # 2026-12-02 重開也記得哪幾筆沒進場
            if it.get("kind") in ("long", "short"):
                mc = re.search(r"\b(\d{4,6})\b", it.get("title", "")); mt = re.match(r"\s*(\d\d:\d\d)", it.get("body", ""))
                if mc and mt: self.cloud_in[(rs, mc.group(1), mt.group(1))] = it
                if mc and rs == "四" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.j4.add(mc.group(1))
                if mc and rs == "五" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.j5.add(mc.group(1))
                if mc and rs == "八" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.j8.add(mc.group(1))   # 2026-11-14 判八一天上限從雲端接回
                if mc and rs == "六4" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.j64.add(mc.group(1))
                if mc and rs == "十2" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.__dict__.setdefault("j102", set()).add(mc.group(1))   # 2026-12-05 十2 一天 3 檔從雲端接回
                if mc and rs == "七2" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.__dict__.setdefault("j72", set()).add(mc.group(1))   # 2026-11-30 七2 一天 8 檔
                if mc and rs == "六6" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.__dict__.setdefault("j66", set()).add(mc.group(1))   # 2026-11-29 #45
                if mc and mt and rs != "六6" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.__dict__.setdefault("entn", set()).add((rs, mc.group(1), mt.group(1)))   # 2026-11-29 #45 現行已進筆數從雲端接回
                if mc and rs == "六5" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.j65.add(mc.group(1))   # 2026-11-28 #36   # 2026-11-27 六4 一天上限從雲端接回
                if mc and rs == "九" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.j9.add(mc.group(1))   # 2026-11-14 判九
                if mc and rs == "一2" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.j12.add(mc.group(1))   # 2026-11-21 判一急彈空一天上限從雲端接回
                if mc and rs == "六3" and not re.search(r"·\s*超額\s*·", it.get("body", "")): self.j63.add(mc.group(1))   # A:判六做空一天上限也從雲端接回   # 2026-10-31 手機 / 上一個 engine 發過的判四也算進一天上限
            elif it.get("pos"):
                p = str(it["pos"]).split("|")
                # 2026-11-21 使用者「改 4」:手機推的部位鍵是「一|代碼|時間」「一2|…」「六3|…」(不是「判一|…」)→ 兩種寫法都認
                r0 = RS_OF.get(p[0]) or (p[0] if p[0] in RS_ALL else None) if len(p) == 3 else None
                if r0: self.cloud_out.add((rs if rs in ("六3", "一2", "三2", "七2", "七3", "六4", "六5", "六6", "六7", "十2") else r0, p[1], p[2]))   # B:判六做空的平倉記成 六3
        # 2026-11-21 使用者「改 1」(檢查抓到):判一急彈空(一2)的平倉內容沒有「急彈空」,上面會記成 判一(一)→ 同一檔同一進場時間是 一2 的進場(雲端或本機部位)就也記成 一2
        for (r_, c_, t_) in [x for x in self.cloud_out if x[0] in ("一", "三", "七", "六", "十")]:   # 2026-11-24 三2 / 七2 的平倉內容也沒有「判新」「極端」→ 同一招
            for r2_ in {"一": ("一2",), "三": ("三2",), "七": ("七2", "七3"), "六": ("六4", "六5", "六6", "六7"), "十": ("十2",)}[r_]:   # 2026-11-25 七3 平倉內容也沒有「大跌」
                if (r2_, c_, t_) in self.cloud_in or (self.pos.get((r2_, c_)) or {}).get("t") == t_: self.cloud_out.add((r2_, c_, t_))

    def load_local_sent(self):
        """2026-11-22 使用者「全部做」(E9):開工時把本機已寫出的通知(live_<日>.jsonl = 中繼照它下單的那份、cloud_queue_<日>.jsonl = 還沒送上雲端的)也當成「雲端已有」:
           推了進場、還沒存狀態就當機,重開時雲端又連不上 → 原本會再發一次(中繼看 _k 一樣不會重下,但手機 / 檢討會多一筆、部位也接不回來)。
           進場 → cloud_in(apply_one 照「雲端已有這筆進場 → 接回、不重發」);平倉 → cloud_out(部位結束、不重推)"""
        arr = []
        for f in (DATA / f"live_{self.day}.jsonl", DATA / f"cloud_queue_{self.day}.jsonl"):
            try:
                for ln in f.read_text(encoding="utf-8").splitlines():
                    try:
                        x = json.loads(ln)
                        if isinstance(x, dict) and (not x.get("d") or x.get("d") == self.day): arr.append(x)
                    except Exception: continue
            except FileNotFoundError: pass
            except Exception as e: log("讀本機通知檔失敗", f.name, repr(e))
        if arr:
            n0, m0 = len(self.cloud_in), len(self.cloud_out); self._ingest(arr)
            log(f"本機通知檔:{len(arr)} 則,進場 {len(self.cloud_in) - n0} 筆、平倉 {len(self.cloud_out) - m0} 筆記為已發(不重發)")

    def push_exit(self, rs, code, p, tm, ex, why, at, phantom=False):
        nm = self.names.get(code, code); j = JUDGE[rs]
        pl = (ex - p["px"]) / p["px"] * 100 * p["side"]; plTxt = f" {pl:+.1f}%"
        side = "做多" if p["side"] > 0 else "做空"; frm = f"{side} {p['t']} 進 {p['px']:.2f} → "
        if not p.get("fc") and not p.get("over"):   # 2026-11-30 中環 2323(使用者「加碼一張後並沒有更改 11.50 點位」):判別式部位被手動加碼、中繼改元三接管(real_ent man)
            try:   #   → 這筆原判別式的平倉通知標「· 已強平 ·」(和強平過一樣:永久版 App 不顯示不響、中繼不理、看盤版照常),中繼照元三自己的停利停損管
                if any(int(r.get("man") or 0) and int(r.get("d") or 0) == int(p["side"]) for r in self.real_ent().get(code, [])):
                    p["fc"] = 1; log(f"{j} {code} 已被手動加碼改元三(中繼接管)→ 原判別式的平倉通知只給看盤版")
            except Exception: pass
        if not phantom and "反轉平" in str(why) and (not getattr(self, "vrv_at", None) or tm < self.vrv_at):   # 2026-11-27 使用者「解鎖 改」:⑨ 觸發 → 當天之後不開新空單
            self.vrv_at = tm; log(f"⑨ 反轉平 {tm} 觸發 → 今天之後不再開新空單(私人庫 rs_env IRON_VRV_NOSHORT 開著才擋,現在 {'開' if getattr(self, 'vrv_noshort', False) else '關'})")
        if phantom:   # 2026-10-29 稽核 #2:已推的進場在重算裡不見了(形成中那根變了)→ 一定要叫中繼平掉,不然部位沒人管
            title, kind = f"{nm} {code} 出場:訊號重算消失,平倉", "exit"
        else:
            text = exit_text(why)
            if pl < 0: title, kind = f"⚠⚠ {nm} {code} {text}{plTxt} 立即平倉", "loss"
            elif text == "停利": title, kind = f"✅ {nm} {code} 停利{plTxt}", "profit"
            elif text == "OBV": title, kind = f"✅ {nm} {code} OBV 反轉提早停利{plTxt} 立即平倉", "profit"
            else: title, kind = f"{nm} {code} 出場{plTxt}:{text}", "exit"
        ne = (j, code, str(p.get("t") or "")) in getattr(self, "noent", ()) and not p.get("fc")   # 2026-12-02 中繼沒進場那筆 → 「· 未進場」(13:38 使用者「都改 有真的進 才有出」:超額的也標)
        body = f"{tm} {frm}現價 {ex:.2f} · {'超額' if p.get('over') else str(p['lots']) + '張'}{' · 已強平' if p.get('fc') and not p.get('over') else ''}{' · 未進場' if ne else ''} · {j}"   # 2026-10-30 超額的部位平倉也標「超額」
        it = {"d": self.day, "t": at, "title": title, "body": body, "kind": kind, "key": self.key_of(code, title, rs), "pos": f"{j}|{code}|{p['t']}"}
        y = self.prev.get(code)
        if y: it["prev"] = y
        ok = self.push(it)
        if ok:   # 2026-11-10 15:01(實際時間)使用者「金額對不上」(明細虛擬 +4,934、檢討 +2,961):「訊號重算消失」的平倉(群創 +1,260、富喬 +713)明細有算、檢討沒算 → 一起算進檢討
            try: self.closed.append({"rs": j, "code": code, "name": nm, "side": p["side"], "t": p["t"], "e": p["px"], "xt": tm, "x": ex, "lots": int(p.get("vlots", p.get("lots") or 1)), "nofund": not p.get("over") and int(p.get("vlots", p.get("lots") or 1)) < 1, "over": bool(p.get("over")), "why": "訊號消失" if phantom else exit_text(why)})
            except Exception: pass
            threading.Thread(target=self.push_vdone, daemon=True).start()   # 2026-11-13 雲端虛擬明細(唯一來源)
        return ok

    V_AMOUNT, V_CAP, V_STOP, V_KILL = 5000000.0, 250000, 35000, 50000   # 2026-12-03 使用者「虛擬改成35000」:停進 2.5 萬 → 3.5 萬(多空 25 萬 × 14%,和主導$ 同比例)   # 2026-11-30 21:09 使用者「多空25 全平就是5萬(多空的20%) 停進應該是2.5萬(多空的10%)」   # 2026-11-30 20:52~20:56 使用者「虛擬就是固定這個 不會改變」「程式也不要自己去改」:虛擬寫死,不讀主導機 / 任何設定

    def vpnl(self):
        """虛擬今天的輸贏(已實現 + 帳面;帳面用引擎手上的現價、照 vnet 扣手續費 / 稅)"""
        tot = sum(vnet(c["side"], float(c["e"]), float(c["x"]), int(c["lots"])) for c in self.closed if not c.get("over") and not c.get("nofund") and int(c.get("lots") or 0) > 0)
        for (r_, c_), q in self.pos.items():
            vl = int(q.get("vlots", q.get("lots") or 0) or 0); x = (getattr(self, "px", {}) or {}).get(c_)
            if q.get("over") or vl < 1 or not x: continue
            tot += vnet(q["side"], float(q["px"]), float(x), vl)
        return tot

    def vfund_lots(self, code, side, px, over=None):
        """2026-11-30 虛擬(使用者 11:39「虛擬也要受500萬限制」→ 20:52~20:56 更正「虛擬就是500萬 多空25萬那個」「虛擬就是固定這個 不會改變」「一樣要受 2萬停進 五萬全平節制」):
           虛擬寫死 —— 每筆 25 萬能買幾張(照 max(進場價, 委託價 = 進場價讓 2 檔),一張 > 25 萬 = 超額不算);一天 500 萬額度(累計成交 = 進場 + 已平倉出場金額,加持倉漲停預留);
           虧 2.5 萬(已實現 + 帳面)停止新進場、虧 5 萬全部平倉(vkill_check);不看主導機的多空上限 / 張數按鈕 / 投資金額 / 禁止入場 / 全部平倉。回傳虛擬張數(0 = 虛擬不算)"""
        try:
            if getattr(self, "vkilled", False): return 0
            def _tk(v): return 0.01 if v < 10 else 0.05 if v < 50 else 0.1 if v < 100 else 0.5 if v < 500 else 1 if v < 1000 else 5
            def _lu(c, e):
                y = float(self.prev.get(c) or e); x = y * 1.1; t = _tk(x); return math.floor(x / t + 1e-9) * t
            P = float(px)
            for _ in range(2): P = round(P + _tk(P) if side > 0 else P - _tk(P - 1e-9), 2)
            pk = max(float(px), P)
            if pk * 1000 > self.V_CAP: return 0
            if self.vpnl() <= -self.V_STOP:
                if not getattr(self, "_vstop_noted", False): self._vstop_noted = True; log(f"虛擬今天已虧 {-self.vpnl():,.0f}(≥ {self.V_STOP:,})→ 之後的進場虛擬不算(通知照發)")
                return 0
            lots = max(1, int(self.V_CAP // (pk * 1000)))
            amt = sum((float(c["e"]) + float(c["x"])) * int(c.get("lots") or 0) * 1000 for c in self.closed if not c.get("over") and not c.get("nofund"))
            opn = [(c_, q) for (r_, c_), q in self.pos.items() if not q.get("over") and int(q.get("vlots", q.get("lots") or 0) or 0) > 0]
            # 2026-12-02 21:3x 使用者「虛擬也不受四筆管束 只受資金500萬/多空上限25萬/停進/全平 限制」:鐵律 ⑩ 同時最多 4 檔只管程式真單(中繼 trader),虛擬不套(原本這裡 len(opn) >= 4 → 0)
            amt += sum(float(q["px"]) * int(q.get("vlots", q.get("lots") or 0)) * 1000 for c_, q in opn)
            hold = sum(int(q.get("vlots", q.get("lots") or 0)) * _lu(c_, float(q["px"])) * 1000 for c_, q in opn)
            fit = int((self.V_AMOUNT - amt - hold) // ((P + _lu(code, float(px))) * 1000))
            return max(0, min(int(lots), fit))
        except Exception as e:
            log("虛擬額度算不出來(這筆虛擬照 25 萬能買幾張)", repr(e)[:80]); return max(1, int(self.V_CAP // (float(px) * 1000))) if float(px) * 1000 <= self.V_CAP else 0

    def vkill_check(self):
        """虛擬虧到 5 萬(已實現 + 帳面)→ 虛擬全部平倉(現價記一筆「虛擬全平」),之後的進場虛擬不算;只動虛擬帳,通知 / 中繼不受影響"""
        try:
            if getattr(self, "vkilled", False) or not self.pos: return
            t = self.vpnl()
            if t > -self.V_KILL: return
            self.vkilled = True; n = 0; tm = (self.upto_hm or now_tw().strftime("%H:%M"))[:5]
            for (r_, c_), q in list(self.pos.items()):
                vl = int(q.get("vlots", q.get("lots") or 0) or 0); x = (getattr(self, "px", {}) or {}).get(c_)
                if q.get("over") or vl < 1 or not x: continue
                self.closed.append({"rs": JUDGE.get(r_, r_), "code": c_, "name": self.names.get(c_, c_), "side": q["side"], "t": q["t"], "e": q["px"], "xt": tm, "x": float(x), "lots": vl, "nofund": False, "over": False, "why": "虛擬全平"})
                q["vlots"] = 0; n += 1   # 之後真的平倉通知不再算進虛擬
            log(f"!! 虛擬今天已虧 {-t:,.0f}(≥ {self.V_KILL:,})→ 虛擬 {n} 筆持倉照現價全部平倉、之後不再進場(只動虛擬帳,通知照發)")
            if n: threading.Thread(target=self.push_vdone, daemon=True).start()
        except Exception as e: log("虛擬全平檢查失敗", repr(e)[:80])

    @staticmethod
    def raw123(rows, i, d):
        """2026-11-07 判七原始 ①②③(不看 4 特徵),d=+1 做多方向(①爆量殺到底 ②量縮 ③力道翻多),d=-1 反過來;rows = 今天 [hm,o,h,l,c,v](和回測 rb_j5x._raw123 同一套)"""
        if i < 12: return False
        v = [r[5] for r in rows[:i + 1]]; c = [r[4] for r in rows[:i + 1]]; h = [r[2] for r in rows[:i + 1]]; l = [r[3] for r in rows[:i + 1]]
        a = max(0, i - 60); va = sum(v) / len(v)
        if (v[i - 1] + v[i]) / 2 > va * 0.35 + 1e-9: return False
        def R(j):
            bb = max(1, j - 9); u = sum(v[k] for k in range(bb, j + 1) if c[k] > c[k - 1]); dn = sum(v[k] for k in range(bb, j + 1) if c[k] < c[k - 1])
            return (u - dn) / (u + dn) if u + dn > 0 else 0.0
        r = R(i)
        if not (r * d > 0 and min(R(i - q) * d for q in (1, 2, 3)) < 0): return False
        if d > 0:
            seg = l[a:i + 1]; ex = min(seg); ie = a + seg.index(ex); oth = max(h[a:ie + 1])
            if (oth - ex) / ex * 100 < 2 - 1e-9 or (c[i] - ex) / ex * 100 > 1.5 + 1e-9 or ie >= i: return False
        else:
            seg = h[a:i + 1]; ex = max(seg); ie = a + seg.index(ex); oth = min(l[a:ie + 1])
            if (ex - oth) / oth * 100 < 2 - 1e-9 or (ex - c[i]) / ex * 100 > 1.5 + 1e-9 or ie >= i: return False
        return max(v[max(a, ie - 5):ie + 1]) >= va * 1.3 - 1e-9

    def push_vdone(self, fin=False):
        """2026-11-13 15:15 使用者「這樣已經好幾次不同 能統一在雲端 再讓手機讀取嗎」→「改」:每平倉一筆就把今天全部虛擬成交(含淨輸贏)推 Worker(?vdone=push),
           手機 / 電腦版的虛擬明細、燈號、監控區已交易都讀這一份,不再自己算(fin = 收盤後最後一份)"""
        if self.dry: return
        try:
            L = [{**c, "net": vnet(c["side"], float(c["e"]), float(c["x"]), int(c["lots"]))} for c in list(self.closed) if not c.get("over") and not c.get("nofund")]   # 2026-11-30 額度放不下的不算
            r = http(worker_url("vdone=push"), {"d": self.day, "list": L, "fin": bool(fin)}, key=True)
            if not r.get("ok"): log("[虛擬明細] 推雲端被拒", r)
        except Exception as e: log("[虛擬明細] 推雲端失敗", repr(e))

    def push_review(self):
        """2026-11-07 14:32 使用者「檢討」A+B 的 A:收盤後電腦自己算今天的數字推 Worker(?review=push),App 資訊頁「檢討」顯示;重大發現(B)由每天的 Claude 排程寫"""
        net = vnet
        L = []; L7 = []; L6 = []   # 2026-11-09 觀察版判七另外算 → 15:28 判七解凍上線,和其他判別式一起算(L7 留空);2026-11-10 觀察版判六另外算(L6)
        for c in self.closed:
            if c.get("over") or c.get("nofund"): continue   # 2026-11-30 虛擬 500 萬額度放不下的不算
            L.append({**c, "net": net(c["side"], float(c["e"]), float(c["x"]), int(c["lots"]))})   # 2026-11-11 00:20 判六上線:和其他判別式一起算(L6 留空)
        byj = {}
        for c in L:
            b = byj.setdefault(c["rs"], {"n": 0, "w": 0, "net": 0}); b["n"] += 1; b["w"] += c["net"] > 0; b["net"] += c["net"]
        med = lambda a: sorted(a)[len(a) // 2] if a else None
        auto = {"n": len(L), "w": sum(c["net"] > 0 for c in L), "net": sum(c["net"] for c in L), "by": byj,
                "best": max(L, key=lambda c: c["net"]) if L else None, "worst": min(L, key=lambda c: c["net"]) if L else None,
                "list": sorted(L, key=lambda c: c["t"]),
                "drag": sorted({k.split("|")[1] for k in self.drag}), "lat_med": med(self.lat), "lat_max": max(self.lat) if self.lat else None,
                "round_med": med(self.rounds), "round_max": max(self.rounds) if self.rounds else None,
                "obs": {k_: {"n": len(v_), "w": sum(c["net"] > 0 for c in v_), "net": sum(c["net"] for c in v_), "list": sorted(v_, key=lambda c: c["t"])} for k_, v_ in (("判七", L7), ("判六", L6)) if v_}}
        if not L and not L7 and not L6 and not self.lat and not self.drag and not getattr(self, "rounds", None): log("[檢討] 今天沒有資料(收盤後才開?),不推"); return auto
        # 2026-11-24 判別式聊天:11/24 引擎整天 0 筆 → 原本不推 → review:last 停在 11/23,App「檢討」一直顯示前一天;盤中有跑過(rounds)就照推(0 筆也推)
        if self.dry: log("[檢討] " + json.dumps(auto, ensure_ascii=False)[:300]); return auto
        self.push_vdone(fin=True)
        try:
            r = http(worker_url("review=push"), {"d": self.day, "auto": auto}, key=True)
            log(f"[檢討] 推上去:{len(L)} 筆 {auto['net']:+,}" if r.get("ok") else f"[檢討] 被拒 {r}")
        except Exception as e: log("[檢討] 推不上去", repr(e))
        return auto

    def drag_check(self, bars, hm):
        """2026-11-07 11:55 使用者「做出 中級 提示」(定義:「進場後一直沒往對的方向走、帳面小虧、大盤反向走」= 可能拖到 13:20 的輸單):
           開著的部位進場滿 DRAG_MIN(60)分鐘後,只要「曾順向 < DRAG_MFE(0.3)%、現在帳面虧、名單平均反向走 ≥ DRAG_MKT(0.5)點」→ 推一則中級提示(kind lv2 = 手機「⚠⚠ 警告」那級的顏色 / 聲音)。
           只提示、不平倉(21 天回測提早平倉反而少賺);每筆部位只發一次。11/06 聯合再生 11:24 空 16.80 → 12:27 會發(實際 12:55 停損 −9,902)"""
        if CFG.get("DRAG_ON", "1") != "1" or not self.pos: return
        try: mins = int(CFG.get("DRAG_MIN", "60")); a_mfe = float(CFG.get("DRAG_MFE", "0.3")); a_mkt = float(CFG.get("DRAG_MKT", "0.5"))
        except Exception: mins, a_mfe, a_mkt = 60, 0.3, 0.5
        try: av = (json.loads((DATA / "mktavg.json").read_text(encoding="utf-8")) or {}).get(self.day) or {}
        except Exception: av = {}
        def mk(t):
            ks = [k for k in av if k <= t and av[k] is not None]
            return float(av[max(ks)]) if ks else None
        for (rs, code), p in list(self.pos.items()):
            k = f"{rs}|{code}|{p['t']}"
            if k in self.drag or p.get("over"): continue
            if (JUDGE[rs], code, str(p.get("t") or "")) in getattr(self, "noent", ()): continue   # 2026-12-14 13:33 使用者「1 改」(漢翔 2634 判六 11:08 沒進場,12:24 還跳可能拖輸):中繼沒進場的那筆不發
            rows = sorted(r for r in (bars.get(code) or []) if p["t"] < r[0] <= hm)
            if len(rows) < mins: continue
            e = float(p["px"]); sd = p["side"]
            if not e: continue
            mfe = max(((e - r[3]) if sd < 0 else (r[2] - e)) / e * 100 for r in rows)
            cur = ((e - rows[-1][4]) if sd < 0 else (rows[-1][4] - e)) / e * 100
            m0, m1 = mk(p["t"]), mk(hm)
            if m0 is None or m1 is None: continue
            against = (m1 - m0) * (-sd)
            if mfe < a_mfe - 1e-9 and cur < 0 and against >= a_mkt - 1e-9:
                # 2026-11-07 13:10 使用者「123先出現 表示反手增加 再出現拖輸 可能就是要反攻了」→ 好:通知加「①②③ 什麼時候出現 / 幾分鐘前」(反方向的原始 ①②③,進場後第一次);
                #   21 天:①②③ 早於提示 ≥ 45 分 11 筆 9 輸、< 45 分 5 筆全贏(樣本小,先只顯示、不改規則)
                allr = sorted(bars.get(code) or []); i0 = next((q for q, r in enumerate(allr) if r[0] > p["t"]), None); t123 = None
                if i0 is not None:
                    for q in range(i0, len(allr)):
                        if allr[q][0] > hm: break
                        if self.raw123(allr, q, -sd): t123 = allr[q][0]; break
                def _mm(x): return int(x[:2]) * 60 + int(x[3:5])
                s123 = f"、①②③ {t123}({_mm(hm) - _mm(t123)} 分鐘前)" if t123 else "、沒有①②③"
                try:
                    with open(DATA / f"drag_{self.day}.jsonl", "a", encoding="utf-8") as f:   # 累積實盤紀錄(之後看 ①②③ 間隔準不準)
                        f.write(json.dumps({"d": self.day, "hm": hm, "rs": rs, "code": code, "t": p["t"], "px": e, "side": sd, "mfe": round(mfe, 3), "cur": round(cur, 3), "mkt": round(against, 3), "t123": t123}, ensure_ascii=False) + "\n")
                except Exception: pass
                nm = self.names.get(code, code); side = "做多" if sd > 0 else "做空"
                title = f"⚠⚠ 可能拖輸 {nm} {code}"
                body = (f"{hm} {side} {p['t']} 進 {e:.2f} · {p.get('lots') or max(1, int(self.cap // (e * 1000)))}張,進場 {len(rows)} 分鐘:曾順向只有 {mfe:.2f}%、現價 {rows[-1][4]:.2f} 帳面 {cur:+.2f}%、"
                        f"名單平均 {m0:+.2f} → {m1:+.2f}(反向 {against:+.2f} 點){s123} · {JUDGE[rs]} · 只提示不平倉,請自行判斷")
                it = {"d": self.day, "t": hm, "title": title, "body": body, "kind": "lv2", "key": f"drag|{code}|{JUDGE[rs]}|{p['t']}"}
                # 2026-11-07 使用者「這會不會影響通知速度」:提示改在背景執行緒推(Worker 慢 / 掛掉時最多會卡 ~66 秒,不能擋到下一分鐘的進場通知);推成功才記,下一輪存檔
                self.drag.add(k)
                def _send(it=it, k=k):
                    if not self.push(it): self.drag.discard(k)
                threading.Thread(target=_send, daemon=True).start()

    def push_entry(self, rs, code, tm, d, at):
        nm = self.names.get(code, code); j = JUDGE[rs]
        side = "做多" if d["side"] > 0 else "做空"; px = d["px"]
        if rs in ("三2", "七2", "七3", "六4") and not d.get("tp"):   # 2026-11-24 三2:停損 NJSTOP 2%、空單停利 NJTPS 3%(多單沒有固定停利,通知寫 ±6.5% 線);七2:停損 EXSTOP 2%、停利 EXTP 3%
            _e2 = self.envs.get(rs, {}); _st = float(_e2.get("NJSTOP" if rs == "三2" else "RVSTOP" if rs == "六4" else "EXSTOP", "2")); _tpp = float(_e2.get("NJTPS" if rs == "三2" else "EXTP", "3"))   # 七3 同七2:EXSTOP 2% / EXTP 4%
            d = dict(d, sl=px * (1 - _st / 100 * d["side"]), tp=px * (1 - _tpp / 100) if d["side"] < 0 else px * (1.099 if rs == "六4" else 1.065))   # 六4 沒有固定停利(抱到 13:20)→ 通知停利寫接近漲停
        tp = d.get("tp") or px * (1 + (float(self.envs[rs].get("T4TAKE", "9")) if rs == "四" else float(self.envs[rs].get("T5TAKE", "3")) if rs == "五" else float(self.envs[rs].get("T7TAKE", "5.5")) if rs == "七" else float(self.envs[rs].get("T8TAKE", "3")) if rs == "八" else float(self.envs[rs].get("T9TAKE", "3")) if rs == "九" else float(self.envs[rs].get("TGTAKE", "5")) if rs == "十" else _f(self.envs[rs].get("TAKE"), TAKE)) / 100 * d["side"])   # 2026-10-31 22:48 停利 % 改讀私人庫參數(判三改 3%;原本寫死 2.5)   # 2026-10-31 判四不停利(9% 才停,通知要有停利價中繼才收)
        sl = d.get("sl") or (px * (1 - (float(self.envs[rs].get("STOPCAP", self.envs[rs].get("STOP", "4.5"))) / 100) * d["side"]))   # 判一 pts 停損價模擬器沒印,用上限 3% 當外圍(真正的停損由平倉通知來)
        try:   # 2026-11-11 14:57 使用者「缺口 一樣要跟剛剛設定的進出場範圍一樣」:通知上的停損價不超過昨收 ±6.5%(和中繼 / 元大條件單同一價)
            _y = float(self.prev.get(code) or 0); _mm = float(CFG.get("TRADE_MAX_MOVE_PCT", "6.5") or 0); _mm = _mm if 0 < _mm <= 6.5 else 6.5   # 鐵律 6.5%
            if _y > 0 and _mm > 0:
                import math as _m; _v = _y * (1 - d["side"] * _mm / 100); _t = 0.01 if _v < 10 else 0.05 if _v < 50 else 0.1 if _v < 100 else 0.5 if _v < 500 else 1 if _v < 1000 else 5
                _lim = round(_m.floor(_v / _t + 1e-6) * _t if d["side"] < 0 else _m.ceil(_v / _t - 1e-6) * _t, 2)
                sl = min(sl, _lim) if d["side"] < 0 else max(sl, _lim)
        except Exception: pass
        try:   # 2026-11-21 18:56 使用者「漏洞 全修 解鎖改」:通知上的停利 / 停損價取到升降單位(比進場高往上取、低往下取;模擬器 close_trade / 手機同一套)
            import math as _m2
            def _tk(v):
                t_ = 0.01 if v < 10 else 0.05 if v < 50 else 0.1 if v < 100 else 0.5 if v < 500 else 1 if v < 1000 else 5
                return v if abs(v / t_ - round(v / t_)) < 1e-6 else round(_m2.ceil(v / t_ - 1e-9) * t_ if v > px else _m2.floor(v / t_ + 1e-9) * t_, 2)
            tp, sl = _tk(float(tp)), _tk(float(sl))
        except Exception: pass
        qty, over = lots_mode(px, self.cap)   # 2026-11-30 照主導機張數按鈕(分級縮 = 15 萬分級 3/2/1)   # 2026-11-17 23:45 照多空上限算張數   # 鐵律 ⑤(2026-11-11 19:29):張數分級關不掉   # 2026-11-11 14:49 張數分級(和中繼一樣):≤ 70 元 3 張、≤ 150 元 2 張、其他 1 張;一張超過多空上限照舊「超額」
        # 2026-10-30 01:55 使用者「超過限額的股票 也要出現在訊息通知欄裡 只是註記“超額”不交易 給強制進場提供一個發揮的平台」:一張就超過多空上限 → 照推、張數改寫「超額」(中繼看到不自動進場)
        title = f"{nm} {code} {side}{'強訊號' if d['strong'] else ''}進場 {px:.2f}"
        body = f"{tm} {d['text']} · 停利 {tp:.2f} 停損 {sl:.2f} · {'超額' if over else str(qty) + '張'} · {j}"
        if rs in ("六", "六3", "七", "一2", "三2", "七2", "七3", "六4", "六5", "六6", "六7", "十2"): body = f"{tm} {d['text']} · 停利 {tp:.2f} 停損 {sl:.2f} · {'超額' if over else str(qty) + '張'} · {d.get('note', '')} · {j}"   # 2026-11-10 觀察版判六一樣帶研究數字   # 2026-11-09 判七帶 12/06 驗證用的三個數字(15:28 解凍上線:照張數下單)
        it = {"d": self.day, "t": at, "title": title, "body": body, "kind": "long" if d["side"] > 0 else "short", "key": self.key_of(code, title, rs)}
        y = self.prev.get(code)
        if y: it["prev"] = y
        if self.push(it):
            try:   # 2026-11-07 收盤檢討:進場通知比訊號那根 K 收完晚幾秒
                n_ = now_tw(); self.lat.append(round((n_.hour * 3600 + n_.minute * 60 + n_.second) - (int(tm[:2]) * 3600 + int(tm[3:5]) * 60 + 60)))
            except Exception: pass
            _vl = self.vfund_lots(code, d["side"], px, over)   # 2026-11-30 虛擬也受 500 萬額度
            if not over and _vl < 1: log(f"{JUDGE.get(rs, rs)} {code} {tm} 虛擬:今天 500 萬額度放不下 → 虛擬不算(通知照發)")
            self.pos[(rs, code)] = {"side": d["side"], "t": tm, "px": px, "lots": qty, "vlots": _vl, "text": d["text"], "over": over, "tp": round(tp, 2), "sl": round(sl, 2), "ver": RULES.get("ver", "")}   # 2026-11-10 記停利 / 停損 / 規則版本(訊號因資料微調消失時續抱用)
            if rs == "四" and not over: self.j4.add(code)
            if rs == "五" and not over: self.j5.add(code)
            if rs == "八" and not over: self.j8.add(code)
            if rs == "六4" and not over: self.j64.add(code)
            if rs == "七2" and not over: self.__dict__.setdefault("j72", set()).add(code)   # 2026-11-30 七2 一天 8 檔
            if rs == "十2" and not over: self.__dict__.setdefault("j102", set()).add(code)   # 2026-12-05 十2 一天 3 檔
            if rs == "六5" and not over: self.j65.add(code)   # 2026-11-28 #36
            if rs == "六6" and not over: self.__dict__.setdefault("j66", set()).add(code)   # 2026-11-29 #45
            if rs != "六6" and not over: self.__dict__.setdefault("entn", set()).add((rs, code, tm))   # 2026-11-29 #45 現行判別式今天已進(六6 只在 ≤ J66SYS 筆時做)
            if rs == "九" and not over: self.j9.add(code)
            if rs == "六3" and not over: self.j63.add(code)
            if rs == "一2" and not over: self.j12.add(code)
            return True
        return False

    def compute(self, only=None, stream=False):
        """only = {(判別式, 代碼)}:只算這些(2026-10-30 預判收盤確認用)"""
        if self.__dict__.get("judge_off"): return (iter(()), 0) if stream else ([], 0.0, 0)   # 2027-01-02 判一~判十關掉
        jobs = []
        hm_now = self.upto_hm or ""
        # 2026-11-07 19:52 使用者「加速 程式運行跟進場訊息」:不可能再發進場、也沒持倉的不算 —— 強平過的股票;判四 / 判五今天檔數已滿、又不是已進過的股票
        #   (對帳那邊本來就不會發,算了也白算);ENGINE_SKIP_IDLE=0 全部照算
        skip_on = CFG.get("ENGINE_SKIP_IDLE", "1") == "1"
        full = {"四": len(self.j4) >= int(_f(self.envs.get("四", {}).get("T4MAX"), T4MAX)), "五": len(self.j5) >= getattr(self, "j5max", J5MAX), "六3": len(self.j63) >= getattr(self, "j63max", J63MAX), "一2": len(getattr(self, "j12", set())) >= getattr(self, "j12max", J12MAX), "八": len(getattr(self, "j8", set())) >= getattr(self, "j8max", J8MAX), "九": len(getattr(self, "j9", set())) >= getattr(self, "j9max", J9MAX), "六4": getattr(self, "j64max", 0) > 0 and len(getattr(self, "j64", set())) >= self.j64max, "六5": getattr(self, "j65max", 0) > 0 and len(getattr(self, "j65", set())) >= self.j65max, "六6": getattr(self, "j66max", 0) > 0 and len(getattr(self, "j66", set())) >= self.j66max, "七2": getattr(self, "j72max", 0) > 0 and len(getattr(self, "j72", set())) >= self.j72max, "十2": getattr(self, "j102max", 0) > 0 and len(getattr(self, "j102", set())) >= self.j102max}
        pri = list(getattr(self, "rs_pri", None) or RS_PRIORITY)
        for rs in sorted(RS_ALL, key=lambda x: pri.index(x) if x in pri else 99):   # 2026-11-10 同一分鐘同一檔:勝率高的判別式先算、先發
            e_ = self.envs.get(rs); gone = e_ is None
            if gone:   # 2026-11-05 判五規則還沒到
                # 2026-11-22 使用者「全部做」(E7):盤中重載規則後被拿掉的判別式,還開著部位的照最後一份參數算到平倉
                e_ = (getattr(self, "_env_last", None) or {}).get(rs)
                if not e_ or not any(k_[0] == rs for k_ in self.pos): continue
                _nt = self.__dict__.setdefault("_gone_note", set())
                if rs not in _nt: _nt.add(rs); log(f"!! {JUDGE.get(rs, rs)} 規則已拿掉,還開著的部位 {sorted(c_ for r_, c_ in self.pos if r_ == rs)} 照舊參數算到平倉")
            # 2026-11-06 加速:過了這個判別式最後進場時間 + 11 分鐘(10 分鐘內的進場還會補發),只算還開著虛擬部位的股票
            # 2026-11-20 使用者「改 B D」 D:還沒到這個判別式最早能進場的時間(判六做多 T6KFROM 10:50、判七 T7FROM 10:00、判六做空 T63FROM 10:30、鐵律 ③ ENTRYFROM 09:30,取最晚的)
            #   前一分鐘以前、又沒開部位 → 不算(原本只有判六做空 10:29 前不算;這段時間本來就不可能進場,每分鐘重算整天、不影響之後)
            _e0 = e_; _fr = [x for x in (_e0.get("T6KFROM"), _e0.get("T7FROM"), _e0.get("T63FROM"), _e0.get("T5FROM"), _e0.get("ENTRYFROM")) if x and re.match(r"^\d\d:\d\d$", str(x))]
            if _e0.get("MODE") == "gh9": _fr = [x for x in (_e0.get("GHFROM", "09:01"),) if re.match(r"^\d\d:\d\d$", str(x))]   # 2026-12-05 十2:鐵律 ③ 只對十2 放寬(09:01~09:29 進場),不套 ENTRYFROM 09:30
            if _fr and hm_now and hm_now < hm_add(max(_fr), -1) and not any(k_[0] == rs for k_ in self.pos): continue
            _hm_ok = lambda x: bool(x) and bool(re.match(r"^\d\d:\d\d$", str(x)))
            _lt = [x for x in (e_.get("NOENTRYAFTER"), e_.get("T5TO"), e_.get("T4NOENTRY"), e_.get("T8TO"), e_.get("GHTO") if e_.get("MODE") == "gh9" else None) if _hm_ok(x)]   # 2026-12-05 十2 訊號最晚 GHTO 09:29
            _to = e_.get("ENTRYTO") if _hm_ok(e_.get("ENTRYTO")) else ""
            # 2026-11-19 使用者「改A」:加鐵律 ③ ENTRYTO(12:30,每個判別式都有)—— 原本判一 / 三 / 六 / 七 / 九 / 十沒有自己的最後進場時間,整個下午照算;取最早的
            # 2026-11-22 使用者「全部做」(E6):上面那幾個是「訊號那根」的最後時間;有 KZONE(鐵律 ⑦ 等回 Ka~Kb,最多 KZONE 分鐘、不超過 ENTRYTO)/ ENTRYDELAY(晚幾根進)時,
            #   真正進場可以晚到 訊號 + 等待(判一 NOENTRYAFTER 12:00 + KZONE 15 → 12:15 還能進;原本 12:11 就不算了,會漏)→ 最後進場時間 = min(訊號最後時間 + 等待, ENTRYTO + ENTRYDELAY)
            try: _wait = int(_f(e_.get("KZONE"), 0)); _dly = int(_f(e_.get("ENTRYDELAY"), 0))
            except Exception: _wait = _dly = 0
            _cand = ([hm_add(min(_lt), _wait + _dly)] if _lt else []) + ([hm_add(_to, _dly)] if _to else [])
            last_ = min(_cand) if _cand else ""
            idle = bool(last_) and bool(hm_now) and hm_now > hm_add(last_, 11) and CFG.get("ENGINE_SKIP_IDLE", "1") == "1"
            _re = self.real_ent()
            for c in self.codes:
                if only is not None and (rs, c) not in only: continue
                if (idle or gone) and (rs, c) not in self.pos: continue
                if skip_on and only is None and (rs, c) not in self.pos and (c in self.fclosed or (full.get(rs) and c not in (self.j4 if rs == "四" else self.j63 if rs == "六3" else self.j12 if rs == "一2" else self.j8 if rs == "八" else self.j9 if rs == "九" else self.j64 if rs == "六4" else self.j65 if rs == "六5" else getattr(self, "j66", set()) if rs == "六6" else getattr(self, "j72", set()) if rs == "七2" else getattr(self, "j102", set()) if rs == "十2" else self.j5))): continue
                # 2026-11-10 13:35(實際時間)使用者「修」:今天還沒有任何成交(元大第一根 K 還沒出來,例:11/10 中華電 2412、3605 09:02 才第一筆)的股票先不算 ——
                #   原本模擬器找不到今天的 K 會退到 Yahoo 備用檔(引擎沒有)→ FileNotFoundError,log 出現假的「錯誤 14/462」;沒成交本來就不會有訊號
                if self.last_hm and c not in self.last_hm and (rs, c) not in self.pos:
                    if c not in self.no_bar_note: self.no_bar_note.add(c); log(f"{c} 今天還沒有成交(沒有 K)→ 先不算,有 K 了再算")
                    continue
                env = dict(e_)
                if not self.canshort.get(c, False): env["CANSHORT"] = "0"   # 2026-10-29 稽核 #3:不能先賣 → 空單只記錄
                if c in _re: env["REALENT"] = ";".join(f"{r['d']}:{r['e']}:{r['t']}" for r in _re[c])   # 2026-11-24 使用者「改鐵律」:這檔有元大真實部位 → 鐵律 ④ 總平用元大成交均價算虧幾 %(模擬器 _brx 讀 REALENT)
                jobs.append((c, self.names.get(c, c), rs, env, self.day))
        if skip_on: jobs.sort(key=lambda x: 0 if (x[2], x[0]) in self.pos else 1)   # 2026-11-07 開著的部位先算(停損 / 停利早一點發);其他照原本順序(新進場的先後不變)
        if CFG.get("ENGINE_GROUP", "1") == "1" and jobs:   # 2026-11-20 使用者「改1,2」:同一檔的判別式一起算(① 前段共用)+ ② 熱門股先算
            return self._compute_group(jobs, stream)
        if stream:   # 2026-11-06 算完一檔就交回(照原本順序,對帳順序和以前一樣)
            return (self.pool.imap(_sim_one, jobs, chunksize=1) if jobs else iter(())), len(jobs)
        t0 = time.time(); res = self.pool.map(_sim_one, jobs, chunksize=4) if jobs else []
        return res, time.time() - t0, len(jobs)

    def real_ent(self):
        """2026-11-24 使用者「改鐵律」:中繼 trader 記的今天真實部位元大成交均價(engine_data/real_ent.json:代碼 → d 方向 / e 均價 / t 成交時間);讀不到 = 空(照舊用訊號價)"""
        try:
            f = DATA / "real_ent.json"; st = f.stat(); key = (st.st_mtime_ns, st.st_size, self.day)
            if getattr(self, "_re_key", None) != key: self._re_key = key; self._re = (json.loads(f.read_text(encoding="utf-8")) or {}).get(self.day) or {}
            out = {}   # 2026-11-24 17:10 一檔一天多筆(先平倉又再進場):代碼 → [{d, e, t}, …]
            for c, v in (self._re or {}).items():
                L = [r for r in (v if isinstance(v, list) else [v]) if isinstance(r, dict) and r.get("e") and r.get("d") in (1, -1) and r.get("t")]
                if L: out[c] = L
            return out
        except Exception: return {}

    def order12(self, it, upto):
        """2026-11-30 14:14 🔓→🔒 使用者「解鎖 改」:同一輪會是新進場的結果先留著,這輪其他結果(平倉、沒訊號)照舊算完就交回;
           這輪最後把新進場照 (進場那根, −和加權相關度 corr60, 判別式順序 RS_PRIORITY, 引擎計算順序, 代碼) 交回 —— 相關度高的先發、先拿額度 / 檔數名額
           (Stock-logic alloc.py QK 同一套;原本只有判一急彈空 一2 照量比排、其他照計算順序,2026-11-21 版本見 git 歷史)"""
        pri = list(getattr(self, "rs_pri", None) or RS_PRIORITY)
        rank = lambda rs: pri.index(rs) if rs in pri else len(pri) + 1
        cidx = {c: i for i, c in enumerate(getattr(self, "codes", []) or [])}
        buf = []
        def is_new(r):
            if r[3] or (r[1], r[0]) in self.pos: return None
            try:
                tr, ot = sim_trades(parse_events(r[2], r[1]), upto); return (tr, ot) if ot is not None else None
            except Exception: return None
        for r in it:
            x = is_new(r)
            if x: buf.append((x[1], r)); continue
            yield r
        if not buf: return
        ix = {}
        if len(buf) > 1 and len({ot for ot, _ in buf}) < len(buf):   # 同一分鐘 2 筆以上才需要相關度(加權 1 分 K 才去拿,不拖慢只有 1 筆的輪)
            try: ix = self.ix_map() or {}
            except Exception: ix = {}
        def key(z):
            ot, r = z
            try: cr = corr60(r[0], ot, ix) if ix else 0.0
            except Exception: cr = 0.0
            return (ot, -cr, rank(r[1]), cidx.get(r[0], 99999), r[0])
        for _, r in sorted(buf, key=key): yield r

    CAPPED = ("四", "五", "六3", "八", "九", "一2")   # 一天有檔數上限的判別式(2026-11-21 起所有判別式的新進場都照原本順序交回,見 blocked)

    def _hot_codes(self):
        """② 熱門股:有開著的部位、或最近 10 分鐘有訊號 / 等回 Ka~Kb / 被擋的股票"""
        lim = hm_add(self.upto_hm or "00:00", -10); hot = {c for _, c in self.pos}
        hot |= {c for c, t in self.__dict__.setdefault("hot", {}).items() if t >= lim}
        return hot

    def _compute_group(self, jobs, stream):
        """jobs(原本的順序)按股票分組;熱門股的組先送去算;算完的組照「不影響結果」的順序交回:
           - 同一檔的判別式照原本順序(同一檔只做一筆、判六多空互斥都看先後)
           - 會是新進場的(任何判別式),要等原本排在它前面的工作都對帳完才交回(判別式檔數上限、中繼總額度 / 同時檔數都先到先拿,順序和以前一樣);
             平倉、沒訊號的算完就交回"""
        idx = {(j[2], j[0]): i for i, j in enumerate(jobs)}
        groups = {}
        for j in jobs: groups.setdefault(j[0], []).append(j)
        hot = self._hot_codes(); first = {c: idx[(g[0][2], c)] for c, g in groups.items()}
        order = sorted(groups, key=lambda c: (0 if c in hot else 1, first[c]))
        args = [(c, groups[c][0][1], [(j[2], j[3]) for j in groups[c]], groups[c][0][4]) for c in order]
        if not stream:
            t0 = time.time(); res = [r for g in self.pool.map(_sim_group, args, chunksize=1) for r in g]
            res.sort(key=lambda r: idx.get((r[1], r[0]), 0))
            return res, time.time() - t0, len(jobs)
        upto = self.upto_hm or "99:99"
        _it = self.pool.imap_unordered(_sim_group, args, chunksize=1)   # 2026-11-21 馬上送出(原本在 gen() 第一次取才送;改了對帳等待移到開算之後)
        def gen():
            left = {}   # 判別式 → 還沒交回的工作序號
            for i, j in enumerate(jobs): left.setdefault(j[2], set()).add(i)
            ready = {}   # 代碼 → 這檔還沒交回的結果(照原本順序)
            pend = set(range(len(jobs)))   # 還沒交回的工作序號(全部判別式)
            def blocked(r):
                # 2026-11-21 使用者「跑程式確認程式邏輯無漏洞」→ 檢查抓到:中繼 trader 的總額度 / 同時檔數上限是「先到先拿」,
                #   跨股票的新進場通知順序也要和以前一樣 → 任何判別式會是新進場的,都等原本排在它前面的工作全部交回才交(平倉、沒訊號照舊算完就交)
                code, rs = r[0], r[1]
                if r[3] or (rs, code) in self.pos: return False
                i = idx[(rs, code)]
                if not pend or min(pend) >= i: return False
                try: return sim_trades(parse_events(r[2], rs), upto)[1] is not None   # 會是新進場才要等
                except Exception: return True
            def drain():
                moved = True
                while moved:
                    moved = False
                    for c in list(ready):
                        q = ready[c]
                        while q and not blocked(q[0]):
                            r = q.pop(0); left[r[1]].discard(idx[(r[1], r[0])]); pend.discard(idx[(r[1], r[0])]); moved = True
                            yield r
                        if not q: ready.pop(c)
            for g in _it:
                if g:
                    ready[g[0][0]] = sorted(g, key=lambda r: idx[(r[1], r[0])])
                yield from drain()
            yield from drain()
            for c, q in ready.items():   # 照理不會剩;保險起見照原本順序交回
                for r in sorted(q, key=lambda r: idx[(r[1], r[0])]): yield r
        return gen(), len(jobs)

    def apply(self, res, upto, allow_new=True, allow_phantom=True, rs_block=None):
        """對帳(2026-10-29 稽核 #2 / #7):每檔每判,拿模擬器現在的交易清單和已推的部位對;
           allow_new = 這輪可以發新進場;allow_phantom = 這輪資料完整、可以判定「訊號消失」;rs_block = {判別式: 原因} 這輪不發新進場"""
        cutoff = hm_add(upto, -10); n_ev = 0; rs_block = rs_block or {}
        for r in self.order12(res, upto):
            n_ev += self.apply_one(r, upto, cutoff, allow_new, allow_phantom, rs_block)
        self.save()
        return n_ev

    def apply_one(self, r, upto, cutoff, allow_new, allow_phantom, rs_block):
        """2026-11-06 拆出來:一檔一判的對帳(apply 的迴圈內容原封不動;continue → return),好讓算完一檔就先對帳發通知"""
        code, rs, out, err = r; n = 0
        if err: log(f"模擬器錯誤 {JUDGE[rs]} {code}: {err[:160]}"); return n
        ev = parse_events(out, rs); n = sum(1 for tm, _, _ in ev if tm < upto)
        trades, open_tm = sim_trades(ev, upto); k = (rs, code)
        try:   # 2026-11-20 ② 最近 10 分鐘有進出場訊號的股票 → 下一輪先算
            _lim = hm_add(upto, -10)
            if any(_lim <= tm < upto for tm, _, _ in ev): self.__dict__.setdefault("hot", {})[code] = upto
        except Exception: pass
        try: self.note_blocked(rs, code, out, upto)   # 2026-11-12 20:29 使用者「再來」(物盡其用 4):被鐵律 ⑦ / 大盤條件擋掉、在等回 Ka~Kb 的訊號記下來(中繼備份到雲端)
        except Exception: pass
        fc = code in self.fclosed   # 2026-11-02 強平過:部位已由中繼平掉,不發新進場
        # 2026-11-04 使用者「我強平過的 當沖最後就不用顯示未平倉的訊息 看盤版就是照程式設定來 該怎麼平倉就怎麼平倉」(一進一出):
        #   還開著的虛擬部位照算到程式自己的出場(停利 / 停損 / 13:20…),平倉卡內容加「· 已強平」—— 永久版 App 藏、不響,中繼不理;Worker 給看盤版時拿掉這個字
        if fc:
            p = self.pos.get(k)
            if not p:
                if open_tm: self.emitted.add((rs, code, open_tm))
                return n
            if not p.get("fc"): p["fc"] = 1; log(f"{JUDGE[rs]} {code} 已強平 → 虛擬部位照算到程式出場(只給看盤版)")
        p = self.pos.get(k)
        if p and (rs, code, p["t"]) in self.cloud_out:   # 雲端已有這個部位的平倉(手機發的 / 重開前發的)
            log(f"{JUDGE[rs]} {code} {p['t']} 雲端已有平倉通知 → 結束部位"); self.pos.pop(k); p = None
        if p:
            tr = trades.get(p["t"])
            if tr is None or tr[0]["side"] != p["side"]:
                # 2026-11-22 使用者「全部做」(E8):原本看 last_hm(形成中那根每輪都把它推到現在這分鐘)→ 幾乎永遠成立,這檔 Worker K 卡住時也會被判「訊號消失」。
                #   改看這檔最後一根「收完」的 K(last_done,只算 Worker / 本機 K,不含形成中那根)要到 upto-1;沒有 last_done(舊呼叫方式)才照舊
                _ld = self.__dict__.get("last_done")
                if _ld: have = _ld.get(code, "") >= hm_add(upto, -1) and p["t"] < upto and "無資料" not in out
                else: have = self.last_hm.get(code, "") >= hm_add(p["t"], 1) and p["t"] < upto and "無資料" not in out   # 這檔今天的 K 沒到 / 不夠 → 不是訊號消失,是資料缺
                # 2026-11-10 12:55(實際時間)使用者「要改善修正」→ 選「不平倉,照停利停損走」(富喬 11:30 判四:進場價離 VWAP −4.06% 剛好過門檻,
                #   下一分鐘元大 K 補了幾筆成交、VWAP 變 −4.09% → 訊號消失被平倉 −287):規則沒改版(進場時和現在同一版)= 資料微調 → 不推平倉,
                #   部位續抱,照進場時的停利 / 停損 / 13:20 出場(這裡用最新價判斷、推平倉通知;中繼本來也自己盯停利停損、條件單)。
                #   規則改版造成的消失(群創 09:47 那種)照使用者 09:50「以後就照新規定走」→ 照舊推平倉
                same_rule = bool(p.get("ver")) and p.get("ver") == RULES.get("ver") and p.get("tp") and p.get("sl")
                if allow_phantom and have and same_rule:
                    if not p.get("orphan"): p["orphan"] = 1; log(f"!! {JUDGE[rs]} {code} {p['t']} 已推的進場在重算裡不見了,但規則沒改版(資料微調)→ 不平倉,照停利 {p['tp']} / 停損 {p['sl']} / 13:20 續抱")
                    px_ = self.px.get(code, p["px"]); sd = p["side"]
                    hit = "停損" if (px_ - p["sl"]) * sd <= 0 else "停利" if (px_ - p["tp"]) * sd >= 0 else ("13:20 強制平倉" if upto >= "13:20" else "")
                    if hit and self.push_exit(rs, code, p, upto, px_, hit, upto): self.pos.pop(k); self.save()   # 2026-11-22 使用者「全部做」(E9):推完馬上存狀態
                elif allow_phantom and have:
                    log(f"!! {JUDGE[rs]} {code} {p['t']} 已推的進場在重算裡不見了 → 推平倉")
                    if self.push_exit(rs, code, p, upto, self.px.get(code, p["px"]), "", upto, phantom=True): self.pos.pop(k); self.save()   # E9
                elif (k, p["t"]) not in self.held_note:
                    self.held_note.add((k, p["t"])); log(f"{JUDGE[rs]} {code} {p['t']} 這輪重算看不到它,但 K 不完整 → 先不判定")
            elif tr[1] is not None:   # 2026-10-29 已推的部位不管多舊都要推平倉(原本出場時間早於 10 分鐘就默默丟掉,中繼的部位沒人平)
                _xt, _xw = tr[1][0], str(tr[1][1].get("why") or "")
                # 2026-12-07 11:50 🔓→🔒 使用者「所有的平倉 … 當條件觸發 到 真正執行時 都要再檢查條件是否全部成立」「解鎖 改」「不用等到盤後」→ 12:05「都要改 繼續」
                #   (12/07 ⑨ 11:04 成立、引擎 11:27 才回頭判到 → 那時反彈早沒了、量 0.35 倍,4 檔空單錯殺 + 鎖今天不做空):
                #   回頭判到的平倉(出場那根比現在早 > 2 分)→ late_recheck 用現在的資料再檢查;不成立 → 不推、不鎖空單,部位續抱(照停利 / 停損 / 13:20),下一輪再看
                if _xt < hm_add(upto, -2) and not p.get("fc"):
                    _ok, _m = self.late_recheck(rs, code, p, _xw, float(tr[1][1]["px"]), upto)
                    if p.get("_late_nt") != (_ok, _m):
                        p["_late_nt"] = (_ok, _m)
                        try:
                            import recheck as _rcm; _rcm.note(Path(os.environ.get("ENGINE_DIR") or (HERE / "engine_data")), self.day, {"src": "引擎", "rs": JUDGE[rs], "code": code, "t": p.get("t"), "side": p["side"], "why": exit_text(_xw), "xt": _xt, "now": hm_add(upto, -1), "ok": _ok, "msg": _m, "px": self.px.get(code)})
                        except Exception: pass
                    if not _ok:
                        if p.get("_late_rc") != _m: p["_late_rc"] = _m; log(f"{JUDGE[rs]} {code} 平倉「{exit_text(_xw)}」{_xt} 是回頭判到的,現在 {hm_add(upto, -1)} 再檢查不成立({_m})→ 不平倉{'、不鎖空單' if '反轉平' in _xw else ''},續抱")
                        px_ = self.px.get(code, p["px"]); sd = p["side"]   # 續抱期間照停利 / 停損 / 13:20 出
                        hit = "停損" if p.get("sl") and (px_ - p["sl"]) * sd <= 0 else "停利" if p.get("tp") and (px_ - p["tp"]) * sd >= 0 else ("13:20 強制平倉" if upto >= "13:20" else "")
                        if hit and self.push_exit(rs, code, p, upto, px_, hit, upto): self.pos.pop(k); self.save()
                        return n
                    log(f"{JUDGE[rs]} {code} 平倉「{exit_text(_xw)}」{_xt} 回頭判到,現在再檢查仍成立({_m})→ 照現價平")
                    if self.push_exit(rs, code, p, upto, self.px.get(code, tr[1][1]["px"]), _xw, upto): self.pos.pop(k); self.save()
                    return n
                if self.push_exit(rs, code, p, tr[1][0], tr[1][1]["px"], tr[1][1]["why"], upto): self.pos.pop(k); self.save()   # E9
        if fc:   # 強平過的股票不發新進場(和原本一樣)
            if open_tm and k not in self.pos: self.emitted.add((rs, code, open_tm))
            return n
        if k in self.pos or open_tm is None: return n
        ek = (rs, code, open_tm); d = trades[open_tm][0]
        if ek in self.emitted: return n
        ci = self.cloud_in.get(ek)
        if ek in self.cloud_out:
            self.emitted.add(ek); return n
        if ci and (ci.get("kind") == "long") == (d["side"] > 0):   # 雲端已經有(手機 / 上一個 engine)→ 接回來管平倉,不重發
            mq = re.search(r"·\s*(\d+)張", ci.get("body", "")); mp = re.search(r"([\d.]+)\s*$", ci.get("title", ""))
            px = float(mp.group(1)) if mp else d["px"]
            self.pos[k] = {"side": d["side"], "t": open_tm, "px": px, "lots": int(mq.group(1)) if mq else max(1, int(self.cap // (px * 1000))), "text": d["text"]}
            self.emitted.add(ek); log(f"{JUDGE[rs]} {code} {open_tm} 雲端已有這筆進場 → 接回、不重發"); return n
        if open_tm < cutoff:
            self.emitted.add(ek); log(f"{JUDGE[rs]} {code} {open_tm} 進場已超過 10 分鐘 → 不發"); return n
        if rs not in self.envs:   # 2026-11-22 使用者「全部做」(E7):規則重載後被拿掉的判別式只算到平倉,不發新進場
            self.emitted.add(ek); log(f"{JUDGE.get(rs, rs)} {code} {open_tm} 這個判別式的規則已拿掉 → 不發新進場"); return n
        self._tx_miss = ""
        if code in self.no_new: why = "今天已不合格(只算平倉)"
        elif not allow_new: why = "這輪資料不完整"
        elif rs in rs_block: why = rs_block[rs]
        elif rs == "四" and code not in self.j4 and len(self.j4) >= int(_f(self.envs.get("四", {}).get("T4MAX"), T4MAX)):   # 2026-10-31 判四一天最多 T4MAX 檔(到了就不再發,記 emitted)
            self.emitted.add(ek); log(f"判四 {code} {open_tm} 今天判四已 {len(self.j4)} 檔(到上限)→ 不發"); return n
        elif rs == "五" and code not in self.j5 and len(self.j5) >= getattr(self, "j5max", J5MAX):   # 2026-11-05 判五一天最多 J5MAX 筆
            self.emitted.add(ek); log(f"判五 {code} {open_tm} 今天判五已 {len(self.j5)} 檔(到上限)→ 不發"); return n
        elif rs == "九" and code not in self.j9 and len(self.j9) >= getattr(self, "j9max", J9MAX):   # 2026-11-14 判九一天最多 J9MAX 檔
            self.emitted.add(ek); log(f"判九 {code} {open_tm} 今天判九已 {len(self.j9)} 檔(到上限)→ 不發"); return n
        elif d["side"] < 0 and getattr(self, "vrv_at", None) and open_tm >= self.vrv_at and getattr(self, "vrv_noshort", False):   # 2026-11-27 使用者「解鎖 改」(11/27 台塑:⑨ 10:06 平空後 10:14 判七又空):⑨ 當天觸發過 → 之後的空單不發
            self.emitted.add(ek); self.note_miss(rs, code, open_tm, f"⑨ {self.vrv_at} 已反轉,今天不再做空"); log(f"{JUDGE[rs]} {code} {open_tm} ⑨ {self.vrv_at} 已反轉 → 今天不再做空、不發"); return n
        elif rs == "六6" and len(getattr(self, "entn", set())) > getattr(self, "j66sys", J66SYS):   # 2026-11-29 #45 現行判別式今天已進 > JRS_SYSMAX 筆 → 六6 不做(模擬器 alloc / 手機同一套)
            self.emitted.add(ek); log(f"判六(強勢){code} {open_tm} 現行判別式今天已進 {len(self.entn)} 筆(> {getattr(self, 'j66sys', J66SYS)})→ 不發"); return n
        elif rs == "六6" and getattr(self, "j66max", 0) > 0 and code not in getattr(self, "j66", set()) and len(getattr(self, "j66", set())) >= self.j66max:   # 2026-11-29 #45 六6 一天最多 JRSMAX 檔
            self.emitted.add(ek); log(f"判六(強勢){code} {open_tm} 今天六6 已 {len(getattr(self, 'j66', set()))} 檔(到上限)→ 不發"); return n
        elif rs == "六5" and getattr(self, "j65max", 0) > 0 and code not in self.j65 and len(self.j65) >= self.j65max:   # 2026-11-28 #36 六5 一天最多 JPVMAX 檔、先到先做
            self.emitted.add(ek); log(f"判六(強回){code} {open_tm} 今天六5 已 {len(self.j65)} 檔(到上限)→ 不發"); return n
        elif rs == "七2" and getattr(self, "j72max", 0) > 0 and code not in self.__dict__.setdefault("j72", set()) and len(self.j72) >= self.j72max:   # 2026-11-30 14:12 七2 一天最多 J11MAX 檔、先到先做(超額不佔)
            self.emitted.add(ek); log(f"判七(極端){code} {open_tm} 今天七2 已 {len(self.j72)} 檔(到上限)→ 不發"); return n
        elif rs == "十2" and getattr(self, "j102max", 0) > 0 and code not in self.__dict__.setdefault("j102", set()) and len(self.j102) >= self.j102max:   # 2026-12-05 十2 一天最多 J102MAX(3)檔、先到先做(超額不佔)
            self.emitted.add(ek); log(f"判十(開高走低){code} {open_tm} 今天十2 已 {len(self.j102)} 檔(到上限)→ 不發"); return n
        elif rs == "六4" and getattr(self, "j64max", 0) > 0 and code not in self.j64 and len(self.j64) >= self.j64max:   # 2026-11-27 六4 一天最多 J64MAX 檔、先到先做
            self.emitted.add(ek); log(f"判六(恐慌翻紅){code} {open_tm} 今天六4 已 {len(self.j64)} 檔(到上限)→ 不發"); return n
        elif rs == "八" and code not in self.j8 and len(self.j8) >= getattr(self, "j8max", J8MAX):   # 2026-11-14 判八一天最多 J8MAX 檔
            self.emitted.add(ek); log(f"判八 {code} {open_tm} 今天判八已 {len(self.j8)} 檔(到上限)→ 不發"); return n
        elif rs == "一2" and code not in self.j12 and len(self.j12) >= getattr(self, "j12max", J12MAX):   # 2026-11-21 判一急彈空一天最多 J12MAX 檔
            self.emitted.add(ek); log(f"判一(急彈空){code} {open_tm} 今天判一急彈空已 {len(self.j12)} 檔(到上限)→ 不發"); return n
        elif rs == "六3" and code not in self.j63 and len(self.j63) >= getattr(self, "j63max", J63MAX):   # 2026-11-12 23:40 判六做空一天最多 J63MAX 檔
            self.emitted.add(ek); log(f"判六(做空){code} {open_tm} 今天判六做空已 {len(self.j63)} 檔(到上限)→ 不發"); return n
        elif any(c == code and r != rs for (r, c) in self.pos):   # 2026-11-17 00:17 使用者「同一檔同方向 只能做一筆」→「改」:同一檔已經有別的判別式的部位開著 → 不發(元大下單本來就一檔一筆;11/16 神達 判五 + 判六、大成鋼 判七 + 判五 虛擬帳重複記)
            _o = next(r for (r, c) in self.pos if c == code and r != rs); self.emitted.add(ek); log(f"{JUDGE[rs]} {code} {open_tm} 這檔{JUDGE.get(_o, _o)}的部位還開著(同一檔只做一筆)→ 不發"); return n
        elif rs in ("六", "六3") and (("六3" if rs == "六" else "六"), code) in self.pos:   # 2026-11-12 23:40 判六做多 / 做空同一檔同時只留一筆
            self.emitted.add(ek); log(f"判六 {code} {open_tm} 這檔判六另一個方向的部位還開著 → 不發"); return n
        elif _f(self.envs.get(rs, {}).get("PXMIN"), 0) > 0 and float(d.get("px") or 0) < _f(self.envs.get(rs, {}).get("PXMIN"), 0) - 1e-9:   # 2026-11-17 10:45 模擬器 PXMIN 在 close_trade 才擋(引擎看進場那行就發)→ 引擎自己擋(判四 70、判五 15;11/17 國喬 11.60 判五漏擋)
            self.emitted.add(ek); log(f"{JUDGE[rs]} {code} {open_tm} 進場價 {float(d.get('px') or 0):.2f} 低於 {self.envs[rs]['PXMIN']} 元 → 不發"); return n
        elif getattr(self, "pre_mode", False) and rs in getattr(self, "br_rs", ()) and not getattr(self, "pre_br_ok", True):   # 2026-11-21(檢查 E1)
            why = "預判確認:這分鐘雲端寬度還沒到,等整輪"
        elif getattr(self, "pre_mode", False) and self.pre_wait(rs, code, open_tm, d["side"]):   # 2026-11-18 16:43 使用者「定穎 改緩衝那個」:預判收盤確認時台指期這根還沒收、或台指期條件離門檻太近 → 先不發(不記 emitted),等整輪用收完的 K 再判
            why = self.pre_wait(rs, code, open_tm, d["side"])
        elif not _f(self.prev.get(code), 0) > 0:   # 2026-11-26 缺資料改擋:沒有昨收 → ±5% 進場範圍 / 通知停損收 ±6.5% / 中繼 ② 都沒辦法確認 → 不發(原本照發、停損不收)
            why = "缺資料:昨收"
        elif not self._tx_ok_rec(rs, code, open_tm, d["side"]):   # 2026-11-13 22:30 ⑧ 台指期同步進場(23:32 改只看方向):台指期 60 分鐘往不利方向 → 這筆不做(記 emitted,不再發)
            if not self._tx_miss: self.emitted.add(ek); return n
            why = self._tx_miss   # 2026-11-26 缺資料改擋:⑧ 要的台指期 / 加權 / 前一天收盤缺 → 不發,但不記 emitted(10 分鐘內資料回來照判)
        else: why = None
        if why:
            log(f"{JUDGE[rs]} {code} {open_tm} 進場先不發:{why}")   # 不記 emitted:10 分鐘內恢復就照發
            if str(why).startswith("缺資料"): self.note_miss(rs, code, open_tm, why)
            return n
        if open_tm < hm_add(upto, -2):   # 2026-12-07 🔓→🔒 使用者「進場前 有沒有再次確認 是否完全符合進場條件」→「解鎖 改」:回頭判到的進場(訊號那根比現在早 > 2 分)送出前用現在的資料再檢查
            _ok, _m = self.entry_recheck(rs, code, d, upto)
            _nt = self.__dict__.setdefault("_ent_nt", {})
            if _nt.get(ek) != (_ok, _m):
                _nt[ek] = (_ok, _m)
                try:
                    import recheck as _rcm; _rcm.note(Path(os.environ.get("ENGINE_DIR") or (HERE / "engine_data")), self.day, {"src": "引擎", "kind": "進場", "rs": JUDGE[rs], "code": code, "t": open_tm, "side": d["side"], "px": d.get("px"), "now": hm_add(upto, -1), "ok": _ok, "msg": _m})
                except Exception: pass
            if not _ok:
                if _m.startswith("⑨"): self.emitted.add(ek); self.note_miss(rs, code, open_tm, _m)   # ⑨ 鎖空單:今天都不會再成立 → 記 emitted
                elif _m.startswith("缺資料"): self.note_miss(rs, code, open_tm, _m)
                log(f"{JUDGE[rs]} {code} {open_tm} 是回頭判到的進場,現在 {hm_add(upto, -1)} 再檢查不成立({_m})→ 先不發")   # 不記 emitted:10 分鐘內恢復就照發
                return n
            log(f"{JUDGE[rs]} {code} {open_tm} 回頭判到的進場,現在 {hm_add(upto, -1)} 再檢查成立({_m})")
        if self.push_entry(rs, code, open_tm, d, upto): self.emitted.add(ek); self.save()   # 2026-11-22 使用者「全部做」(E9):推完馬上存(原本整輪結束才存,中間當機 + 雲端連不上 → 重開後重發)
        return n

    def note_miss(self, rs, code, tm, why):
        """2026-11-26 缺資料改擋:因為缺資料沒發的進場 → engine_data/blocked_<日期>.jsonl(和被擋的訊號同一個檔,miss = 「缺資料:X」),同一筆同一原因只記一次"""
        try:
            seen = self.__dict__.setdefault("_miss_seen", set()); key = (rs, code, tm, str(why).split("(")[0])   # 同一種缺資料(括號裡的細節每分鐘會變)只記一次
            if key in seen: return
            seen.add(key)
            with open(DATA / f"blocked_{self.day}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": tm, "rs": JUDGE.get(rs, rs), "rsk": rs, "code": code, "name": self.names.get(code, ""), "line": f"{tm} {why}", "miss": why}, ensure_ascii=False) + "\n")
        except Exception as e: log("缺資料紀錄寫不進去", repr(e))

    def _miss(self, rs, code, tm, why):
        """2026-11-26 缺資料改擋:⑧ 要的資料缺 → 記原因(apply_one 照「先不發」處理、不記 emitted)、回 False"""
        self._tx_miss = why; log(f"{JUDGE.get(rs, rs)} {code} {tm} {why} → 不發"); return False

    TX_LAG = 3   # 2026-11-26 缺資料改擋:台指期 / 加權最後一根離訊號那根超過幾分鐘 = 缺資料
    IX_LAG = 2   # 2026-11-27 判別式聊天 10b9ac63:⑧ 改用加權指數時,加權最新一根離訊號那根 ≤ 2 分鐘(模擬器 _ix_fresh age=2 / 手機 ixFresh)

    def tx_fresh(self, m, tm, lag=None):
        """2026-11-26 缺資料改擋:{HH:MM: 值} 到 tm 為止有資料、最後一根離 tm 不超過 TX_LAG 分鐘(加權指數用 IX_LAG,同模擬器 _ix_fresh / 手機 ixFresh)"""
        try:
            ks = [k for k in (m or {}) if k <= tm and m[k] is not None]
            if not ks: return False
            mi = lambda x: int(x[:2]) * 60 + int(x[3:5]); return mi(tm) - mi(max(ks)) <= int(lag if lag is not None else _f(CFG.get("ENGINE_TX_LAG"), self.TX_LAG))
        except Exception: return False

    def tx_src(self, tm, allow_ix=True):
        """2026-11-26 缺資料改擋:⑧ 急殺 / 急彈 / 離今高要用的那份:台指期(到 tm 有、沒斷)→ 沒有改用加權(allow_ix)→ 都沒有回 None(呼叫端不發)"""
        t = self.txf_map()
        if self.tx_fresh(t, tm): return t
        if allow_ix:
            i = self.ix_map()
            if self.tx_fresh(i, tm, self.IX_LAG): return i   # 2026-11-27 加權 ≤ 2 分鐘(同模擬器 _ix_fresh)
        return None

    def tx_flags(self, hm):
        """2026-11-26 使用者「都修正」(情境回放 2):09:00~13:25 台指期 / 加權到 hm 沒有或斷了(> TX_LAG 分)→ 心跳旗標「⚠台指期缺」/「⚠加權缺」"""
        if not ("09:00" <= hm <= "13:25"): return []
        out = []
        try:
            if not self.tx_fresh(self.txf_map(), hm): out.append("⚠台指期缺")
            if hm >= "09:03" and not self.tx_fresh(self.ix_map(), hm): out.append("⚠加權缺")   # 加權 09:00 才有第一根,開盤前 3 分鐘不算缺
        except Exception as e: log("台指期 / 加權新鮮度檢查失敗", repr(e))
        return out

    def txrel_ok(self, rs, code, tm, side, th):
        """🔒 ⑧ 台指期 vs 加權強弱:私人庫 rs_env.txrel 資料不全會「先不看」放行 → 2026-11-26 缺資料改擋:引擎先檢查資料齊全(前一天收盤兩個、今天台指期 / 加權到 tm 沒斷),缺就不發"""
        _rf = getattr(self, "txrel_fn", None)
        if not _rf: log(f"{JUDGE[rs]} {code} {tm} ⑧ 強弱判斷程式沒載入 → 不發"); return False
        try:
            _tp, _ip = self.txrel_prev(); txf = self.txf_map(); ix = self.ix_map()
            lack = [n_ for n_, v_ in (("前一天台指期收盤", _tp), ("前一天加權收盤", _ip)) if not v_] + [n_ for n_, m_ in (("台指期", txf), ("加權", ix)) if not self.tx_fresh(m_, tm)]
            if lack: return self._miss(rs, code, tm, f"缺資料:⑧ 強弱({'、'.join(lack)})")
            ok, why = _rf(side, tm, txf, ix, _tp, _ip, th)
        except Exception as ex: log("⑧ 強弱檢查失敗 → 不發", ex); return False
        if not ok: log(f"{JUDGE[rs]} {code} {tm} {why} → 不發")
        return ok

    PRE_BUF = 0.15   # 預判緩衝(百分點)

    def pre_wait(self, rs, code, tm, side):
        """2026-11-18 16:43 預判緩衝(使用者「定穎 改緩衝那個」;11/18 定穎判九 09:41 預判時台指期離今高 < 2%,那根收完 2.23% → 重算不見):
           預判收盤確認時 ① 台指期檔還沒有 tm 這根 → 等;② 台指期條件(離今高 / 離今高不做多 / 急彈 / 強弱)門檻收緊 PRE_BUF 會擋 → 等。回 說明(要等)或 None"""
        try:
            self._txf_c = None; txf = self.txf_map()
            if not txf: return None
            if tm not in txf: return f"預判:台指期 {tm} 這根還沒收,等整輪確認"
            e = self.envs.get(rs, {}); B = self.PRE_BUF; chk = []
            if side < 0 and e.get("TXOFFHI") and getattr(self, "txoffhi_fn", None): chk.append(("離今高", self.txoffhi_fn, float(e["TXOFFHI"])))
            if side > 0 and e.get("TXLONGHI") and getattr(self, "txlonghi_fn", None): chk.append(("離今高(做多)", self.txlonghi_fn, float(e["TXLONGHI"])))
            if side < 0 and e.get("TXBOUNCE") and getattr(self, "txbounce_fn", None): chk.append(("急彈", self.txbounce_fn, float(e["TXBOUNCE"])))
            if side > 0 and e.get("TXDROP") and getattr(self, "txdrop_fn", None): chk.append(("急殺", self.txdrop_fn, float(e["TXDROP"])))
            for nm, fn, th in chk:
                if th - B > 0 and not fn(side, tm, txf, th - B)[0]: return f"預判:台指期{nm}離門檻 {th:g}% 不到 {B:g}%,等整輪確認"
            _th = float(e.get("TXREL") or 0)
            if side < 0 and float(e.get("TXRELS") or 0) > 0: _th = float(e["TXRELS"])
            if _th > B and getattr(self, "txrel_fn", None):
                _tp, _ip = self.txrel_prev()
                if not self.txrel_fn(side, tm, txf, self.ix_map(), _tp, _ip, _th - B)[0]: return f"預判:台指期強弱離門檻 {_th:g}% 不到 {B:g}%,等整輪確認"
        except Exception as ex: log("預判緩衝檢查失敗(照舊)", ex)
        return None

    def txf_map(self):
        """⑧ 中繼(yuanta_bridge.py)每分鐘寫的台指期近月 1 分 K:HERE/kline_futures/TXF/<日期>.csv → {HH:MM: 收盤};20 秒快取"""
        c = self.__dict__.get("_txf_c")
        if c and time.time() - c[0] < 20 and c[1] == self.day: return c[2]
        m = {}
        try:
            with open(HERE / "kline_futures" / "TXF" / f"{self.day}.csv", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r.get("date") == self.day and "08:45" <= r["time"] <= "13:45": m[r["time"]] = float(r["close"])
        except Exception: pass
        self._txf_c = (time.time(), self.day, m); return m

    def txfl_map(self):
        """⑧ 空單離今低 / 判二做多離今低用:同一份台指期 1 分 K 的最低價 {HH:MM: low}(模擬器 _txfl 同一份;2026-11-24 使用者「改」用 low);20 秒快取"""
        c = self.__dict__.get("_txfl_c")
        if c and time.time() - c[0] < 20 and c[1] == self.day: return c[2]
        m = {}
        try:
            with open(HERE / "kline_futures" / "TXF" / f"{self.day}.csv", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r.get("date") == self.day and "08:45" <= r["time"] <= "13:45" and r.get("low"): m[r["time"]] = float(r["low"])
        except Exception: pass
        self._txfl_c = (time.time(), self.day, m); return m

    def ix_map(self):
        """⑧ 備援 3:Worker ?ixbars=今天(每分鐘加權指數收盤,09:00 起);20 秒快取"""
        c = self.__dict__.get("_ix_c")
        if c and time.time() - c[0] < 20 and c[1] == self.day: return c[2]
        m = {}
        try: m = {k: float(v) for k, v in ((http(worker_url(f"ixbars={self.day}"), timeout=6) or {}).get("m") or {}).items()}
        except Exception: m = (c[2] if c and c[1] == self.day else {})
        lv = self.ix_live()   # 2026-11-18 21:05 使用者「直接改」:電腦自己問證交所的加權(即時)蓋過 Worker 那份(11/18 Worker 加權落後約 5 分鐘)
        if lv.get("m"): m = dict(m); m.update(lv["m"])
        self._ix_c = (time.time(), self.day, m); return m

    def ix_live(self, day=None):
        """中繼 ix_poll 寫的 HERE/engine_data/ix_live/<日期>.json:{"y": 昨收, "m": {HH:MM: 加權}};沒有回 {}"""
        try: return json.loads((HERE / "engine_data" / "ix_live" / f"{day or self.day}.json").read_text(encoding="utf-8")) or {}
        except Exception: return {}

    def rc_flags(self):
        """2026-12-07 平倉再檢查:中繼要的參數(各判別式 env)寫進 iron_flags.json 的 rc(rs 代號 一 / 一2 / 七2… → {VRV, VRVVOL, TXBOUNCEW, TXDROPW, EXNH, EXNL, EXNHVOL, BRX, MTSL, MT6VOL, EXFP})"""
        ks = ("VRV", "VRVVOL", "TXBOUNCEW", "TXDROPW", "EXNH", "EXNL", "EXNHVOL", "BRX", "MTSL", "MT6VOL", "EXFP")
        return {"rc": {rs_: {k: str(v[k]) for k in ks if v.get(k) not in (None, "")} for rs_, v in (self.envs or {}).items()}}

    def late_recheck(self, rs, code, p, why, xpx, upto):
        """2026-12-07 🔓→🔒 使用者「所有的平倉 … 觸發到執行 都要再檢查條件是否全部成立」→「補齊這些指標的即時數值」:回頭判到的平倉,
           用現在剛收完那根的即時數值重算(recheck.py,和模擬器同一套參數 = 這個判別式的 rs_env env)。回 (照平?, 說明)
           · 13:20 / 超過 N% / 硬停 / 13:20 續抱到期:時間或硬門檻,照平
           · ⑨ 反轉平 / ⑧ 急彈 · 急殺平 / 創高平 / 創低平 / ④ 總平 / ⑥ 移平 / 浮平 / 停利 / 停損:完整重算
           · 其他(判別式自己的出場:OBV / 量縮轉折 / 反向 / 沒走 / 保本 / 破Kb / 大盤起跌 / 出):這些是判別式內部指標,只有模擬器算得出來 →
             看現價有沒有比當時出場價對部位更有利(更有利 = 那波已回頭 → 先不平)"""
        import recheck as rc
        w = str(why or ""); sd = p["side"]; px = self.px.get(code); e = (self.envs or {}).get(rs) or {}
        tm = hm_add(upto, -1); k0 = str(p.get("t") or "")[:5]; ent = float(p["px"])
        txdir = HERE / "kline_futures" / "TXF"
        if w.endswith("強制平倉") or "13:20" in w: return True, "時間"
        if "反轉平" in w: return self.vrv_recheck(rs, p, upto)
        if not px: return False, "沒有現價"
        if w.startswith("硬停"):   # 2026-12-07 13:26 使用者「硬停 也要再平倉前再次驗證」:現價還在硬停價外才平
            try: hp = float((str(e.get("SLVOL") or "").split(":") + ["", "", "4"])[2] or 4)
            except Exception: hp = 4.0
            h = ent * (1 - sd * hp / 100)
            if p.get("sl"): h = min(h, float(p["sl"])) if sd > 0 else max(h, float(p["sl"]))
            y = _f(self.__dict__.get("prev", {}).get(code), 0)
            if y > 0: h = max(h, y * (1 - 0.065)) if sd > 0 else min(h, y * 1.065)   # 收到昨收 ±6.5%(和中繼條件單同一價)
            return (px - h) * sd <= 0, f"現價 {px:g} / 硬停 {h:.2f}"
        if w.startswith("超過"):
            mv_ = re.search(r"([\d.]+)\s*%", w); y = _f(self.__dict__.get("prev", {}).get(code), 0)
            if not mv_ or not y > 0: return True, "沒有昨收 / 門檻,照平"
            ln = y * (1 - sd * float(mv_.group(1)) / 100)
            return (px - ln) * sd <= 0, f"現價 {px:g} / 昨收 {y:g} ±{float(mv_.group(1)):g}% = {ln:.2f}"
        def _vol(key):
            v = str(e.get(key) or "")
            if not v: return True
            r_, w_ = (v.split(":") + ["15"])[:2]; return rc.vol_ok(str(txdir), self.day, tm, float(r_), int(w_))
        if "急彈贏單" in w or "急殺贏單" in w:
            if (px - ent) * sd <= 0: return False, f"現價 {px:g} 已不是贏單"
            th = e.get("TXBOUNCEW" if sd < 0 else "TXDROPW")
            if not th: return True, "沒設門檻,照平"
            return rc.tx_burst(rc.rd_map(txdir / f"{self.day}.csv", self.day, "08:45", "13:45"), tm, sd, th)
        if w.startswith(("創高平", "創低平")):
            up = w.startswith("創高平"); pct = e.get("EXNH" if up else "EXNL")
            if pct in (None, ""): return True, "沒設門檻,照平"
            ok_, m_ = rc.nh_now(rc.rd_map(HERE / "engine_data" / "ix" / f"{self.day}.csv", self.day), k0, tm, pct, up)
            if ok_ and not _vol("EXNHVOL"): return False, m_ + ",量不夠"
            return ok_, m_
        if w.startswith("停利"):
            return (bool(p.get("tp")) and (px - p["tp"]) * sd >= 0), f"現價 {px:g} / 停利 {p.get('tp')}"
        if "總停損" in w:
            try: L, E_ = (float(x) for x in str(e.get("BRX") or "1.5:0.15").split(":"))
            except Exception: L, E_ = 1.5, 0.15
            try: d = (json.loads((DATA / "breadth.json").read_text(encoding="utf-8")) or {}).get(self.day) or {}
            except Exception: d = {}
            at = lambda x: (lambda ks: float(d[max(ks)]) if ks else None)([k for k in d if k <= x and d[k] is not None])
            return rc.brx_now(sd, ent, px, at(k0), at(tm), L, E_)
        if "移動停損利" in w:
            th = float(e.get("MTSL") or 3)
            bars = rc.rd_bars(DATA / "kline_yuanta" / code / f"{iso_week(self.day)}.csv", self.day)
            best = rc.best_since([b for b in bars if b[0] <= tm], hm_add(k0, 1), sd)
            ok_, m_ = rc.mt_now(sd, ent, best, px, th)
            if ok_ and not _vol("MT6VOL"): return False, m_ + ",台指期量不夠"
            return ok_, m_
        if w.startswith("浮平"):
            try: A, G = (float(x) for x in str(e.get("EXFP") or "").split(":")[:2])
            except Exception: return True, "沒設浮平,照平"
            bars = rc.rd_bars(DATA / "kline_yuanta" / code / f"{iso_week(self.day)}.csv", self.day)
            return rc.fp_now(sd, ent, rc.best_since([b for b in bars if b[0] <= tm], hm_add(k0, 1), sd), px, A, G)
        if "停損" in w:
            return (bool(p.get("sl")) and (px - p["sl"]) * sd <= 0), f"現價 {px:g} / 停損 {p.get('sl')}"
        better = (px - xpx) * sd > 0
        return (not better), f"判別式自己的出場(只有模擬器算得出),看現價:{px:g} {'比' if better else '沒比'}當時出場價 {xpx:g} 有利"

    ENT_DEV = 0.5   # 回頭判到的進場:現價離訊號價超過 % 就不追(和中繼 TRADE_MAX_DEV_PCT 同值)

    def entry_recheck(self, rs, code, d, upto):
        """2026-12-07 🔓→🔒 使用者「進場前 有沒有再次確認 是否完全符合進場條件」→「解鎖 改」:回頭判到的進場,用現在(剛收完那根)的資料再檢查。回 (照發?, 說明)
           · ⑨ 鎖空單:⑨ 反轉在現在之前觸發過 → 空單不發(原本只看訊號那根之後觸發的)
           · 價格:現價離訊號價 ≤ 0.5%
           · ⑧ 台指期 / 加權(同步方向、急彈、急殺、離今低、強弱):整套 tx_ok 用現在這分鐘重算(和訊號那根同一份程式、同一份參數)
           · 判別式自己的條件(Ka~Kb、OBV…)只有模擬器算得出來 → 用價格那關代替"""
        now = hm_add(upto, -1); sd = d["side"]
        if sd < 0 and getattr(self, "vrv_at", None) and self.vrv_at <= now and getattr(self, "vrv_noshort", False): return False, f"⑨ {self.vrv_at} 已反轉,今天不再做空"
        px = self.px.get(code); p0 = float(d.get("px") or 0)
        if not px or not p0: return False, "缺資料:現價"
        dev = abs(float(px) / p0 - 1) * 100
        if dev > self.ENT_DEV + 1e-9: return False, f"現價 {float(px):g} 離訊號價 {p0:g} 已 {dev:.2f}%(> {self.ENT_DEV:g}%)"
        _BLK_WHY.last = ""; self._tx_miss = ""
        try: ok = self.tx_ok(rs, code, now, sd)
        except Exception as e: return False, f"⑧ 再檢查出錯 {e!r}"
        if not ok:
            if self._tx_miss: m = str(self._tx_miss); self._tx_miss = ""; return False, m
            w = (getattr(_BLK_WHY, "last", "") or "").split(f" {code} {now} ", 1)[-1].rsplit("→ 不發", 1)[0].strip()
            return False, (w or "⑧ 台指期條件") + "(現在不成立)"
        return True, f"現價 {float(px):g} 離訊號價 {dev:.2f}%、⑧ 現在仍成立"

    def vrv_recheck(self, rs, p, upto):
        """⑨ 執行前再檢查:只看現在剛收完那根(recheck.vrv_now)+ 量能(VRVVOL)。缺資料 → 不成立"""
        try:
            import recheck as rc
            e = (self.envs or {}).get(rs) or {}
            fr, md = (float(x) for x in str(e.get("VRV") or "0.6:0.5").split(":"))
            tm = hm_add(upto, -1); k0 = str(p.get("t") or "")[:5]
            tx = rc.rd_map(HERE / "kline_futures" / "TXF" / f"{self.day}.csv", self.day); ix = rc.rd_map(HERE / "engine_data" / "ix" / f"{self.day}.csv", self.day)
            if not tx or not ix: return False, "加權或台指期資料缺"
            a_, am = rc.vrv_now(ix, k0, tm, fr, md); b_, bm = rc.vrv_now(tx, k0, tm, fr, md)
            if not (a_ and b_): return False, f"加權{am or '不成立'} / 台指期{bm or '不成立'}"
            vv = str(e.get("VRVVOL") or "")
            if vv:
                r_, w_ = (vv.split(":") + ["15"])[:2]
                if not rc.vol_ok(str(HERE / "kline_futures" / "TXF"), self.day, tm, float(r_), int(w_)): return False, f"台指期近 {w_} 分量不到 {r_} 倍"
            return True, f"加權{am} / 台指期{bm}"
        except Exception as ex:
            return False, f"再檢查出錯 {ex!r}"[:120]

    def vrv_vol_prep(self):
        """2026-11-27 ⑨ 量能(使用者「解鎖改」;rs_env.vrv_vol_ok 讀 TXFDIR 裡今天之前最後 10 個交易日的量):
        本機 kline_futures/TXF/<日期>.csv 是中繼開始寫之後才有,往前 25 天(平日)找,不到 10 天就從 Worker ?fbars=<日期> 補寫一份(同格式);一天做一次,補不到就用現有天數"""
        if getattr(self, "_vvp_d", None) == self.day: return
        self._vvp_d = self.day
        f = HERE / "kline_futures" / "TXF"; f.mkdir(parents=True, exist_ok=True)
        d0 = dt.date.fromisoformat(self.day); have = 0; got = []
        for i in range(1, 26):
            if have >= 10: break
            d = d0 - dt.timedelta(days=i)
            if d.weekday() >= 5: continue
            ds = d.isoformat(); fn = f / f"{ds}.csv"
            if fn.exists() and fn.stat().st_size > 2000: have += 1; continue
            try: bars = (http(worker_url(f"fbars={ds}"), timeout=8) or {}).get("bars") or []
            except Exception: bars = []
            bars = [b for b in bars if len(b) >= 6 and b[5] is not None and "08:45" <= str(b[0]) <= "13:45"]
            if len(bars) < 100: continue   # 休市 / 雲端沒有
            try:
                tmp = f / f"{ds}.csv.tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    fh.write("date,time,open,high,low,close,volume\n")
                    for b in bars: fh.write(f"{ds},{b[0]}," + ",".join(f"{float(v):g}" for v in b[1:6]) + "\n")
                os.replace(tmp, fn); have += 1; got.append(ds)
            except Exception as e: log("!! ⑨ 量能:補寫台指期", ds, "失敗", e)
        log(f"⑨ 量能:前面交易日台指期量 {have} 天" + (f"(從雲端補 {','.join(x[5:] for x in got)})" if got else "") + ("" if have >= 10 else ";不到 10 天 → 用現有天數(0 天照舊出)"))

    def txrel_prev(self):
        """⑧ 強弱用的前一個交易日收盤:(台指期 13:45 前最後一根, 加權 13:30 前最後一根);台指期先看本機 kline_futures/TXF/<日期>.csv,沒有再問 Worker ?fbars;加權問 Worker ?ixbars;往前找 7 天;一天算一次(拿不到的 5 分鐘後再試)"""
        c = self.__dict__.get("_txrel_p")
        if c and c[0] == self.day and ((c[1] and c[2] and (len(c) < 5 or c[4])) or time.time() - c[3] < 300): return c[1], c[2]   # 加權昨收還不是證交所那份 → 5 分鐘後再試
        tp = ip = None; d0 = dt.date.fromisoformat(self.day)
        # 2026-12-01 11:00 使用者「解鎖 改」:⑧ 強弱的台指期昨收改用前一交易日 ≤ TXRELPT(13:30)最後一根(私人庫 rs_env IRON_TXREL_PT → env TXRELPT;沒有 = 照舊 13:45)
        #   原因:11/30 13:30→13:44 期貨又拉 +0.48% → 12/01 強弱整天偏弱、六6 被擋 89 次;加權昨收本來就是 13:30
        pt = next((str(e_.get("TXRELPT")) for e_ in (self.envs or {}).values() if e_.get("TXRELPT")), "13:45")
        if not re.match(r"^\d\d:\d\d$", pt): pt = "13:45"
        try: ip = float(self.ix_live().get("y") or 0) or None   # 2026-11-18 21:05 證交所給的加權昨收(官方收盤,和模擬器 kline_index 13:30 那根同一個;Worker ixbars 有時只到 13:29)
        except Exception: ip = None
        for i in range(1, 8):
            d = (d0 - dt.timedelta(days=i)).isoformat()
            if tp is None:
                m = {}
                try:
                    with open(HERE / "kline_futures" / "TXF" / f"{d}.csv", encoding="utf-8") as fh:
                        for r in csv.DictReader(fh):
                            if r.get("date") == d and "08:45" <= r["time"] <= pt: m[r["time"]] = float(r["close"])
                except Exception: pass
                if not m:
                    try:
                        for b in ((http(worker_url(f"fbars={d}"), timeout=6) or {}).get("bars") or []):
                            if "08:45" <= str(b[0]) <= pt: m[str(b[0])] = float(b[4])
                    except Exception: pass
                if m: tp = m[max(m)]
            if ip is None:
                try:
                    m = {k: float(v) for k, v in ((http(worker_url(f"ixbars={d}"), timeout=6) or {}).get("m") or {}).items() if "09:00" <= k <= "13:30"}
                    if m: ip = m[max(m)]
                except Exception: pass
            if tp is not None and ip is not None: break
        self._txrel_p = (self.day, tp, ip, time.time(), bool(self.ix_live().get("y")))
        if not (tp and ip): log(f"!! ⑧ 強弱:前一天收盤拿不到(台指期 {tp} / 加權 {ip})→ 強弱先不看")
        return tp, ip

    def stock_closes(self, code):
        """⑧ 這檔今天 09:00~13:30 的 1 分 K 收盤(模擬器同一份 kline_yuanta/<代號>/<週>.csv)"""
        try:
            d = dt.date.fromisoformat(self.day); y, w, _ = d.isocalendar(); rows = {}
            for sub in ("kline_yuanta", "kline"):
                f = DATA / sub / code / f"{y}-W{w:02d}.csv"
                if not f.exists(): continue
                with open(f, encoding="utf-8") as fh:
                    for r in csv.DictReader(fh):
                        if r.get("date") == self.day and "09:00" <= r["time"] <= "13:30": rows.setdefault(r["time"], float(r["close"]))
                if rows: break
            return sorted(rows.items())
        except Exception: return []

    def _tx_ok_rec(self, rs, code, tm, side):
        """2026-11-28 使用者「11/26、27 被台指期方向擋住的通知 列出來」→ 雲端只記到 2 / 113 筆:引擎發進場前的 ⑧ 擋單原本只寫本機 log。
           「兩個都做」:擋下(不是缺資料)→ 原因寫進 blocked_<日期>.jsonl(中繼備份上雲端 → engine_log / 判別式聊天看得到);判斷本身不變"""
        _BLK_WHY.last = ""; self._tx_miss = ""
        ok = self.tx_ok(rs, code, tm, side)
        if not ok and not self._tx_miss:
            try: self.note_tx_block(rs, code, tm, side, getattr(_BLK_WHY, "last", "") or "")
            except Exception as e: log("⑧ 擋單紀錄寫不進去", repr(e))
        return ok

    def note_tx_block(self, rs, code, tm, side, msg):
        why = msg.split(f" {code} {tm} ", 1)[-1].rsplit("→ 不發", 1)[0].strip() if msg else "⑧ 台指期條件不合"
        if "⑧" not in why and "台指期" not in why and "加權" not in why: why = "⑧ " + why
        seen = self.__dict__.setdefault("_txb_seen", set()); key = (rs, code, tm)
        if key in seen: return
        seen.add(key)
        with open(DATA / f"blocked_{self.day}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": tm, "rs": JUDGE.get(rs, rs), "rsk": rs, "code": code, "name": self.names.get(code, ""),
                                "line": f"{tm} {'做多' if side > 0 else '做空'} {why} → 這筆不做", "tx8": 1}, ensure_ascii=False) + "\n")

    def tx_ok(self, rs, code, tm, side):
        if str((self.envs.get(rs) or {}).get("M8", "1")) == "0": return True   # 2026-12-01 02:47 使用者「這判別式不套鐵律8」「解鎖 改」:六7(rs_env J67 M8=0)進場不看 ⑧(模擬器 sim_day mom 同一套);出場的急殺贏單照套
        """2026-11-25 假盤全鏈回放抓到:🔒 ⑧ 空單離今低(TXFROMLO)/ 判二做多離今低(TXLONGLO)引擎原本沒檢查 → 模擬器回測擋掉(close_trade 才印「這筆不做」)、
           盤中引擎照發進場(11/23 多發 7 筆、11/18 1 筆)。進場前補檢查,判斷用私人庫 rs_env.txfromlo / txlonglo(模擬器同一份);沒載入 / 出錯 → 不發"""
        if not self._tx_ok0(rs, code, tm, side): return False
        e = self.envs.get(rs, {})
        _th = float(e.get("TXRELS") or 0) if side < 0 and float(e.get("TXRELS") or 0) > 0 else float(e.get("TXREL") or 0)
        if not e.get("TXSYNC") and _th > 0:   # 2026-11-25 18:33 七3 ⑧ 方向(TXSYNC)不套、強弱照套(使用者「解鎖 改」;手機 txSyncOk 照跑 txRelOk):沒有 TXSYNC 的 _tx_ok0 不看強弱 → 這裡補
            if not self.txrel_ok(rs, code, tm, side, _th): return False   # 2026-11-26 缺資料改擋:資料不全原本放行 → 不發
        for key, fnm, on in (("TXFROMLO", "txfromlo", side < 0), ("TXLONGLO", "txlonglo", side > 0)):
            th = e.get(key)
            if not (on and th): continue
            fn = getattr(self, fnm + "_fn", None)
            if not fn: log(f"{JUDGE[rs]} {code} {tm} ⑧ {fnm} 沒載入(私人庫 rs_env)→ 不發"); return False
            try:
                txf = self.txf_map(); txf = txf if self.tx_fresh(txf, tm) else None; lo = self.txfl_map() if txf else None
                if not txf and not e.get("TXSYNC"): txf = self.ix_map(); txf = txf if self.tx_fresh(txf, tm) else None   # 模擬器:沒有 TXSYNC 的(判七這類)台指期沒有改用加權;有 TXSYNC 的只看台指期
                if not txf: return self._miss(rs, code, tm, f"缺資料:⑧ {'空單離今低' if key == 'TXFROMLO' else '做多離今低'}(台指期{'' if e.get('TXSYNC') else ' / 加權'}到 {tm} 沒有或斷了)")   # 2026-11-26 缺資料改擋:原本沒資料 → rs_env「不看」放行
                ok, why = fn(side, tm, txf, th, lo)
            except Exception as ex: log(f"⑧ {fnm} 檢查失敗 → 不發", ex); return False
            if not ok: log(f"{JUDGE[rs]} {code} {tm} {why} → 不發"); return False
        return True

    def _tx_ok0(self, rs, code, tm, side):
        """⑧ 台指期同步進場(2026-11-13 22:17 使用者「解鎖 改 全部套用」;23:32「只看台指期方向 解鎖改」):rs_env 有 TXSYNC 才看;判斷用私人庫 rs_env.txsync(和模擬器同一份)。
           這天完全沒有台指期 → 先不看(照舊進場)+ 推一次警告;其他算不出來 / 不合 → 不做"""
        c = self.envs.get(rs, {}).get("TXSYNC"); fn = getattr(self, "txsync_fn", None)
        if not c and side > 0 and self.envs.get(rs, {}).get("TXDROP") and not getattr(self, "txdrop_fn", None): log(f"{JUDGE[rs]} {code} {tm} ⑧ 急殺判斷程式沒載入 → 不發"); return False   # 2026-11-26 缺資料改擋:原本程式沒載入 = 放行
        if not c and side < 0 and self.envs.get(rs, {}).get("TXBOUNCE") and not getattr(self, "txbounce_fn", None): log(f"{JUDGE[rs]} {code} {tm} ⑧ 急彈判斷程式沒載入 → 不發"); return False
        if not c and side > 0 and self.envs.get(rs, {}).get("TXDROP") and getattr(self, "txdrop_fn", None):   # 2026-11-18 17:12 🔒 ⑧ 急殺不做多 判七也套
            try:   # 2026-11-21 18:56 使用者「漏洞 全修 解鎖改」:判七沒台指期改用加權指數,兩個都沒有 / 出錯 → 不發(原本放行)
                _m = self.tx_src(tm)   # 2026-11-26 缺資料改擋:台指期 / 加權到 tm 斷了也算沒有(原本有舊資料就照算,rs_env 找不到這段 = 放行)
                if not _m: return self._miss(rs, code, tm, "缺資料:⑧ 急殺(台指期 / 加權指數)")
                ok, why = self.txdrop_fn(side, tm, _m, self.envs[rs]["TXDROP"])
                if not ok: log(f"{JUDGE[rs]} {code} {tm} {why} → 不發")
                return ok
            except Exception as e: log("⑧ 急殺檢查失敗 → 不發", e); return False
        if not c and side < 0 and self.envs.get(rs, {}).get("TXBOUNCE") and getattr(self, "txbounce_fn", None):   # 2026-11-18 11:49 🔒 ⑧ 急彈不做空 判七也套用(使用者「解鎖 改」;判七沒有 TXSYNC,單獨檢查)
            try:   # 2026-11-21 18:56 同上
                _m = self.tx_src(tm)   # 2026-11-26 缺資料改擋(同上)
                if not _m: return self._miss(rs, code, tm, "缺資料:⑧ 急彈(台指期 / 加權指數)")
                ok, why = self.txbounce_fn(side, tm, _m, self.envs[rs]["TXBOUNCE"])
                if not ok: log(f"{JUDGE[rs]} {code} {tm} {why} → 不發")
                return ok
            except Exception as e: log("⑧ 急彈檢查失敗 → 不發", e); return False
        if c and not fn: log(f"{JUDGE[rs]} {code} {tm} ⑧ 判斷程式沒載入(私人庫 rs_env)→ 不發"); return False   # 2026-11-21 18:56 原本放行
        if not c: return True
        try:
            txf = self.txf_map(); frm = None
            _cov = getattr(self, "txcover_fn", None)
            if txf and _cov:
                try:
                    _n0 = int(float(c.split(":")[0]))
                    if not _cov(txf, tm, _n0):   # 2026-11-16 14:38 使用者「現在已經收盤 改」:台指期缺一段(電腦斷線 / 停電 / 中繼盤中重開)→ 改用加權指數
                        ix = self.ix_map()
                        if ix: txf = ix; frm = "09:00"; log(f"{JUDGE[rs]} {code} {tm} 台指期這 {_n0} 分鐘缺資料 → ⑧ 改用加權指數")
                except Exception as e: log("⑧ 台指期完整性檢查失敗(照舊用台指期)", e)
            if not txf:   # 2026-11-13 23:58 ⑧ 備援 3:元大 / 期交所台指期都沒有 → 用 Worker 記的加權指數(09:00 起)
                txf = self.ix_map(); frm = "09:00" if txf else None
            if txf and not self.tx_fresh(txf, tm, self.IX_LAG if frm else None):   # 2026-11-26 使用者「都修正」(情境回放 1):原本台指期缺一段改用加權時沒看加權新不新(11/23 10:20~10:40 兩個都斷,10:29 用 10:19 的舊加權判 ⑧ → 「不合」記 emitted,資料回來也不再判)
                _t0 = self.txf_map(); _i0 = self.ix_map()   # 用的那份不新鮮 → 換另一份(台指期中間缺一段但到 tm 新鮮 → 照舊用台指期;台指期斷了 → 加權),兩份都不新鮮 = 缺資料(不發、不記 emitted、記 blocked)
                if frm and self.tx_fresh(_t0, tm): txf = _t0; frm = None; log(f"{JUDGE[rs]} {code} {tm} ⑧ 加權到 {tm} 沒更新 → 照舊用台指期")
                elif not frm and self.tx_fresh(_i0, tm, self.IX_LAG): txf = _i0; frm = "09:00"; log(f"{JUDGE[rs]} {code} {tm} ⑧ 台指期到 {tm} 斷了 → 改用加權指數")
                else:
                    log(f"!! {JUDGE[rs]} {code} {tm} ⑧ 台指期 / 加權到 {tm} 都沒有或斷了 → 當缺資料")
                    return self._miss(rs, code, tm, f"缺資料:⑧ 台指期 / 加權指數(到 {tm} 都斷了)")
            if not txf:
                if not self.__dict__.get("_txf_warn") and now_tw().strftime("%H:%M") >= "09:05":
                    self._txf_warn = True; log("!! ⑧ 今天沒有台指期 1 分 K(中繼沒收到)、加權指數也沒有 → 全部判別式不進場")
                    try: http(worker_url("log=add"), {"d": self.day, "t": now_tw().strftime("%H:%M"), "title": "⚠ 沒有台指期 / 加權資料,暫停進場", "body": "中繼沒收到台指期逐筆、加權指數也沒有,鐵律 ⑧ 沒辦法檢查 → 全部判別式先不進場(資料回來自動恢復) · 元大中繼", "kind": "pc", "key": "txf|missing"}, key=True)
                    except Exception: pass
                return self._miss(rs, code, tm, "缺資料:⑧ 台指期 / 加權指數")   # 2026-11-26 缺資料改擋:記原因、不記 emitted   # 2026-11-21 18:56 使用者「漏洞 全修 解鎖改」:原本只有判八 / 九不進、其他照進
            _p = c.split(":"); n_ = int(float(_p[0])); r_ = float(_p[1]) if len(_p) > 1 and _p[1] else None   # 「60」= 只看台指期方向(2026-11-13 23:32 使用者「只看台指期方向 解鎖改」)
            mvs = float(self.envs.get(rs, {}).get("TXMVS") or 0) or None   # 2026-11-14 12:56 判二(使用者「解鎖 改 0.25%」):做空時台指期 60 分要跌 ≥ TXMVS%(rs_env J2 TXMVS=0.25)
            m15 = float(self.envs.get(rs, {}).get("TX15") or 0) or None   # 2026-11-14 18:35 判九(使用者「改」):做空時台指期最近 15 分要跌 ≥ TX15%(加權指數備援時也照樣檢查)
            kw = {"mvs": mvs}
            if m15: kw["mv15"] = m15
            ok, why = fn(side, tm, self.stock_closes(code), txf, n_, r_, frm, **kw) if frm else fn(side, tm, self.stock_closes(code), txf, n_, r_, **kw)
            if frm: why = why.replace("台指期", "加權指數(台指期沒資料)")
            if not ok: log(f"{JUDGE[rs]} {code} {tm} {why} → 不發")
            _th = float(self.envs.get(rs, {}).get("TXREL") or 0); _rf = getattr(self, "txrel_fn", None)
            if side < 0 and float(self.envs.get(rs, {}).get("TXRELS") or 0) > 0: _th = float(self.envs[rs]["TXRELS"])   # 2026-11-17 22:57 判六做空強弱 0.5%(使用者「解鎖 改」;env TXRELS)
            if ok and _th > 0:   # 🔒 ⑧ 台指期 vs 加權強弱(2026-11-17 18:58 使用者「解鎖 改」):台指期比加權強 > 0.7% 不做空、弱 > 0.7% 不做多
                ok = self.txrel_ok(rs, code, tm, side, _th)   # 2026-11-26 缺資料改擋:原本「資料不全 → 不看」/ 判斷程式沒載入 → 放行,改不發
            _dh = self.envs.get(rs, {}).get("TXDROP"); _df = getattr(self, "txdrop_fn", None)
            if ok and _dh and side > 0 and not _df: log(f"{JUDGE[rs]} {code} {tm} ⑧ 急殺判斷程式沒載入 → 不發"); ok = False   # 2026-11-26 缺資料改擋:原本沒載入 = 放行
            if ok and _dh and side > 0 and not self.tx_src(tm): ok = self._miss(rs, code, tm, "缺資料:⑧ 急殺(台指期 / 加權指數到 " + tm + " 沒有或斷了)")
            if ok and _dh and _df and side > 0:   # 🔒 ⑧ 急殺不做多 2026-11-18 17:12 使用者「解鎖 改」:台指期 15 分鐘內從高點急殺 > 0.8% 不做多
                try:
                    ok, why = _df(side, tm, self.tx_src(tm), _dh)
                    if not ok: log(f"{JUDGE[rs]} {code} {tm} {why} → 不發")
                except Exception as e: log("⑧ 急殺檢查失敗 → 不發", e); ok = False
            _bh = self.envs.get(rs, {}).get("TXBOUNCE"); _bf = getattr(self, "txbounce_fn", None)
            if ok and _bh and side < 0 and not _bf: log(f"{JUDGE[rs]} {code} {tm} ⑧ 急彈判斷程式沒載入 → 不發"); ok = False   # 2026-11-26 缺資料改擋:原本沒載入 = 放行
            if ok and _bh and side < 0 and not self.tx_src(tm): ok = self._miss(rs, code, tm, "缺資料:⑧ 急彈(台指期 / 加權指數到 " + tm + " 沒有或斷了)")
            if ok and _bh and _bf and side < 0:   # 🔒 ⑧ 急彈不做空 2026-11-18 11:31 使用者「解鎖 改」:台指期 15 分鐘內從低點急彈 > 0.8% 不做空
                try:
                    ok, why = _bf(side, tm, self.tx_src(tm), _bh)
                    if not ok: log(f"{JUDGE[rs]} {code} {tm} {why} → 不發")
                except Exception as e: log("⑧ 急彈檢查失敗 → 不發", e); ok = False
            _oh = self.envs.get(rs, {}).get("TXOFFHI"); _of = getattr(self, "txoffhi_fn", None)
            if ok and _oh and side < 0 and not _of: log(f"{JUDGE[rs]} {code} {tm} ⑧ 離今高(不追空)判斷程式沒載入 → 不發"); ok = False   # 2026-11-26 缺資料改擋:原本沒載入 = 放行
            if ok and _oh and side < 0 and not self.tx_src(tm): ok = self._miss(rs, code, tm, "缺資料:⑧ 離今高(不追空)(台指期 / 加權指數到 " + tm + " 沒有或斷了)")
            if ok and _oh and _of and side < 0:   # 判九 2026-11-17 20:28 使用者「改」:台指期離今高已跌 > 2% 不追空
                try:
                    ok, why = _of(side, tm, self.tx_src(tm), _oh)
                    if not ok: log(f"{JUDGE[rs]} {code} {tm} {why} → 不發")
                except Exception as e: log("判九離今高檢查失敗 → 不發", e); ok = False
            _lh = self.envs.get(rs, {}).get("TXLONGHI"); _lf = getattr(self, "txlonghi_fn", None)
            if ok and _lh and side > 0 and not _lf: log(f"{JUDGE[rs]} {code} {tm} ⑧ 離今高(不做多)判斷程式沒載入 → 不發"); ok = False   # 2026-11-26 缺資料改擋:原本沒載入 = 放行
            if ok and _lh and side > 0 and not self.tx_src(tm): ok = self._miss(rs, code, tm, "缺資料:⑧ 離今高(不做多)(台指期 / 加權指數到 " + tm + " 沒有或斷了)")
            if ok and _lh and _lf and side > 0:   # 判一 / 二 / 六做多 2026-11-17 21:47 使用者「解鎖 都改」:台指期離今高已跌 > 1.5% 不做多
                try:
                    ok, why = _lf(side, tm, self.tx_src(tm), _lh)
                    if not ok: log(f"{JUDGE[rs]} {code} {tm} {why} → 不發")
                except Exception as e: log("做多離今高檢查失敗 → 不發", e); ok = False
            return ok
        except Exception as e:
            log(f"⑧ 檢查失敗 → {JUDGE[rs]}不進場", e); return False   # 2026-11-21 18:56 使用者「漏洞 全修 解鎖改」:原本只有判八 / 九不進、其他照進

    RE_BLK = re.compile(r"^\s*(\d\d:\d\d) .*(不在 Ka~Kb|沒回 Ka~Kb|Ka~Kb 沒回|大盤寬度|不做多|延遲進場取消|等回 Ka~Kb|回到 Ka~Kb)")
    def note_blocked(self, rs, code, out, upto):
        """被擋 / 等待中的訊號(模擬器那行原文)→ engine_data/blocked_<日期>.jsonl,同一行只記一次"""
        seen = self.__dict__.get("_blk")
        if seen is None:   # 引擎重開:先讀今天已記過的,避免重複
            seen = self._blk = set()
            try:
                for x in (DATA / f"blocked_{self.day}.jsonl").read_text(encoding="utf-8").splitlines():
                    try: o = json.loads(x); seen.add((o.get("rsk"), o.get("code"), o.get("line")))
                    except Exception: pass
            except Exception: pass
        new = []
        for line in out.splitlines():
            m = self.RE_BLK.match(line)
            if not m or m.group(1) >= upto: continue
            if m.group(1) >= hm_add(upto, -10): self.__dict__.setdefault("hot", {})[code] = upto   # 2026-11-20 ② 等回 Ka~Kb / 被擋的 → 下一輪先算
            key = (rs, code, line.strip())
            if key in seen: continue
            seen.add(key); new.append({"t": m.group(1), "rs": JUDGE.get(rs, rs), "rsk": rs, "code": code, "name": self.names.get(code, ""), "line": line.strip()})
        if new:
            with open(DATA / f"blocked_{self.day}.jsonl", "a", encoding="utf-8") as f:
                for x in new: f.write(json.dumps(x, ensure_ascii=False) + "\n")

    def candidates(self, res, upto):
        """2026-10-30 預判:模擬器結果裡 upto 前一分鐘(還在形成、假設用現價收)會出新進場的 (判別式, 代碼);已推 / 已處理過的不算"""
        sig = hm_add(upto, -1); out = set()
        for code, rs, out_, err in res:
            if err: continue
            trades, open_tm = sim_trades(parse_events(out_, rs), upto)
            if open_tm == sig and (rs, code) not in self.pos and (rs, code, sig) not in self.emitted: out.add((rs, code))
        return out

    def write_ix(self):
        """今天的加權指數(Worker ixbars + 電腦即時)寫成 engine_data/ix/<日期>.csv 給模擬器(IXFDIR:七2 極端日 / ⑨ 反轉平 / ⑧ 備援);前一交易日沒有就補。
           2026-11-25 假盤即時測試抓到:原本只寫在 step()(回放才走),盤中 live() 從來沒寫 → 七2 盤中不發(11/24 電腦 0 筆)、⑨ 沒有加權"""
        try:   # 2026-11-16 14:38 使用者「改」:⑧ 台指期缺一段時的加權指數備援,寫成檔給模擬器讀(IXFDIR)
            _ix = self.ix_map()
            if _ix:
                _d = HERE / "engine_data" / "ix"; _d.mkdir(parents=True, exist_ok=True)
                write_atomic(_d / f"{self.day}.csv", "date,time,open,high,low,close,volume\n" + "".join(f"{self.day},{k},{v},{v},{v},{v},0\n" for k, v in sorted(_ix.items())))
        except Exception as e: log("⑧ 加權指數備援檔寫入失敗", e)
        if self.__dict__.get("_ixprev_d") != self.day:   # 2026-11-25 假盤回放抓到:判七2 加權昨收(EXX)/ ⑧ TXREL 讀前一個交易日的 engine_data/ix;電腦前一天沒跑到收盤(或剛裝好)就沒有 → 七2 整天不發、沒 log
            self._ixprev_d = self.day
            try:
                _d = HERE / "engine_data" / "ix"; _d.mkdir(parents=True, exist_ok=True)
                if not any(f.stem < self.day for f in _d.glob("20*.csv")):
                    _got = None; _x = dt.date.fromisoformat(self.day)
                    for _i in range(1, 8):
                        _p = (_x - dt.timedelta(days=_i)).isoformat()
                        if dt.date.fromisoformat(_p).weekday() >= 5: continue
                        try: _m = (http(worker_url(f"ixbars={_p}"), timeout=6) or {}).get("m") or {}
                        except Exception: _m = {}
                        if _m:
                            write_atomic(_d / f"{_p}.csv", "date,time,open,high,low,close,volume\n" + "".join(f"{_p},{k},{v},{v},{v},{v},0\n" for k, v in sorted(_m.items()))); _got = _p; break
                    log(f"前一個交易日加權指數檔補好了({_got})" if _got else "!! 沒有前一個交易日的加權指數檔(engine_data/ix),雲端也補不到 → 判七2 今天不發、⑧ 強弱不看")
            except Exception as e: log("前一日加權指數檔檢查失敗", e)

    def step(self, upto, **kw):
        """跑到 upto(不含)那分鐘的 K;發 upto 前 10 分鐘內的新事件(回放用;盤中用 compute + apply)"""
        if CFG.get("ENGINE_REPLAY_OLD") == "1":   # 驗證用:舊的整輪算完再對帳
            res, dtm, njobs = self.compute()
            errs = sum(1 for r in res if r[3])
            n_ev = self.apply(res, upto, **kw)
            return dtm, errs, n_ev
        # 2026-11-06 回放和盤中走同一條路:算完一檔就對帳、過了進場時段只算持倉
        self.write_ix()
        self.upto_hm = upto; t0 = time.time(); it, njobs = self.compute(stream=True); errs = 0; n_ev = 0
        cutoff = hm_add(upto, -10); an = kw.get("allow_new", True); ap = kw.get("allow_phantom", True); rb = kw.get("rs_block") or {}
        for r in self.order12(it, upto):
            errs += bool(r[3]); n_ev += self.apply_one(r, upto, cutoff, an, ap, rb)
        self.save()
        return time.time() - t0, errs, n_ev

    def heartbeat(self, on, msg="", flags=()):
        if self.dry or not CFG.get("PUSH_KEY"): return
        fl = "".join(flags)
        try:   # 2026-11-26 使用者「你自動監控」:加權來源(元大幾分鐘 / 證交所補幾分鐘)帶在心跳,雲端看得到元大加權有沒有收到
            _src = (self.ix_live() or {}).get("src") or {}
            if _src: msg = (msg + f" 加權元{_src.get('元大', 0)}證{_src.get('證交所補', 0)}").strip()
        except Exception: pass
        try: http(worker_url("engine=push"), {"d": self.day, "hm": now_tw().strftime("%H:%M"), "on": 1 if on else 0, "n": len(self.codes),
                                               "msg": (fl + " " if fl else "") + msg + f" 規則{RULES['ver']}", "ver": RULES["ver"], "stale": 1 if RULES["stale"] else 0, "vrv9": getattr(self, "vrv_at", None) or "",   # 2026-11-27 ⑨ 當天第一次反轉平時間(手機 vrv9At 讀)
                                               # 2026-11-21 使用者「改 1」:今天各有上限的判別式已進的股票(超額不算),手機在電腦在線 / 剛離線時以這份為準(Worker ?engine=get 的 caps)
                                               "caps": {k: sorted(v) for k, v in (("四", self.j4), ("五", self.j5), ("六3", self.j63), ("八", getattr(self, "j8", set())), ("九", getattr(self, "j9", set())), ("一2", getattr(self, "j12", set())), ("六4", getattr(self, "j64", set())), ("六5", getattr(self, "j65", set())), ("六6", getattr(self, "j66", set())), ("七2", getattr(self, "j72", set())), ("十2", getattr(self, "j102", set())))}, "entN": len(getattr(self, "entn", set()))}, key=True, timeout=10)
        except Exception as e: log("心跳推不上", e)


def acquire_lock():
    """2026-10-29 稽核 #7:同一個資料夾只能有一個 engine(兩個一起跑 → 每則通知發兩次、K 檔互相蓋)。鎖跟著行程,當掉自動放開"""
    DATA.mkdir(parents=True, exist_ok=True)
    f = open(DATA / "engine.lock", "a+")
    try:
        if os.name == "nt":
            import msvcrt; f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl; fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log(f"!! 已經有另一個 engine 在用 {DATA}(engine.lock 被鎖)→ 這個不跑"); raise SystemExit(2)
    return f


def live():
    lockf = acquire_lock()
    day = now_tw().strftime("%Y-%m-%d")
    cap = cloud_cap(int(CFG.get("ENGINE_CAP", "250000")))   # 2026-11-02 跟 5861 主導機
    j = load_pool(day)
    try:   # 先看狀態檔裡今天通知過哪些股票(和手機一樣不受篩選,平倉要靠它)
        sj = json.loads((DATA / f"engine_state_{day}.json").read_text(encoding="utf-8"))
        held = {k.split("|")[1] for k in sj.get("pos", {})}; noted = {x[1] for x in sj.get("emitted", [])} | {x[1] for x in sj.get("seen", []) if len(x) == 4}
    except Exception: held, noted = set(), set()
    uni = build_universe(j, day, cap, held, noted)
    prep_day(day, uni["codes"])
    eng = Engine(day, uni)
    eng.sync_cloud()
    try:   # 2026-12-10 21:42 使用者「判一~判十封存 … 現在通知 該 v1+扎空」「只通知 不真實進場」:扎空盤中通知(背景執行緒,只推雲端、不寫本機通知檔 → 中繼不下單;ENGINE_ZK=0 關)
        import v1zk_live
        v1zk_live.PUSH = lambda q, data: http(worker_url(q), data, key=True)   # 2026-12-18 改進版虛擬推雲端(?vimp)
        threading.Thread(target=v1zk_live.run, args=(eng, CFG, log, now_tw), daemon=True, name="zk").start()
    except Exception as e: log("[扎空] 背景執行緒開不起來", repr(e))
    if judge_off(): log("判一~判十盤中不算(2027-01-02 使用者關掉;ENGINE_JUDGE=1 可再開);名單 / 寬度 / 加權 / 心跳照舊")
    log(f"公式在電腦:{len(eng.codes)} 檔 × 判一二三四,每分鐘重算;名單 {uni['stamp']},篩掉 {uni['why']};規則 {RULES['ver']};心跳 ?engine")
    log(set_desc(j, cap))
    err_max = float(CFG.get("ENGINE_ERR_MAX", "0.2")); rules_every = float(CFG.get("ENGINE_RULES_MIN", "30")) * 60; bar_wait = float(CFG.get("ENGINE_BAR_WAIT", "15"))
    done = set(); pool_chk = time.time(); pool_906 = False; late_n = 0; br = {"ok_at": 0.0, "last": ""}
    # 2026-10-30 01:40 使用者「能夠預判嗎 … 股價已經來到判一二三的臨界點啟動預判」→「做法一」:每分鐘第 ENGINE_PRE_SEC(45)秒先用本機 K「假設這根用現價收」全部算一遍,
    #   挑出快要成立的(候選);下一分鐘第 0 秒這根真的收了,只重算候選(本機 K,不等 Worker),條件還成立就馬上推(本機檔 → 中繼 1 秒內送單)。
    #   判斷依據還是收盤後的 K(和回測一樣);第 4 秒的整輪照舊(已推的不會重發,沒趕上的照發)。ENGINE_PRE=0 關掉
    # 2026-11-06 13:14 使用者「那把預判拿掉 浪費時間」:一輪要 ~53 秒,第 45 秒開始的預判算完已過下一分鐘第 4 秒 → 快速確認幾乎跑不到
    #   (11/02~11/06 約 960 次預判只提早推出 4 則,11/04 起 0 則),還連續搶走整輪(11/06 華經 10:22 訊號連 3 輪預判,10:26:35 才通知)→ 預設關;ENGINE_PRE=1 可再開
    pre_on = CFG.get("ENGINE_PRE", "1") == "1" and not judge_off(); pre_sec = int(CFG.get("ENGINE_PRE_SEC", "45")); pre_max = float(CFG.get("ENGINE_PRE_MAXSEC", "20"))   # 2026-11-21 使用者「改」:15 → 20 秒   # 2026-11-08 20:28 預設改回開(有 15 秒保險)
    try: start_sec = int(CFG.get("ENGINE_START_SEC", "2"))
    except Exception: start_sec = 2
    pre = {"for": "", "cand": set(), "done": set(), "fast": set(), "ok": False, "rs_block": {}}
    try:
        _pre_hb = 0.0   # 2026-12-07 開算前「準備中」心跳的時間
        while True:
            n = now_tw(); hm = n.strftime("%H:%M")
            if hm >= "13:32":
                try: eng.push_review()   # 2026-11-07 收盤檢討(A)
                except Exception as e: log("[檢討] 失敗", repr(e))
                break
            # 2026-11-08 20:28 使用者「改」:預判重新打開(ENGINE_PRE=1),加保險 —— 最近 3 輪都在 ENGINE_PRE_MAXSEC(15)秒內算完才做;慢了就自動不做,照一般整輪跑(不再像 11/06 一輪 53 秒時插隊)
            pre_fast = len(eng.rounds) >= 3 and max(eng.rounds[-3:]) <= pre_max and not pre.get("off")
            if pre_on and pre_fast and "09:00" <= hm < "13:24" and n.second >= pre_sec and hm not in pre["done"] and pre["ok"]:
                pre["done"].add(hm); t0 = time.time()
                # 2026-11-21 使用者「全改」(檢查 E2):預判要在下一分鐘第 2 秒前算完才有用 —— 照上次花的時間,這分鐘剩的時間不夠就不做(不拖到下一輪)
                if n.second + n.microsecond / 1e6 + float(pre.get("dur") or 0) * 1.1 > 61.5:
                    log(f"預判 {hm} 跳過:現在第 {n.second} 秒,上次預判 {float(pre.get('dur') or 0):.1f} 秒,來不及在下一分鐘第 2 秒前算完")
                    # 2026-12-01 使用者「異常 修正」:12/01 11:05 預判慢了一次(18.5 秒)→ 之後都跳過、dur 永遠不更新,11:06~13:23 預判全停(138 次)。
                    #   跳過後改用最近 3 輪整輪的時間當估計(整輪和預判算的是同一批),下一分鐘再試;真的又慢,照原本「算完已過第 3 秒連 2 次 / 超過上限」今天不再預判
                    try: pre["dur"] = min(float(pre.get("dur") or 0), max(eng.rounds[-3:]))
                    except Exception: pre["dur"] = 0
                    continue
                try:
                    lb_ = local_bars()
                    if lb_:
                        nxt = hm_add(hm, 1); bs, fm = pre_frame(lb_, nxt, set(eng.codes), pre.get("base"))
                        write_today(day, bs, upto=nxt, forming=fm)
                        res_, dtm_, nj_ = eng.compute()
                        pre["for"], pre["cand"] = nxt, eng.candidates(res_, nxt); pre["dur"] = time.time() - t0
                        _nw = now_tw()
                        if _nw.strftime("%H:%M") > hm and _nw.second >= 3:   # 2026-11-21(檢查 E2):算完已經過了下一分鐘第 3 秒 → 收盤確認來不及,這次作廢;連 2 次今天不再預判
                            pre["cand"] = set(); pre["late"] = pre.get("late", 0) + 1; log(f"!! 預判 {hm} 算完已經 {_nw.strftime('%H:%M:%S')},作廢(第 {pre['late']} 次)")
                            if pre["late"] >= 2: pre["off"] = True; log("!! 預判連續來不及 → 今天不再預判,照一般整輪跑")
                        else: pre["late"] = 0
                        log(f"預判 {hm} 這根(假設現價收):{len(pre['cand'])} 個候選 {sorted(JUDGE[r] + c for r, c in pre['cand'])},{time.time() - t0:.1f} 秒")
                        if time.time() - t0 > pre_max:   # 2026-11-08 20:30 使用者「改」:預判自己超過 15 秒 → 今天不再預判(不讓它拖到下一分鐘的整輪)
                            pre["off"] = True; pre["cand"] = set(); log(f"!! 預判 {time.time() - t0:.1f} 秒超過 {pre_max:.0f} 秒 → 今天不再預判,照一般整輪跑")
                except Exception as e: log("預判失敗", repr(e))
                continue
            if pre_on and pre["cand"] and hm == pre["for"] and hm not in pre["fast"] and n.second < 4:
                pre["fast"].add(hm); t0 = time.time(); cand = pre["cand"]; pre["cand"] = set()
                try:
                    lb_ = local_bars()
                    if lb_:
                        bs, fm = pre_frame(lb_, hm, {c for _, c in cand}, pre.get("base"))
                        write_today(day, bs, upto=hm, forming=fm)
                        # 2026-11-21 使用者「全改」(檢查 E1):原本只有候選有判二才更新寬度 → 一 / 一2 / 五 / 六 / 八 / 九 / 十 拿上一分鐘的寬度確認、先發後消失。
                        #   改成:有看寬度的候選就快問一次雲端這分鐘(最多 1 秒);雲端還沒有 → 這些候選先不發,等整輪(apply_one 看 pre_br_ok)
                        eng.pre_br_ok = True
                        if any(r in getattr(eng, "br_rs", ()) for r, _ in cand):
                            try: breadth_since(day, hm_add(hm, -2), timeout=1.0)
                            except Exception as e: log("預判確認:寬度抓不到", repr(e)[:80])
                            eng.pre_br_ok = _BR_LAST.get("d") == day and hm_add(hm, -1) in (_BR_LAST.get("br") or {})
                            try: breadth_cached(day)
                            except Exception as e: log("預判確認:寬度寫檔失敗", repr(e)[:80])
                        res_, dtm_, nj_ = eng.compute(only=cand)
                        nb = len(eng.sent); eng.pre_mode = True; eng.t_first = None   # 2026-11-18 16:43 預判緩衝
                        try: eng.apply(res_, hm, allow_new=True, allow_phantom=False, rs_block=pre["rs_block"])
                        finally: eng.pre_mode = False
                        log(f"預判收盤確認 {hm}:候選 {len(cand)} 個,推出 {len(eng.sent) - nb} 則,{time.time() - t0:.1f} 秒" + (f",第一則在整分後 {eng.t_first:.1f} 秒" if eng.__dict__.get("t_first") is not None else ""))
                except Exception as e: log("預判確認失敗", repr(e))
                continue
            if hm == "08:55" and ("cfg" + hm) not in done:   # 2026-12-27 使用者「照建議」開盤前時間統一 08:30 / 08:45 / 08:55(原 08:50、08:58 各一次)   # 2026-11-07 19:32 使用者「開盤中不用追蹤主導機設定 因為開盤中 設定是封閉的」:
                done.add("cfg" + hm)                                       #   開盤前 08:50、08:58 各讀一次主導機設定(最後一次為準),選股設定變了就重選監控股票;09:00 後不再讀
                try:
                    keys = ("hi", "lo", "amp", "cnt", "lots", "bars", "days"); old = {k: CLOUD_SET.get(k) for k in keys}
                    c2 = cloud_cap(eng.cap)
                    if c2 != eng.cap: log(f"多空上限 {eng.cap:,} → {c2:,}(5861 主導機)"); eng.cap = cap = c2
                    # 2026-12-04 使用者「選股的機制 在開盤前也要一再核實才可以」:08:50 / 08:58 也重讀雲端最新名單(盤前複檢後)、看中繼資格複檢檔有沒有新的,有變就重選
                    nj_ = fetch_pool_json(day); why_ = []
                    if nj_ is not None and f"{nj_.get('generated', '')}|{nj_.get('elig_checked_at', '')}" != eng.uni["stamp"]: why_.append("雲端名單更新"); eng.uni["j"] = nj_; j = nj_
                    if elig_stamp(day) != eng.uni.get("estamp", ""): why_.append("資格複檢有新結果")
                    if {k: CLOUD_SET.get(k) for k in keys} != old: why_.append("主導機選股設定改了")
                    if why_:
                        held, noted = eng.carried(); nu = build_universe(eng.uni.get("j") or j, day, cap, held, noted, eng.uni.get("src"))
                        add = [c for c in nu["codes"] if c not in eng.codes]
                        if add: prep_day(day, add)
                        log(f"開盤前核實 {hm}:{'、'.join(why_)}({old} → { {k: CLOUD_SET.get(k) for k in keys} }):重選 {len(nu['codes'])} 檔,新增 {len(add)} 檔,拿掉 {[c for c in eng.codes if c not in nu['codes']]},篩掉 {nu['why']}")
                        log(set_desc(eng.uni.get("j") or j, cap))
                        eng.set_universe(nu)
                except Exception as e: log("開盤前讀主導機設定失敗", repr(e))
            if "08:45" <= hm < "09:01" and time.time() - _pre_hb >= 60:   # 2026-12-07 09:00 使用者「電腦也8.45 綠色」→「現在改」:09:01 開算前每分鐘送「準備中」心跳(引擎在跑 = 電腦版燈號 08:45 起就綠,和手機一樣;引擎沒開 / 當掉 3 分鐘才紅)
                _pre_hb = time.time(); eng.heartbeat(True, f"{hm} 準備中(09:01 開算)")
            if hm < "09:01" or n.second < start_sec or hm in done:   # 2026-11-07 中繼換分鐘第 1 秒就推 K → 開算從第 4 秒提早到第 2 秒(ENGINE_START_SEC;下面還是會等 hm-1 那根到齊)
                time.sleep(0.2); continue   # 2026-11-07 等開算 1 → 0.2 秒(第 2 秒準時開)
            done.add(hm); _tm = {"開始": _msec()}   # 2026-11-20 使用者「改1,4」:每輪各段在整分後第幾秒完成(log + 心跳)
            c2 = cloud_cap(eng.cap) if hm < "09:00" else eng.cap   # 2026-11-07 19:32 使用者「開盤中不用追蹤主導機設定」:原 09:03 前 → 09:00 前(開盤前最後一次為準)   # 2026-11-02 跟 5861 主導機的多空上限(通知裡的張數);盤中設定禁改 → 只在開盤頭兩分鐘再確認
            if c2 != eng.cap: log(f"多空上限 {eng.cap:,} → {c2:,}(5861 主導機)"); eng.cap = c2
            try:
                flags = []; off = []
                # 2026-11-06 名單外股票:中繼補好 K 寫 extra_codes.json → 這一輪就加進來(不等 5 分鐘重讀名單)
                if extra_stamp() != eng.uni.get("xstamp", "") or elig_stamp(day) != eng.uni.get("estamp", ""):   # 2026-12-04 資格複檢有新結果(09:01 / 09:05 盤中複檢)→ 這一輪就重選,不等 09:06 / 5 分鐘
                    try:
                        held, noted = eng.carried(); nu = build_universe(eng.uni.get("j") or {"pool": list(eng.uni["src"].values())}, day, cap, held, noted, eng.uni["src"])
                        add = [c for c in nu["codes"] if c not in eng.codes]
                        if add: log(f"名單外股票加入:{add}(中繼已補 K)")
                        try:
                            pk_ = [c for c in add if not (nu["src"].get(c) or {}).get("extra")]   # 複檢放行回來的名單股要先補 K(名單外的中繼已補)
                            if pk_: prep_k(day, pk_)
                        except Exception as e: log("複檢放行股票補 K 失敗", repr(e))
                        gone_ = [c for c in eng.codes if c not in nu["codes"]]
                        if gone_ or nu["no_new"] != eng.uni.get("no_new"): log(f"資格複檢 / 名單外更新:拿掉 {gone_},只算平倉 {sorted(nu['no_new'])},篩掉 {nu['why']}")
                        eng.set_universe(nu)
                    except Exception as e: log("名單外股票加入 / 複檢重選失敗", repr(e))
                # 2026-11-07 使用者「看看還有什麼會拖慢速度的」:寬度 / 名單平均(Worker ?breadth)和雲端通知對帳(?log=get)原本排在等到 K 之後一個一個做 → 一開始就在背景同時做,開算前等它們做完
                _bg = {}
                def _bg_br():   # 2026-11-21 使用者「改」(3):背景只抓雲端(不寫檔),寫檔由主程式決定用哪一份
                    try: _bg["j"] = breadth_fetch(day)
                    except Exception as e: _bg["err"] = e; log("寬度背景抓失敗", repr(e)[:120])
                def _bg_sync():
                    try: eng.sync_cloud()
                    except Exception as e: log("雲端通知對帳失敗", repr(e))
                _ths = [threading.Thread(target=_bg_br, daemon=True), threading.Thread(target=_bg_sync, daemon=True)]
                for _t in _ths: _t.start()
                # 等 hm-1 那根上來(稽核 #6)
                want = hm_add(hm, -1); t_end = time.time() + bar_wait
                # 2026-11-24 使用者「改」:13:25~13:29 是收盤集合競價,沒有逐筆成交、不會有 1 分 K → 不等(原本每輪等滿 ENGINE_BAR_WAIT 15 秒,心跳 K 顯示 17 秒);只抓一次就算
                if "13:25" <= want <= "13:29": t_end = time.time()
                _lk = CFG.get("ENGINE_LOCAL_K", "1") == "1"; _lk_n = 0
                while True:
                    bars, last = today_bars_fast(day); lb = latest_bar(bars, last)   # 2026-11-07 只抓最近幾分鐘
                    if lb >= want or time.time() >= t_end: break
                    # 2026-11-25 使用者「有加快訊息的方法嗎」→「改」:11/23 實盤引擎整分後第 12 秒才發通知(中繼看到 → 成交 < 1 秒)。
                    #   雲端還沒有 hm-1 那根 → 直接用中繼本機逐筆組的 K(就是中繼推上雲端的同一份),只補雲端最後一根之後、已收完的分鐘;下一輪照舊以雲端為準
                    if _lk and bars:
                        lb_ = local_bars()
                        if not lb_: _lk = False   # 本機拿不到 → 這輪不再問(不洗紀錄)
                        if lb_:
                            for c, rows in bars.items():
                                l0 = max((r[0] for r in rows), default="")
                                add = [list(r) for r in (lb_.get(c) or []) if l0 < r[0] < hm]
                                if add: bars[c] = rows + add; _lk_n += 1
                            lb = latest_bar(bars, last)
                            if lb >= want: flags.append("本機K"); break
                    time.sleep(0.5)   # 2026-11-06 3 → 1 秒;2026-11-07 → 0.5 秒
                _tm["K到齊"] = _msec()
                forming = live_forming(eng.codes, eng.mkts, hm, bars)
                write_today(day, bars, upto=hm, forming=forming)
                eng.last_hm = {}; eng.last_done = {}
                for c, rows in bars.items():
                    if rows: r = max(rows); eng.px[c] = r[4]; eng.last_hm[c] = r[0]
                    _dn = [x[0] for x in rows if x[0] < hm]   # 2026-11-22 使用者「全部做」(E8):這檔最後一根收完的 K(不含形成中那根)
                    if _dn: eng.last_done[c] = max(_dn)
                for c, r in forming.items(): eng.px[c] = r[4]; eng.last_hm[c] = max(eng.last_hm.get(c, ""), r[0])
                try: eng.apply_refs()   # 2026-11-10 每分鐘對一次昨收(中繼的元大參考價檔有新的就套上)
                except Exception as e: log("昨收對照失敗", repr(e))
                # 寬度每分鐘(稽核 #1)
                # 2026-11-21 使用者「改」(3 寬度先用電腦算的):K 到齊後最多再等雲端寬度 ENGINE_BR_WAIT(0.5)秒;還沒回 → 先用上一次的雲端 + 新的分鐘電腦補(原本最多等 35 秒)
                # 2026-11-21 使用者「改 2b」(取代「B 先擋、再等雲端」):雲端正常時,開算前等雲端寬度有 hm-1 這一分鐘,最多 ENGINE_BR_MAXWAIT(4)秒、不超過這分鐘第 15 秒
                #   (背景那次沒有 → 換沒用過的 since 再問,避開 Worker 50 秒邊緣快取);全部判別式一起等,順序不變、不用事後重算。等不到 / 雲端斷線 → 新的分鐘電腦補(心跳旗標「寬度先補」)
                _tm["整理K"] = _msec(); _ths[0].join(max(0.0, _f(CFG.get("ENGINE_BR_WAIT"), 0.5)))
                try:
                    if not breadth_wait(day, hm, want, _ths[0], "err" not in _bg) and "err" not in _bg: flags.append("寬度先補")
                    ok, nbr, blast = breadth_cached(day)   # 雲端拿到的(含這輪問到的)+ 雲端還沒有的分鐘電腦補
                except Exception as e: ok, nbr, blast = False, 0, ""; log("寬度寫檔失敗", repr(e))
                _tm["寬度"] = _msec()
                if ok: br.update(ok_at=time.time(), last=blast)
                rs_block = {}
                if not br["last"] or time.time() - br["ok_at"] > 180 or (hm < "13:26" and br["last"] < hm_add(hm, -5)):
                    # 2026-11-26 缺資料改擋:原本只擋判二;所有看寬度 / 名單平均的判別式(br_rs)都要寬度 → 一起不發新進場(sim_day 沒寬度時其他判別式「不看」)
                    for r_ in set(getattr(eng, "br_rs", ())) | {"二"}: rs_block[r_] = f"缺資料:寬度(大盤寬度{'沒有' if not br['last'] else '過期,到 ' + br['last']})"
                    flags.append("⚠寬度")
                _rw = rules_miss(day)
                if _rw:   # 2026-11-26 缺資料改擋:規則(私人庫模擬器 / 參數)今天一次都沒抓到最新的 → 全部判別式不發新進場(平倉照算)
                    for r_ in list(eng.envs): rs_block[r_] = _rw
                    flags.append("⚠規則缺")
                flags += eng.tx_flags(hm)   # 2026-11-26 使用者「都修正」(情境回放 2):⑧ 要的台指期 / 加權斷了 → 心跳旗標(和 ⚠寬度 / ⚠規則缺一樣看得到)
                late = bool(lb < want) and hm < "13:26"   # 13:25 起收盤集合競價本來就沒有 K
                stale_bars = (not lb or lb < hm_add(hm, -3)) and hm < "13:26"
                late_n = late_n + 1 if late else 0
                if late: flags.append("K晚到")
                if RULES["stale"]: flags.append("⚠規則舊")
                if not eng.codes: off.append("名單是空的")
                if stale_bars: off.append(f"K 只到 {lb or '(沒有)'}")
                if late_n >= 3: off.append(f"K 連續 {late_n} 分鐘晚到")
                # 2026-11-06 13:24 使用者「還有什麼可以再更快的」:算完一檔就對帳發通知,不等整輪(順序和以前一樣)
                eng.upto_hm = hm
                eng.write_ix()   # 2026-11-25 盤中也寫今天的加權指數檔(原本只有回放寫 → 七2 盤中不發)
                eng.t_first = None; t0c = time.time(); it, njobs = eng.compute(stream=True); res = []; errs = 0; n_ev = 0
                _ths[1].join(15); _tm["對帳"] = _msec()   # 2026-11-21 使用者「改」(2):先開算(工作行程已經在跑),對帳前才等雲端通知對帳回來(原本開算前等)
                cutoff = hm_add(hm, -10); ok0 = not off and not late
                for r in eng.order12(it, hm):
                    res.append(r); errs += bool(r[3])
                    ok = ok0 and not (njobs and errs / njobs > err_max)
                    n_ev += eng.apply_one(r, hm, cutoff, ok, ok, rs_block)
                eng.save(); dtm = time.time() - t0c
                eng.rounds.append(round(dtm, 1))
                try: eng.drag_check(bars, hm)   # 2026-11-07 可能拖輸提示(中級)
                except Exception as e: log("可能拖輸檢查出錯", repr(e))
                if njobs and errs / njobs > err_max: off.append(f"模擬器錯誤 {errs}/{njobs}")
                healthy = not off
                pre["ok"] = healthy and not late and bool(bars); pre["rs_block"] = dict(rs_block); pre["base"] = bars   # 2026-10-30 預判只在上一輪健康時做,判二沒寬度那種封鎖也照帶
                if off: log(f"!! {hm} 心跳送 on=0(手機接手):{';'.join(off)}")
                _tm["算完"] = _msec(); _ft = eng.__dict__.get("t_first")
                _tt = " ".join(f"{k} {v:.1f}" for k, v in _tm.items()) + (f" 第一則通知 {_ft:.1f}" if _ft is not None else "")
                eng.heartbeat(healthy, f"{hm} {dtm:.0f}s {n_ev} 事件" + (" " + ";".join(off) if off else "") + f" ⏱K{_tm['K到齊']:.1f}/寬{_tm['寬度']:.1f}/對{_tm['對帳']:.1f}/完{_tm['算完']:.1f}" + (f"/通{_ft:.1f}" if _ft is not None else ""), flags)
                log(f"{hm} 算完 {dtm:.1f} 秒,K 到 {lb},事件 {n_ev},錯誤 {errs}/{njobs},開著 {len(eng.pos)}{' ' + ' '.join(flags) if flags else ''}")
                log(f"{hm} 時間(整分後第幾秒):{_tt}")
                try:   # 2026-11-25 每輪各段在整分後第幾秒,中繼每分鐘備份上雲端(pcbk rounds),延遲分析 workflow 讀
                    with open(DATA / f"rounds_{day}.jsonl", "a", encoding="utf-8") as _rf_:
                        _rf_.write(json.dumps({"hm": hm, **{k: round(v, 2) for k, v in _tm.items()}, "first": round(_ft, 2) if _ft is not None else None, "dtm": round(dtm, 1), "n": n_ev, "fl": flags}, ensure_ascii=False) + "\n")
                except Exception: pass
                # 2026-11-06 加速:規則重抓 / 名單重讀移到算完之後(原本在算之前,碰到的那一輪會晚幾秒)
                # 規則每 30 分鐘重抓(稽核 #5)
                if time.time() - RULES["at"] >= rules_every:
                    try:
                        if fetch_rules(): eng.reload_envs()
                    except SystemExit: raise
                    except Exception as e: RULES.update(stale=True, why=repr(e), at=time.time()); log("!!!!!!!! 規則重抓出錯", repr(e))
                # 名單:每 5 分鐘看雲端;09:06 後一定重讀一次(資格複檢後)(稽核 #8)
                if time.time() - pool_chk >= 300 or (hm >= "09:06" and not pool_906):
                    pool_chk = time.time(); first906 = hm >= "09:06" and not pool_906; pool_906 = pool_906 or hm >= "09:06"
                    nj = fetch_pool_json(day)
                    if nj is not None:
                        stamp = f"{nj.get('generated', '')}|{nj.get('elig_checked_at', '')}"
                        if stamp != eng.uni["stamp"] or first906:
                            held, noted = eng.carried()
                            nu = build_universe(nj, day, cap, held, noted, eng.uni["src"])
                            new = [c for c in nu["codes"] if c not in eng.codes]
                            if new: prep_k(day, new)
                            fetch_raw("pool.json", DATA / "pool.json")
                            if stamp != eng.uni["stamp"] or set(nu["codes"]) != set(eng.codes) or nu["canshort"] != eng.canshort:
                                log(f"名單更新 {eng.uni['stamp']} → {stamp}:{len(eng.codes)} → {len(nu['codes'])} 檔,新增 {new},拿掉 {[c for c in eng.codes if c not in nu['codes']]},只算平倉 {sorted(nu['no_new'])},篩掉 {nu['why']}")
                            eng.set_universe(nu)
                    else:
                        log("名單重讀:雲端 pool.json 抓不到,沿用手上的")
            except SystemExit: raise
            except Exception as e:
                log("這一分鐘失敗", repr(e)); eng.heartbeat(False, "錯誤 " + repr(e)[:80])
    except KeyboardInterrupt:
        log("手動中斷")
    finally:
        try: eng.vq_join()   # 2026-11-22 使用者「全部做」(E12):背景還沒推完的進場通知先推完
        except Exception: pass
        eng.heartbeat(False, "收工"); eng.pool.terminate(); log("收工")
        try: lockf.close()
        except Exception: pass


def replay(day, only=None, dry=True):
    lockf = acquire_lock()
    j = load_pool(day, fresh=False)
    cap = int(CFG.get("ENGINE_CAP", "250000"))
    uni = build_universe(j, day, cap)
    if only:   # 指定代碼:不管篩選,照算(對照用)
        pool = {str(s["code"]): s for s in j.get("pool", [])}
        uni["codes"] = [c for c in only if c]
        for c in uni["codes"]:
            s = pool.get(c, {}); uni["names"][c] = s.get("name", ""); uni["prev"][c] = s.get("close") if str(s.get("date") or j.get("date", "")) < day else s.get("prev")
            uni["mkts"][c] = "otc" if str(s.get("market", "")).lower() in ("otc", "tpex") else "tse"; uni["canshort"][c] = s.get("daytrade") == 1 and s.get("short_first") == 1
        uni["no_new"] = set()
    prep_day(day, uni["codes"])
    bars, last = today_bars(day); write_breadth(day)
    eng = Engine(day, uni, dry=dry, state=not dry)   # 2026-10-29 --dry 不讀不寫狀態檔(不會蓋到盤中那份)
    log(f"回放 {day}:{len(eng.codes)} 檔,K 到 {last},規則 {RULES['ver']}")
    mins = sorted({hm for rows in bars.values() for hm, *_ in rows})
    by = {c: {r[0]: r for r in rows} for c, rows in bars.items()}
    import bisect; tl = {c: sorted(d) for c, d in by.items()}   # 2026-11-22 使用者「全部做」(E8):回放也照盤中記每檔最後一根收完的 K
    try:
      for hm0 in mins:
          hm = hm_add(hm0, 1)   # 這根走完的下一分鐘
          forming = {c: [hm, by[c][hm][1], by[c][hm][1], by[c][hm][1], by[c][hm][1], 0] for c in eng.codes if c in by and hm in by[c]}   # 回放:形成中的那根用那分鐘的開盤價當即時價
          write_today(day, bars, upto=hm, forming=forming)
          for c in eng.codes:
              if c in forming: eng.px[c] = forming[c][4]; eng.last_hm[c] = hm
              elif c in by and hm0 in by[c]: eng.px[c] = by[c][hm0][4]; eng.last_hm[c] = hm0
              _i = bisect.bisect_left(tl.get(c, []), hm)
              if _i: eng.last_done[c] = tl[c][_i - 1]
          dtm, errs, n_ev = eng.step(hm)
    except KeyboardInterrupt:   # 2026-10-29 使用者「怎麼 CTRL+C 無法中斷」:Windows 的工作行程會卡住,接住後直接把它們殺掉
        print("\n中斷"); eng.pool.terminate(); eng.pool.join(); return
    eng.vq_join(); eng.pool.terminate()   # 2026-11-22(E12)非 --dry 回放:背景的進場通知先推完
    print(); print(f"共發 {len(eng.sent)} 則")
    for it in eng.sent: print(f"{it['t']} {it['kind']:6} {it['title']} | {it['body']}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--replay":
        only = a[2].split(",") if len(a) > 2 and not a[2].startswith("--") else None
        replay(a[1], only, dry="--dry" in a or not CFG.get("PUSH_KEY"))
    else:
        live()
