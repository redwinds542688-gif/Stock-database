"""自動交易(2026-10-22 使用者:「真的接通 可以先試 一次只掛一單 成交後才能繼續」→「先寫好 預設測試環境」)

2026-10-28 06:27 使用者「改 判一二三暫時解除鎖定」(強制進場 / 強制平倉規格定案):
  · 同時最多 TRADE_MAX_POS(5)檔判一 / 二 / 三的部位;一檔股票同時只會有一個部位。取消「一天最多幾筆」的限制
  · 強制進場(手機長按股票 → 滑到底):做多掛漲停買、做空掛跌停賣(ROD,一定成交),張數由手機算好送來;
    判別式記「強三」,停利 / 停損用判三的 % 從實際成交價算;不佔 5 檔名額,不受「當天虧損上限」和 STOP 檔限制
  · 強制平倉(強平):一律全部平倉,做多跌停賣、做空漲停買;強平過的股票今天判一 / 二 / 三不再自動進場(強制進場仍可)
  · 全部不預掛元大條件單(TRADE_BROKER_STOP 預設 0):價格碰到停利 / 停損 / 昨收 ±TRADE_MAX_MOVE_PCT(6.5%)→ 程式立刻掛漲停 / 跌停全部平倉
  · 漲停 / 跌停單(ROD)送出 TRADE_VERIFY_WAIT(30)秒還沒成交完 → bridge 查元大:單子還掛著 = 繼續等;元大沒有這張單 = 重送一次並推播

訊號來源 = 手機的通知(雲端紀錄 ?log=get):進場通知(做多 / 做空進場)→ 進場;同一檔的平倉通知 → 出場。
保護:每筆 TRADE_QTY 張、當天虧損到 TRADE_MAX_LOSS 就不再自動進場、13:20 一律平倉、
      STOP 檔案(緊急停止:不再自動進場,有部位照樣平)、正式環境要 TRADE_ALLOW_PROD=1 才會下單。
以元大的即時回報為準(RR_RealReport:51 = 股票成交),不自己假設成交。

這個檔不依賴元大元件:下單 / 取消透過 gateway(bridge 提供),測試時可以換成假的。
"""
import csv, json, math, os, re, time, threading, urllib.request
from decimal import Decimal
from pathlib import Path


IMP_HARD_SL = 2.0   # 2026-12-12 15:44 改進版硬停損 2%
IMP_LONG_TP = 4.5   # 2026-12-17 15:16 使用者「解鎖 改」:原多(改進版做多、非新多;含元三 / 強三做多 impx)加固定停利 4.5%(程式盯 + 元大條件單停利,也是斷線保險);其他改進版出場照舊。11/27~12/16 主導$ 12 檔 +489,832 → +511,720、0 天變差
IMP_PART_S = 30.0   # 2026-12-15 01:53 改進版進場單部分成交幾秒後取消剩下的
IMP_NL_PBA = 0.8   # 2026-12-20 13:32 使用者「改」:新多曾漲 ≥0.8% 後回到進場價 → 回本加碼(同 v1zk_live.IMP_NL_PBA;None = 關)
IMP_BE_S = 4.0   # 2026-12-19 12:16 使用者「要保本 改」:改進版做空曾賺到 4% 後,停損移到成本(程式盯 + 元大條件單一起改;同 v1zk_live.IMP_BE_S)
IMP_TS_S = (2.5, 1.5)   # 2026-12-28 12:19 使用者「改 只改主導$」(「怎樣保本最好」):改進版做空曾賺到 2.5% → 停損從成本 +3% 縮到成本 +1.5%(往上取到升降單位;程式盯 + 元大條件單);只在中繼(主導$),v1zk_live 回測 / 虛擬A 不套。20 天 0 誤砍(沒動到任何一筆)、12/28 中磊 −10,374 → −5,543;None = 關
IMP_NS_WARN_GAIN = 1.0   # 2026-12-21 10:55 使用者「改」:新空 10 分警訊回本出 要曾浮贏 ≥ 1% 之後漲回進場價才出(同 v1zk_live.IMP_NS_WARN_GAIN);None = 舊版(跌回進場價就出)
IMP_SHORT_TP_S = 6.0   # 2026-12-19 12:13 使用者「照建議」:改進版做空(原空 / 新空 / 速空)停利 4% → 6%(新多、元三 / 強三照 IMP_SHORT_TP 4%;同 v1zk_live.IMP_STP_S)
IMP_SHORT_SL, IMP_SHORT_TP = 3.0, 4.0   # 2026-12-15 00:52 使用者「改這個」:改進版做空出場改成「停損 3%、固定停利 4%、其他抱到 13:20」(Kb 轉向 / 10 分 Kb / 30 分未啟動 / 收盤離 Ka / 走 4% 回 1% 全拿掉;停損不套無量暫緩)。120 筆空單 14 天 +48,884 → +182,972
IMP_LONG_HIGH = 5.0   # 2026-12-14 23:41 使用者「解鎖改 我們現在只有針對改進版」:改進版做多上限 +7% → +5%(同 v1zk_live.IMP_LHI;14 天 +5%~+7% 做多 15 筆 4 贏 −20,339)
IMP_LONG_LOW = -7.5   # 2026-12-19 09:28 使用者「改」(做多不能離跌停很近):−9.5% → −7.5%(同 v1zk_live.IMP_LLOW)
IMP_FAST_LONG_HIGH = 6.0   # 2026-12-19 10:54 使用者「改這樣」:速多上限 +6%(同 v1zk_live.IMP_FAST_LHI)
IMP_NEW_LONG_HIGH = 7.0   # 2026-12-19 09:28 新多上限 +7%(回測 v1zk_live 新多本來就到 ±7%;原本實盤一律擋 +5% → 對齊回測)
IMP_SHORT_LOW, IMP_SHORT_HIGH = -7.0, 6.5   # 2026-12-19 09:28 做空 −7%~+6.5%(同 v1zk_live.IMP_SHORT_MAX)
# 2026-12-13 15:27 改進版做多最低到昨收 −9.5%(同 v1zk_live.IMP_LLOW;±7% 外只認爆量紅 K,由通知端判)
IMP_LOT_CAP = 200000   # 2026-12-22 21:37 使用者「先改20萬分級」:回 20 萬分級(≤ 66.6 元 3 張、≤ 100 元 2 張、≤ 200 元 1 張、> 200 元超額 1 張)(19:31 曾改 25 萬能買幾張)
NS_RETRY_S, NS_RETRY_GAP = 30, 5   # 2027-01-02 19:53 使用者「要再發送 以30秒為限 再沒有 就不再做」:做空(新進場 / 加碼)被元大 21352(無券)退 → 每 5 秒再送一次,第一次送出後 30 秒還是沒券 → 這檔今天不再做空
IMP_FILL_WAIT = 60   # 2026-12-17 14:13 使用者「好 就60秒」「改」:改進版進場單(自動 / 拖曳)送出 60 秒還沒成交完 → 取消剩下的(已成交的照常接手);逐筆模擬 11/27~12/16 全部 347 筆 60 秒內成交,擋「掛著很久才突然成交」
SSM_RUSH_PCT = 1.5   # 2026-12-23 15:42 使用者「我覺得急殺 改1.5%比較穩」「比較可能可以做到」(全新 重掛 301.0 → 299.5,19 天逐筆模擬一樣只全新 1 筆、每張 +30,849、誤判 0);原 14:56 使用者「急殺 1%」:時時監控版進場遇急殺 / 急拉,重掛在訊號價 ±1%(中繼 ssm_rush_tick 判定;19 天逐筆模擬 251 筆只全新 1 筆用到,誤判 0)
IMP_CHASE = 0.5   # 2026-12-13 18:48 使用者「改」(找漏洞 1):改進版拖曳下單現價比訊號價不利超過 0.5% 就不追
IMP_PT, IMP_PP, IMP_ACT, IMP_KBN = 4.0, 1.0, 0.5, 10   # 走 4% 回 1%、啟動 +0.5%、Kb 沒轉 10 分鐘


def tick_size(p):
    """台股升降單位"""
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5


def px_tick(v, ref):
    """2026-11-22 使用者「手動加碼之後 價格也可能出現這樣 也照合理價位寫」:停利 / 停損價取到升降單位(和模擬器 _pxr / 引擎通知 / 手機 pxTk 同一套):
       比進場(均價)高 → 往上取、比進場低 → 往下取(價格碰到那個價位才算到);一樣高就取最近的。0 / None 照回"""
    if not v: return v
    t = tick_size(v)
    if v > ref + 1e-9:
        r = math.ceil(v / t - 1e-6) * t
        if tick_size(r) != t: r = math.ceil(v / tick_size(r) - 1e-6) * tick_size(r)
    elif v < ref - 1e-9:
        r = math.floor(v / t + 1e-6) * t
        if tick_size(r) != t: r = math.floor(v / tick_size(r) + 1e-6) * tick_size(r)
    else:
        r = round(v / t) * t
    return round(r, 2)


def limit_down(ref):
    """2026-12-15 跌停價 = 昨收 × 0.9 往上取到升降單位;沒昨收回 0"""
    if not ref or ref <= 0: return 0.0
    v = ref * 0.9; t = tick_size(v); ld = math.ceil(v / t - 1e-6) * t
    if tick_size(ld) != t: ld = math.ceil(v / tick_size(ld) - 1e-6) * tick_size(ld)
    return round(ld, 2)


IMP_FINAL_SL = 8.5   # 2026-12-19 09:36 使用者「停損點最遠到 改設+-8.5%好了 這樣稍微放心點」(09:32 原 ±9%):改進版(含元三 / 強三改進版接管)做多跌到昨收 −9%、做空漲到 +9% 一律出場(不套無量暫緩);條件單停損也不超過這條線


def final_guard(ref, d):
    """2026-12-19 最終停損線:做多 = 昨收 −9% 往上取到升降單位(和「跌停 + 3 檔」取比較近的那條),做空 = 昨收 +9% 往下取(和「漲停 − 3 檔」取比較近的);沒昨收回 0"""
    g = lim_guard(ref, d)
    if not ref or ref <= 0: return g
    v = ref * (1 - IMP_FINAL_SL / 100 * d); t = tick_size(v)
    f = round((math.ceil(v / t - 1e-9) if d > 0 else math.floor(v / t + 1e-9)) * t, 2)
    if not g: return f
    return max(g, f) if d > 0 else min(g, f)


def lim_guard(ref, d, n=3):
    """2026-12-15 00:00 使用者「解鎖改」:改進版停損不能比「跌停價 + n 檔」低(做多)/ 不能比「漲停價 − n 檔」高(做空);回那條線(沒昨收回 0)"""
    if d > 0:
        ld = limit_down(ref)
        if not ld: return 0.0
        x = ld
        for _ in range(n): x = round(x + tick_size(x), 2)
        return x
    lu = limit_up(ref)
    if not lu: return 0.0
    x = lu
    for _ in range(n): x = round(x - tick_size(x - 1e-9), 2)
    return x


def limit_up(ref):
    """2026-11-02 漲停價 = 昨收 × 1.1 往下取到升降單位;沒昨收回 0"""
    if not ref or ref <= 0: return 0.0
    v = ref * 1.1; t = tick_size(v); lu = math.floor(v / t + 1e-6) * t
    if tick_size(lu) != t: lu = math.floor(v / tick_size(lu) + 1e-6) * tick_size(lu)
    return round(lu, 2)


def fb_price(sig, d, ref=0.0, pct=1.0):
    """2026-11-08 16:09 使用者「改」:進場補單的限價 = 訊號價往不利方向 pct%(做多往上、做空往下),取到升降單位(做多往下取、做空往上取 → 不超過 pct%);
       超過漲停 / 跌停就用漲停 / 跌停"""
    v = sig * (1 + d * pct / 100); t = tick_size(v)
    px = math.floor(v / t + 1e-6) * t if d > 0 else math.ceil(v / t - 1e-6) * t
    if ref and ref > 0:
        lu = limit_up(ref); ld = ref * 0.9; tl = tick_size(ld); ld = math.ceil(ld / tl - 1e-6) * tl
        px = min(px, lu) if d > 0 else max(px, ld)
    return round(px, 2)


def close_side(d):
    return "B" if d < 0 else "S"

def shift(p, ticks):
    """價格往上(+)/ 往下(−)移 ticks 檔
    2026-11-21 使用者「全改」(檢查 輕b):原本用浮點數一檔一檔加,跨過升降單位邊界時累積誤差會算出不合法的價格
      (shift(49.9, 3) → 50.05、shift(99.8, 3) → 100.1,元大會拒單)→ 改用 Decimal 精確算(每一檔照當下價位的升降單位)"""
    v = Decimal(str(round(float(p), 2)))
    for _ in range(abs(ticks)):
        if ticks > 0: v += Decimal(str(tick_size(v)))
        else: v -= Decimal(str(tick_size(v - Decimal("0.001"))))   # 往下:用「下面那一檔」的升降單位(50.00 往下是 49.95)
    return float(v)


IDLE, ENTERING, HOLDING, EXITING, HALT = "空閒", "進場中", "持倉中", "平倉中", "停止"
RE_CODE = re.compile(r"\b(\d{4,6})\b")
# 2026-10-29 稽核 #7:價格可能帶千分位(1,035.00),原本 [\d.]+ 會只抓到「1」→ 改成 [\d,]+(?:\.\d+)?,用 num() 去掉逗號
RE_TPSL = re.compile(r"停利\s*([\d,]+(?:\.\d+)?)\s*停損\s*([\d,]+(?:\.\d+)?)")
RE_PX_END = re.compile(r"([\d,]+(?:\.\d+)?)\s*$")      # 標題最後的進場價
RE_BAR = re.compile(r"^\s*(\d{1,2}:\d{2})")            # 2026-10-29 稽核 #3:通知內容開頭的 K 棒時間(例如「09:05 多✓ · …」)
RE_JUDGE = re.compile(r"判[一二三四五六七八九十]")   # 2026-11-11 00:20 判六上線(使用者「把判六啟動 加入明天進場行列」:照通知自動下單);2026-11-10 加觀察版判六
_RE_JUDGE_OLD = re.compile(r"判[一二三四五七]")   # 2026-11-05 加判五;2026-11-09 加判七(15:28 使用者「判七 解凍上線」:照通知自動下單)
EXIT_KINDS = ("loss", "profit", "exit")


def num(s):
    return float(str(s).replace(",", ""))


def code_of(title):
    """通知標題裡的股票代碼(跟 on_signal 同一種取法;2026-10-29 稽核 #4 接回改用這個精確比對,不用 `c in title` 子字串)"""
    m = RE_CODE.search(title or "")
    return m.group(1) if m else None


def judge_of(body):
    m = RE_JUDGE.search(body or "")
    return m.group(0) if m else None


# 2026-12-06 使用者「主導只用前14個 解鎖 改 虛擬不變」:通知 → 細分判別式代號(和 recon.rs_of / engine_log.sub_rs 同一套關鍵字)
RS_SUB_KW = (("一", "急彈空", "一2"), ("三", "判新", "三2"), ("七", "極端", "七2"), ("七", "大跌", "七3"), ("六", "恐慌翻紅", "六4"),
             ("六", "強回", "六5"), ("六", "多 強勢", "六6"), ("六", "多 強者", "六7"), ("十", "開高走低", "十2"))
RE_SHORT_BAR = re.compile(r"(^|\s)\d\d:\d\d 空(\s|·|$)")


def rs_key(judge, body):
    """判一 + 急彈空 → 一2、判三 + 判新 → 三2 …;判六做空 = 六3;看不懂回 ''"""
    r = (judge or "").replace("判", "", 1) if (judge or "").startswith("判") else ""
    b = body or ""
    for base, kw, sub in RS_SUB_KW:
        if r == base and kw in b: return sub
    if r == "六" and RE_SHORT_BAR.search(b): return "六3"
    return r


def minutes_of(s):
    """'HH:MM' / 'HH:MM:SS' / '2026/10/29 下午 01:05:02' / 'HHMMSS' → 一天的第幾分鐘;看不懂回 None"""
    s = str(s or "")
    m = re.search(r"(\d{1,2}):(\d{2})", s)
    if m:
        h = int(m.group(1))
        if "下午" in s or "PM" in s.upper():
            h = h + 12 if h < 12 else h
        elif ("上午" in s or "AM" in s.upper()) and h == 12:
            h = 0
        return h * 60 + int(m.group(2))
    m = re.fullmatch(r"\s*(\d{2})(\d{2})(\d{2})?\d*\s*", s)
    if m and int(m.group(1)) < 24:
        return int(m.group(1)) * 60 + int(m.group(2))
    return None
FORCED = "強三"
def lot_tier_qty(px, cap=250000):   # 2026-11-17 23:45 🔓→🔒 鐵律 ⑤(使用者「依照多空上限金額 能買幾張算幾張」→「解鎖改」):每筆照多空上限(cap,最多 25 萬)能買幾張就買幾張;一張就超過上限 = 超額另外管
    """2026-11-11 16:43 張數分級:≤ 80 元 最多 3 張且 ≤ 16 萬;80~250 元 最多 2 張且 ≤ 25 萬;至少 1 張(超過 250 元一張 > 25 萬 = 超額,另外管)"""
    px = float(px or 0)
    if px <= 0: return 1
    cap = min(float(cap or 250000), 250000.0)
    return max(1, int(cap // (px * 1000)))   # 2026-11-14 00:55 🔓→🔒 鐵律 ⑤ 改「不分級」(使用者「如果購買不分級呢」→「解鎖 改」):每筆 25 萬能買幾張就買幾張(原 ≤80 元最多 3 張 ≤16 萬、80~250 元最多 2 張);超過 250 元一張 > 25 萬 = 超額,另外管
def tier321(px, cap=150000):   # 2026-11-30 16:37 🔓→🔒 使用者「解鎖 改」鐵律 ⑤ 15 萬分級(lot_mode 3「分級縮」;模擬器 alloc NEW / 手機 judge.js qty 同一套)
    """≤ 50 元 3 張、50~75 元 2 張、75~150 元 1 張;> 150 元 = 超額(回 0)。多空上限比較小時再縮到上限內(至少 1 張;一張就超過上限 = 超額)"""
    px = float(px or 0)
    if px <= 0: return 1
    if px > TIER_MAX_PX or (cap and px * 1000 > float(cap) + 1e-6): return 0
    c = float(cap) if cap else 150000.0   # 2026-12-04 14:44 🔓→🔒 使用者「解鎖 改 照比例」:分級照多空上限比例 —— 一張 × 3 ≤ 上限 → 3 張、× 2 ≤ 上限 → 2 張、× 1 ≤ 上限 → 1 張、一張 > 上限 = 超額(15 萬 = 50/75/150 元;20 萬 = 66.7/100/200 元;25 萬 = 83.3/125/250 元)
    n = 3 if px * 3000 <= c + 1e-6 else 2 if px * 2000 <= c + 1e-6 else 1   # 原:3 if px <= 50 else 2 if px <= 75 else 1(固定 15 萬)
    return max(1, min(n, int(float(cap) // (px * 1000)))) if cap else n
TIER_MAX_PX = 250.0   # 分級縮:一張 > 多空上限 = 超額(照比例;最多 25 萬 = IRON_CAP_MAX)   # 2026-12-04 14:44 照比例 200 → 250(上限由多空上限決定)   # 2026-12-04 14:31 🔓→🔒 使用者「解鎖 改」(6 檔、200 元;報酬風險比 / 資金使用率最好):150 → 200 元(多空上限 20 萬時 150~200 元 1 張)
IRON_FAV = 7.0   # 2026-11-25 使用者「統一定義 所有進場 做多範圍 -5%到+7% 做空範圍-7%到+5%」「包含 手動進場 強制進場」:有利方向最遠 7%、不利方向最遠 IRON_PCT 5%
IRON_PCT, IRON_MOVE, IRON_FROM, IRON_TO, IRON_TO_SIG, IRON_BRX_L, IRON_BRX_E = 5.0, 6.5, "09:30", "12:30", "12:32", 1.5, 0.15   # 鐵律 ③ 09:30(23:38 曾改 09:15,23:49 使用者「改成9點30分進場 解鎖改」改回)
GH_FROM, GH_TO_SIG, GH_TO_RECV = "09:01", "09:29", "09:31"   # 2026-12-05 🔒 鐵律 ③ 例外只給十2「開高走低」(使用者 12/05 00:14「解鎖 改」;判別式任務 #49):訊號那根 09:01~09:29、收到最晚 09:31(09:29 那根 09:30 收完才推,留 1 分鐘);其他判別式照 09:30~12:30
OVER_END_M = int(IRON_TO[:2]) * 60 + int(IRON_TO[3:]) + 10   # 2026-11-26 使用者「全改」(稽核 7)「超額補進有10分鐘 所以應該12.39分.59秒止」:超額 / 太晚補進場最晚 = 訊號 12:30 + 10 分鐘(12:40:00 起不補)
IRON_CAP_MAX = 250000   # 2026-11-11 22:46 使用者「最多上限改25萬」:多空上限(設定檔 / 主導機)最多 25 萬   # 原 500000 # 2026-11-11 22:35 使用者「改 1 2 3 4 5」 4:設定檔的多空上限最多 50 萬(和主導機能設的範圍一樣)
IRON_EXIT, JUDGES_ALL = "13:24", ("判一", "判二", "判三", "判四", "判五", "判六", "判七", "判八", "判九", "判十")   # 2026-11-18 23:35 加判十   # 2026-11-14 15:14 加判八;17:58 加判九   # 2026-11-11 22:25 使用者「改13」:設定檔的開關不能關掉鐵律保護   # 2026-12-17 13:38 🔓→🔒 使用者「解鎖改」:鐵律收盤平倉 13:20 → 13:24(13:25 起收盤集合競價;改進版 11/27 起 14 天主導$ 12 檔 +483,681 → +489,832)
RE_IRON_EXIT = re.compile(r"超過?\s*[\d.]+\s*%|總停損|移動停損利|總平|移平|反轉平|鐵律|強制平倉")   # 2026-11-23 加 ⑨ 反轉平
#    # 2026-11-11 22:47 使用者「總停損 =總平 移動停損利=移平」:加短名 總平 / 移平   # 2026-11-11 21:34 鐵律平倉(含引擎平倉通知標題):有權取消手動預掛、立即平
IRON_MTSL_EX = {"判五": 4.0}   # 2026-11-15 01:07 🔓→🔒 鐵律 ⑥ 例外(使用者「解鎖 改」):判五移平 4%(私人庫 rs_env IRON_MTSL_EX 同一套)
IRON_CAP, IRON_AMOUNT, IRON_MTSL = 250000, 5000000.0, 3.0   # ⑥ 2026-11-13 02:37 🔓 使用者「解鎖 改」:改用股價、3%(2026-11-12 08:34 3 → 3.5)   # ⑤ IRON_CAP = 固定張數模式(cap=0)時的一張上限;2026-11-11 22:24 使用者「針對 2項 改鐵律」:一張上限改以主導機多空上限為準,不再固定最多 25 萬   # 原:一張上限 25 萬(超過 = 超額)、一天總額度 500 萬   # 鐵律(2026-11-11 15:42),見 __init__
MANUAL = "元三"      # 2026-10-28 使用者:在元大(投資先生)自己下的單,成交後交給判三管


def why_short(title, cap):
    """2026-11-13 不進場原因 → 通知上的短字"""
    m = next((x for x in cap if f"不進場 {title}:" in x), None)
    if not m:
        return "太晚" if any("太晚了先記著" in x for x in cap) else ""
    r = m.split(f"不進場 {title}:", 1)[1]
    if r.startswith("缺資料:"): return re.split(r"[(,(;;]", r)[0].strip()[:14]   # 2026-11-26 缺資料改擋:通知上寫「缺資料:X」
    for k, v in (("不管的名單", "留倉不管"), ("超額", "超額"), ("太晚", "太晚"), ("已經過", "太晚"), ("不能空", "不能空"), ("昨收", "超過±5%" if "超過 ±" in r else "沒昨收"),
                 ("不夠 1 張", "額度不夠"), ("額度", "額度不夠"), ("已經進場過", "已進過"), ("順序不合理", "訊號價不合理"), ("不在停利", "價格已過停利停損"), ("即時價", "沒報價"), ("緊急停止", "緊急停止"), ("時段", "過了時段")):
        if k in r: return v
    return re.split(r"[(,:(]", r)[0].strip()[:10]


SSM_AUTO = True   # 2026-12-30 23:17 使用者「現在把 主導$ 從虛擬A 改成用 虛擬C」→「照這樣改,明天上線」:時時監控版自動下單再打開(新進場要虛擬C 有選,見 MIX_LIVE)   # 原 False: 2026-12-24 13:32 使用者「把主導跟虛擬B 交換 主導=改進版真實交易 虛擬B=時時監控版 虛擬A=改進版虛擬」:時時監控版改回只算虛擬(App 虛擬B),不下單   # 原 True: 2026-12-22 20:00 使用者「明天上線的是時時監控版」「直接自動下單」:時時監控版(引擎 ssm_live → engine_data/ssm_log)由中繼 ssm_auto_tick 自動進場 / 條件出場 / 加碼;停損 3%、最終停損 ±8.5%、13:24 由 trader 管、沒有固定停利
MIX_LIVE = True   # 2026-12-30 23:17 使用者「主導$ 改用 虛擬C」:改進版(imp_auto_tick)和 時時監控版(ssm_auto_tick)兩條自動下單同時開,每筆新進場先比對引擎寫的 engine_data/mix_log/<日>_virt.json(虛擬C 這輪選的進場卡,同來源 / 同檔 / 同方向 / 同訊號分鐘)
#   有選才送單;還沒算到 → 等(到 IMP_AUTO_LATE 前);沒選 → 不做(記 why)。出場 / 加碼照各自那一套;App 進場檔數、500 萬、停進、全平照舊。False = 回到各自照自己的訊號
IMP_AUTO = True   # 2026-12-24 13:32 使用者「主導=改進版真實交易」:改進版自動進場恢復(主導$)   # 原 False: 2026-12-22 20:00 時時監控版接手,改進版自動進場關(改回 True 就恢復)   # 原 True: 2026-12-17 13:49 🔓 使用者「照主導 $. 解鎖 改」:改進版通知由中繼自動進場(主導$:同時上限照 max_pos(App 進場檔數,鐵律 ⑩ ≤ 12)、超額扣 1、
                 #   一張 ≤6.6 萬 3 張 / ≤10 萬 2 張 / ≤20 萬 1 張、>20 萬超額 ≤40 萬 1 張且持倉 <4 檔且同時只 1 筆超額、總額 500 萬);走 force_enter(mode=imp)同一套出場;
                 #   停進(TRADE_MAX_LOSS)/ 全平(killed)/ 最後進場時間照擋;判別式(判一~判十)自動進場仍由 AUTO_OFF_ALL 鎖著
IMP_AUTO_BUDGET = 5000000   # 主導$ 總額
IMP_AUTO_LATE = 120   # 通知送出超過幾秒才讀到 → 不追(價格可能跑了)
AUTO_OFF_DAYS = {"2026-12-09"}   # 2026-12-08 使用者「明天程式進場全部關閉 只出訊號跟通知 不能自動交易」
AUTO_OFF_ALL = True   # 2026-12-08 使用者「不是只有明天 以後都一樣不准自動交易進場 除非我又說開通了 但是強制進場跟手動進場還是要受程式監控」
                      #   True = 不管 bridge.env TRADE_AUTO,一律不自動進場(訊號 / 通知照發;強制進場、手動單元三照收、照停損停利 / 13:20 監控)。使用者說「開通」才改 False


class Trader:
    ZP_WIN = 20000.0   # 2027-01-02 22:03 使用者「暫時把這些先加回去」:實盤帳面平倉恢復。原 0.0 2027-01-01 13:02 使用者「改」拿掉實盤帳面平倉(虛擬C 24 天模擬:116 次觸發 幫 10 次 +11,200、害 95 次 −308,800,合計 −297,600);0 = zp_check 整個不跑(賺平 / 浮平 / 浮贏回落平最賺 / 浮贏消退都關)。原 20000.0 2026-12-28 11:51 使用者「改 只改主導$」「虛擬A 還是照舊」:賺平(判別式任務 #13,11/27 使用者「2萬啟動 平 贏最多那筆 扣除後 再觸發 再平 最多那筆 如此反覆 2萬只計當沖 不包含已經平倉」)——
    #   只在元大真實部位(主導$)做:還開著的當沖部位帳面合計(現價、扣手續費 / 稅;已平倉不算、留倉不算)≥ ZP_WIN → 平掉帳面賺最多的那一檔,平完再看,反覆;0 = 關。
    #   改進版回測 / 虛擬A(v1zk_live)不套。20 天回測:少賺 213,549、輸的天數不變(1 天 −80);12/28 V 轉日少輸 17,678
    ZP_FADE_BLOCK = True   # 2026-12-28 13:59 使用者「改」(#15 浮平啟動後暫停不利方向進場):浮平觸發後,當時部位的方向(做多 / 做空)改進版自動新倉當天都不進;加碼不擋、App 手動強制進場不擋;只做主導$。
    #   20 天(以賺平 + 浮平為基準)再少賺 97,106、擋 39 筆(贏 34 輸 5)、輸的天數不變(1 天 −80);12/28 −2,757 → +9,479(擋大聯大 / 楠梓電 / 所羅門)
    ZP_NOREV = True   # 2026-12-29 01:37 使用者「改」:被浮贏回落平最賺 / 浮贏消退 / 浮平收掉的股票,當天不開反方向的改進版新倉(v1zk_live.IMP_ZP_NOREV)
    ZP_FADE_BLK2 = True   # 2026-12-28 22:44 使用者「先改」:浮平條件成立(有賺 2 檔以上的部位)就擋同方向新倉,不管個股 PT 有沒有讓它平
    ZP_MID = (15000, 12000)   # 2027-01-02 22:03 使用者「暫時把這些先加回去」:恢復。原 None 2027-01-01 13:02 使用者「改」拿掉實盤帳面平倉(虛擬C 24 天模擬:116 次觸發 幫 10 次 +11,200、害 95 次 −308,800,合計 −297,600)。原 (15000, 12000) 2026-12-28 19:06 使用者「改」:開著部位帳面今天曾 ≥ 1.5 萬、回到 ≤ 1.2 萬 → 只平帳面最賺那一檔(一天一次、不看大盤);None = 關
    ZP_SMALL = (10000, 7000)   # 2027-01-02 22:03 使用者「暫時把這些先加回去」:恢復。原 None 2027-01-01 13:02 使用者「改」拿掉實盤帳面平倉(虛擬C 24 天模擬:116 次觸發 幫 10 次 +11,200、害 95 次 −308,800,合計 −297,600)。原 (10000, 7000) 2026-12-28 18:51 使用者「改」浮贏消退:開著部位帳面今天曾 ≥ 1 萬、之後回到 ≤ 7 千 → 帳面賺 ≥ 2 檔的全平(一天一次、不看大盤);None = 關
    ZP_GATE = (2.0, 0.20)   # 2026-12-28 18:16 使用者「改」:賺平 / 浮平只在大盤極端時啟動(空單為主:加權離今高 ≥ 2% 且寬度 ≤ 20%;多單為主:離今低 ≥ 2% 且寬度 ≥ 80%);None = 一直開
    ZP_FADE = 0.25   # 2026-12-28 12:02 使用者「改」(「扣除最賺 回到15000 贏2檔以上者全平」= 判別式任務 #14 浮平):賺平啟動後,開著部位帳面從最高(賺平平掉那檔的帳面從最高扣掉)回落 25% →
    #   帳面賺 ≥ 2 檔的部位全部平倉(沒賺 / 不到 2 檔照原規則續抱),最高改從剩下的重算;只做主導$;None / 0 = 關。20 天(和賺平一起):再少賺約 21 萬、輸的天數不變;12/28 −35,262 → −2,757
    SL_KILL_PH = True   # 2026-12-15 17:53 使用者「改1」:停損不讓位給手動預掛(取消預掛再平;測試舊讓位行為時關掉)
    Y3_IMPX = True   # 2026-12-15 15:59 元三 / 強三改照改進版停損停利出場(測試舊判三行為時關掉)
    IRON_LOTS = True   # 鐵律 ⑤(測試舊案例用固定張數時才由 test_trader.py 關掉;bridge.env 沒有開關)
    def __init__(self, cfg, gateway, log, now):
        """gateway:send(code, mkt, side 'B'/'S', qty 張, price, order_type, tif, tag, price_flag ' '限價 / H 漲停 / L 跌停) -> 委託書號或 None;cancel(order_no, code)
           place_oco(code, mkt, dir, 張, 停利價, 停損價)(結果從 on_strategy_reply 回來);delete_oco(策略編號)
           now():回傳台灣時間 datetime"""
        self.cfg, self.gw, self.log, self.now = cfg, gateway, log, now
        self.enabled = cfg.get("TRADE_ENABLE", "0") == "1"
        # 2026-10-28 18:34 使用者「改」(先只開元三):TRADE_ENABLE = 總開關(會不會送真單);TRADE_AUTO = 照手機判一二三通知自動進場(預設 0 = 關)。
        #   AUTO=0 時:不自動進場;元三(手動單接管)、手機長按強三 / 強平、已有部位的停利 / 停損 / ±6.5% / 13:20 平倉照常
        self.auto = cfg.get("TRADE_AUTO", "0") == "1"
        # 2026-12-08 使用者「明天程式進場全部關閉 只出訊號跟通知 不能自動交易」:列在 AUTO_OFF_DAYS 的日子自動進場關(引擎 / 手機通知照發;
        #   元三、手機強三 / 強平是使用者自己按的,照舊)。要恢復:把日期拿掉(或過了那天自動恢復)
        self.auto_off_day = ""
        try:
            _d = now().strftime("%Y-%m-%d")
            if self.auto and (AUTO_OFF_ALL or _d in AUTO_OFF_DAYS): self.auto = False; self.auto_off_day = _d; log(f"[交易] 使用者指定(2026-12-08 起,說「開通」才恢復):自動進場關閉,只出訊號跟通知;強制進場 / 手動單照常監控")
        except Exception: pass
        self.qty = int(cfg.get("TRADE_QTY", "1"))
        # 2026-10-30 10:16 使用者「和桐 是程式自己下單的 … 照25萬上限 應該成交14張 可是卻只交易一張」:自動進場張數 = 多空上限 ÷ 一張(和手機 / 通知同一套),
        #   TRADE_CAP 沒設就用 ENGINE_CAP(25 萬);TRADE_CAP=0 才回到固定 TRADE_QTY 張
        self.cap = int(float(cfg.get("TRADE_CAP", cfg.get("ENGINE_CAP", "250000")) or 0))
        self.max_pos = int(cfg.get("TRADE_MAX_POS", "0"))          # 2026-10-28 使用者「開放同時可以五檔股票在線 強制進場不在受限範圍內」
        # 2026-10-31 03:55 使用者「改 10」(16 天回測:同時 2 檔 +72,395、5 檔 +212,220、10 檔 +338,404、不限 +371,487;超過 10 檔是一天 490 萬先用完):
        #   預設 10;bridge.env 還是以前設的 2 或 5(10/29 開自動交易時 2、10/28 的 5)也當 10,不用動桌機檔案;要別的數字就寫成 2、5 以外的值
        # 2026-11-04 22:20 使用者「不用固定這10檔 反正買到不能買為止就好」:預設 0 = 不限檔數,只看 500 萬額度(已成交 + 漲停預留);bridge.env 舊的 2 / 5 / 10 也當不限
        #   19 天額度版(判一~四、判四 OBV40 2.5%):10 檔 +529,419 → 不限 +543,756(判四 115 → 122 筆),輸的日子一樣只有 10/28
        if self.max_pos in (2, 5, 10): self.max_pos = 0
        # 2026-12-02 19:51 🔓→🔒 鐵律 ⑩(使用者「加一條鐵律 所有判別式進場 同時最多只能三筆」→「四筆最好」→「解鎖 改」):判別式自動進場同時最多 4 檔(強制進場不佔名額、不受限);設定檔 0 / 更大 一律收回 4
        # 2026-12-03 21:39 🔓→🔒 使用者「4檔改六檔 解鎖改」:上限 4 → 6
        if self.max_pos <= 0 or self.max_pos > IRON_MAX_POS: self.max_pos = IRON_MAX_POS
        self.max_loss = float(cfg.get("TRADE_MAX_LOSS", "20000"))
        # 2026-10-31 使用者「加一道虧到多少就全部平倉」→「改 5 萬」:當天 已平倉 + 持倉帳面 虧到 TRADE_KILL_LOSS 就全部平倉、今天不再自動進場(強制進場照收);0 = 關
        #   16 天回測(判一二三四、同時 10 檔):5 萬一次都沒觸發;3 萬會在 10/20 09:31 帳面 −30,378 鎖死(收盤本來 +36,265),所以只當意外保險
        self.kill_loss = float(cfg.get("TRADE_KILL_LOSS", "50000"))
        # 2026-10-31 使用者「再設一個 浮輸一萬 二萬 三萬 四萬 五萬 的通知」:當天(已平倉 + 持倉帳面)虧到每一級各推手機一次(一天一次,重開還記得)
        # 2026-10-31 使用者「如果贏錢超過一萬呢」→「要有慶祝的通知」:當天合計賺到每一級各推一次慶祝通知(一級比一級熱鬧;只通知,不影響交易)
        self.win_alerts = sorted({float(x) for x in re.split(r"[,\s]+", str(cfg.get("TRADE_WIN_ALERTS", "10000,20000,30000,40000,50000,60000,70000,80000,90000,100000"))) if x.strip().replace(".", "", 1).isdigit() and float(x) > 0})
        self.loss_alerts = sorted({float(x) for x in re.split(r"[,\s]+", str(cfg.get("TRADE_LOSS_ALERTS", "10000,20000,30000,40000,50000"))) if x.strip().replace(".", "", 1).isdigit() and float(x) > 0})
        # 2026-10-31 使用者「改 C」(進場一定成交):進場先掛 IOC(讓 TRADE_SLIP_TICKS 檔);元大回報 IOC 結束還有沒成交的張數 →
        #   現價還在訊號價 ±TRADE_MAX_DEV_PCT 內、13:10 前、沒觸發全部平倉 → 剩下的張數改掛漲停買 / 跌停賣(ROD,保證成交,只補一次);0 = 關(照舊沒成交就放棄)
        self.entry_fallback = cfg.get("TRADE_ENTRY_FALLBACK", "1") == "1"
        self.fb_pct = float(cfg.get("TRADE_FALLBACK_PCT", "1") or 1)   # 2026-11-08 16:09 補單限價離訊號價 %   # 2026-10-26 使用者「改。當天虧 20,000 就停止進場」(原 3000)
        # 2026-10-27 使用者:一天買 + 賣成交金額上限(元大額度 500 萬留緩衝 490 萬);自動進場前算這筆一進一出要用多少,不夠就少掛幾張、連 1 張都不夠就不進;
        #   進場委託被拒(額度 / 金額)→ 少 1 張再掛,一直退到 1 張還被拒才放棄。強制進場不看這個(使用者:元大自己會擋)
        self.max_amount = float(cfg.get("TRADE_MAX_AMOUNT", "5000000"))
        # 2026-10-31 14:57 使用者「490萬 改成500萬」:預設 500 萬;bridge.env 還是以前寫的 4900000 也當 500 萬(不用動桌機檔案)
        if self.max_amount == 4900000: self.max_amount = 5000000
        self.judges = set(x.strip() for x in cfg.get("TRADE_JUDGES", "判一,判二,判三,判四,判五,判六,判七,判八,判九,判十").split(",") if x.strip())   # 2026-10-31 預設加判四(使用者「判四 … 真正的下單也啟動 自動平倉機制也啟動」);bridge.env 有寫 TRADE_JUDGES 的要自己加
        if self.judges == {"判一", "判二", "判三"}: self.judges.add("判四")
        if self.judges == {"判一", "判二", "判三", "判四"}: self.judges.add("判五")   # 2026-11-05 使用者「完整上線」判五:bridge.env 寫的是判一~四(舊預設)= 沒特別排除 → 一樣加判五   # bridge.env 還是舊範本那行(判一,判二,判三)= 沒特別排除 → 一樣加判四;要排除就寫成別的(例如 判一,判二,判三,-)
        if self.judges == {"判一", "判二", "判三", "判四", "判五", "判七"}: self.judges.add("判六")   # 2026-11-11 00:20 判六上線:bridge.env 寫的是舊預設(一~五 + 七)= 沒特別排除 → 一樣加判六
        if self.judges == {"判一", "判二", "判三", "判四", "判五", "判六", "判七"}: self.judges.add("判八")
        if self.judges == {"判一", "判二", "判三", "判四", "判五", "判六", "判七", "判八"}: self.judges.add("判九")   # 2026-11-14 17:58 判九上線(使用者「改」):舊預設(一~八)一樣加判九   # 2026-11-14 15:14 判八上線(使用者「判八 100% 先加入修改好」):bridge.env 寫的是舊預設(一~七)= 沒特別排除 → 一樣加判八
        if {"判一", "判二", "判三", "判四", "判五", "判六", "判七", "判八", "判九"} <= self.judges: self.judges.add("判十")   # 2026-11-18 23:35 判十上線(使用者「直接用9筆這一個 加入判十 明天直接上線 解鎖 改」):舊設定檔列滿判一~九 → 自動加判十
        self.slip = int(cfg.get("TRADE_SLIP_TICKS", "2"))          # 讓價檔數(確保成交)
        self.max_dev = float(cfg.get("TRADE_MAX_DEV_PCT", "0.5"))  # 現價離訊號價超過 % 就不追
        # 2026-11-03 12:08 使用者(晶豪科 257.50 超額沒進,跌到 250 以下也沒補)「改」:超額的進場訊號先記著,現價回到一張 ≤ 多空上限、還在停利 / 停損之間、
        #   這份判別式還沒發平倉通知、沒過最後進場時間 → 補進場一次(照當下價格,停利 / 停損照原訊號);0 = 關
        #   12:10 使用者「這種股票要加上 確認按鍵」:條件到了不自動下單,手機跳「確認補進場」(?trade=pos 的 redo),按了才進(act=redo)
        self.over_redo = cfg.get("TRADE_OVER_REDO", "1") == "1"
        # 2026-11-23 使用者(判別式聊天轉達)「所有的停損 都必須照真正的進場價來算」:判別式部位成交後停損價照元大成交均價重算(停損 % 照訊號價那份),
        #   「沒走」(訊號後 TRADE_NOMOVE_MIN 分鐘內、照成交均價算的最有利幅度 < TRADE_NOMOVE_PCT%)中繼自己盯(引擎照訊號價算的沒走通知照收,哪個先到先平)
        self.nm_judges = {x.strip() for x in cfg.get("TRADE_NOMOVE_JUDGES", "判二,判三,判八,判十").split(",") if x.strip()}
        self.nm_min = int(float(cfg.get("TRADE_NOMOVE_MIN", "45") or 45)); self.nm_pct = float(cfg.get("TRADE_NOMOVE_PCT", "0.3") or 0.3)
        # 2026-11-06 使用者「如果價格又回到原預計空的點位呢」→「改重啟一次」:因「太晚了」沒進的訊號先記著,
        #   N 分鐘內現價回到訊號價 ±TRADE_MAX_DEV_PCT 以內、還沒碰到停利 / 停損 → 自動補進場(0 = 關)
        self.late_redo_min = float(cfg.get("TRADE_LATE_REDO_MIN", "10"))
        self.late_wait = {}
        self.y3_post_delay = float(cfg.get("TRADE_Y3_POST_DELAY", "3"))
        self.y3_near = float(cfg.get("TRADE_Y3_NEAR_PCT", "1.5"))
        self.man_move = float(cfg.get("TRADE_MANUAL_MAX_MOVE_PCT", "6.5"))   # 2026-11-11 15:36 使用者「所有的判別式都需要受到 ±5% 進場限制跟 ±6.5% 的強力限制 沒有任何特殊可以例外」:元三 / 強三 8.5 → 6.5   # 2026-11-03 13:17 元三 / 強三離昨收 ±8.5% 強制平倉(判一~四照舊 ±6.5%);設成跟 TRADE_MAX_MOVE_PCT 一樣 = 回到原本
        self.j7_move = float(cfg.get("TRADE_J7_MAX_MOVE_PCT", "6.5"))   # 2026-11-11 14:17 使用者「做空 漲跌幅限制+-5% 停損+-6.5」→「做多做空都一樣 解鎖 全改」:判四 / 五 / 七 8% → 6.5%(和其他判別式一樣)
        self.ent_pct = float(cfg.get("TRADE_ENTRY_PCT", "5"))   # 同上:進場時現價離昨收超過 ±5% 不進(多空一樣;0 = 不看)   # 2026-11-11 10:40 判四 / 判五也用這條(使用者「判四判五 都跟判七一樣」→「解鎖 改」)   # 2026-11-09 判七空單強平線(離昨收 %);0 = 跟其他判別式一樣用 TRADE_MAX_MOVE_PCT
        self.mtsl = float(cfg.get("TRADE_MTSL_PCT", "3"));   # 2026-11-12 08:34 使用者「解鎖 改 3.5%」
        self._mc = {}; self._prot0 = None; self._prot_t = 0.0; self._br_warn = 0.0   # 2026-11-11 19:50 鐵律 ⑥ 移動停損利(Ka 從最有利點回頭 > 3% → 平倉)
        self.brx_l = float(cfg.get("TRADE_BRX_LOSS_PCT", "1.5")); self.brx_e = float(cfg.get("TRADE_BRX_DIFF", "0.15"))   # 2026-11-11 19:16 使用者「解鎖 改」:寬度反向停損(帳面虧 > 1.5% 且大盤上漲比例比進場時反向 ≥ 0.15 → 平倉)
        self.lot_tier = cfg.get("TRADE_LOT_TIER", "1") == "1"   # 2026-11-11 14:49 使用者「70 元以內 3 張、150 元以內 2 張、超過 150 元到 250 元 1 張」→「解鎖 都改」(超過 25 萬 = 超額照舊不做)
        self.force_to = cfg.get("TRADE_FORCE_TO", "12:30")   # 2026-11-11 15:38 強制進場也 09:30~12:30
        self.j_from = cfg.get("TRADE_JUDGE_FROM", "09:30"); self.j_to = cfg.get("TRADE_JUDGE_TO", "12:32")   # 同上「所有判別式 9:30 到 12:30 才能進場」(訊號 12:30 那根 12:31 才推,留 1 分鐘)
        self.y3_free_mv = self.man_move > 0
        self.force_block_pct = float(cfg.get("TRADE_FORCE_BLOCK_PCT", "5"))   # 2026-11-11 15:36 同上:強制進場也照 ±5%(多空都擋,原本只擋不利方向 6.5%)   # 2026-11-03 強制進場:跌超過這麼多 % 不給做多、漲超過不給做空(0 = 不擋)   # 2026-11-03 手動單進場時離 ±6.5% 不到這麼多(%)= 已經接近 → 不套 ±6.5%   # 2026-11-03 元三進場卡等分批成交併完再發(秒)
        self.over_wait = {}
        self.ov1_on = str(cfg.get("TRADE_OV1", "1")) != "0"   # 2026-12-07 超額單(測試舊情境可關)
        self.ov_hold = {}   # 2026-12-07 超額單讓位:{code: {it, at}} 等 OV1_YIELD_S 秒再進
        self.fill_wait = float(cfg.get("TRADE_FILL_WAIT", "8"))    # 自動進場(限價 IOC)送單後等成交回報幾秒
        # 2026-10-29 稽核 #5:IOC 等 fill_wait 秒沒回報 → 不馬上拿掉部位,改「等確認」再等 TRADE_CONFIRM_WAIT 秒(晚到的 T 成交照樣接成持倉)
        self.confirm_wait = float(cfg.get("TRADE_CONFIRM_WAIT", "60"))
        # 2026-10-29 稽核 #1:進場通知的時間(t,發通知那分鐘)比現在舊超過幾分鐘就不進場
        self.sig_max_age = float(cfg.get("TRADE_SIGNAL_MAX_AGE_MIN", "5"))
        # 2026-11-21 使用者「改 A」(A4):對帳記下的成交和晚到的即時回報比對:時間容許差幾秒 / 回報沒時間時記錄多久後過期
        self.rc_tol = float(cfg.get("TRADE_RC_TIME_TOL", "3") or 3); self.rc_ttl = float(cfg.get("TRADE_RC_TTL_SEC", "180") or 180)
        # 2026-10-22 使用者:「30 元做空反漲到 30.5 觸發平倉,直接掛漲停價贖回」:平倉空單掛漲停(H)買回、多單掛跌停(L)賣出,ROD
        self.exit_mode = cfg.get("TRADE_EXIT_MODE", "limitup")
        # 2026-10-28 使用者「這1取消 所有都不預掛 只要股價觸發停利/停損 程式立刻啟動強制平倉機制」:預設不掛元大條件單(1 = 舊做法)
        self.broker_stop = cfg.get("TRADE_BROKER_STOP", "1") == "1"   # 2026-11-08 00:14 使用者「改」(電腦斷線時元大自己守停利停損):預設改成掛元大停損停利條件單(二擇一)
        # 2026-10-28 使用者「+6.5 是針對做空的股票 -6.5 是針對做多的股票 全部股票都列入管理」:離昨收 ±6.5%(對部位不利的方向)→ 程式立刻全部平倉
        self.max_move = float(cfg.get("TRADE_MAX_MOVE_PCT", "6.5"))
        # 2026-10-28 使用者「如果30秒內沒有強制平倉成功 則再次檢查元大 是平倉單還掛著未成交 還是強制平倉訊息沒傳到元大 前者再等 後者再掛一次」
        self.verify_wait = float(cfg.get("TRADE_VERIFY_WAIT", "30"))
        self.max_resend = int(cfg.get("TRADE_MAX_RESEND", "3"))     # 平倉單最多自動重送幾次(之後推播請手動)
        # 2026-10-28 12:27 使用者「我在元大自己下的股票 成交後也顯示在這邊 受判三管制」→「這個都下單的叫做 元三」→「改」:
        #   不是程式送的單成交、這檔程式又沒有部位 → 接成「元三」部位,停利 / 停損用判三的 %(TRADE_Y3_TP_PCT / TRADE_Y3_SL_PCT,從成交價算),±6.5%、13:20、強平照樣管
        self.y3 = cfg.get("TRADE_Y3", "1") == "1"
        self.oco_grace = float(cfg.get("TRADE_OCO_GRACE", "15") or 0)   # 2026-11-08 01:26 使用者「改」:價格碰到停利 / 停損 N 秒部位還在(條件單沒觸發)→ 程式刪條件單自己平;0 = 關
        self.y3_tp = float(cfg.get("TRADE_Y3_TP_PCT", "3"))   # 2026-11-06 15:29 使用者「改一樣」:2.5 → 3(判三 TAKE=3)
        self.y3_sl = float(cfg.get("TRADE_Y3_SL_PCT", "4.5"))
        self.force_exit = cfg.get("TRADE_FORCE_EXIT", "13:24")
        self.ignore = set(x.strip() for x in cfg.get("TRADE_IGNORE_CODES", "YY0070").split(",") if x.strip())   # 2026-10-28 庫存裡下市、不能賣的股票:元三不接、13:22 複查不平
        try:   # 2026-11-11 20:44 使用者「和益 已經借券交割 但還在庫存裡面」:隔日留倉 / 借券的股票寫在 ignore_codes.txt(一行一檔,# 後是說明)→ 程式不接成元三、不平、不自動進場
            _ig = Path(cfg.get("TRADE_IGNORE_FILE", str(Path(__file__).with_name("ignore_codes.txt"))))
            if _ig.exists():
                for ln in _ig.read_text(encoding="utf-8").splitlines():
                    c_ = ln.split("#")[0].strip()
                    if c_: self.ignore.add(c_)
        except Exception: pass
        self.last_entry = cfg.get("TRADE_LAST_ENTRY", "13:10")
        # 2026-12-06 🔓→🔒 使用者「主導只用前14個 解鎖 改 虛擬不變」:主導$(元大實盤)只做 判十2 六7 一2 十 七3 六4 五 三2 二 六 六3 七 六6 六5;
        #   不做 七2(12/05 起)+ 八 三 一 四 九。TRADE_SKIP_RS 可改(逗號分隔);TRADE_SKIP_72=0 = 七2 照做(測試驗舊行為)
        self.skip_rs = {x.strip().replace("判", "") for x in str(cfg.get("TRADE_SKIP_RS", "七2,八,三,一,四,九")).split(",") if x.strip()}
        if str(cfg.get("TRADE_SKIP_72", "1")) == "0": self.skip_rs.discard("七2")
        self.skip72 = "七2" in self.skip_rs
        self.over_min = min(float(cfg.get("TRADE_OVER_MIN", "10") or 10), 10.0)   # 2026-11-11 22:22 使用者「超額 補進 照程式最初發布時間為準的10分鐘內 10分鐘後自動取消 假設12.29發布 12.39即失效」(最多 10 分鐘)
        # ═══ 鐵律(2026-11-11 15:42 使用者「這三個 寫成鐵律 任何判別式都不可以違背」):設定只能收緊、不能放寬(bridge.env 寫更鬆也會被拉回)═══
        #   ① 進場時現價離昨收 ±5% 以內   ② 部位離昨收不利 6.5% 強制平倉(判別式 / 元三 / 強三都一樣)   ③ 只在 09:30~12:30 進場(判別式通知最晚 12:32 到)   ④ 總停損:虧 > 1.5% 且大盤寬度反向 ≥ 0.15 → 平倉
        _lo = lambda v, cap: v if 0 < v <= cap else cap
        self.ent_pct = _lo(self.ent_pct, IRON_PCT); self.force_block_pct = _lo(self.force_block_pct, IRON_PCT)
        self.ent_fav = _lo(float(cfg.get("TRADE_ENTRY_FAV_PCT", "7") or 7), IRON_FAV)   # 2026-11-25 有利方向最遠(做多 +7%、做空 −7%)
        self.max_move = _lo(self.max_move, IRON_MOVE); self.j7_move = _lo(self.j7_move, IRON_MOVE); self.man_move = _lo(self.man_move, IRON_MOVE)
        self.j_from = max(self.j_from, IRON_FROM); self.j_to = min(self.j_to, IRON_TO_SIG); self.force_to = min(self.force_to, IRON_TO)
        # 2026-11-11 22:25 使用者「改13」:設定檔的開關不能關掉鐵律保護:元三一律接手(TRADE_Y3=0 無效)、13:20 一律強制平倉(TRADE_FORCE_EXIT 寫更晚拉回)、TRADE_JUDGES 留空 = 預設判一~七
        self.y3_cfg_off = not self.y3; self.y3 = True
        self.force_exit = min(self.force_exit, IRON_EXIT) if self.force_exit else IRON_EXIT
        if not self.judges: self.judges = set(JUDGES_ALL)
        self.brx_l = _lo(self.brx_l, IRON_BRX_L); self.brx_e = _lo(self.brx_e, IRON_BRX_E); self.mtsl = _lo(self.mtsl, IRON_MTSL)   # ⑥ 移動停損利
        # ⑤ 張數分級 + 500 萬額度(2026-11-11 19:29 使用者「這套 也加入 鐵律」):lot_tier_qty(≤ 80 元 最多 3 張且 ≤ 16 萬、80~250 元 最多 2 張且 ≤ 25 萬;一張超過 25 萬 = 超額不做);一天成交總額度 500 萬(買 + 賣、持倉漲停預留)
        self.lot_tier = True if Trader.IRON_LOTS else self.lot_tier; self.cap = min(max(self.cap, 0), IRON_CAP_MAX); self.master_cap = 0; self.max_amount = _lo(self.max_amount, IRON_AMOUNT)   # ④ 總停損(2026-11-11 19:21 使用者「把這套 叫做 總停損 寫進鐵律 監控所有判別式」)
        self.recheck_times = [x.strip() for x in cfg.get("TRADE_RECHECK", "13:24:30,13:26,13:28").split(",") if x.strip()]   # 2026-12-17 13:38 平倉改 13:24(備援 13:25)→ 複查 13:24:30(使用者 13:39「13.24.30秒再檢查一次」,還在盤中可成交)/ 13:26 / 13:28(收盤集合競價中,掛單 13:30 撮合)
        self.recheck_at = self.recheck_times[0] if self.recheck_times else "13:23"
        self.recheck_close = cfg.get("TRADE_RECHECK_CLOSE", "all")
        # 2026-11-05 13:29 使用者「程式要檢查 我是否預掛」→「改」:13:20 時手動預掛的平倉單(方向對、張數剛好等於未沖銷張數)保留,程式不另外平;
        #   到 TRADE_PREHANG_DEADLINE(13:24)還沒成交 → 取消那張、程式照舊漲停 / 跌停平倉。0 = 關(照舊 13:20 全部取消)
        # 2026-11-08 01:08 使用者「13點20分也要取消所有元大預掛」:預設 13:24 → 13:20(盤中照舊讓位給預掛;13:20 預掛和條件單、委託全部取消,程式平倉)
        # 2026-11-17 13:50 使用者「修改 13:20 預掛規則」(取代 11/11「13:20 取消所有預掛」):13:20 有手動預掛平倉單的部位先不平,預掛保留到 13:25;
        #   13:25 還沒成交 → 取消該檔所有預掛,改掛漲停(買回空單)/ 跌停(賣出多單)平倉,進 13:30 收盤集合競價。沒預掛的部位照舊 13:20 平。
        #   期限最晚 13:25(設定寫更晚也拉回);設 0 / 比 13:20 早 = 13:20 全部取消(舊做法)
        self.prehang_deadline = cfg.get("TRADE_PREHANG_DEADLINE", "13:25").strip()
        if self.prehang_deadline not in ("", "0") and self.prehang_deadline > "13:25": self.prehang_deadline = "13:25"
        if self.prehang_deadline not in ("", "0") and self.prehang_deadline > self.force_exit:   # 期限那分鐘和下一分鐘一定要複查(取消預掛 → 平倉)
            h_, m_ = map(int, self.prehang_deadline.split(":")); _nx = f"{h_ + (m_ + 1) // 60:02d}:{(m_ + 1) % 60:02d}"
            self.recheck_times = sorted(set(self.recheck_times) | {self.prehang_deadline, _nx})
        self.prehang_hard = _nx if self.prehang_deadline not in ("", "0") and self.prehang_deadline > self.force_exit else ""   # 中繼自己的備援:期限後再等 1 分鐘(先讓 bridge 確認取消預掛再平,免得預掛和平倉單一起成交)
        self.j2_brcap = [(float(a_), int(b_)) for a_, b_ in (x.split(":") for x in cfg.get("TRADE_J2_BRCAP", "").split(",") if ":" in x)]   # 2026-11-10 01:45 判二第二十六次修改:預設關(改用 TRADE_J2_BRRANGE)
        # 2026-11-10 01:45 判二第二十六次修改(使用者「判二 贏單 大盤寬度上下多少可以涵蓋所有贏單」→「解鎖 改」):TRADE_J2_BRRANGE="short:0.044:0.881,long:0.106:0.92",空字串 = 關(01:52 使用者「解鎖改 判二做多:10.6%~92%」做多上限 95.7% → 92%)
        self.j2_brng = {}
        for x_ in cfg.get("TRADE_J2_BRRANGE", "short:0.044:0.881,long:0.106:0.92").split(","):
            try: k_, lo_, hi_ = x_.split(":"); self.j2_brng[k_.strip()] = (float(lo_), float(hi_))
            except Exception: pass   # 2026-11-09 判二大盤分級檔數(見 reset_day 說明)
        self.br_file = Path(cfg.get("TRADE_BR_FILE") or (Path(__file__).resolve().parent / "engine_data" / "breadth.json")); self._br = (0.0, None)
        self.re_file = Path(cfg.get("TRADE_REALENT_FILE") or (Path(__file__).resolve().parent / "engine_data" / "real_ent.json"))   # 2026-11-24 鐵律 ④ 總平用元大成交均價(給電腦引擎讀)
        # 2026-11-26 缺資料改擋(使用者:缺資料 → 不進新單;持倉的保護缺資料 > 2 分鐘 → 高優先手機通知、只通知不平倉)
        self.miss_s = float(cfg.get("TRADE_MISS_ALERT_S", "120"))      # 持倉保護缺資料多久(秒)發高優先通知
        self.miss_rep = float(cfg.get("TRADE_MISS_REPEAT_S", "300"))   # 同一檔同一種資料最多幾秒提醒一次
        self.miss_kind = cfg.get("TRADE_MISS_KIND", "lv4")             # 手機提醒等級(lv1~lv5 一級比一級強)
        self.tick_stale = float(cfg.get("TRADE_TICK_STALE_S", "120"))  # 新進場:最後一筆即時價超過幾秒 = 缺逐筆
        self.ph_ref_wait = float(cfg.get("TRADE_PH_REF_WAIT_S", "30"))  # 手動預掛沒有昨收(背景查)最多等幾秒,還沒有就取消
        self._px_at = {}; self._dmiss = {}; self._dw_at = 0.0; self._br_lag = None
        # 2026-11-26 使用者「都修正」(情境回放 3):持倉的 ⑨ 反轉平 / ⑧ 急彈贏單 / 急殺贏單(引擎用台指期 / 加權算)→ 讀中繼寫的檔看新不新(20 秒快取)
        _hd = Path(__file__).resolve().parent
        self.bars_dir = Path(cfg.get("BARS_DIR") or (_hd / "bars_yuanta"))   # 2026-12-15 中繼本機 1 分 K(改進版重開補分 K 用)
        self.txf_dir = Path(cfg.get("TRADE_TXF_DIR") or (_hd / "kline_futures" / "TXF"))      # 中繼 ⑧ 每分鐘寫的台指期 1 分 K <日期>.csv
        self.ixl_dir = Path(cfg.get("TRADE_IXLIVE_DIR") or (_hd / "engine_data" / "ix_live"))  # 中繼 ix_poll 寫的加權 <日期>.json {"m": {HH:MM: 收}}
        self._txc = {}
        self._slv = (None, 0.0); self._slvv = {}   # 2026-11-27 停損加量能(引擎寫 engine_data/iron_flags.json 的 slvol)
        self.prehang = {}   # code → 保留的手動預掛委託書號 [no, …]
        self.del_q = []     # 2026-11-08 20:50 等元大確認刪除的條件單編號
        self.man_cards = {}  # 2026-11-06 14:26 手動預掛(新進場 / 加碼)發過卡的書號 → {lots, px, d, end}
        self.man_meta = {}  # 2026-11-06 手動預掛的書號 → {bs, typ}(強平時取消用)
        self.ph_cancel = {}  # 2026-11-07 23:34 強平時程式取消掉的手動委託書號 → 時間;取消前一兩秒它還是成交了 → 多出來的部位程式馬上再強平
        self.alert = lambda title, body="", kind="pc": None      # bridge 會換成「發提醒到手機」(kind:pc = 一般、lv1~lv5 = 虧損分級)
        self.post_card = lambda it: None   # 2026-12-17 改進版自動進場:元大成交後推引擎做好的監控區卡(bridge 換成 card_post)
        self.post = lambda title, body, kind, t=None: None    # bridge 會換成「寫一則交易訊息到手機的訊息欄」(強三進出場、強平)
        self.ref_of = lambda code: None                # bridge 會換成「這檔的昨收」(±6.5% 用)
        self.name_of = lambda code: code               # bridge 會換成「這檔的名稱」
        self.want_sub = lambda code: None              # 2026-10-28 平倉檢查 #7:bridge 會換成「這檔補訂閱逐筆、回傳市場」(元三 / 接回的股票不在名單上也盯得到價)
        self.cancel_all = cfg.get("TRADE_CANCEL_ALL", "1") == "1"
        self.type_long = cfg.get("TRADE_TYPE_LONG", "0")           # 委託種類:0 現股
        self.type_short = cfg.get("TRADE_TYPE_SHORT", "9")         # 9 現股當沖委託控管(先賣後買)
        self.stop_file = stop_path(cfg)
        # 2026-11-22 00:56 使用者「開盤中 長按 進場 … 停止所有進場」→ 建議「隔天開盤自動解除」→「改」:從手機進場鍵設的停止檔(內容有「長按進場」),
        #   不是今天建的 → 開工時自動刪掉(標題長按設的緊急停止照舊要手動解除)
        try:
            if self.stop_file.exists():
                txt = self.stop_file.read_text(encoding="utf-8", errors="ignore")
                if "長按進場" in txt and txt[:10] != self.now().strftime("%Y-%m-%d"):
                    self.stop_file.unlink(missing_ok=True); log(f"[交易] 昨天(或更早)從手機進場鍵設的「停止所有進場」自動解除({txt.strip()[:40]})")
        except Exception as e:
            log(f"[交易] 檢查停止檔失敗 {e!r}")
        sf = cfg.get("TRADE_STATE_FILE", "")
        self.state_file = Path(sf) if sf else None                 # 強三的停利 / 停損 % 和今天強平過的股票(程式重開接回用)
        self.noshort = dict(self.load_state().get("noshort") or {})   # 2026-11-06 今天元大回 21352(無券)的股票 → 原因;之後的空單訊號不再送   # 2026-12-07 修:原本在 state_file 設定前讀 → 一定是空的,中繼重開後無券的股票又會送空單;移到 state_file 之後
        try: self.late_exits = {c: v for c, v in (self.load_state().get("late_exits") or {}).items() if isinstance(v, dict) and v.get("title")}   # 2026-12-07 重開接回晚到的平倉通知(部位接回後 step 照樣再算)
        except Exception: self.late_exits = {}
        self.lock = threading.RLock()
        self.reset_day()

    def reset_day(self):
        self.positions = {}        # code → {code, mkt, dir, qty(張), entry, tp, sl, judge, typ, title, state, order, forced, ...}
        self.seen = set()          # 已處理的通知 _k
        self.n_trades, self.pnl, self.last_px = 0, 0.0, {}
        self._px_at = {}; self._dmiss = {}   # 2026-11-26 缺資料改擋:每檔最後一筆價的時間、持倉保護缺資料的開始時間 / 上次提醒
        self.amount_today = 0.0
        self.fill_rt, self.fill_rc, self.rc_rows, self.rc_ids = {}, {}, {}, set()   # 2026-11-21 使用者「全改」(檢查 T7 / T9):每筆成交算過幾張的帳本(見 rt_mark / rc_pick)
        self.rc_tot = {}   # 2026-11-21 使用者「改 A」(A4):記 rc_rows 時那張書號的成交總張數(之後又成交 → 拿掉舊紀錄)
        self.mkt_of = {}
        self.journal = []
        self.flat_watch = {}       # code → 剛平倉的部位 {dir, typ, mkt, until}:這段時間又有同方向平倉成交(手動 / 條件單同時觸發)= 多平了,要補回來
        self.locked = set()        # 今天強平過的股票:判一 / 二 / 三不再自動進場
        self.traded_keys = set(self.load_state().get("traded") or []) if getattr(self, "state_file", None) else set()   # 2026-11-09 存檔(判二大盤分級檔數要算今天真的進過幾檔,程式重開也記得)
        # 2026-11-09 14:45 判二第二十四次修改(使用者「上漲家數大於90%只限制做一檔 80%二檔 70%沒限制」→「解鎖 改」):
        #   判二進場那一刻看名單上漲家數比例(engine_data/breadth.json,和判二 / 判三 / 判四同一份):≥ 90% → 今天判二最多 1 檔、≥ 80% → 2 檔、以下不限;
        #   檔數只算真的有送單變成部位的(太晚了 / 超額 / 沒成交放棄的不算);TRADE_J2_BRCAP="0.9:1,0.8:2",空字串 = 關
        #   15:02 判二第二十五次修改(使用者「92%以上不做 其他都做呢」→「解鎖 改」):改成 TRADE_J2_BRCAP="0.92:0" = 上漲家數 ≥ 92% 判二多空都不進,其他照做
        self.skipped = set()       # 2026-11-02 今天沒變成部位的進場訊號(代碼|判別式|訊號那根),手機標「未交易」
        # 2026-11-03 和益 1709 判三 OBV 停利平倉卡在主程式訊息欄不見(使用者「和益 已經平倉 進場資訊欄 沒顯示平倉」):
        #   手機收到平倉通知才問 ?trade=pos,電腦已經照同一則通知平完 → 手機以為元大根本沒這檔、把平倉卡藏了。
        #   這裡記「程式自己平掉的部位」(代碼|判別式;強平、元大條件單 / 手動平的不算),?trade=pos 帶給手機,手機看到就照常顯示平倉卡
        try: self.closed_ok = set(self.load_state().get("closed_ok") or []) if getattr(self, "state_file", None) else set()
        except Exception: self.closed_ok = set()
        self.cmd_seen = {}         # 強制指令編號 → 結果(手機重送 / 滑兩次只做一次)
        self.oco_q = []
        # 2026-10-29 稽核 #1:啟動時要「成功」讀到一次手機通知(prime)才算準備好;沒準備好不自動進場、不理平倉通知
        self.primed = False
        self.start_hm = self.hm()
        # 2026-10-29 稽核 #3:今天已進場過的訊號(代碼|判別式|K 棒時間),同一個訊號換了發送分鐘重送也不再進;存狀態檔(程式重開還在)
        self.entered_keys = set(self.load_state().get("entered") or [])
        self.killed = bool(self.load_state().get("killed"))   # 2026-10-31 今天已經虧到 TRADE_KILL_LOSS 全部平倉過(程式重開還記得)
        self.loss_hit = {float(x) for x in (self.load_state().get("loss_hit") or [])}   # 2026-10-31 今天已經通知過的虧損級距
        _zp = self.load_state().get("zp") or {}; self.zp_on = bool(_zp.get("on")); self.zp_pk = float(_zp.get("pk") or 0.0); self.zp_blk = {int(x) for x in (_zp.get("blk") or [])}; self.zps_pk = float(_zp.get("spk") or 0.0); self.zps_done = bool(_zp.get("sdone")); self.zpm_pk = float(_zp.get("tpk") or 0.0); self.zpm_done = bool(_zp.get("tdone")); self.zp_rev = {(str(x[0]), int(x[1])) for x in (_zp.get("rev") or [])}   # 2026-12-28 浮平(同一天重開接回)
        self.win_hit = {float(x) for x in (self.load_state().get("win_hit") or [])}     # 2026-10-31 今天已經慶祝過的賺錢級距
        # 2026-10-31 使用者「增加一個開盤後檢查股票是否真能當沖的機制」:元大以「資格」類原因(不可當沖 / 暫停先賣後買 / 處置 / 全額交割…)拒絕進場單的股票,
        #   今天不再自動進場(元大才是最後的真相;官方名單、雲端 / 電腦複檢都漏掉時,第一次被拒就記住,不會整天一直送一直被拒);存狀態檔(程式重開還在)
        self.brk_block = dict(self.load_state().get("brk_block") or {})

    # ── 小工具 ──
    @property
    def state(self):
        """整體狀態(給紀錄 / 舊介面):停止 / 空閒 / 有部位"""
        if not self.enabled:
            return HALT
        return IDLE if not self.positions else HOLDING

    def auto_count(self):
        return sum(1 for p in self.positions.values() if not p.get("forced"))

    def ov_count(self):
        """2026-12-07 超額單在線檔數:記 ov1 的,或中繼重開後接回的(非強制、一張 > 多空上限)"""
        lim = self.cap_lim()
        return sum(1 for p in self.positions.values() if p.get("ov1") or (not p.get("forced") and lim > 0 and (p.get("entry") or p.get("px_sig") or 0) * 1000 > lim + 1e-6))

    def ov1_why(self, code, px=0.0):
        """2026-12-07 超額單能不能直接進(回 '' = 可以):判別式持倉 < OV1_K 檔、沒有其他超額(在線 / 等讓位)、一張 ≤ OV1_CAP"""
        if OV1_CAP <= 0 or not getattr(self, "ov1_on", True): return "超額單關閉"
        if code in self.positions: return "這檔已經有部位"
        n = self.auto_count()
        if n >= OV1_K: return f"判別式持倉 {n} 檔,不足 {OV1_K} 檔才進超額"
        if self.ov_count() + sum(1 for c in self.ov_hold if c != code) >= OV1_N: return f"已經有超額在線(同時最多 {OV1_N} 檔)"
        if px and px * 1000 > OV1_CAP + 1e-6: return f"一張 {px * 1000:,.0f} 超過 {OV1_CAP:,.0f}"
        return ""

    def ov_go(self):
        """2026-12-07 超額單讓位:收到後等 OV1_YIELD_S 秒(這段時間的一般訊號先進),條件還在才進 1 張"""
        for code, h in list(self.ov_hold.items()):
            if self.now().timestamp() - h["at"] < OV1_YIELD_S: continue
            self.ov_hold.pop(code, None); it = h["it"]
            why = self.ov1_why(code)
            if why:
                self.log(f"[交易] 不進場 {it.get('title', '')}:超額讓位後 {why}")
                self.skipped.add(self.sig_key(code, judge_of(it.get("body", "")), it.get("body", ""))); continue
            it2 = dict(it); it2["body"] = re.sub(r"·\s*超額\s*·", "·", it.get("body", "")); it2["_ovgo"] = True
            self.on_signal(it2)

    def hm(self):
        return self.now().strftime("%H:%M")

    def imp_log(self, rec):
        """2026-12-12 17:06 使用者「改」(每則改進版通知做了或沒做都記,之後比):拖曳下單的進場 / 出場寫進 engine_data/imp_log/<日>_trades.jsonl(和 TRADE_STATE_FILE 同一個資料夾)"""
        try:
            if not getattr(self, "state_file", None): return
            d = self.state_file.parent / "engine_data" / "imp_log"; d.mkdir(parents=True, exist_ok=True)
            with open(d / f"{self.now():%Y-%m-%d}_trades.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(dict(rec, at=self.now().strftime("%H:%M:%S")), ensure_ascii=False) + "\n")
        except Exception as e: self.log(f"[交易] 改進版紀錄寫不進去 {e!r}")

    def new_pos(self, code, d, judge, title, forced=False, tp=0.0, sl=0.0):
        sl = self.cap_sl(code, d, judge, sl)
        p = {"code": code, "mkt": self.mkt_of.get(code, "TWSE"), "dir": d, "qty": 0, "entry": 0.0, "tp": tp, "sl": sl, "judge": judge,
             "typ": self.type_long if d > 0 else self.type_short, "title": title, "state": ENTERING, "order": None, "forced": forced,
             "closed_lots": 0, "closed_cost": 0.0}
        self.positions[code] = p
        return p

    def save_state(self):
        """回傳 True = 寫成功(2026-11-22 U5:定期存檔要知道有沒有存成功,失敗下次再存)"""
        if not self.state_file:
            return False
        try:
            js = {"day": self.now().strftime("%Y-%m-%d"), "locked": sorted(self.locked),
                  "oco": {c: p["oco_no"] for c, p in self.positions.items() if p.get("oco_live") and p.get("oco_no")},   # 2026-11-10 15:16 使用者「改」:元大條件單查詢一直失敗(簽章不合)→ 掛著的條件單編號存檔,中繼重開接回時用它,不重複掛
                  "forced": {c: {"tp_pct": p.get("tp_pct"), "sl_pct": p.get("sl_pct"), "imp": p.get("imp"), "impn": p.get("impn"), "imp_fast": p.get("imp_fast"), "added": bool(p.get("add_tag")), "imp_t0": p.get("imp_t0"), "be_on": p.get("be_on"), "ts_on": p.get("ts_on"), "impns": p.get("impns"), "ssm": p.get("ssm"), "ssm_typ": p.get("ssm_typ"), "ssm_x": p.get("ssm_x"), "bao_x": p.get("bao_x"), "ssm_lots": p.get("ssm_lots"), "nwr_chk": p.get("nwr_chk"), "nwr_wf": p.get("nwr_wf"), "nwr_e": p.get("nwr_e"), "nwr_lo": p.get("nwr_lo"), "impnlob": p.get("impnlob"), "nlw_chk": p.get("nlw_chk"), "nlw_x": p.get("nlw_x"), "impnsdl": p.get("impnsdl"), "nfb_chk": p.get("nfb_chk"), "nfb_x": p.get("nfb_x"), "nrv_chk": p.get("nrv_chk"), "nrv_x": p.get("nrv_x"), "nrv_os": p.get("nrv_os"), "nmk_chk": p.get("nmk_chk"), "nmk_x": p.get("nmk_x"), "ncs_chk": p.get("ncs_chk"), "ncs_wf": p.get("ncs_wf"), "ncs_e": p.get("ncs_e"), "ncs_up": p.get("ncs_up"), "npu_chk": p.get("npu_chk"), "npu_n": p.get("npu_n"), "nu2_n": p.get("nu2_n"), "nu2_q": p.get("nu2_q"), "npu_why": p.get("npu_why"), "npu_q": p.get("npu_q"), "npu_wf": p.get("npu_wf"), "npu_e": p.get("npu_e"), "npu_up": p.get("npu_up"), "fwk_n": p.get("fwk_n"), "fwk_q": p.get("fwk_q"), "fwk_wf": p.get("fwk_wf"), "fwk_e": p.get("fwk_e"), "fwk_up": p.get("fwk_up"), "pba_hi": p.get("pba_hi"), "pba_go": p.get("pba_go"), "pba_sent": p.get("pba_sent"), "nzb_chk": p.get("nzb_chk"), "nzb_wf": p.get("nzb_wf"), "nzb_e": p.get("nzb_e"), "pbo_x": p.get("pbo_x"), "ndz_chk": p.get("ndz_chk"), "ndz_wf": p.get("ndz_wf"), "ndz_e": p.get("ndz_e"), "add_gg": p.get("add_gg"), "gg_e0": p.get("gg_e0"), "add_sxa": p.get("add_sxa"), "imp_e0": p.get("imp_e0"), "imp_auto": p.get("imp_auto"), "imp_ov": p.get("imp_ov"), "imp_sx2": p.get("imp_sx2"), "add_fast": bool(p.get("add_fast") and p.get("add_got", 0) > 0)} for c, p in self.positions.items() if p.get("forced")}}   # 2026-12-18 加速也存(重開接回時同時上限照算)
            old = self.load_state()
            for c, v in (old.get("forced") or {}).items():
                js["forced"].setdefault(c, v)                       # 已平倉的也留著(同一天程式重開接回時還找得到)
            js["entered"] = sorted(set(old.get("entered") or []) | self.entered_keys)   # 2026-10-29 稽核 #3
            js["killed"] = bool(getattr(self, "killed", False) or old.get("killed"))
            js["late_exits"] = {c: v for c, v in (getattr(self, "late_exits", None) or {}).items() if c in self.positions}   # 2026-12-07 晚到、再算不成立先不平的平倉通知(重開接回照樣每輪再算)
            js["zp"] = {"on": bool(getattr(self, "zp_on", False)), "pk": round(float(getattr(self, "zp_pk", 0.0) or 0.0), 1), "blk": sorted(getattr(self, "zp_blk", None) or set()), "spk": round(float(getattr(self, "zps_pk", 0.0) or 0.0), 1), "sdone": bool(getattr(self, "zps_done", False)), "tpk": round(float(getattr(self, "zpm_pk", 0.0) or 0.0), 1), "tdone": bool(getattr(self, "zpm_done", False)), "rev": sorted([list(x) for x in (getattr(self, "zp_rev", None) or set())])}   # 2026-12-28 浮平
            js["win_hit"] = sorted({float(x) for x in (old.get("win_hit") or [])} | getattr(self, "win_hit", set()))      # 2026-10-31 賺錢慶祝
            js["loss_hit"] = sorted({float(x) for x in (old.get("loss_hit") or [])} | getattr(self, "loss_hit", set()))   # 2026-10-31 虧損級距通知
            js["closed_ok"] = sorted(set(old.get("closed_ok") or []) | getattr(self, "closed_ok", set()))   # 2026-11-03 程式自己平掉的部位(手機照常顯示平倉卡)
            js["noshort"] = {**(old.get("noshort") or {}), **getattr(self, "noshort", {})}   # 2026-11-06 元大 21352 無券
            js["brk_block"] = {**(old.get("brk_block") or {}), **getattr(self, "brk_block", {})}   # 2026-10-31 元大拒絕(資格)的股票
            js["traded"] = sorted(getattr(self, "traded_keys", set()))
            js["prot"] = {k_: v_ for k_, v_ in {**(old.get("prot") or {}), **(getattr(self, "_prot0", None) or {})}.items() if v_}   # 2026-11-21(檢查 T3):值是 None = 部位結束清掉的,不寫回檔   # ③ 2026-11-11 20:25 總停損 / 移動停損利的起點   # 2026-11-09 判二大盤分級檔數
            self._state_write(json.dumps(js, ensure_ascii=False))
            return True
        except Exception as e:
            self.log(f"[交易] 存狀態檔失敗 {e}")
            return False

    def _state_write(self, text):
        """2026-11-22 使用者「全部做」(U5):原本 write_text 直接蓋 → 寫到一半當機 / 斷電,整個狀態檔讀不出來被當成 {}
             (killed / entered / locked 全忘 → 可能重複進場)。改成:先寫 .tmp + fsync 再 os.replace 換上(主檔不會只寫一半);
             換上後同一份內容再用同樣方法寫一份 .bak(主檔被別的原因弄壞時 load_state 改讀它)。
             Windows 檔案被別的程式(防毒 / 備份 / 中繼每分鐘讀狀態檔)開著時 replace 會 PermissionError → 等一下重試幾次"""
        f = self.state_file
        def put(dst):
            tmp = dst.with_name(dst.name + ".tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(text); fh.flush()
                try: os.fsync(fh.fileno())
                except OSError: pass
            _replace_retry(tmp, dst)
        put(f)
        try: put(f.with_name(f.name + ".bak"))
        except Exception as e: self.log(f"[交易] 狀態檔備份 .bak 失敗(主檔已存好){e!r}")

    @staticmethod
    def _state_read(f):
        """讀一個狀態檔;讀不到 / 不是完整 JSON 物件回 None"""
        try:
            js = json.loads(f.read_text(encoding="utf-8"))
            return js if isinstance(js, dict) else None
        except Exception:
            return None

    def load_state(self):
        # 2026-11-22 使用者「全部做」(U5):主檔讀不出來(寫到一半 / 壞掉)或剛好在換檔的空檔不見了 → 改讀上一份好的 .bak;
        #   主檔讀得到但不是今天的 → 照舊當成 {}(不拿 .bak 的)
        try:
            if not self.state_file: return {}
            js = self._state_read(self.state_file) if self.state_file.exists() else None
            if js is None:
                bak = self.state_file.with_name(self.state_file.name + ".bak")
                js = self._state_read(bak) if bak.exists() else None
                if js is not None and not getattr(self, "_bak_logged", False):
                    self._bak_logged = True; self.log(f"[交易] !! 狀態檔 {self.state_file.name} 讀不出來 → 改用上一份備份 {bak.name}")
            if js and js.get("day") == self.now().strftime("%Y-%m-%d"):
                return js
        except Exception:
            pass
        return {}

    def prime(self, signals):
        """啟動時把當天已經有的通知都標成「看過」,不會拿舊訊號進場
        2026-10-29 稽核 #1:signals = None(讀取失敗)→ 不算準備好(step 之後每次讀成功的那一次才 prime);
          延後 prime 時,啟動那分鐘之後才發的平倉通知照常處理(啟動前的不理),進場通知一律不補"""
        if signals is None:
            self.log("[交易] !! 啟動:讀不到手機通知(網路 / Worker 失敗)→ 先不自動進場、不理平倉通知,之後每 3 秒重讀,讀到才開始")
            return
        later = []
        for it in signals:
            if it.get("kind") in EXIT_KINDS and it.get("t") and str(it["t"]) > self.start_hm:
                later.append(it); continue                          # 啟動之後才來的平倉通知:prime 完照常處理
            self.seen.add(it.get("_k") or (it.get("t", "") + it.get("title", "")))
        self.primed = True
        self.log(f"[交易] 啟動:略過今天已有的 {len(signals) - len(later)} 則通知;{('開啟' + ('' if self.auto else '(自動進場關,只管元三 / 強制模式)')) if self.enabled else '關閉(TRADE_ENABLE=0)'},"
                 f"每筆 {"多空上限 " + format(self.cap, ",") + " ÷ 一張" if self.cap > 0 else str(self.qty) + " 張"}、同時最多 {self.max_pos if self.max_pos > 0 else '不限'} 檔、虧損上限 {self.max_loss:,.0f}、±{self.max_move}% 強制平倉、"
                 f"{'預掛元大條件單' if self.broker_stop else '不預掛條件單(程式盯價)'}")
        for it in later:
            self.on_signal(it)

    def prime_local(self, items, why=""):
        """2026-11-21 使用者「改 A」(A9):雲端通知紀錄一直讀不到(Worker 整天掛)→ 原本永遠不 prime,連電腦引擎寫在本機的訊號也不做。
           bridge 等一段時間(或雲端明顯掛了)後改用本機通知檔(live_<日期>.jsonl 到目前為止的全部)prime:那些都當「啟動時已有」(進場通知一律不補),
           之後本機新寫的訊號照常交易;雲端恢復後第一次讀到的那批交給 merge_cloud(不補舊的進場)。回傳 True = 這次有 prime"""
        if self.primed: return False
        self.prime(list(items or []))
        self.primed_local = self.hm(); self.cloud_merged = False
        self.log(f"[交易] !! 雲端通知讀不到{('(' + why + ')') if why else ''} → 改用本機通知檔 prime(已有 {len(items or [])} 則當成舊的),之後電腦引擎的本機訊號照常交易;"
                 f"雲端恢復後 {self.primed_local} 以前的進場通知不補")
        return True

    def merge_cloud(self, signals):
        """2026-11-21 使用者「改 A」(A9):本機 prime 之後第一次讀到雲端通知:看過的跳過;本機 prime 那分鐘(含)以前的進場通知一律當成看過、不補
           (「延後 prime 時進場通知一律不補」);啟動之後才來的平倉通知照常處理(同 prime);之後的照常(太舊的 on_signal 照 TRADE_SIGNAL_MAX_AGE_MIN 擋)"""
        out, n = [], 0
        for it in signals or []:
            k = it.get("_k") or (it.get("t", "") + it.get("title", ""))
            if k in self.seen: continue
            t = str(it.get("t") or "")
            if it.get("kind") in EXIT_KINDS:
                if t and t > self.start_hm: out.append(it)
                else: self.seen.add(k); n += 1
                continue
            if not t or t <= (getattr(self, "primed_local", "") or "99:99"):
                self.seen.add(k); n += 1; continue
            out.append(it)
        self.log(f"[交易] 雲端通知恢復:{n} 則舊通知當成看過(不補進場),{len(out)} 則照常處理")
        return out

    def resume(self, trades, order_tags, strategies, signals, working=(), order_types=None):
        """見 _resume。2026-11-21 使用者「全改」(檢查 T3):接回完,移平 / 總停損存檔裡有、但沒接回成部位的股票(程式沒在跑時已經平掉)→ 清掉,
           之後同一檔新進場不會接到舊的最有利價"""
        try:
            return self._resume(trades, order_tags, strategies, signals, working, order_types)
        finally:
            try:
                with self.lock:
                    for c_ in list((self.load_state().get("prot") or {}).keys()) + list((self._prot0 or {}).keys()):
                        if c_ not in self.positions: self.prot_clear(c_)
            except Exception as e_: self.log(f"[交易] 接回:清移平存檔失敗 {e_!r}")

    def _resume(self, trades, order_tags, strategies, signals, working=(), order_types=None):
        """2026-10-22 使用者:「加 啟動時接回部位」:程式重開時,從元大今天的成交回報算出還沒平的部位,是這支程式開的就接回來管理。
        trades:[{code, bs 'B'/'S', lots, price, time, order_no}](時間舊到新);order_tags:{委託書號: BasketNo};
        strategies:[{no, code, status}](有效的條件單);signals:手機今天的通知(找停利 / 停損價)。
        只接「程式送的單」(BasketNo 以 T = 自動 / F = 強制 開頭)開的部位;手動在投資先生做的不管。今天已做筆數、已實現損益也一起算回來。
        2026-10-28 改成全部接回(最多 5 檔 + 強制單),回傳接回的代碼清單"""
        self._oco_saved = dict(self.load_state().get("oco") or {})   # 2026-11-10 開頭先讀(接回過程中存檔會蓋掉)
        with self.lock:
            st = self.load_state()
            self.locked |= set(st.get("locked") or [])
            net, cost, by, otyp, t_open = {}, {}, {}, {}, {}
            oman = {}; ofl = {}   # 2026-11-11 22:20 開倉 / 加碼的成交(時間, 價)→ 接回元三時檢查鐵律
            order_types = order_types or {}
            signals = signals or []                                  # 2026-10-29 稽核 #1:讀通知失敗(None)當作沒有
            # 2026-11-16 12:06 使用者「接回時先把今天的成交金額歸零再重算,並用成交序號去掉重複的成交」:11/16 斷線重開接回後程式算 5,784,900、元大總價金約 340 萬
            #   → 先歸零;同一筆成交(委託書號 + 成交時間 + 價 + 量 + 買賣)回報兩次只算一次
            self.amount_today = 0.0; _seen = set(); _tr = []
            for t in trades:
                k_ = (str(t.get("order_no", "")), str(t.get("time", "")), float(t.get("price") or 0), int(t.get("lots") or 0), str(t.get("bs", "")), str(t.get("code", "")))
                if k_ in _seen: self.log(f"[交易] 接回:重複的成交回報不算 {t.get('code')} {t.get('bs')} {t.get('lots')} 張 @ {t.get('price')}(書號 {t.get('order_no')} {t.get('time')})"); continue
                _seen.add(k_); _tr.append(t)
            trades = _tr
            # 2026-11-21 使用者「全改」(檢查 T7):接回時今天的成交金額照全部成交重算了 → 帳本也從頭記(每一筆都算過),之後對帳不會再算一次
            self.fill_rt, self.fill_rc, self.rc_rows, self.rc_ids = {}, {}, {}, set()
            self.rc_tot = {}
            for t in trades: self.rt_mark(t.get("order_no"), int(t.get("lots") or 0))
            # 2026-11-22 使用者選 B(留倉對帳):留倉的期初張數當成今天第一筆(with_carry)→ 今天回補的成交不會被當成新開的部位(手動元三 / 程式部位)接回去平;
            #   還在「留倉那一段」(淨部位沒歸 0 過)的股票不在這裡接,記在 carry_rem 交給 load_carry(照剩下張數接、回補完了不接);回補的損益照留倉均價入帳
            cseg = set()
            for t in sorted(self.with_carry(trades), key=lambda x: (Trader._tsec(x.get("time")) if Trader._tsec(x.get("time")) is not None else -1)):
              try:   # 2026-11-21 使用者「全改」(檢查 S3):一筆成交資料壞掉不能讓整個接回中斷(跳過那筆、記錄)
                  c, q = t["code"], t["lots"] * (1 if t["bs"] == "B" else -1)
                  n0 = net.get(c, 0); n1 = n0 + q
                  if t.get("carry"):                                          # 2026-11-22 使用者選 B:留倉期初部位(不算今天成交金額 / 筆數)
                      cost[c] = [abs(n1), t["price"] * abs(n1)]; by[c] = ""; cseg.add(c); net[c] = n1; continue
                  if n0 == 0 and n1 != 0:                                     # 開新部位
                      cost[c] = [abs(n1), t["price"] * abs(n1)]
                      tag = str(order_tags.get(t["order_no"], ""))
                      by[c] = "F" if tag.startswith("F") else "T" if tag.startswith("T") else ""
                      otyp[c] = str(order_types.get(t["order_no"], "") or "").strip()   # 開倉那張單的委託種類(元三平倉用同一種;判斷是不是賣庫存)
                      t_open[c] = t.get("time", "")                    # 2026-10-29 稽核 #4:開倉成交時間(找最接近的進場通知)
                      ofl[c] = [(t.get("time", ""), t["price"])]
                      if by[c]: self.n_trades += 1
                      self.amount_today += t["price"] * abs(q) * 1000
                  elif n0 != 0 and (n0 > 0) == (q > 0):                       # 同方向加碼
                      cost[c][0] += abs(q); cost[c][1] += t["price"] * abs(q); self.amount_today += t["price"] * abs(q) * 1000
                      ofl.setdefault(c, []).append((t.get("time", ""), t["price"]))
                      if not str(order_tags.get(t["order_no"], "") or "").strip(): oman.setdefault(c, []).append((t.get("time", ""), t["price"]))   # 2026-11-11 22:44 使用者「全改」 7:程式部位裡的手動加碼
                  elif n0 != 0:                                               # 平倉
                      self.amount_today += t["price"] * min(abs(q), abs(n0)) * 1000
                      if by.get(c) or c in cseg:   # 2026-11-22 使用者選 B:留倉回補也照留倉均價入帳
                          lots = min(abs(q), abs(n0)); avg = cost[c][1] / cost[c][0]; d = 1 if n0 > 0 else -1
                          self.pnl += (t["price"] - avg) * lots * 1000 * d - self.cost_amt(avg if d > 0 else t["price"], t["price"] if d > 0 else avg, lots)
                      if n1 != 0 and (n1 > 0) != (n0 > 0):                  # 2026-11-21(檢查 S3):一筆平倉多出來翻成反向部位 → 多出來的當新部位(成本 / 開倉單 / 成交金額照這筆重算)
                          cost[c] = [abs(n1), t["price"] * abs(n1)]; self.amount_today += t["price"] * abs(n1) * 1000
                          tag = str(order_tags.get(t["order_no"], "")); by[c] = "F" if tag.startswith("F") else "T" if tag.startswith("T") else ""
                          otyp[c] = str(order_types.get(t["order_no"], "") or "").strip(); t_open[c] = t.get("time", ""); ofl[c] = [(t.get("time", ""), t["price"])]; oman.pop(c, None)
                          if by[c]: self.n_trades += 1
                  if n1 == 0 or (n0 != 0 and (n1 > 0) != (n0 > 0)) or n0 == 0: cseg.discard(c)   # 2026-11-22 使用者選 B:留倉那一段結束(回補完 / 翻向 / 重新開)
                  net[c] = n1
              except Exception as e_:
                self.log(f"[交易] !! 接回:成交資料看不懂,跳過 {t!r}({e_!r})")
            # 2026-11-22 使用者選 B(留倉對帳):留倉股票的「留倉 + 今天成交」記下來給 load_carry;還在留倉那一段的不在這裡接(manual / open_mine 都排除)
            self.carry_rem = {c: (net.get(c, 0) if c in cseg else 0) for c in self.carry_base()}
            for c in list(cseg):
                q_ = self.positions.get(c)
                if q_ and q_.get("carry"):   # 已經先接了留倉(load_carry 比接回早跑)→ 張數照元大;回補完了 → 結束
                    r_ = net.get(c, 0)
                    if r_ == 0 or (r_ > 0) != (q_["dir"] > 0):
                        if not q_.get("order"): self.log(f"[交易] 接回:留倉 {c} 今天已經回補完 → 結束"); self.positions.pop(c, None)
                    elif not q_.get("order"): q_["qty"] = abs(r_)
            for c in self.carry_rem:
                q_ = self.positions.get(c)
                if c not in cseg and q_ and q_.get("carry") and not q_.get("order"): self.log(f"[交易] 接回:留倉 {c} 今天已經回補完 → 結束"); self.positions.pop(c, None)
            open_mine = [c for c, n in net.items() if n != 0 and by.get(c) and c not in cseg]
            if self.hm() < self.force_exit:   # 2026-11-08 01:00 盤中重開:元大上還掛著的手動平倉單 = 預掛(程式讓位、不掛條件單)
                for w in working:
                    c = w["code"]; n = net.get(c, 0)
                    if n and not str(w.get("tag") or "").strip() and w["bs"] == ("S" if n > 0 else "B") and w.get("no"):
                        self.prehang.setdefault(c, []).append(w["no"]); self.man_meta[w["no"]] = {"bs": w["bs"], "typ": w.get("typ", ""), "lots": w["lots"], "fl": 0, "px": w.get("px") or 0, "t": 0}   # t = 0:重開前就掛著 = 預掛
                        self.log(f"[交易] 接回:{c} 元大有手動預掛平倉 {w['lots']} 張(書號 {w['no']})→ 程式讓位、不掛條件單")
            for w in working:                                       # 2026-11-08 16:00 預掛扣額度:重開時元大上還掛著的手動新進場 / 加碼預掛也記起來(進場前先扣額度,不重發卡)
                no = w.get("no")
                if no and not str(w.get("tag") or "").strip() and no not in self.man_meta and no not in self.man_cards:
                    self.man_cards[no] = {"lots": w["lots"], "px": w.get("px") or 0, "d": 1 if w["bs"] == "B" else -1, "fl": 0, "code": w["code"]}
            for w in working:                                       # 強制進場單還掛著、還沒成交(沒有部位)→ 接成「進場中」
                c, tg = w["code"], str(w.get("tag", ""))
                if tg[:1] == "F" and net.get(c, 0) == 0 and c not in self.positions:
                    m = (st.get("forced") or {}).get(c) or {}
                    d = 1 if w["bs"] == "B" else -1
                    p = self.new_pos(c, d, FORCED, "強制部位(接回)", forced=True); p["tp_pct"], p["sl_pct"] = m.get("tp_pct"), m.get("sl_pct"); self.fix_sl_pct(p, m, c)
                    if m.get("imp"): p["imp"] = True   # 2026-12-12 改進版視窗下的單:接回也照改進版出場
                    if m.get("impn"): p["impn"] = True   # 2026-12-16 改進版新進場多:接回也照停損 3% / 停利 4% / 13:20
                    if m.get("ssm"): p["ssm"], p["ssm_typ"], p["ssm_x"], p["ssm_lots"] = m["ssm"], m.get("ssm_typ"), m.get("ssm_x"), m.get("ssm_lots")   # 2026-12-22 時時監控版接回
                    if m.get("bao_x"): p["bao_x"] = m["bao_x"]   # 2027-01-01 19:28 保利接回
                    if m.get("imp_fast"): p["imp_fast"] = True   # 2026-12-18 改進版加速
                    if m.get("added"): p["add_tag"], p["add_done"], p["add_fast"] = "(接回)", True, bool(m.get("add_fast"))   # 2026-12-19 已加碼過:接回後不再加碼、加速 5 檔照算
                    if m.get("imp_t0"): p["imp_t0"] = m["imp_t0"]   # 2026-12-19 找漏洞:接回時 t0 是空的 → 改進版 Kb 轉向 / 30 分 / 收盤離 Ka 出場整個不判;用存檔的訊號時間接回
                    if m.get("be_on"): p["be_on"] = True   # 2026-12-19 保本已啟動:接回後停損照成本(set_forced_tpsl 之後補)
                    if m.get("ts_on"): p["ts_on"] = True   # 2026-12-28 停損已縮到成本 +1.5%(接回)
                    for _nk in ("impns", "nwr_chk", "nwr_wf", "nwr_e", "nwr_lo", "impnlob", "nlw_chk", "nlw_x", "impnsdl", "nfb_chk", "nfb_x", "nrv_chk", "nrv_x", "nrv_os", "nmk_chk", "nmk_x", "ncs_chk", "ncs_wf", "ncs_e", "ncs_up", "npu_chk", "npu_n", "npu_q", "nu2_n", "nu2_q", "npu_why", "npu_wf", "npu_e", "npu_up", "fwk_chk", "fwk_n", "fwk_q", "fwk_wf", "fwk_e", "fwk_up", "pba_hi", "pba_go", "pba_sent", "add_gg", "gg_e0", "add_sxa", "imp_e0", "imp_auto", "imp_ov", "imp_sx2", "nzb_chk", "nzb_wf", "nzb_e", "pbo_x", "ndz_chk", "ndz_wf", "ndz_e"):   # 2026-12-20 新空 10 分警訊 / 突破開盤路新多 15 分轉弱:接回照舊
                        if m.get(_nk): p[_nk] = m[_nk]
                    p["order"] = {"no": w["no"], "tag": tg, "purpose": "進場", "side": w["bs"], "want": w["lots"] * 1000, "filled": 0, "cost": 0.0,
                                  "at": time.time(), "price": 0, "typ": w.get("typ", p["typ"]), "flag": "H" if d > 0 else "L", "tif": "0"}
                    self.log(f"[交易] 接回:{c} 強制進場單 {w['no']} 還掛著 → 進場中")
            manual = [c for c, n in net.items() if n != 0 and not by.get(c) and c not in cseg]   # 2026-11-22 使用者選 B:留倉那一段交給 load_carry
            if manual and self.y3 and self.enabled:                 # 2026-10-28 元三:今天手動開、還沒平的也接回來(判三管)
                for c in manual:
                  try:   # 2026-11-21 使用者「全改」(檢查 S3):一檔接回出錯不能讓其他檔(和程式開的部位)整個沒接回
                    n = net[c]; d = 1 if n > 0 else -1; avg = cost[c][1] / cost[c][0]
                    why = self.y3_skip(d, otyp.get(c, ""), c)
                    if why:
                        self.log(f"[交易] 接回:{c} 手動{'買' if d > 0 else '賣'} {abs(n)} 張 {why},不接管"); continue
                    p = self.new_pos(c, d, MANUAL, "元大手動(接回)", forced=True)
                    if otyp.get(c): p["typ"] = otyp[c]
                    p.update({"qty": abs(n), "entry": avg, "state": HOLDING, "t0": "", "tp_pct": self.y3_tp, "sl_pct": self.y3_sl}); self.set_forced_tpsl(p, avg)
                    self.resume_exiting(p, working)
                    self.sub(p); p["y3_posted"] = True
                    if p["state"] == HOLDING:
                        mo = self._resume_oco(c, strategies)   # 2026-11-21(檢查 S3):條件單查詢失敗(None)原本這裡 `for x in None` 當掉 → 整個接回中斷、程式開的部位沒接回(沒停損)
                        if mo: p["oco_no"] = mo[-1]["no"]; p["oco_live"] = True
                        self.oco_refresh(p, "接回元三")   # 2026-11-08 01:00 元三接回也照規則掛 / 刪條件單
                    self.log(f"[交易] 接回元三 {c} {'多' if d > 0 else '空'} {abs(n)} 張 均價 {avg:.2f}(停利 {p['tp']} 停損 {p['sl']})")
                    if p["state"] == HOLDING: p["_iron_pending"] = {"px": avg, "lots": abs(n), "what": "手動單(重開接回)", "fills": ofl.get(c) or []}
                  except Exception as e_:
                    self._resume_err(c, net.get(c, 0), cost, MANUAL, e_)
            elif manual:
                self.log(f"[交易] 接回:{', '.join(manual)} 有未平部位但不是程式開的(手動),不管")
            if not open_mine:
                self.log(f"[交易] 接回:沒有程式開的未平部位;今天已做 {self.n_trades} 筆、已實現 {self.pnl:+,.0f}")
                return [c for c in manual if c in self.positions] or None
            for c in open_mine:
              try:   # 2026-11-21 使用者「全改」(檢查 S3):一檔接回出錯不能讓其他檔整個沒接回
                n = net[c]; d = 1 if n > 0 else -1; avg = cost[c][1] / cost[c][0]
                if by[c] == "F":
                    m = (st.get("forced") or {}).get(c) or {}
                    p = self.new_pos(c, d, FORCED, "強制部位(接回)", forced=True)
                    p["tp_pct"], p["sl_pct"] = m.get("tp_pct"), m.get("sl_pct"); self.fix_sl_pct(p, m, c)
                    if m.get("imp"): p["imp"] = True   # 2026-12-12 改進版視窗下的單:接回也照改進版出場
                    if m.get("impn"): p["impn"] = True   # 2026-12-16 改進版新進場多:接回也照停損 3% / 停利 4% / 13:20
                    if m.get("ssm"): p["ssm"], p["ssm_typ"], p["ssm_x"], p["ssm_lots"] = m["ssm"], m.get("ssm_typ"), m.get("ssm_x"), m.get("ssm_lots")   # 2026-12-22 時時監控版接回
                    if m.get("bao_x"): p["bao_x"] = m["bao_x"]   # 2027-01-01 19:28 保利接回
                    if m.get("imp_fast"): p["imp_fast"] = True   # 2026-12-18 改進版加速
                    if m.get("added"): p["add_tag"], p["add_done"], p["add_fast"] = "(接回)", True, bool(m.get("add_fast"))   # 2026-12-19 已加碼過:接回後不再加碼、加速 5 檔照算
                    if m.get("imp_t0"): p["imp_t0"] = m["imp_t0"]   # 2026-12-19 找漏洞:接回時 t0 是空的 → 改進版 Kb 轉向 / 30 分 / 收盤離 Ka 出場整個不判;用存檔的訊號時間接回
                    if m.get("be_on"): p["be_on"] = True   # 2026-12-19 保本已啟動:接回後停損照成本(set_forced_tpsl 之後補)
                    if m.get("ts_on"): p["ts_on"] = True   # 2026-12-28 停損已縮到成本 +1.5%(接回)
                    for _nk in ("impns", "nwr_chk", "nwr_wf", "nwr_e", "nwr_lo", "impnlob", "nlw_chk", "nlw_x", "impnsdl", "nfb_chk", "nfb_x", "nrv_chk", "nrv_x", "nrv_os", "nmk_chk", "nmk_x", "ncs_chk", "ncs_wf", "ncs_e", "ncs_up", "npu_chk", "npu_n", "npu_q", "nu2_n", "nu2_q", "npu_why", "npu_wf", "npu_e", "npu_up", "fwk_chk", "fwk_n", "fwk_q", "fwk_wf", "fwk_e", "fwk_up", "pba_hi", "pba_go", "pba_sent", "add_gg", "gg_e0", "add_sxa", "imp_e0", "imp_auto", "imp_ov", "imp_sx2", "nzb_chk", "nzb_wf", "nzb_e", "pbo_x", "ndz_chk", "ndz_wf", "ndz_e"):   # 2026-12-20 新空 10 分警訊 / 突破開盤路新多 15 分轉弱:接回照舊
                        if m.get(_nk): p[_nk] = m[_nk]
                    self.set_forced_tpsl(p, p["gg_e0"] if ((p.get("add_gg") or p.get("add_sxa")) and p.get("gg_e0")) else avg)   # 2026-12-27 17:12 使用者「修」:原空加碼新空 / 時時監控版後到加碼過的,接回後停利停損照原進場價(和成交時一致),不用加碼後均價
                else:
                    tp = sl = 0.0; title = ""; judge = "接回"; body = ""; exit_it = None
                    # 2026-10-29 稽核 #4:代碼用 code_of 精確比對(原本 `c in title` 子字串,2330 會配到 23301);
                    #   有好幾則時:判別式在 TRADE_JUDGES 的優先,再選通知時間最接近元大開倉成交時間的,都一樣取最新的
                    cands = [(i, it) for i, it in enumerate(signals) if it.get("kind") in ("long", "short") and code_of(it.get("title")) == c and (it["kind"] == "long") == (d > 0)]
                    if cands:
                        m0 = minutes_of(t_open.get(c))
                        def score(x):
                            i, it = x; ms = minutes_of(it.get("t"))
                            return (0 if judge_of(it.get("body")) in self.judges else 1, abs(ms - m0) if (ms is not None and m0 is not None) else 0, -i)
                        i0, it = min(cands, key=score); body = it.get("body", "")
                        m = RE_TPSL.search(body)
                        if m: tp, sl, title = num(m.group(1)), num(m.group(2)), it.get("title", "")
                        judge = judge_of(body) or judge
                        if judge != "接回":                                   # 這則進場通知之後(斷線期間)同一判別式、同一檔已經發過平倉通知 → 接回後馬上平
                            exit_it = next((x for x in signals[i0 + 1:] if x.get("kind") in EXIT_KINDS and code_of(x.get("title")) == c and judge_of(x.get("body")) == judge), None)
                    p = self.new_pos(c, d, judge, title or "接回部位", tp=tp, sl=sl)
                    try:   # 2026-11-23 停損照真正進場價:接回時一樣從元大均價重算;沒走要用訊號那根時間
                        mp_ = RE_PX_END.search(title or ""); ps_ = num(mp_.group(1)) if mp_ else 0
                        if ps_ > 0: p["px_sig"] = ps_; p["tp_sig"], p["sl_sig"] = tp or None, sl or None
                        if "判新" in (body or ""): p["sub"] = "三2"
                        elif "極端" in (body or ""): p["sub"] = "七2"
                        elif "空 大跌" in (body or ""): p["sub"] = "七3"
                        elif "恐慌翻紅" in (body or ""): p["sub"] = "六4"
                        elif "強回" in (body or ""): p["sub"] = "六5"   # 2026-11-28 #36 六5(強勢股回檔做多):標記,鐵律照一般多單
                        elif "多 強勢" in (body or ""): p["sub"] = "六6"
                        elif "急彈空" in (body or ""): p["sub"] = "一2"   # 2026-12-05 稽核:子判別式標記補齊(判一不在沒走名單,目前不影響)
                        elif "開高走低" in (body or ""): p["sub"] = "十2"   # 2026-12-05 程式聊天室稽核:十2 漏標 → 被當判十套 45 分 0.3% 沒走(sim J102 沒有 TGNM)
                        if "✓破" in (body or ""): p["fb"] = True   # 2026-12-05 稽核:判三假突破空單 sim 不走沒走(sim_day 假突破出場只有 13:20 / 停損 / 停利 / ④⑥⑧)
                        elif "多 強者" in (body or ""): p["sub"] = "六7"   # 2026-12-01 六7(強者恆強):標記,鐵律照一般多單   # 2026-11-29 #45 六6(強勢股做多・補空檔):標記,鐵律照一般多單
                        if ps_ > 0 and avg > 0: self.sig_rebase(p, avg)
                        mb_ = RE_BAR.match(body or "")
                        if mb_: p["t_sig"] = mb_.group(1).zfill(5)
                    except Exception as e_: self.log(f"[交易] 接回 {c} 停損照均價重算失敗 {e_!r}")
                    p["no_max_move"] = False   # 2026-11-11 14:17 全改:假突破也套 ±6.5%   # 原 "✓破" in body   # 2026-10-29 稽核 #4:假突破空單接回後一樣不套 ±6.5%
                    if exit_it: p["resume_exit"] = "接回:斷線期間已有平倉通知 " + exit_it.get("title", "")
                p["qty"], p["entry"], p["state"] = abs(n), avg, HOLDING
                p["t0"] = ""
                self.resume_exiting(p, working)
                rx = p.pop("resume_exit", None)
                if rx and p["state"] == HOLDING:
                    self.log(f"[交易] {c} {p['judge']} 程式沒在跑時已經發過平倉通知 → 接回後馬上平倉")
                    self.sub(p); self.exit_pos(p, rx, self.last_px.get(c, avg)); continue
                self.sub(p)
                if oman.get(c) and p["state"] == HOLDING:   # 2026-11-11 22:44 使用者「全改」 7:重開接回的程式部位裡有手動加碼 → 照鐵律檢查
                    p["_iron_pending"] = {"px": oman[c][-1][1], "lots": len(oman[c]), "what": "手動加碼(重開接回)", "fills": oman[c]}
                oco = self._resume_oco(c, strategies)
                if oco:
                    p["oco_no"] = oco[-1]["no"]; p["oco_live"] = True
                self.log(f"[交易] 接回部位 {c} {p['judge']} {'多' if d > 0 else '空'} {abs(n)} 張 均價 {avg:.2f} 停利 {p['tp'] or '?'} 停損 {p['sl'] or '?'};"
                         f"元大條件單 {'在(' + p['oco_no'] + ')' if oco else '沒有'}")
                if oco and (not self.oco_ok(c) or self.prehang.get(c)):   # 13:20 後接回 / 有預掛 → 元大上還在的條件單刪掉(有預掛的下面照沒預掛的張數重掛)
                    self.gw.delete_oco(p["oco_no"]); p["oco_live"] = False; self.log(f"[交易] 接回:{c} 已過 {self.force_exit} 或有預掛 → 刪除元大條件單 {p['oco_no']}")
                if (not oco or self.prehang.get(c)) and self.oco_ok(c) and self.oco_tp(p) and p["sl"]:
                    p["oco_no"] = None; self.oco_q.append(c)
                    self.gw.place_oco(c, p["mkt"], d, self.oco_lots(c), self.oco_tp(p), self.oco_sl(p))
                elif not (self.oco_tp(p) and p["sl"]):
                    self.log(f"[交易] !! {c} 找不到停利 / 停損價,只剩 ±{self.max_move}%、手機平倉通知、強平和 13:20 會出場")
              except Exception as e_:
                self._resume_err(c, net.get(c, 0), cost, FORCED if by.get(c) == "F" else "接回", e_)
            self.log(f"[交易] 接回 {len(open_mine)} 檔;今天已做 {self.n_trades} 筆、已實現 {self.pnl:+,.0f}")
            return open_mine

    def _resume_oco(self, c, strategies):
        """2026-11-21 使用者「全改」(檢查 S3):接回時這檔在元大的條件單;strategies = None(查詢失敗)→ 用狀態檔存下的編號(2026-11-10 15:16 同一套,元三接回也一樣)"""
        if strategies is None:   # 2026-11-10 15:16 元大條件單查詢失敗 → 用狀態檔存下的編號(重開前程式掛的那張),不再當作沒有、重掛一張(兩張同時在,碰停損會平兩次)
            sv = (getattr(self, "_oco_saved", None) or {}).get(c)
            self.log(f"[交易] 接回:{c} 元大條件單查不到 → " + (f"用存下的編號 {sv}" if sv else "狀態檔也沒有,當作沒有條件單"))
            return [{"code": c, "no": str(sv)}] if sv else []
        return [x for x in strategies if isinstance(x, dict) and x.get("code") == c]

    def _resume_err(self, c, n, cost, judge, e):
        """2026-11-21 使用者「全改」(檢查 S3):接回某一檔出錯 → 記錄、推手機;部位至少接成最基本的持倉(±6.5% / 13:20 / 強平照管),不要變成沒人管"""
        self.log(f"[交易] !! 接回 {c} 出錯 {e!r} → 先接成最基本的持倉(±{self.max_move:g}% / {self.force_exit} / 強平照管),其他檔照常接回")
        try:
            q = self.positions.get(c)
            if n and (not q or not q.get("qty") or q.get("state") not in (HOLDING, EXITING)):
                d = 1 if n > 0 else -1; avg = cost[c][1] / cost[c][0] if cost.get(c) and cost[c][0] else (self.last_px.get(c) or 0.0)
                q = self.new_pos(c, d, judge, "接回部位(出錯,基本管理)", forced=judge in (MANUAL, FORCED))
                q.update({"qty": abs(n), "entry": avg, "state": HOLDING, "t0": ""})
                if judge in (MANUAL, FORCED): q.update({"tp_pct": self.y3_tp, "sl_pct": self.y3_sl, "y3_posted": True}); self.set_forced_tpsl(q, avg)
        except Exception as e2: self.log(f"[交易] !! 接回 {c} 基本持倉也失敗 {e2!r}")
        try: self.alert(f"⚠ 接回 {c} 出錯", f"{e!r}"[:120] + ";已先接成基本持倉(±6.5% / 13:20 照管),請在投資先生確認")
        except Exception: pass

    def resume_exiting(self, p, working):
        """2026-10-28 獨立檢查 #4 / 平倉檢查 #3:接回時,程式送的平倉方向委託還掛著(例如鎖跌停)→ 接成「平倉中」,不再送第二張(元三也適用)"""
        c, d = p["code"], p["dir"]
        wx = [w for w in working if w["code"] == c and w["bs"] == ("S" if d > 0 else "B") and str(w.get("tag", ""))[:1] in ("T", "F", "R")]
        if not wx:
            return
        w = wx[-1]; p["state"] = EXITING; p["force_limit"] = True
        p["order"] = {"no": w["no"], "tag": w.get("tag", ""), "purpose": "平倉", "side": w["bs"], "want": w["lots"] * 1000, "filled": 0, "cost": 0.0,
                      "at": time.time(), "price": 0, "typ": w.get("typ", p["typ"]), "flag": "H" if d < 0 else "L", "tif": "0"}
        if w["lots"] < p["qty"]:
            p["order"]["want"] = w["lots"] * 1000; p["order"]["partial"] = True     # 掛著的比部位少:成交後剩下的再送
        self.log(f"[交易] 接回:{c} 平倉單 {w['no']} 還掛著({w['lots']} 張)→ 平倉中,等它成交")

    def sub(self, p):
        """平倉檢查 #7:部位的股票補訂閱逐筆(不在名單上也盯得到價);bridge 回傳市場就用它"""
        try:
            m = self.want_sub(p["code"])
            if m: p["mkt"] = self.mkt_of[p["code"]] = str(m)
        except Exception as e:
            self.log(f"[交易] {p['code']} 補訂閱失敗 {e}")

    def y3_skip(self, d, typ, code=""):
        """平倉檢查 #6(2026-10-28 18:57 使用者「13.20 開始 一連串平倉動作 皆以元大庫存為主 讓庫存裡只剩下一檔我以前買過現在已經下市無法刪除的股票」):
           帳戶平常沒有庫存(只有下市的 YY0070),所以手動賣出 = 當沖放空,照接;只排除 TRADE_IGNORE_CODES 裡的股票(下市股)"""
        if code and code in self.ignore:
            return "在 TRADE_IGNORE_CODES(不管的股票)"
        return None

    @staticmethod
    def pos_fills(trades, c, d):
        """2026-11-21 使用者「全改」(檢查 T4):元大今天這檔的成交,只取「最後一段方向 = d 的部位」(淨部位從 0 開出去起算;一筆翻成反向的,多出來的算新的一段)。
        回 (開倉 / 加碼 [(張, 價, 成交)], 平倉 [(張, 價, 成交)]);更早已經來回平掉的那幾筆不算(原本同方向全部平均,均價會被上一筆拉走)"""
        net = 0; cur = None; last = ([], [])
        for t in sorted((t for t in trades if t.get("code") == c), key=lambda x: (Trader._tsec(x.get("time")) if Trader._tsec(x.get("time")) is not None else -1)):
            q = int(t["lots"]) * (1 if t["bs"] == "B" else -1); px = float(t["price"]); n1 = net + q
            if not q: continue
            if net == 0:
                cur = ([(abs(q), px, t)], [], 1 if q > 0 else -1)
            elif (net > 0) == (q > 0):
                cur[0].append((abs(q), px, t))
            else:
                cur[1].append((min(abs(q), abs(net)), px, t))
                if n1 != 0 and (n1 > 0) != (net > 0): cur = ([(abs(n1), px, t)], [], 1 if n1 > 0 else -1)
            if cur and cur[2] == d: last = (cur[0], cur[1])
            net = n1
        return last

    @staticmethod
    def fills_avg(fs, default=0.0, last_lots=None):
        """(張, 價, …) 的加權均價;last_lots = 只取最後那幾張(平倉價用最近的成交)"""
        if last_lots:
            out, need = [], int(last_lots)
            for x in reversed(fs):
                if need <= 0: break
                k = min(int(x[0]), need); out.append((k, x[1])); need -= k
            fs = out
        q = sum(int(x[0]) for x in fs)
        return (sum(int(x[0]) * float(x[1]) for x in fs) / q) if q else default

    # ── 2026-11-21 使用者「全改」(檢查 T7 / T9 / T10):元大每一筆成交「已經算過」的帳本(每一張的成交金額只算一次;對帳先入帳、晚到的回報不再算第二次)──
    #   fill_rt[書號] = 即時回報(on_other_fill / 程式自己的單 / 接回)已經處理過的張數;fill_rc[書號] = 對帳(reconcile)處理過的張數;
    #   rc_rows[書號] = 對帳處理過、還沒等到即時回報的那幾筆 [剩幾張, 價]:之後同書號、同價的回報來了 = 晚到的同一筆 → 不再處理
    @staticmethod
    def _no(no):
        return str(no or "").strip()

    def rt_mark(self, no, lots):
        """2026-11-21 使用者「全改」(檢查 T7):即時回報已經處理(成交金額已算)的張數記下來;手動多平接元三遞迴用的「書號+x」記在原書號"""
        no = self._no(no)
        if no.endswith("+x"): no = no[:-2]
        if no and lots > 0:
            d_ = self.__dict__.setdefault("fill_rt", {}); d_[no] = d_.get(no, 0) + int(lots)

    def rc_pick(self, trades, fs, lots):
        """2026-11-21 使用者「全改」(檢查 T7 / T10):從部位的成交 fs [(張, 價, 成交)] 由新到舊挑出還沒被「即時回報 / 對帳」算過的張數(最多 lots 張);
           回 [(張, 價, 成交)]。挑不到 = 那幾張早就算過了(不能再算一次成交金額 / 不能再入帳一次)"""
        rt = self.__dict__.setdefault("fill_rt", {}); rc = self.__dict__.setdefault("fill_rc", {})
        tot = {}
        for t in trades:
            k = self._no(t.get("order_no"))
            if k: tot[k] = tot.get(k, 0) + int(t.get("lots") or 0)
        left = {k: max(0, v - rt.get(k, 0) - rc.get(k, 0)) for k, v in tot.items()}
        out, need = [], int(lots)
        for k_, px, t in reversed(fs):
            if need <= 0: break
            no = self._no(t.get("order_no"))
            a = min(int(k_), need, left.get(no, 0)) if no else min(int(k_), need)
            if a > 0:
                out.append((a, px, t)); need -= a
                if no: left[no] -= a
        return out

    @staticmethod
    def _tsec(x):   # 2026-11-26 成交排序也改用它(元大時間是 12 小時制「下午 01:20」,直接比字串會排錯)
        """2026-11-21 使用者「改 A」(A4):成交時間 → 一天的第幾秒(格式 / 精度不同都能比):'2026/11/23 09:35:00'、'09:35:00.123'、
           '下午 01:05:02'、'093500'、'093500123';看不懂 / 空的回 None"""
        s_ = str(x or "").strip()
        if not s_: return None
        m = re.search(r"(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,](\d+))?)?", s_)
        if m:
            h, mi, se = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
            if re.search(r"下午|PM", s_, re.I) and h < 12: h += 12
            if re.search(r"上午|AM", s_, re.I) and h == 12: h = 0
            return h * 3600 + mi * 60 + se + (float("0." + m.group(4)) if m.group(4) else 0.0)
        m = re.fullmatch(r"(\d{2})(\d{2})(\d{2})(\d{0,6})", s_)
        if m: return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + (float("0." + m.group(4)) if m.group(4) else 0.0)
        return None

    def rc_use(self, picks, trades=None):
        """2026-11-21 使用者「全改」(檢查 T9):對帳用掉的成交記下來(之後那筆的即時回報晚到 → rc_skip 認得,不再開新部位 / 加碼 / 入帳)
           2026-11-21 使用者「改 A」(A4):每筆另外記成交時間(一天的第幾秒)和記下來的時間(沒時間可比時過期用);這張書號當時的成交總張數記在 rc_tot
             (之後對帳看到總張數變多 → rc_prune 拿掉舊的);同一筆的判斷加上「同樣內容的第幾筆」(trades 有給時:真的分筆成交、內容完全一樣的兩筆各記一次)"""
        rc = self.__dict__.setdefault("fill_rc", {}); rows = self.__dict__.setdefault("rc_rows", {}); ids = self.__dict__.setdefault("rc_ids", set())
        tot = self.__dict__.setdefault("rc_tot", {})
        occ, nth, per = {}, {}, {}
        for t in trades or []:
            k0 = (self._no(t.get("order_no")), str(t.get("time", "")), float(t.get("price") or 0), int(t.get("lots") or 0), str(t.get("bs", "")))
            nth[id(t)] = occ.get(k0, 0); occ[k0] = occ.get(k0, 0) + 1
            if k0[0]: per[k0[0]] = per.get(k0[0], 0) + k0[3]
        for a, px, t in picks:
            no = self._no(t.get("order_no"))
            if not no: continue
            rc[no] = rc.get(no, 0) + int(a)
            if no in per: tot[no] = max(tot.get(no, 0), per[no])
            rid = (no, str(t.get("time", "")), float(t.get("price") or 0), int(t.get("lots") or 0), str(t.get("bs", "")), nth.get(id(t), 0))
            if rid not in ids:   # 同一筆成交(例如一筆多平:前幾張平倉、後幾張接元三)只記一次整筆
                ids.add(rid); rows.setdefault(no, []).append([int(t.get("lots") or 0), float(t.get("price") or 0), self._tsec(t.get("time")), time.time()])

    def rc_prune(self, trades):
        """2026-11-21 使用者「改 A」(A4):對帳看到某張書號今天成交的總張數比當初記 rc_rows 時多 = 那張單之後又成交了(手動限價單分批成交),
           即時回報那條路是通的 → 舊的「等晚到回報」紀錄拿掉(不然新的成交回報同價就被當成晚到的舊回報吞掉)"""
        rows = self.__dict__.get("rc_rows") or {}; tot = self.__dict__.get("rc_tot") or {}
        if not rows: return
        per = {}
        for t in trades or []:
            no_ = self._no(t.get("order_no"))
            if no_: per[no_] = per.get(no_, 0) + int(t.get("lots") or 0)
        for no_ in list(rows):
            if no_ in tot and per.get(no_, 0) > tot[no_]:
                self.log(f"[交易] 對帳:書號 {no_} 之後又成交了(總共 {per[no_]} 張 > 記錄時 {tot[no_]} 張)→ 拿掉等晚到回報的舊紀錄")
                rows.pop(no_, None); tot[no_] = per[no_]

    def rc_skip(self, no, lots, price, tm=None):
        """2026-11-21 使用者「全改」(檢查 T9):這筆即時成交回報是不是對帳已經處理過的同一筆(同書號、同價、張數沒超過)→ True = 不要再處理
           2026-11-21 使用者「改 A」(A4):原本只看書號 + 價 + 張數、記錄永遠不過期 → 同一張手動限價單之後同價又成交(分批成交)會被當成晚到的舊回報吞掉。
             改成:回報有成交時間 tm → 要和記錄的時間一樣(容許 TRADE_RC_TIME_TOL 秒,預設 3;格式 / 精度不同照樣比),時間不同 = 新的成交;
             回報沒有時間 → 只認對帳記下來 TRADE_RC_TTL_SEC 秒(預設 180)內的(晚到的回報通常在重連後馬上來;之後真的吞錯,下一次對帳照元大補回來);
             元大查詢把一筆拆成好幾列、即時回報合成一筆 → 同書號、同價、同時間的幾列加起來夠就算同一筆"""
        rows = self.__dict__.get("rc_rows", {}).get(self._no(no))
        if not rows or lots <= 0: return False
        tol = float(getattr(self, "rc_tol", 3.0)); ttl = float(getattr(self, "rc_ttl", 180.0))
        ts = self._tsec(tm) if tm else None; now = time.time()
        cand = []
        for r in rows:
            if r[0] <= 0 or abs(r[1] - float(price)) >= 1e-6: continue
            rt_ = r[2] if len(r) > 2 else None; at_ = r[3] if len(r) > 3 else now
            if ts is not None and rt_ is not None:
                if abs(ts - rt_) > tol: continue                     # 時間不同 = 不同筆(之後新的成交)
            elif now - at_ > ttl: continue                          # 沒時間可比:太久以前記的不再當成同一筆
            cand.append(r)
        if not cand: return False
        for r in cand:                                              # 一列就夠
            if r[0] >= lots:
                r[0] -= lots
                if r[0] <= 0: rows.remove(r)
                return True
        grp = {}
        for r in cand: grp.setdefault(round(r[2]) if len(r) > 2 and r[2] is not None else None, []).append(r)
        for g in grp.values():                                      # 同時間的幾列加起來(查詢拆列、回報合成一筆)
            if sum(r[0] for r in g) >= lots:
                need = lots
                for r in g:
                    a = min(r[0], need); r[0] -= a; need -= a
                    if r[0] <= 0: rows.remove(r)
                    if need <= 0: break
                return True
        return False

    def dup_fill(self, p, k, order_no, qty, price):
        """2026-11-21 使用者「全改」(檢查 T10):程式進場單(k = "ioc" / "entry")晚到的成交是不是重複的回報:
           這張單的成交加起來會超過下單張數(不可能)而且同書號、同股數、同價的成交已經收過 → True(不再併);不是重複 → 記下來,回 False"""
        sig = [self._no(order_no), int(qty), round(float(price), 4)]; sigs = p.setdefault(k + "_sigs", [])
        if p.get(k + "_want") and p.get(k + "_got", 0) + qty > p[k + "_want"] and sig[0] and sig in sigs:
            return True
        p[k + "_got"] = p.get(k + "_got", 0) + qty; sigs.append(sig)
        return False

    @staticmethod
    def dedupe_trades(trades):
        """2026-11-21 使用者「全改」(檢查 T10):元大成交查詢同一筆回兩次(書號 + 時間 + 價 + 量 + 買賣 + 代碼都一樣)只算一次(接回已經這樣做,對帳也要)"""
        seen, out = set(), []
        for t in trades or []:
            k_ = (str(t.get("order_no", "")), str(t.get("time", "")), float(t.get("price") or 0), int(t.get("lots") or 0), str(t.get("bs", "")), str(t.get("code", "")), str(t.get("fill_id", "")))   # 2026-11-21「改 A」(A2):序號不同 = 不同筆
            if k_ in seen: continue
            seen.add(k_); out.append(t)
        return out

    def reconcile(self, trades, working, tags=None, types=None):
        """2026-10-28 模擬測試(幾百個隨機交易日)找到:斷線 / 重開時漏掉的回報 → 元大有部位、程式不知道(或張數不對),要到 13:20 才會被平。
        盤中每分鐘(和每次重連後)拿元大今天的成交對一次帳;同一個差異連續兩次都在(排除回報還在路上)才處理:
          · 元大有、程式沒有,開倉那筆是手動 → 接成元三(停利 / 停損照判三 %)
          · 元大有、程式沒有,開倉那筆是程式的單(晚到的成交 / 多平反向)→ 馬上漲停 / 跌停平掉
          · 程式有、張數跟元大不一樣(沒有單在跑)→ 以元大為準;元大已經 0 → 結束這個部位"""
        tags = tags or {}; types = types or {}
        # 2026-11-21 使用者「全改」(檢查 T10):元大同一筆成交回兩次只算一次(接回本來就這樣做)
        # 2026-11-21 使用者「改 A」(A2):沒有成交序號時,同書號、同秒、同價、同量的兩筆可能是真的分筆成交(空 2 張成交 1+1)→ 去重複會把部位縮成 1 張。
        #   改成只有成交帶序號(bridge.env FILL_ID_FIELD)才去重複;沒有序號就照原樣,可疑重複交給 bridge 的 fills_guard(會參考程式自己記的部位)
        if any(str(t.get("fill_id") or "").strip() for t in trades or []): trades = self.dedupe_trades(trades)
        else: trades = list(trades or [])
        with self.lock:
            self.rc_prune(trades)   # 2026-11-21 使用者「改 A」(A4):書號之後又成交了 → 舊的「等晚到回報」紀錄拿掉
            # 2026-11-22 使用者選 B(留倉對帳):淨部位 = 留倉期初張數 + 今天成交(原本只看今天成交 → 留倉沒在不管名單的,淨 0、兩次對帳後被結束,之後沒停損 / 13:20)。
            #   今天回補了 → 淨 0 → 照一般平倉入帳(留倉均價 → 回補價)後結束;部分回補 → 張數照元大、回補那幾張入帳
            trades = self.with_carry(trades)
            net, opener, otyp = {}, {}, {}
            for t in sorted(trades, key=lambda x: (Trader._tsec(x.get("time")) if Trader._tsec(x.get("time")) is not None else -1)):
                c = t["code"]; n0 = net.get(c, 0); n1 = n0 + t["lots"] * (1 if t["bs"] == "B" else -1)
                if n1 != 0 and (n0 == 0 or (n0 > 0) != (n1 > 0)):
                    opener[c] = str(tags.get(t["order_no"], "") or ""); otyp[c] = str(types.get(t["order_no"], "") or "").strip()
                net[c] = n1
            self.ph_stale(working)   # 2026-11-26 使用者「全改」(稽核 3)
            mytags = {p["order"]["tag"] for p in self.positions.values() if p.get("order")}
            busy = {w["code"] for w in working if w.get("tag") not in mytags}   # 別的(手動)委託還掛著 = 先不動;程式自己的單不算
            seen, self.recon_seen = getattr(self, "recon_seen", {}), {}
            for c in set(net) | set(self.positions):
                if c in self.ignore or (c in busy and c in self.positions):   # 2026-11-26 使用者「全改」(稽核 2):別的手動單掛著只擋「改張數」;程式完全沒有這檔部位 → 照樣接回(原本整檔跳過,手動單掛多久就沒人管多久)
                    continue
                n = net.get(c, 0); p = self.positions.get(c)
                if p and p.get("add_tag") and not p.get("add_done") and time.time() - p.get("add_at", 0) < 90: continue   # 2026-12-18 速單加碼單還在處理 → 這輪先不對這檔
                if p and p["state"] == EXITING and p.get("order") and not p["order"].get("dead") and p["order"]["purpose"] == "平倉":
                    # 模擬測試 seed 2233:平倉單掛著(例如鎖漲停)時,漏了回報的手動加碼 → 平倉單張數不夠;元大淨部位跟「部位 − 已成交」對不上兩次 → 改張數取消重送
                    o = p["order"]; left = (p["qty"] - o["filled"] // 1000) * p["dir"]
                    if n == left or n == 0 or (n > 0) != (p["dir"] > 0):
                        continue
                    key = ("x", n, left)
                    if seen.get(c) != key:
                        self.recon_seen[c] = key; continue
                    self.log(f"[交易] 對帳:{c} 平倉中,元大還有 {abs(n)} 張、平倉單只剩 {abs(left)} 張 → 改成 {abs(n)} 張重送")
                    p["qty"] = abs(n) + o["filled"] // 1000; self.resize_exit(p, "對帳張數不同"); continue
                if p and p.get("wait_confirm") and p["state"] == ENTERING and p.get("order") and not p["order"].get("filled"):
                    # 2026-10-29 23:55 使用者「現在做」:進場單「等確認」中(IOC 沒收到回報),元大的成交才是準的:連續兩次看到
                    #   元大有同方向的部位 → 當成這張單成交了(張數、均價照元大),走一般進場成交流程(停利 / 停損照通知);元大 0 張 → 確定沒成交,拿掉
                    if n != 0 and (n > 0) != (p["dir"] > 0):
                        continue                                          # 方向相反 = 不是這張單,交給 60 秒逾時 / 下面的規則
                    key = ("w", n)
                    if seen.get(c) != key:
                        self.recon_seen[c] = key; continue
                    o = p["order"]
                    ml, mc = p.get("man_lots", 0), p.get("man_cost", 0.0)   # 2026-11-02 元大的張數包含進場中的手動成交,扣掉才是程式這張單成交的
                    if n == 0 or abs(n) <= ml:
                        # 2026-10-31 改 C:元大確認 IOC 一張都沒成交 → 照樣可以改掛漲停 / 跌停補進場(現價還在訊號價 ±0.5% 內才補)
                        if (self.entry_fallback and not o.get("fallback") and o.get("tif") != "0" and not p.get("forced") and not p.get("close_after_entry")
                                and self.entry_fallback_send(p, o)):
                            self.log(f"[交易] 對帳:{c} 進場單等確認中,元大連續兩次都沒有這檔部位 → 確定 IOC 沒成交,已改掛補單"); continue
                        if self.man_only(p, "對帳:進場單確定沒成交"): continue
                        self.log(f"[交易] 對帳:{c} 進場單等確認中,元大連續兩次都沒有這檔部位 → 確定沒成交,拿掉"); p["order"] = None; self.positions.pop(c, None); self.mark_skip(p); continue
                    # 2026-11-21 使用者「全改」(檢查 T4):均價只算這個部位的成交(原本今天同方向全部平均,先前來回做過同一檔 → 均價被拉走、一轉持倉就移平)
                    avg = self.fills_avg(self.pos_fills(trades, c, p["dir"])[0], self.last_px.get(c) or p["entry"])
                    np_ = abs(n) - ml; pc = avg * abs(n) * 1000 - mc; avg_p = pc / (np_ * 1000) if np_ > 0 and pc > 0 else avg
                    self.log(f"[交易] 對帳:{c} 進場單等確認中,元大有 {abs(n)} 張(手動 {ml})→ 程式這張當成成交 {np_} 張(均價 {avg_p:.2f}),轉持倉")
                    # 2026-11-21 使用者「全改」(檢查 T9):這幾張是對帳才看到的 → 記下來,IOC 的成交回報之後才到不會再併一次
                    self.rc_use(self.rc_pick(trades, self.pos_fills(trades, c, p["dir"])[0], np_), trades); o["_rc"] = True
                    o["filled"] = np_ * 1000; o["cost"] = avg_p * np_ * 1000; o["dead"] = True; self.after_report(p); continue
                if p and (p.get("order") or p["state"] != HOLDING):
                    continue                                              # 程式自己的單還在跑,以它為準
                mine = p["qty"] * p["dir"] if p else 0
                if mine == n:
                    continue
                key = (n, mine)
                if seen.get(c) != key:
                    self.recon_seen[c] = key; continue                    # 第一次看到:可能回報還在路上,下一分鐘再確認
                if p:
                    if n == 0 or (n > 0) != (p["dir"] > 0):
                        # 2026-11-21 使用者「全改」(檢查 T5):原本只拿掉部位 → 今天損益 / 成交金額都少算(當天虧損上限、500 萬額度看不到)。
                        #   改:照一般平倉入帳(平倉價 = 元大今天這個部位最近的平倉成交均價,沒有就用現價),走 finish_pos(平倉卡、預掛清掉)
                        cl = self.pos_fills(trades, c, p["dir"])[1]
                        # 2026-11-21 使用者「全改」(檢查 T10):只入帳元大真的有、還沒被即時回報算過的平倉成交(rc_pick);沒有平倉成交的那幾張 = 程式自己多記了
                        #   (進場回報重複 / IOC 晚到併兩次)→ 不入帳(原本照現價當成平倉 → 假損益算進當天虧損上限),只改成元大的張數、推手機
                        pk = self.rc_pick(trades, cl, max(p["qty"], 0)); bk = sum(x[0] for x in pk)   # 2026-11-22 使用者選 B(留倉對帳):留倉也照元大的回補成交入帳(原本不入帳)
                        xp = self.fills_avg(pk, self.last_px.get(c) or p["entry"])
                        self.log(f"[交易] 對帳:{c} 元大已經沒有這個部位(程式記 {mine})→ " + f"照元大的平倉成交入帳 {bk} 張 @ {xp:.2f}(" + ("留倉回補 / " if p.get("carry") else "元大條件單 / ") + "手動 / 回報漏了)後結束"); p["order"] = None
                        if p.get("oco_live"): self.gw.delete_oco(p["oco_no"]); p["oco_live"] = False; self.log(f"[交易] 對帳:{c} 部位沒了 → 刪除元大條件單 {p['oco_no']}")
                        # 2026-11-22 使用者選 B(留倉對帳):留倉部位和一般部位一樣入帳 / finish_pos(原本只拿掉、不入帳)
                        p["exit_why"] = p.get("exit_why") or "元大條件單 / 手動"
                        try:
                            if bk: self.book_close(p, bk, xp); self.rc_use(pk, trades)   # 2026-11-21(檢查 T9):用掉的平倉成交記下來,那筆回報晚到(例如條件單 YA…)不會再開反向元三
                        except Exception as e_: self.log(f"[交易] !! 對帳:{c} 平倉入帳失敗 {e_!r}")
                        if p["qty"] > 0:
                            self.log(f"[交易] !! 對帳:{c} 程式多記了 {p['qty']} 張(元大今天沒有這幾張的平倉成交:回報重複 / 晚到併兩次)→ 不入帳,張數以元大為準")
                            self.alert(f"⚠ {self.name_of(c)} {c} 張數對不上,以元大為準", f"程式記 {abs(mine)} 張、元大 {abs(n) if (n > 0) == (p['dir'] > 0) else 0} 張;多記的 {p['qty']} 張元大沒有平倉成交,不算損益")
                            p["qty"] = 0
                        self.finish_pos(p); self.flat_watch.pop(c, None)   # 漏掉的平倉回報晚到不能當成「多平」去補回
                        if n == 0: continue
                    else:
                        self.log(f"[交易] 對帳:{c} 程式記 {abs(mine)} 張、元大 {abs(n)} 張 → 以元大為準"); more = abs(n) > abs(mine)
                        # 2026-11-21 使用者「全改」(檢查 T5):張數變了也要入帳:變少 = 漏了平倉回報 → 照平倉入帳(損益 / 成交金額);變多 = 漏了加碼回報 → 成交金額、均價照元大成交算
                        op_, cl_ = self.pos_fills(trades, c, p["dir"]); dq = abs(abs(n) - abs(mine))
                        if not more:   # 2026-11-22 使用者選 B(留倉對帳):留倉部位也照一般規則(原本只改張數不入帳)
                            # 2026-11-21 使用者「全改」(檢查 T10):張數變少 → 先看元大今天有沒有這幾張「還沒算過」的平倉成交:有才照平倉入帳;
                            #   沒有 = 程式自己多記了(進場回報重複 / IOC 晚到併兩次)→ 只改張數、推手機,不當成現價平倉(假損益)
                            pk = self.rc_pick(trades, cl_, dq); bk = sum(x[0] for x in pk)
                            if bk:
                                xp = self.fills_avg(pk, self.last_px.get(c) or p["entry"]); w0 = p.get("exit_why")
                                p["exit_why"] = "元大條件單 / 手動"; self.book_close(p, bk, xp); p["exit_why"] = w0; self.rc_use(pk, trades)
                            if bk < dq:
                                self.log(f"[交易] !! 對帳:{c} 程式多記了 {dq - bk} 張(元大今天沒有這幾張的平倉成交:回報重複 / 晚到併兩次)→ 不入帳,張數以元大為準")
                                self.alert(f"⚠ {self.name_of(c)} {c} 張數對不上,以元大為準", f"程式記 {abs(mine)} 張、元大 {abs(n)} 張;多記的 {dq - bk} 張元大沒有平倉成交,不算損益")
                        else:
                            # 2026-11-21 使用者「全改」(檢查 T7 / T9):成交金額只算還沒算過的那幾張;用掉的成交記下來(手動加碼的回報晚到不會再併一次)
                            pk = self.rc_pick(trades, op_, dq)
                            ap = self.fills_avg(op_, self.last_px.get(c) or p["entry"], last_lots=dq)
                            p["entry"] = (p["entry"] * abs(mine) + ap * dq) / abs(n); self.amount_today += sum(x[0] * float(x[1]) for x in pk) * 1000; self.rc_use(pk, trades)
                            if p.get("judge") in (MANUAL, FORCED) and (p.get("tp_pct") or p.get("sl_pct")): self.set_forced_tpsl(p, p["entry"])
                        p["qty"] = abs(n); self.oco_refresh(p, "對帳張數以元大為準")
                        if more and p.get("add_tag"): self.log(f"[交易] 對帳:{c} 多出來的是速單加碼(回報沒收到)→ 照元大張數 / 均價管,不當手動加碼")
                        elif more:   # 2026-11-11 22:44 使用者「全改」 6:張數變多 = 漏了回報的手動加碼 → 照鐵律檢查(手動那幾筆的成交時間 / 價,整個部位張數)
                            mf = [(x[2].get("time", ""), x[1]) for x in op_ if not str(tags.get(x[2].get("order_no"), "") or "").strip()]   # 2026-11-21(檢查 T4):只看這個部位的成交
                            p["_iron_pending"] = {"px": mf[-1][1] if mf else (self.last_px.get(c) or p["entry"]), "lots": abs(n) - abs(mine), "what": "手動加碼(對帳才看到)", "fills": mf or None}
                        continue
                d = 1 if n > 0 else -1; px = self.last_px.get(c) or 0
                if opener.get(c, "")[:1] in ("T", "F", "R"):
                    self.log(f"[交易] !! 對帳:{c} 元大有 {abs(n)} 張{'多' if d > 0 else '空'}單、程式不知道(程式的單晚到 / 多平)→ 馬上平掉")
                    self.alert(f"⚠ {c} 對帳發現 {abs(n)} 張沒管到", f"程式的單晚到成交 / 多平,已{'跌停賣出' if d > 0 else '漲停買回'}")
                    self.recon_card(c, d, abs(n), trades, px)
                    pk = self.rc_pick(trades, self.pos_fills(trades, c, d)[0], abs(n)); self.rc_use(pk, trades)   # 2026-11-21 使用者「全改」(檢查 T7):只算還沒算過的張數
                    self.amount_today += sum(x[0] * float(x[1]) for x in pk) * 1000   # 2026-11-21(檢查 T5):漏掉回報的開倉成交也算成交金額
                    self.rebuy(c, d, abs(n), px or 0, None, otyp.get(c) or None)
                elif any(t.get("order_no") in self.ph_cancel for t in trades if t["code"] == c and t["bs"] == ("B" if d > 0 else "S")):
                    # 2026-11-07 23:38 使用者「再補」:漏了回報、對帳才看到的部位,其實是強平時程式取消掉的預掛(取消前成交)→ 不接成元三,馬上再強平
                    self.log(f"[交易] !! 對帳:{c} 元大有 {abs(n)} 張{'多' if d > 0 else '空'}單,是強平時取消掉的手動預掛成交的 → 馬上再強平")
                    self.alert(f"⚠ {self.name_of(c)} {c} 預掛取消前成交了", f"對帳才發現多出 {abs(n)} 張{'多' if d > 0 else '空'}單,程式已再強平({'跌停賣出' if d > 0 else '漲停買回'})")
                    self.recon_card(c, d, abs(n), trades, px)
                    pk = self.rc_pick(trades, self.pos_fills(trades, c, d)[0], abs(n)); self.rc_use(pk, trades)   # 2026-11-21 使用者「全改」(檢查 T7 / T9):只算還沒算過的;取消的預掛回報晚到不會再強平一次
                    self.amount_today += sum(x[0] * float(x[1]) for x in pk) * 1000   # 2026-11-21(檢查 T5):同上
                    self.rebuy(c, d, abs(n), px or 0, None, otyp.get(c) or None)
                elif self.y3 and self.enabled:
                    p = self.new_pos(c, d, MANUAL, "元大手動(對帳接回)", forced=True); self.prot_clear(c)   # 2026-11-21(檢查 T3):新部位,清掉上一筆的移平存檔
                    if otyp.get(c): p["typ"] = otyp[c]
                    avg = px
                    p.update({"qty": abs(n), "entry": avg, "state": HOLDING, "t0": self.hm(), "tp_pct": self.y3_tp, "sl_pct": self.y3_sl})
                    # 2026-11-21 使用者「全改」(檢查 T4):均價只算這個部位的成交(不含今天更早已經來回平掉的同方向成交)
                    # 2026-11-21 使用者「全改」(檢查 T8):均價用這一段的張數(pos_fills 的 x[0]),不是整筆成交的張數(翻成反向那筆只有多出來的幾張算開倉;
                    #   原本 買 2@40、賣 5@41、賣 2@40 → 40.71,應該 40.6)
                    op = self.pos_fills(trades, c, d)[0]; cs = [x[2] for x in op]
                    if op: p["entry"] = self.fills_avg(op, avg or p["entry"])
                    # 2026-11-21 使用者「全改」(檢查 T7):成交金額只算還沒被即時回報算過的張數(手動多平那筆即時回報已經把多出來的張數算進去了,原本這裡又算一次);
                    #   用掉的成交記下來(T9:那筆的回報晚到不會再加碼一次)
                    pk = self.rc_pick(trades, op, abs(n)); self.rc_use(pk, trades)
                    self.amount_today += sum(x[0] * float(x[1]) for x in pk) * 1000   # 2026-11-21(檢查 T5):對帳才接回的元三,開倉成交也算進今天成交金額
                    self.set_forced_tpsl(p, p["entry"]); self.sub(p); p["y3_posted"] = True; self.oco_refresh(p, "對帳接回元三")
                    self.log(f"[交易] 對帳:{c} 元大有手動 {abs(n)} 張{'多' if d > 0 else '空'}單、程式沒收到回報 → 接成元三(均價 {p['entry']:.2f})")
                    self.alert(f"⚠ {c} 對帳接回元三 {abs(n)} 張", "斷線時漏了回報,程式已接手(停利 / 停損照判三)")
                    try: self.post(f"{self.name_of(c)} {c} {'做多' if d > 0 else '做空'}進場 {p['entry']:.2f}",   # 2026-11-13 10:49 使用者「改1」:對帳接回元三也發進場卡
                                   f"{p['t0']} 元大 · 對帳接回 · 停利 {p['tp']:.2f} 停損 {p['sl']:.2f} · {abs(n)}張 · {MANUAL}", "long" if d > 0 else "short")
                    except Exception as e: self.log(f"[交易] 對帳接回發卡失敗 {e!r}")
                    p["_iron_pending"] = {"px": p["entry"], "lots": abs(n), "what": "手動單(對帳接回)", "fills": [(t.get("time", ""), t["price"]) for t in cs]}

    def ph_stale(self, working):
        """2026-11-26 使用者「全改」(稽核 3):手動預掛的取消 / 失效回報漏了(斷線)→ 預掛一直留著,程式整天讓位(停利停損不平、條件單張數 0)。
           每分鐘對帳時看元大的掛單清單:預掛書號連續兩次都不在 → 拿掉、程式恢復盯、條件單補回(oco_refresh)"""
        try:
            nos = {self._no(w.get("no")) for w in working or []}; miss = self.__dict__.setdefault("_ph_miss", {})
            for c, lst in list(self.prehang.items()):
                if c in self.ignore: continue
                for no in list(lst):
                    if self._no(no) in nos: miss.pop(no, None); continue
                    miss[no] = miss.get(no, 0) + 1
                    if miss[no] < 2: continue
                    miss.pop(no, None); lst.remove(no); self.man_meta.pop(no, None)
                    if not lst: self.prehang.pop(c, None)
                    p = self.positions.get(c)
                    self.log(f"[交易] !! {c} 手動預掛 {no} 連續兩次對帳都不在元大掛單裡(取消 / 失效回報漏了)→ 拿掉,程式恢復盯停利停損")
                    if p and p["state"] == HOLDING and lst: self.ph_still(p, lst)   # 2026-12-04 12:11 使用者「看看還有沒有類似的問題」:還有別筆預掛 → 不跳「恢復盯」,預掛卡改成剩下那筆
                    elif p and p["state"] == HOLDING and self.ph_late_close(p, f"手動預掛 {no} 對帳不在元大"): pass   # 2026-12-10 使用者「改」:13:20 後預掛沒了 → 立刻平
                    elif p and p["state"] == HOLDING:
                        self.alert(f"↩ {self.name_of(c)} {c} 預掛單已不在元大", f"取消 / 失效回報漏了,程式恢復盯停利 {p['tp']} / 停損 {p['sl']}")
                        self.oco_refresh(p, "預掛不在元大 → 條件單補回")
        except Exception as e: self.log(f"[交易] 預掛對帳檢查失敗 {e!r}")

    def prepare_close_all(self):
        """13:20 取消全部掛單的第一步:刪程式自己的條件單、取消還在等的委託;部位以之後查到的元大成交回報為準"""
        with self.lock:
            for p in self.positions.values():
                o = p.get("order")
                try:   # 2026-11-21 使用者「改 A」(A6):一檔取消失敗(元大沒登入等)不能讓其他檔不做;沒取消掉的單 bridge 確認掛單時會再取消
                    if p.get("oco_live"):
                        self.gw.delete_oco(p["oco_no"]); p["oco_live"] = False; self.log(f"[交易] 13:20 取消:刪除元大條件單 {p['oco_no']}")
                    if o and not o.get("dead") and o.get("purpose") == "平倉":
                        # 2026-11-22 使用者「全部做」(U3):程式自己的平倉單不取消(原本連剛送的平倉單也取消、p["order"] 清掉 →
                        #   例:13:21 中繼重開,trader 13:21 備援平倉單一送出馬上被這裡取消,部位卡在「平倉中、沒有單」)。
                        #   留著照常等成交(IOC 沒成交完 after_report 會照 force_limit 改掛漲停 / 跌停 ROD 重送);bridge 確認掛單時也認得是自己的平倉單不取消
                        p["force_limit"] = True; continue
                    if o and not o.get("dead") and o.get("no"):
                        self.gw.cancel(o["no"], p["code"], o["side"], o["typ"]); self.log(f"[交易] 13:20 取消:{p['code']} {o['purpose']}委託 {o['no']}")
                except Exception as e:
                    self.log(f"[交易] !! 13:20 取消 {p.get('code')} 的條件單 / 委託失敗 {e!r}(bridge 確認掛單時再取消)")
                p["order"] = None
                p["force_limit"] = True

    def close_now(self, at=None, codes=None):
        """2026-11-21 使用者「改 A」(A1):13:20 不等元大查詢,照程式自己記的部位馬上送平倉單(持倉中的部位,和 13:21 備援平倉同一條路:
           exit_pos「13:20 強制平倉」,手動預掛規則照舊);進場中 / 平倉單剛被取消的部位張數要看元大成交,留給之後的複查。
           (A6)每檔各自 try:送不出去(元大沒登入丟 ConnectionError 等)的檔記下來回傳,bridge 下一圈 / 重連後只重送那幾檔。
           codes = 只做這幾檔(重送用);回傳 (整個部位已送出平倉單的股票, 送不出去的股票)"""
        sent, fail = set(), set()
        with self.lock:
            for c, p in list(self.positions.items()):
                if codes is not None and c not in codes: continue
                if not p.get("qty"): continue
                o = p.get("order")
                if p.get("state") == EXITING:
                    # 2026-11-22 使用者「全部做」(U3):平倉中的部位原本這裡不管 → 平倉單被取消 / 沒在掛的就沒人送。
                    #   改:平倉單還活著 → 不重送(整個部位已有平倉單就算已送出);沒有單(取消 / 失效、不是卡住重送上限)→ 照剩下張數補送漲停 / 跌停 ROD
                    if o and not o.get("dead"):
                        if o.get("purpose") == "平倉" and not p.get("ph_part"): sent.add(c)
                        continue
                    # 2026-11-26 使用者「全改」(稽核 1):原本 stuck(重送超過上限)這裡跳過 → 改成一樣補送(不放棄)
                    free = p["qty"] - (self.ph_lots(c) if self.prehang_wait(c) else 0)
                    if free <= 0: continue
                    try:
                        self.log(f"[交易] {at or self.force_exit} {c} 平倉中但沒有掛著的平倉單 → 補送 {free} 張")
                        p["force_limit"] = True; p["order"] = None
                        if free < p["qty"]: p["ph_part"] = True
                        self.send_exit(p, free, self.last_px.get(c, p["entry"]))
                    except Exception as e:
                        p["order"] = None; fail.add(c); self.log(f"[交易] !! {at or self.force_exit} {c} 平倉單送不出去 {e!r} → 之後再送"); continue
                    if p.get("order") and not p.get("ph_part"): sent.add(c)
                    continue
                if p.get("state") != HOLDING: continue
                try:
                    self.exit_pos(p, f"{self.force_exit} 強制平倉", self.last_px.get(c, p["entry"]), force_limit=True)
                except Exception as e:
                    fail.add(c); self.log(f"[交易] !! {at or self.force_exit} {c} 平倉單送不出去 {e!r} → 之後再送"); continue
                if p.get("state") == EXITING and p.get("order") and not p.get("ph_part"): sent.add(c)
        return sent, fail

    def recheck(self, trades, working=(), at=None):
        """收盤前複查:trades = 元大今天的成交回報(同 resume);working = 還掛著沒成交的委託 [{code, bs, lots}]。
        回傳還沒沖銷、而且掛著的委託也不夠平掉的 [(code, 淨張數)]"""
        at = at or self.recheck_at
        self.recheck_fail = set()   # 2026-11-21 使用者「改 A」(A6):這次送不出去的股票(bridge 下一圈再做一次複查)
        with self.lock:
            net = {}
            # 2026-11-22 使用者選 B(留倉對帳):淨部位 = 留倉期初張數 + 今天成交(原本留倉的公式只在留倉部位那段;留倉結束後今天的回補成交被當成「手動多單沒沖」又賣出去)
            for t in self.with_carry(trades):
                net[t["code"]] = net.get(t["code"], 0) + t["lots"] * (1 if t["bs"] == "B" else -1)
            for c, p in list(self.positions.items()):
              try:   # 2026-11-21 使用者「改 A」(A6):一檔出錯(送單失敗)不能讓其他檔不平
                o = p.get("order")
                if p.get("carry"):   # 2026-11-11 23:05 使用者「全改」(第三輪) 1/5:留倉接回 → 元大實際剩 = 留倉張數 + 今天成交;沒了(手動買回、回報漏了)→ 結束不再平;還在、平倉單被 13:20 取消 → 馬上重送
                    live = o and not o.get("dead"); rem = net.get(c, 0)   # 2026-11-22 使用者選 B(留倉對帳):net 已經含留倉期初張數(with_carry;nofill 的不加,和原本 carry0 = 0 一樣)
                    if rem == 0 and not live:
                        self.log(f"[交易] {at} 複查:留倉 {c} 元大已經沒有部位(留倉 + 今天成交 = 0)→ 程式這邊結束,不再平"); del self.positions[c]; continue
                    if live or (rem > 0) != (p["dir"] > 0):
                        if not live: self.alert(f"⚠ {self.name_of(c)} {c} 留倉部位對不上", f"元大剩 {rem:+d} 張,和程式記的方向不一樣,請在投資先生確認")
                        continue
                    p["qty"] = abs(rem)
                    if p["state"] == EXITING: p["state"] = HOLDING; p["order"] = None; self.log(f"[交易] {at} 複查:留倉 {c} 平倉單被取消了,還剩 {abs(rem)} 張 → 重送平倉")
                    if p["state"] == HOLDING and self.hm() >= self.force_exit: self.exit_pos(p, f"{self.force_exit} 強制平倉", self.last_px.get(c, p["entry"]), force_limit=True, kill_ph=True)
                    continue
                if net.get(c, 0) == 0 and not (o and not o.get("dead")):
                    if c in self.ignore:   # 2026-11-11 22:35 使用者「改 1 2 3 4 5」 1:留倉接回(昨天的部位,今天沒成交 → 淨 0)不是「已經沒有部位」,留著給 13:21 平
                        self.log(f"[交易] {at} 複查:{c} 是留倉接回 / 不管名單的部位,今天成交淨 0 不代表沒部位 → 保留,照程式部位平"); continue
                    self.log(f"[交易] {at} 複查:元大顯示 {c} 已經沒有部位 → 程式這邊結束"); del self.positions[c]
              except Exception as e:
                self.recheck_fail.add(c); self.log(f"[交易] !! {at} 複查 {c} 送單失敗 {e!r} → 下一次再做")
            left = []
            for c, n in net.items():
                if n == 0 or c in self.ignore:
                    continue
                d = 1 if n > 0 else -1
                pend = sum(w["lots"] for w in working if w["code"] == c and w["bs"] == ("B" if d < 0 else "S"))   # 已經掛著的平倉方向委託
                if pend >= abs(n):
                    self.log(f"[交易] {at} 複查:{c} 未沖銷 {abs(n)} 張,已有 {pend} 張平倉委託掛著,不重複下單"); continue
                left.append((c, n, abs(n) - pend))
            if not left:
                self.log(f"[交易] {at} 複查:沒有需要補單的未沖銷股票"); return []
            for c, n, need in left:
              try:   # 2026-11-21 使用者「改 A」(A6):每檔各自 try,送不出去的記下來(bridge 下一圈 / 重連後再複查一次),其他檔照送
                d = 1 if n > 0 else -1; what = f"{c} {'多' if d > 0 else '空'} {abs(n)} 張"
                p = self.positions.get(c)
                if p:                                                      # 程式的部位
                    if p["qty"] != abs(n):
                        self.log(f"[交易] 複查:{c} 程式記 {p['qty']} 張、元大 {abs(n)} 張 → 以元大為準"); p["qty"] = abs(n)
                    o = p.get("order")
                    if p["state"] in (ENTERING, HOLDING):
                        if p["state"] == ENTERING:
                            p["entry"] = p["entry"] or self.last_px.get(c, 0); p["state"] = HOLDING; p["order"] = None
                        self.exit_pos(p, f"{at} 平倉", self.last_px.get(c, p["entry"]), force_limit=True)
                    elif p["state"] == EXITING and o and not o.get("dead"):
                        self.log(f"[交易] {at} 複查:{c} 程式的平倉單還在送 / 等回報,不重複")
                    else:
                        p["order"] = None; p["state"] = EXITING; p["force_limit"] = True; p["qty"] = need
                        try: self.send_exit(p, need, self.last_px.get(c, p["entry"]))
                        except Exception:
                            p["order"] = None; raise   # 2026-11-21「改 A」(A6):沒送出去 → 不留「送單中」的單,下一次複查再送
                    self.log(f"[交易] {at} 複查:程式的 {what} 還沒平完,已掛漲停 / 跌停 ROD")
                    self.alert(f"⚠ {at} 還有未沖銷 {what}", "程式已掛漲停 / 跌停 ROD,13:30 前會成交(鎖漲停 / 跌停除外)")
                    continue
                close = self.recheck_close == "all" or (self.recheck_close == "short" and d < 0)
                if close:
                    tag = f"R{self.now().strftime('%H%M%S')}{c}"[:32]
                    typ = self.type_short if d < 0 else self.type_long
                    self.gw.send(c, self.mkt_of.get(c, "TWSE"), "B" if d < 0 else "S", need, 0, typ, "0", tag, "H" if d < 0 else "L")
                    self.log(f"[交易] {at} 複查:{what} 不是程式開的(手動),已掛{'漲停買回' if d < 0 else '跌停賣出'} {need} 張 ROD")
                    self.alert(f"⚠ {at} 手動部位未沖銷 {what}", f"程式已掛{'漲停買回' if d < 0 else '跌停賣出'} {need} 張 ROD")
                else:
                    self.log(f"[交易] {at} 複查:{what} 不是程式開的(手動),只提醒不處理")
                    self.alert(f"⚠ {at} 手動部位未沖銷 {what}", "程式沒有處理,請在投資先生確認")
              except Exception as e:
                self.recheck_fail.add(c); self.log(f"[交易] !! {at} 複查 {c} 送單失敗 {e!r} → 下一次再做")
            return [(c, n) for c, n, _ in left]

    # ── 外部事件 ──
    def unreal_pnl(self):
        """持倉帳面損益(現價、扣手續費 / 稅)"""
        unreal = 0.0
        for p in self.positions.values():
            # 2026-11-21 使用者「全改」(檢查 T2):原本只算持倉中;平倉中(例如鎖跌停、平倉單排隊)的部位浮虧不算 → 當天虧損上限 / 全部平倉保險看不到最大的虧損。
            #   平倉中也算:平倉單已成交的張數(還沒入帳)用成交均價、還沒成交的張數用現價
            if p["state"] not in (HOLDING, EXITING) or not p.get("entry"): continue
            px = self.last_px.get(p["code"]) or p["entry"]; lots = p["qty"]
            o = p.get("order") if p["state"] == EXITING else None
            fl = 0
            if o and o.get("purpose") == "平倉" and o.get("filled"):
                fl = min(lots, o["filled"] // 1000)
                if fl > 0:
                    fx = o["cost"] / o["filled"]; b_, s_ = (p["entry"], fx) if p["dir"] > 0 else (fx, p["entry"])
                    unreal += (fx - p["entry"]) * p["dir"] * fl * 1000 - self.cost_amt(b_, s_, fl)
            lots = max(0, lots - fl)
            if lots <= 0: continue
            buy, sell = (p["entry"], px) if p["dir"] > 0 else (px, p["entry"])
            unreal += (px - p["entry"]) * p["dir"] * lots * 1000 - self.cost_amt(buy, sell, lots)
        return unreal

    def snap_pnl(self, total, unreal):
        """2026-11-27 判別式任務 #16(中繼 09:51「當天賺 2 萬」但用元大成交 + 1 分 K 算最多 1.8 萬):發輸贏級距通知時,把每檔部位
           (代碼 / 方向 / 張數 / 均價 / 用的現價 / 現價幾秒前 / 帳面)記到 log 和 self.pnl_snaps(中繼備份到雲端 ?pcbk name=pnl_snaps,engine_log 會列)"""
        try:
            rows = []
            for p in self.positions.values():
                if p["state"] not in (HOLDING, EXITING) or not p.get("entry"): continue
                px = self.last_px.get(p["code"]) or p["entry"]; age = None
                try: age = round(self.now().timestamp() - self._px_at[p["code"]]) if p["code"] in getattr(self, "_px_at", {}) else None
                except Exception: age = None
                b_, s_ = (p["entry"], px) if p["dir"] > 0 else (px, p["entry"])
                u = (px - p["entry"]) * p["dir"] * p["qty"] * 1000 - self.cost_amt(b_, s_, p["qty"])
                rows.append({"code": p["code"], "dir": p["dir"], "qty": p["qty"], "entry": p["entry"], "px": px, "age": age, "u": round(u), "state": p["state"], "carry": bool(p.get("carry"))})
            snap = {"t": self.now().strftime("%H:%M:%S"), "pnl": round(self.pnl), "unreal": round(unreal), "total": round(total), "pos": rows}
            self.__dict__.setdefault("pnl_snaps", []).append(snap); self.pnl_snaps[:] = self.pnl_snaps[-30:]
            self.log(f"[交易] 輸贏通知明細 {snap['t']} 已平倉 {snap['pnl']:+,} 帳面 {snap['unreal']:+,}:" + " ".join(f"{r['code']}{'多' if r['dir'] > 0 else '空'}{r['qty']}@{r['entry']}→{r['px']}({r['u']:+,}{',' + str(r['age']) + 's' if r['age'] is not None else ''}{',留倉' if r['carry'] else ''})" for r in rows))
        except Exception as e: self.log("輸贏通知明細記不下來", repr(e))

    def check_kill(self):
        """2026-10-31 當天虧損保險:已平倉損益 + 持倉帳面(現價、扣手續費 / 稅)≤ −TRADE_KILL_LOSS → 全部平倉(漲停買 / 跌停賣),今天不再自動進場"""
        if self.killed or self.hm() < "09:00" or (self.kill_loss <= 0 and not self.loss_alerts and not self.win_alerts):
            return
        with self.lock:
            unreal = self.unreal_pnl()
            total = self.pnl + unreal
            kill = self.kill_loss > 0 and total <= -self.kill_loss
            # 2026-10-31 虧損級距通知(1 萬 / 2 萬 / 3 萬 / 4 萬 / 5 萬):每一級一天一次;同時到全部平倉的那級不另發(全部平倉那則已經寫了)
            new = [lv for lv in self.loss_alerts if total <= -lv and lv not in self.loss_hit]
            if new:
                self.loss_hit |= set(new); self.save_state()
                show = [x for x in new if not (kill and x >= self.kill_loss)]
                if show:
                    # 2026-10-31 使用者「浮輸1,2,3,4 訊息通知 要有危機感 一則要比一則嚴重」:第幾級(1 萬 = 1 … )標題、內容、手機聲音 / 震動一級比一級強(kind lv1~lv5)
                    amt = max(show); n = self.loss_alerts.index(amt) + 1; w = lambda v: f"{v / 10000:g} 萬"
                    head = {1: "⚠ 注意", 2: "⚠⚠ 警告", 3: "🔴🔴🔴 危險", 4: "🚨🚨🚨🚨 緊急"}.get(n, "🚨🚨🚨🚨🚨 最高警戒")
                    body = f"已平倉 {self.pnl:+,.0f}、持倉帳面 {unreal:+,.0f},合計 {total:+,.0f}"
                    if n >= 2 and self.max_loss > 0:
                        body += ";已停止新進場" if total <= -self.max_loss else f";已平倉 + 帳面虧到 {w(self.max_loss)} 會停止新進場"
                    if self.kill_loss > 0:
                        body += f";再虧 {self.kill_loss + total:,.0f} 就全部平倉" + ("!!" if n >= 4 else "")
                    if n >= 3:
                        body += ";要停手請長按標題啟動緊急停止"
                    self.log(f"[交易] 當天虧損達 {w(amt)}(第 {n} 級):{body}")
                    self.alert(f"{head}:當天虧損 {w(amt)}", body, f"lv{min(n, 5)}")
            # 2026-10-31 賺錢慶祝(1 萬 / 2 萬 / … / 10 萬):每一級一天一次(回落再漲回去不重發);一次跳好幾級只發最大的;kind win1~win5(手機綠 → 金、提示音 / 震動越來越熱鬧)
            if [lv for lv in self.loss_alerts if total <= -lv and lv not in self.loss_hit] or [lv for lv in self.win_alerts if total >= lv and lv not in self.win_hit]:
                self.snap_pnl(total, unreal)
            gain = [lv for lv in self.win_alerts if total >= lv and lv not in self.win_hit]
            if gain:
                self.win_hit |= set(gain); self.save_state()
                amt = max(gain); n = self.win_alerts.index(amt) + 1; w = lambda v: f"{v / 10000:g} 萬"
                head = {1: "🎉 恭喜", 2: "🎉🎉 太棒了", 3: "🎊🎉🎉🎉 大豐收", 4: "🏆🎉🎉🎉🎉 超強"}.get(n, "💰🏆🎆🎉🎊 名揚四海")
                body = f"已平倉 {self.pnl:+,.0f}、持倉帳面 {unreal:+,.0f},合計 {total:+,.0f}"
                if unreal > 0 and unreal >= total / 2:
                    body += ";大部分還在帳面上,還沒落袋"
                self.log(f"[交易] 當天賺到 {w(amt)}(第 {n} 級):{body}")
                self.alert(f"{head}!當天賺 {w(amt)}", body, f"win{min(n, 5)}")
            if not kill: self.zp_check()
            if not kill:
                return
            self.killed = True; self.save_state()
            why = f"當天虧 {-total:,.0f}(上限 {self.kill_loss:,.0f})全部平倉"
            self.log(f"[交易] !!!! {why}:已平倉 {self.pnl:+,.0f}、持倉帳面 {unreal:+,.0f};今天不再自動進場")
            self.alert("🚨🚨🚨🚨🚨 當天虧損到上限,全部平倉", f"已平倉 {self.pnl:+,.0f}、持倉帳面 {unreal:+,.0f},合計 {total:+,.0f};今天不再自動進場", "lv5")
            self.close_all(why)

    def zp_rev_add(self, cds):
        """2026-12-29 ZP_NOREV:回落類平倉收掉的 (代碼, 方向) → 記 (代碼, −方向),當天不開反方向改進版新倉"""
        if not Trader.ZP_NOREV: return
        self.zp_rev = set(getattr(self, "zp_rev", None) or set()) | {(str(c), -int(d)) for c, d in cds}
        try: self.log("[交易] 回落類平倉收掉,今天不開反方向新倉:" + "、".join(f"{c} {'做多' if d > 0 else '做空'}" for c, d in sorted(self.zp_rev)))
        except Exception: pass

    def zp_gate_ok(self, sd_sum):
        """2026-12-28 IMP_ZP_GATE(v1zk_live 同一套):中繼每分鐘設 self.zp_mkt = (時間, 加權離今高, 加權離今低, 寬度 0~1);空單為主要 離今高 ≥ G 且 寬度 ≤ B,多單為主要 離今低 ≥ G 且 寬度 ≥ 1−B;
           沒設定 = 一直開;設定了但中繼還沒給資料 = 不啟動"""
        g = Trader.ZP_GATE
        if not g: return True
        mk = getattr(self, "zp_mkt", None)
        if not mk: return False
        _t, hi, lo, b = mk
        return (hi >= g[0] and b <= g[1]) if sd_sum < 0 else (lo >= g[0] and b >= 1 - g[1])

    def zp_check(self):
        """2026-12-28 賺平(ZP_WIN):開著的當沖部位帳面合計 ≥ ZP_WIN → 平帳面賺最多那檔;那檔平倉中(還沒成交)先不再平下一檔。呼叫時已拿著 self.lock"""
        if Trader.ZP_WIN <= 0 or not ("09:00" <= self.hm() < self.force_exit): return
        if any(q.get("zp_x") and q["state"] == EXITING for q in self.positions.values()): return
        rows = []
        for p in self.positions.values():
            if p["state"] != HOLDING or not p.get("entry") or not p.get("qty") or p.get("carry") or p["code"] in self.ignore: continue
            px = self.last_px.get(p["code"]) or p["entry"]; b_, s_ = (p["entry"], px) if p["dir"] > 0 else (px, p["entry"])
            rows.append(((px - p["entry"]) * p["dir"] * p["qty"] * 1000 - self.cost_amt(b_, s_, p["qty"]), p, px))
        tot = sum(r[0] for r in rows)
        if not rows: return
        _cf = getattr(self, "zp_conf", None) or {}; _sd = sum(r[1]["dir"] for r in rows)
        conf = True if not _sd else _cf.get(-1 if _sd < 0 else 1, True)   # 2026-12-28 20:35 回落類平倉先看大盤(中繼每分鐘給 zp_conf;沒資料 = 照平)
        _lbd = getattr(self, "zp_lowb", None) or {}; _lb = bool(_sd) and _lbd.get(-1 if _sd < 0 else 1, False)   # 2026-12-29 寬度一面倒 → 不看個股 PT(中繼每分鐘給 zp_lowb)
        _pp = getattr(self, "zp_press", None) or {}; pok = lambda r: _lb or _pp.get((r[1]["code"], r[1]["dir"]), True)   # 2026-12-28 22:19 個股壓力圖 PT 往不利方向斜才平(中繼每分鐘給 zp_press;沒資料 = 照平)
        self.zps_pk = max(getattr(self, "zps_pk", 0.0), tot)
        self.zpm_pk = max(getattr(self, "zpm_pk", 0.0), tot)
        if Trader.ZP_MID and conf and not getattr(self, "zpm_done", False) and self.zpm_pk >= Trader.ZP_MID[0] and tot <= Trader.ZP_MID[1]:   # 2026-12-28 19:06 1.5 萬回到 1.2 萬 → 平最賺那檔
            u, p, px = max(rows, key=lambda r: r[0])
            if u > 0 and pok((u, p, px)):
                why = f"浮贏回落:開著部位帳面今天最高 {self.zpm_pk:+,.0f} 回到 {tot:+,.0f}(≤ {Trader.ZP_MID[1]:,.0f}),平帳面最賺那檔(帳面 {u:+,.0f})"
                self.log(f"[交易] {p['code']} {why}")
                try: self.alert(f"💰 {self.name_of(p['code'])} {p['code']} 浮贏回落平最賺", f"帳面最高 {self.zpm_pk:+,.0f} 回到 {tot:+,.0f} → 平這檔 {p['qty']} 張(帳面 {u:+,.0f})")
                except Exception: pass
                self.zpm_done = True; self.zpm_pk = tot - u; self.zps_pk = tot - u; self.save_state()   # 2026-12-28 19:39 浮贏消退最高點從剩下部位重算
                self.zp_rev_add([(p["code"], p["dir"])])
                p["zp_x"] = True; self.exit_pos(p, why, px, force_limit=True, kill_ph=True)
                return
        if Trader.ZP_SMALL and conf and not getattr(self, "zps_done", False) and self.zps_pk >= Trader.ZP_SMALL[0] and tot <= Trader.ZP_SMALL[1]:   # 2026-12-28 18:51 浮贏消退
            w = [r for r in rows if (r[2] - r[1]["entry"]) * r[1]["dir"] >= 2 * tick_size(r[1]["entry"]) - 1e-9 and pok(r)]
            if w:
                why = f"浮贏消退:開著部位帳面今天最高 {self.zps_pk:+,.0f} 回到 {tot:+,.0f}(≤ {Trader.ZP_SMALL[1]:,.0f}),賺 2 檔以上的全平"
                self.log(f"[交易] {why}:" + "、".join(f"{r[1]['code']}({r[0]:+,.0f})" for r in w))
                try: self.alert(f"💰 浮贏消退 {len(w)} 檔", f"帳面最高 {self.zps_pk:+,.0f} 回到 {tot:+,.0f} → 賺 2 檔以上的全平:" + "、".join(f"{self.name_of(r[1]['code'])} {r[0]:+,.0f}" for r in w))
                except Exception: pass
                self.zps_done = True; self.zps_pk = sum(r[0] for r in rows if r not in w); self.zp_rev_add([(r[1]["code"], r[1]["dir"]) for r in w]); self.save_state()
                for _u, q, qx in w: q["zp_x"] = True; self.exit_pos(q, why, qx, force_limit=True, kill_ph=True)
                return
        gate = self.zp_gate_ok(sum(r[1]["dir"] for r in rows))   # 2026-12-28 18:16 使用者「改」:賺平 / 浮平只在大盤極端時啟動(中繼每分鐘給 zp_mkt)
        if tot < Trader.ZP_WIN or max(r[0] for r in rows) <= 0 or not gate:
            self.zp_pk = max(getattr(self, "zp_pk", 0.0), tot)
            if gate and conf and Trader.ZP_FADE and getattr(self, "zp_on", False) and self.zp_pk > 0 and tot <= self.zp_pk * (1 - Trader.ZP_FADE):
                w0 = [r for r in rows if (r[2] - r[1]["entry"]) * r[1]["dir"] >= 2 * tick_size(r[1]["entry"]) - 1e-9]; w = [r for r in w0 if pok(r)]
                if Trader.ZP_FADE_BLK2 and w0 and not w:   # 2026-12-28 22:44 浮平條件成立、但個股 PT 都還沒轉向 → 先不平,同方向新倉照擋
                    _nb = {r[1]["dir"] for r in rows} - set(getattr(self, "zp_blk", None) or set())
                    if _nb:
                        self.zp_blk = set(getattr(self, "zp_blk", None) or set()) | _nb; self.save_state()
                        self.log(f"[交易] 浮平條件成立(帳面 {tot:+,.0f} 從最高 {self.zp_pk:+,.0f} 回落 ≥ {Trader.ZP_FADE * 100:g}%),個股壓力圖 PT 還沒轉向先不平;今天不再開新倉的方向:{'、'.join('做多' if x > 0 else '做空' for x in sorted(self.zp_blk))}")
                if w:
                    why = f"浮平:開著部位帳面 {tot:+,.0f} 從最高 {self.zp_pk:+,.0f} 回落 ≥ {Trader.ZP_FADE * 100:g}%,賺 2 檔以上的全平"
                    self.log(f"[交易] {why}:" + "、".join(f"{r[1]['code']}({r[0]:+,.0f})" for r in w))
                    try: self.alert(f"💰 浮平 {len(w)} 檔", f"開著部位帳面 {tot:+,.0f},從最高 {self.zp_pk:+,.0f} 回落 ≥ {Trader.ZP_FADE * 100:g}% → 賺 2 檔以上的全平:" + "、".join(f"{self.name_of(r[1]['code'])} {r[0]:+,.0f}" for r in w))
                    except Exception: pass
                    self.zp_blk = set(getattr(self, "zp_blk", None) or set()) | {r[1]["dir"] for r in rows}
                    if Trader.ZP_FADE_BLOCK: self.log(f"[交易] 浮平後今天不再開新倉的方向:{'、'.join('做多' if x > 0 else '做空' for x in sorted(self.zp_blk))}(改進版自動新倉;加碼 / 手動不擋)")
                    self.zp_pk = sum(r[0] for r in rows if r not in w); self.zp_on = False; self.zp_rev_add([(r[1]["code"], r[1]["dir"]) for r in w]); self.save_state()
                    for _u, q, qx in w: q["zp_x"] = True; self.exit_pos(q, why, qx, force_limit=True, kill_ph=True)
            return
        u, p, px = max(rows, key=lambda r: r[0])
        self.zp_on = True; self.zp_pk = max(getattr(self, "zp_pk", 0.0), tot) - u; self.zps_pk = max(getattr(self, "zps_pk", 0.0), tot) - u; self.zpm_pk = max(getattr(self, "zpm_pk", 0.0), tot) - u; self.save_state()   # 2026-12-28 浮平:平掉那檔的帳面從最高扣掉(平倉造成的下降不算回落)
        why = f"賺平:開著部位帳面合計 {tot:+,.0f} ≥ {Trader.ZP_WIN:,.0f},平賺最多那檔(帳面 {u:+,.0f})"
        self.log(f"[交易] {p['code']} {why}")
        try: self.alert(f"💰 {self.name_of(p['code'])} {p['code']} 賺平", f"開著部位帳面合計 {tot:+,.0f} ≥ {Trader.ZP_WIN / 10000:g} 萬 → 平賺最多的這檔 {p['qty']} 張(帳面 {u:+,.0f})")
        except Exception: pass
        p["zp_x"] = True
        self.exit_pos(p, why, px, force_limit=True, kill_ph=True)

    def close_all(self, why, lock=False):
        """全部平倉(漲停買回 / 跌停賣出);進場單還沒成交的,成交轉持倉後馬上平。回傳處理的檔數。
           2026-10-31 虧到 TRADE_KILL_LOSS 和手機「緊急停止 + 全部平倉」共用"""
        n = 0
        with self.lock:
            for p in list(self.positions.values()):
                if p["state"] in (HOLDING, ENTERING) and lock: self.locked.add(p["code"])   # 2026-11-03「只全部平倉」:自動進場照常,但平掉的這幾檔今天不再自動進(和強平一樣)
                if p["state"] == HOLDING: self.exit_pos(p, why, self.last_px.get(p["code"]) or p["entry"], force_limit=True, kill_ph=True); n += 1
                elif p["state"] == ENTERING and lock:
                    # 2026-11-03 11:45 使用者「進場單還沒成交完 … 應該是還沒成交撤銷吧」:只全部平倉 → 進場單沒成交的部分撤銷;已經成交的那幾張馬上平(和強平進場中一樣)
                    p["forced_close"] = True; p["close_after_entry"] = True; n += 1
                    o = p.get("order")
                    if o and not o.get("dead"):
                        if o.get("no") and not o.get("cancel_sent"): o["cancel_sent"] = True; self.gw.cancel(o["no"], p["code"], o["side"], o["typ"])
                        else: o["cancel_after"] = True
                elif p["state"] == ENTERING: p["exit_pending"] = why; n += 1   # 進場單還沒成交:成交轉持倉後馬上平
                elif p["state"] == EXITING and self.prehang.get(p["code"]):
                    # 2026-11-08 20:45 檢查:只平沒預掛那幾張的途中(ph_part)按緊急全平 → 預掛也要取消,平倉單成交後剩下的(原預掛張數)照全平送出
                    self.cancel_ph(p, why); n += 1
            if lock and n: self.save_state()
        return n

    def on_tick(self, code, price):
        self.last_px[code] = price
        try: self._px_at[code] = self.now().timestamp()   # 2026-11-26 缺資料改擋:記每檔最後一筆價的時間(新進場看逐筆有沒有斷、持倉缺價 > 2 分鐘推高優先通知)
        except Exception: pass
        try:   # 2026-11-11 19:50 鐵律 ⑥ 移動停損利:每檔每分鐘最後一個價 = 那分鐘收盤(算 Ka 用)
            mc = self._mc.setdefault(code, {}); mc[self.hm()] = price
            if len(mc) > 60:   # 2026-12-12 改進版出場要 Kb(28 根)+ 5 分鐘斜率 → 留 60 分鐘(原 40)
                for k_ in sorted(mc)[:-60]: mc.pop(k_, None)
        except Exception: pass
        self.check_kill()
        with self.lock:
            if self.__dict__.get("_ph_ref") and (self.ref_of(code) or 0) > 0: self.ph_ref_check(code)   # 2026-11-26 使用者「全改」(稽核 8)
            p = self.positions.get(code)
            if p and p["state"] == ENTERING and self.hm() >= "09:00":   # 2026-11-11 22:35 使用者「改 1 2 3 4 5」 2:強制進場限價只成交一部分(還在進場中)→ 已成交的張數也照 6.5% / 總停損 / 移動停損利盯
                # 2026-11-26 使用者「全改」(稽核 9):原本只有強制進場;程式自己的進場單(限價 / 補單)只成交一部分還在進場中時也一樣盯(已成交 ≥ 1 張;補單前 IOC 成交的也算)
                o = p.get("order"); fl_ = (o or {}).get("filled", 0) + (p.get("pre_filled") or 0)
                if o and p.get("imp") and o.get("purpose") == "進場" and fl_ >= 1000 and not o.get("dead") and not o.get("cancel_sent") and o.get("no") and time.time() - float(o.get("at") or time.time()) >= IMP_PART_S:
                    o["cancel_sent"] = True; self.gw.cancel(o["no"], code, o["side"], o["typ"])   # 2026-12-15 01:53 使用者「全修正」(停損漏洞 1):改進版進場單 30 秒沒全部成交 → 取消剩下的,已成交的轉持倉(照停損 / 條件單)
                    self.log(f"[交易] {code} 改進版進場單 {IMP_PART_S:g} 秒只成交 {fl_ // 1000} 張 → 取消剩下的,已成交的轉持倉")
                if o and o.get("purpose") == "進場" and fl_ >= 1000 and not o.get("dead") and not p.get("close_after_entry"):
                    why = self.iron_hit_part(p, code, price, (o["cost"] + (p.get("pre_cost") or 0.0)) / fl_)
                    if why and not p.get("forced"):   # 2026-11-26(稽核 9)判別式部位:取消剩下的,已成交的轉持倉當下照這個原因平(不標強平)
                        p["close_after_entry"] = True; p["iron_part"] = why
                        if o.get("no") and not o.get("cancel_sent"): o["cancel_sent"] = True; self.gw.cancel(o["no"], code, o["side"], o["typ"])
                        elif not o.get("no"): o["cancel_after"] = True
                        self.log(f"[交易] !! {code} {p.get('judge')} 還在進場中(已成交 {fl_ // 1000} 張)碰到{why} → 取消剩下的,已成交的馬上平")
                        self.alert(f"⛔ {self.name_of(code)} {code} 鐵律平倉:{why}", f"進場單只成交 {fl_ // 1000} 張,剩下的取消、已成交的馬上平")
                    elif why:
                        p["forced_close"] = True; p["close_after_entry"] = True
                        if o.get("no") and not o.get("cancel_sent"): o["cancel_sent"] = True; self.gw.cancel(o["no"], code, o["side"], o["typ"])
                        self.log(f"[交易] !! {code} 強制進場還在進場中(已成交 {o['filled'] // 1000} 張)碰到{why} → 取消剩下的,已成交的馬上平")
                        self.alert(f"⛔ {self.name_of(code)} {code} 鐵律平倉:{why}", f"強制進場已成交 {o['filled'] // 1000} 張,剩下的取消、已成交的馬上平")
                return
            if not p or p["state"] != HOLDING:
                return
            if self.hm() < "09:00":                                   # 2026-10-28 開盤前的試撮價不算
                return
            if self.iron_resend(p): return   # 2026-11-26 使用者「全改」(稽核 4)
            if p.get("_xwait") and time.time() - p.get("_xfail", 0) < p["_xwait"]:   # 2026-11-26 使用者「全改」(稽核 1):平倉單剛被拒 → 等退避秒數到了再判斷(不每個價都送)
                return
            d = p["dir"]
            if IMP_BE_S and d < 0 and p.get("imp") and not p.get("impn") and not p.get("be_on") and p.get("entry") and price <= p["entry"] * (1 - IMP_BE_S / 100):
                _be = round(math.floor(p["entry"] / tick_size(p["entry"]) + 1e-9) * tick_size(p["entry"]), 2)   # 2026-12-19 12:16 使用者「要保本 改」:做空賺到 4% → 停損移到成本(往下取到升降單位)
                if not p.get("sl") or _be < p["sl"]:
                    p["sl"] = _be; p["be_on"] = True; self.log(f"[交易] {code} 做空已賺 {IMP_BE_S:g}%(現價 {price})→ 停損移到成本 {_be}(保本)")
                    try: self.oco_refresh(p, "保本"); self.save_state()
                    except Exception as e: self.log("保本改條件單失敗", e)
            if IMP_TS_S and d < 0 and p.get("imp") and not p.get("impn") and not p.get("ts_on") and not p.get("be_on") and p.get("entry") and price <= p["entry"] * (1 - IMP_TS_S[0] / 100):
                _ts = px_tick(p["entry"] * (1 + IMP_TS_S[1] / 100), p["entry"])   # 2026-12-28 做空賺到 2.5% → 停損縮到成本 +1.5%
                p["ts_on"] = True
                if not p.get("sl") or _ts < p["sl"]:
                    _o = p.get("sl"); p["sl"] = _ts; self.log(f"[交易] {code} 做空已賺 {IMP_TS_S[0]:g}%(現價 {price})→ 停損 {_o} 縮到成本 +{IMP_TS_S[1]:g}% {_ts}")
                    try: self.oco_refresh(p, "停損縮到成本 +1.5%"); self.save_state()
                    except Exception as e: self.log("停損縮小改條件單失敗", e)
            if p.get("impns") and d < 0 and price > 0: p["nwr_lo"] = min(float(p.get("nwr_lo") or price), price)   # 2026-12-21 新空進場後最低價(算曾浮贏幾 %)
            if p.get("nwr_wf") and d < 0 and p.get("nwr_e") and ((not IMP_NS_WARN_GAIN and price <= float(p["nwr_e"])) or (IMP_NS_WARN_GAIN and (1 - float(p.get("nwr_lo") or price) / float(p["nwr_e"])) * 100 >= IMP_NS_WARN_GAIN and price >= float(p["nwr_e"]))):   # 2026-12-21 10:55 使用者「改」:有警訊且曾浮贏 ≥ 1% 後漲回進場價才出(保本式)   # 2026-12-20 00:17 使用者「改」:新空進場 10 分有警訊(比大盤強 ≥0.5%、OBV−Oc >−2、Ob 往上)→ 回到進場價就出
                self.log(f"[交易] {code} 新空 10 分警訊、曾浮贏 ≥ {IMP_NS_WARN_GAIN}%(最低 {p.get('nwr_lo')})後漲回進場價 {p['nwr_e']}(現價 {price})→ 出場")
                self.exit_pos(p, "改進版:10分警訊回本出", price); return
            if p.get("fwk_wf") and d > 0 and p.get("fwk_e") and not p.get("add_tag") and ((p.get("fwk_up") and price >= float(p["fwk_e"])) or (not p.get("fwk_up") and price <= float(p["fwk_e"]))):   # 2026-12-21 20:22 使用者「改」:速多 反彈失敗 + 台指轉弱 → 回到進場價就出
                self.log(f"[交易] {code} 速多轉弱(跌回 Kb 下、OBV 轉弱、台指轉弱),回到進場價 {p['fwk_e']}(現價 {price})→ 出場")
                self.exit_pos(p, "改進版:速多轉弱回本出", price); return
            if p.get("npu_wf") and d < 0 and p.get("npu_e") and ((p.get("npu_up") and price <= float(p["npu_e"])) or (not p.get("npu_up") and price >= float(p["npu_e"]))):   # 2026-12-21 19:29 使用者「改」:追空 大盤漲 + 個股帶量自己往上推 → 回到進場價就出
                self.log(f"[交易] {code} {'新空 逆勢轉強(Ka 拐頭、OBV 站上、加權漲)' if p.get('npu_why') else '追空 大盤漲且個股帶量轉強'},回到進場價 {p['npu_e']}(現價 {price})→ 出場")
                self.exit_pos(p, "改進版:" + (p.get("npu_why") or "追空帶量轉強回本出"), price); return
            if p.get("ncs_wf") and d < 0 and p.get("ncs_e") and ((p.get("ncs_up") and price <= float(p["ncs_e"])) or (not p.get("ncs_up") and price >= float(p["ncs_e"]))):   # 2026-12-21 18:13 使用者「改」:追空 第 20 根轉弱 → 回到進場價就出
                self.log(f"[交易] {code} 追空 第 20 根轉弱,回到進場價 {p['ncs_e']}(現價 {price})→ 出場")
                self.exit_pos(p, "改進版:追空轉弱回本出", price); return
            if p.get("ndz_wf") and d < 0 and p.get("ndz_e") and price <= float(p["ndz_e"]):   # 2026-12-20 17:58 使用者「改」:等破低新空 第 4 根比大盤強 → 回到進場價就出
                self.log(f"[交易] {code} 等破低新空 跌破後比大盤強,回到進場價 {p['ndz_e']}(現價 {price})→ 出場")
                self.exit_pos(p, "改進版:等破低比大盤強回本出", price); return
            if p.get("bao_x"):   # 2027-01-01 19:28 使用者「實盤也要保利」:改進版部位保利(中繼 imp_bao_tick 標記)
                self.log(f"[交易] {code} 改進版:{p['bao_x']}(現價 {price})→ 出場")
                self.exit_pos(p, f"改進版:{p['bao_x']}", price); return
            if p.get("ssm_x"):   # 2026-12-22 20:00 時時監控版條件出場(引擎 ssm_live 算、中繼標記)
                self.log(f"[交易] {code} 時時監控版:{p['ssm_x']}(現價 {price})→ 出場")
                self.exit_pos(p, f"時時監控版:{p['ssm_x']}", price); return
            if p.get("pbo_x") and d > 0:   # 2026-12-20 17:40 使用者「改」:突破開盤路新多 回本那刻量價背離 → 不加碼、回本出
                self.log(f"[交易] {code} 突破開盤路新多 回本時量價背離(現價 {price})→ 出場")
                self.exit_pos(p, "改進版:量價背離回本出", price); return
            if p.get("nzb_wf") and d > 0 and p.get("nzb_e") and price >= float(p["nzb_e"]):   # 2026-12-20 16:15 使用者「改」:寬度路新多 10 分沒漲過且非強勢股 → 回到進場價就出
                self.log(f"[交易] {code} 寬度路新多 10 分沒漲過,回到進場價 {p['nzb_e']}(現價 {price})→ 出場")
                self.exit_pos(p, "改進版:新多沒漲回本出", price); return
            if p.get("tri_x"):   # 2026-12-24 23:53 使用者「改 邏輯合理」(IMP_TRI):大環境 + 大盤放量 + 族群 + 個股比族群 都轉不利 連 2 根 → 整筆出
                self.log(f"[交易] {code} 三層不利(大盤 / 台指期 / 寬度 + 族群 + 個股都轉不利、大盤放量)(現價 {price})→ 整筆出場")
                self.exit_pos(p, "改進版:三層不利出", price); return
            if p.get("fawk_x") and d > 0:   # 2026-12-22 15:33 使用者「改」(IMP_FA_WK):速多加碼原多後 連 3 根 跌破 Kb + Ka 往下 + 比加權弱 → 整筆出
                self.log(f"[交易] {code} 速多加碼原多後轉弱(跌破 Kb、Ka 往下、比加權弱 連 3 根)(現價 {price})→ 整筆出場")
                self.exit_pos(p, "改進版:加碼原多轉弱出", price); return
            if p.get("pbwk_wf") and d > 0 and p.get("pbwk_e") and ((p.get("pbwk_up") and price <= float(p["pbwk_e"])) or (not p.get("pbwk_up") and price >= float(p["pbwk_e"]))):   # 2026-12-22 15:33 使用者「改」(IMP_PBA_WK):突破開盤路回本加碼後 連 5 根轉弱 → 回到進場價整筆出
                self.log(f"[交易] {code} 回本加碼後轉弱(Ka 往下、比加權弱、台指轉弱 連 5 根),回到進場價 {p['pbwk_e']}(現價 {price})→ 整筆出場")
                self.exit_pos(p, "改進版:回本加碼轉弱回本出", price); return
            if p.get("nmk_x") and d < 0:   # 2026-12-21 12:56 使用者「改」:馬上空新空 進場後大盤 + 台指期馬上一起轉強 → 出
                self.log(f"[交易] {code} 新空 進場後大盤轉強(現價 {price})→ 出場")
                self.exit_pos(p, "改進版:新空大盤轉強出", price); return
            if p.get("nrv_x") and d < 0:   # 2026-12-20 12:56 使用者「改」:馬上空新空 第 10 分 5 項全轉不利(反彈、比大盤強、Kb 轉上、OBV 站上、加權漲)→ 馬上出
                _nm = "原空" if p.get("nrv_os") else "新空"   # 2026-12-21 01:59 原空也套
                self.log(f"[交易] {code} {_nm} 10 分轉強(現價 {price})→ 出場")
                self.exit_pos(p, f"改進版:{_nm}10分轉強出", price); return
            if p.get("nfb_x") and d < 0:   # 2026-12-20 11:50 使用者「改」:等破低新空 第 8 分反彈 ≥0.4%(假跌破)→ 馬上出
                self.log(f"[交易] {code} 等破低新空 8 分反彈(假跌破,現價 {price})→ 出場")
                self.exit_pos(p, "改進版:等破低假跌破出", price); return
            if p.get("nlw_x") and d > 0:   # 2026-12-20 10:33 使用者「改」:突破開盤路新多 15 分比大盤弱 ≥1% 且 OBV−Oc <−1 → 馬上出
                self.log(f"[交易] {code} 突破開盤路新多 15 分轉弱(現價 {price})→ 出場")
                self.exit_pos(p, "改進版:新多15分轉弱出", price); return
            if d > 0 and p.get("impn") and p.get("imp") and not p.get("imp_fast") and not p.get("impx") and not p.get("add_tag") and not p.get("pba_go") and p.get("entry") and not p.get("ssm"):   # 2026-12-20 13:32 使用者「改」:新多曾漲 ≥0.8% 後回到進場價 → 請中繼加碼(imp_pba_tick)
                _e = float(p["entry"]); p["pba_hi"] = max(float(p.get("pba_hi") or _e), price)
                if IMP_NL_PBA and p["pba_hi"] >= _e * (1 + IMP_NL_PBA / 100) and price <= _e and self.hm() < self.last_entry:
                    p["pba_go"] = True; self.log(f"[交易] {code} 新多曾漲到 {p['pba_hi']}(+{(p['pba_hi'] / _e - 1) * 100:.2f}%)後回到進場價 {_e:.2f} → 回本加碼")
            hit_tp = p["tp"] > 0 and ((price >= p["tp"]) if d > 0 else (price <= p["tp"]))
            hit_sl = p["sl"] > 0 and ((price <= p["sl"]) if d > 0 else (price >= p["sl"]))
            ref = self.ref_of(code) or p.get("ref") or 0             # 2026-11-11 22:35 使用者「改 1 2 3 4 5」 3:先用元大 / 電腦的昨收,手機帶來的只在電腦沒有時用(原:強三先用手機的)
            if ref and p.get("_iron_retry"):   # 2026-11-26 昨收補上了 → 補做手動 / 強制進場的 ① 檢查(違反就整個平)
                _ir = p.pop("_iron_retry")
                if self.iron_manual(p, _ir["px"], _ir["lots"], _ir["what"], fills=_ir.get("fills")): return
                if p.get("sl"):   # 2026-11-26 使用者「都修正」(情境回放 4):成交當下沒昨收 → 停損沒收到 ±6.5% 線(富喬 @105 停損 110)→ 昨收補上後照 cap_sl 重收,元大條件單跟著重掛
                    _s0 = p["sl"]; p["sl"] = self.cap_sl(code, p["dir"], p.get("judge"), _s0)
                    if abs(p["sl"] - _s0) > 1e-9:
                        self.log(f"[交易] {code} 昨收 {ref} 補上 → 停損 {_s0} 收到 {p['sl']}"); self.oco_refresh(p, "昨收補上,停損收到強平線"); self.save_state()
                        hit_sl = p["sl"] > 0 and ((price <= p["sl"]) if d > 0 else (price >= p["sl"]))
            if ref and (p.get("imp") or p.get("impx")) and p["state"] == HOLDING:   # 2026-12-19 09:32 使用者「最終停損 設+-9%」:碰到昨收 ±9% 一律出場(不套無量暫緩、不等其他條件)
                _fg = final_guard(ref, d)
                if _fg and ((price <= _fg) if d > 0 else (price >= _fg)):
                    self.log(f"[交易] {code} 最終停損:現價 {price} 碰到昨收 {'−' if d > 0 else '+'}{IMP_FINAL_SL:g}% 線 {_fg} → 出場")
                    self.exit_pos(p, f"最終停損{IMP_FINAL_SL:g}%", price); return
            if not ref and not p.get("ref_warned"):
                p["ref_warned"] = True; self.log(f"[交易] !! {code} 沒有昨收,±{self.max_move:g}% 保護這檔暫時沒作用")
                if p.get("forced"): self.alert(f"⚠ {code} 沒有昨收", f"±{self.max_move:g}% 保護暫時沒作用,停利 / 停損 / 13:20 照常")
            # 2026-11-03 13:11 使用者「以後如果下跌6.5 不管元買 或是元賣 強買或賣 都不受6.5%管束」:元三(元大手動)、強三(手機強制進場)做多做空都不套 ±6.5%,只用停利 / 停損 / 13:20;判一~四照舊
            #   13:17 使用者「那就改 該股票+-8.5% 為停損」:元三 / 強三改用離昨收 ±8.5%(做多跌到 −8.5%、做空漲到 +8.5%)強制平倉,不是完全不管
            if hit_sl:   # 2026-11-27 使用者「解鎖 改 4%」:停損加量能 —— 碰到停損價時台指期量不夠 = 無量反彈先不停、續抱;虧到硬停價(元大條件單也掛在那)才出
                _v = self.slvol()
                if _v and not self.imp_fixed(p) and (str(p.get("judge") or "").startswith("判") or p.get("judge") in (MANUAL, FORCED)) and not self.sl_vol_ok(self.hm(), _v[0], _v[1]):   # 2026-12-07 13:16 使用者「判三有套移平 移平有套量能 所以就要照做 不管強制或手動」:元三 / 強三也套
                    _h = self.oco_sl(p); hit_sl = (price <= _h) if d > 0 else (price >= _h)
                    if not hit_sl and p.get("_slv_noted") != self.hm():
                        if not p.get("_slv_noted"): self.log(f"[交易] {code} 碰到停損 {p['sl']}(現價 {price})但台指期近 {_v[1]} 分量不到前 10 天平均 {_v[0]:g} 倍 → 無量反彈先不停,硬停 {_h}")
                        p["_slv_noted"] = self.hm()
            man = p.get("judge") in (MANUAL, FORCED) and self.man_move > 0
            mm = self.man_move if man else self.j7_move if p.get("judge") in ("判七", "判四", "判五") and self.j7_move > 0 else self.max_move   # 2026-11-09 15:43 判七第一次修改(使用者「解鎖改」):判七空單漲到昨收 +8% 才強平(其他判別式照舊 ±6.5%)
            hit_mv = (man or not p.get("no_max_move")) and ref > 0 and mm > 0 and ((price <= ref * (1 - mm / 100)) if d > 0 else (price >= ref * (1 + mm / 100)))
            if hit_mv and (p.get("imp") or p.get("impx")):   # 2026-12-15 16:00 使用者「需要 解鎖改 就改」:元三 / 強三改進版接管 → 也不套 ±8.5% / ±6.5%
            # (2026-12-13 18:52 使用者「解鎖改」(找漏洞 3):改進版一律不套 ±6.5% 強平,停損只看改進版硬停損)
                hit_mv = False   # 2026-12-13 15:27 使用者「解鎖 改」:改進版進場價本來就在 ±6.5% 外(做多 −9.5%~−7% 爆量紅 K,台玻 12/11 10:57 −8.0%)→ 不套 ±6.5% 強平,照改進版出場 + 硬停損 2%
            hit_br = False; hit_mt = False
            if self.mtsl > 0 and p.get("sub") != "六4" and not self.imp_fixed(p) and not (hit_tp or hit_sl or hit_mv):   # 2026-12-15 00:59 使用者「解鎖改」:改進版做空不套 ⑥ 移平   # 2026-11-25 六4 不套 ⑥(使用者「六4 解鎖 改」:抱到 13:20)   # 2026-11-11 19:50 鐵律 ⑥ 移動停損利;20:25 使用者「123478改」② 所有部位都由中繼即時盯一份(判別式部位引擎也會推平倉通知,誰先到誰平)
                hit_mt = self.mt_px_hit(p, price, d, p.get("entry"))   # 2026-11-13 02:37 鐵律 ⑥ 改用股價(使用者「解鎖 改」)
                if hit_mt and (str(p.get("judge") or "").startswith("判") or p.get("judge") in (MANUAL, FORCED)):   # 2026-12-07 13:12 使用者「所以要修正」(12/07 啟碁 6285 元三 11:05 量 1.27 倍照移平):元三 / 強三也套   # 2026-11-27 #20 使用者「解鎖 改」:⑥ 碰到時台指期量不夠 → 不移平,之後再碰再看
                    _m6 = self.mt6vol()
                    if _m6 and not self.sl_vol_ok(self.hm(), _m6[0], _m6[1]):
                        hit_mt = False
                        if p.get("_mt6_noted") != self.hm():
                            if not p.get("_mt6_noted"): self.log(f"[交易] {code} 碰到 ⑥ 移平(現價 {price})但台指期近 {_m6[1]} 分量不到前 10 天平均 {_m6[0]:g} 倍 → 先不移平")
                            p["_mt6_noted"] = self.hm()
            if self.brx_l > 0 and not self.imp_fixed(p) and not (hit_tp or hit_sl or hit_mv) and p.get("entry"):   # 2026-12-15 00:59 使用者「解鎖改」:改進版做空不套 ④ 總停損(只看停損 3% / 停利 4% / 13:20)   # 2026-11-11 19:16 總停損;20:25 ② 所有部位都由中繼即時盯一份
                if p.get("br0") is None:
                    p["br0"] = self.prot_get(p, "br0")   # ③ 重開接回:用存檔的進場寬度
                    if p["br0"] is None: p["br0"] = self.br_now()
                    if p["br0"] is not None: self.prot_save(p)
                if p.get("br0") is not None and (p["entry"] - price) / p["entry"] * 100 * d > self.brx_l + 1e-9:
                    b = self.br_now()
                    if b is not None and ((p["br0"] - b) if d > 0 else (b - p["br0"])) >= self.brx_e - 1e-9: hit_br = True
            hit_fp = False
            if p.get("sub") in ("七2", "六4") and p.get("judge") not in (MANUAL, FORCED) and p.get("entry") and not (hit_tp or hit_sl or hit_mv or hit_mt):
                hit_fp = self.fp_hit(p, price, d, float(p["entry"]))   # 2026-11-30 13:30 使用者「解鎖 改」:七2 / 六4 浮平 1:100
            hit_imp = None
            if (p.get("imp") or p.get("impx")) and not (hit_tp or hit_sl or hit_mv or hit_br or hit_mt or hit_fp):   # 2026-12-15 元三 / 強三也照改進版出場
                try: hit_imp = self.imp_hit(p, code, price)   # 2026-12-12 改進版出場(Kb 轉向 / 10 分 Kb 沒轉 / 30 分未啟動 / 收盤離 Ka / 走 4% 回 1%)
                except Exception as e_: self.log(f"[交易] {code} 改進版出場判斷出錯(照其他出場)", repr(e_))
            if not (hit_tp or hit_sl or hit_mv or hit_br or hit_mt or hit_fp or hit_imp):
                return
            why = hit_imp if hit_imp and not (hit_tp or hit_sl or hit_mv or hit_br or hit_mt or hit_fp) else f"超{mm:g}%" if hit_mv else "停利" if hit_tp else "停損" if hit_sl else "總平" if hit_br else "移平" if hit_mt else "浮平"   # 2026-11-11 22:47 使用者「總停損 =總平 移動停損利=移平」
            _osl = self.oco_sl(p) if hit_sl and not hit_tp else None   # 2026-11-27 停損加量能:元大條件單掛在硬停價 → 碰到原停損(量夠)時條件單不會觸發,程式自己平
            _oco_px = not (_osl is not None and _osl != p["sl"] and not ((price <= _osl) if d > 0 else (price >= _osl)))
            if p.get("oco_live") and not hit_mv and not hit_br and not hit_mt and not hit_fp and not hit_imp and _oco_px:
                if not p.get("oco_noted"):
                    p["oco_noted"] = True; p["oco_hit_at"] = time.time(); p["oco_hit_why"] = why
                    self.log(f"[交易] {code} 價格 {price} 碰到{why},由元大條件單(OCO)平倉" + (f"({self.oco_grace:g} 秒內沒平掉由程式平)" if self.oco_grace > 0 else ""))
                return
            self.exit_pos(p, why, price, force_limit=True)
            if hit_mv and p["state"] == EXITING:   # 讓位給手動預掛時沒平,不要每個價都提醒
                self.alert(f"⚠ {code} 離昨收 {'−' if d > 0 else '+'}{mm:g}% 系統強制平倉", f"{'做多跌停賣出' if d > 0 else '做空漲停買回'} {p['qty']} 張")

    def ph_ref_check(self, code):
        """2026-11-26 使用者「全改」(稽核 8):預掛時還沒有昨收(不在交易鎖裡等網路查)→ 昨收補上後補做 ① 檢查;違反 → 取消還沒成交完的預掛、推手機"""
        for no, x in list(self._ph_ref.items()):
            if x["code"] != code: continue
            self._ph_ref.pop(no, None); mc = self.man_cards.get(no)
            if not mc or mc.get("end") or mc.get("iron") or mc.get("fl", 0) >= mc.get("lots", 0): continue   # 已結束 / 成交完(成交的由 iron_manual 管)
            iw = self.man_iron_why(code, x["d"], x["lots"], x["px"])
            if not iw: continue
            mc["iron"] = iw; self.log(f"[交易] !! {code} 昨收補上:手動預掛 {no} 違反鐵律({iw})→ 取消")
            try: self.gw.cancel(no, code, x["bs"], x["typ"])
            except Exception as e: self.log(f"[交易] 取消違規預掛失敗 {e!r}")
            try: self.alert(f"⛔ {self.name_of(code)} {code} 手動預掛違反鐵律,已取消", f"{x['lots']} 張 @ {x['px'] or '市價'}:{iw}")
            except Exception: pass

    def find_order(self, order_no, basket):
        b, n = str(basket or "").strip(), str(order_no or "").strip()
        for p in self.positions.values():
            o = p.get("order")
            if o and ((b and b == o["tag"]) or (o["no"] and n and n == o["no"])):
                return p
        return None

    def on_report(self, rpt_type, order_no, status, qty_shares, price, basket="", code="", bs="", typ="", tm=""):
        """元大即時回報:rpt_type 50 委託、51 成交;status 見文件(1 失敗、2 取消成功、24 失效、25 價穩失效…)
           用自訂編號 basket(下單時帶的 BasketNo)或委託書號對;委託書號可能比回報晚到,所以以 basket 為主"""
        with self.lock:
            p = self.find_order(order_no, basket)
            if not p:
                if rpt_type == 51 and qty_shares > 0 and code:
                    if str(basket or "").strip()[:1] in ("T", "F", "R"):   # 2026-10-28 獨立檢查 #5 #6:程式自己的舊單(已結束 / 已取消)晚到的成交 → 只記錄,不當成別人的平倉
                        if self.rc_skip(order_no, qty_shares // 1000, price, tm):   # 2026-11-21 使用者「全改」(檢查 T9):對帳已經照元大把這筆算進去了;(A4「改 A」)比對成交時間
                            self.log(f"[交易] {code} 程式舊委託({str(basket).strip()} / {order_no})晚到的成交 {qty_shares // 1000} 張 @ {price}:對帳已經處理過 → 不重複算"); return
                        p2 = self.positions.get(str(code).strip())
                        if p2 and p2.get("ioc_tag") and p2["ioc_tag"] == str(basket).strip() and p2["state"] == ENTERING and p2.get("pre_filled") is not None:
                            # 2026-10-31 改 C:IOC 已結束、補單掛著時,IOC 晚到的成交 → 算進補單前的張數(補單成交後一起合併)
                            # 2026-11-21 使用者「全改」(檢查 T10):同一張 IOC 的成交加起來不可能超過它的張數 → 超過 = 重複的回報,不再併(冪等)
                            if self.dup_fill(p2, "ioc", order_no, qty_shares, price):
                                self.log(f"[交易] !! {p2['code']} IOC({str(basket).strip()})晚到的成交 {qty_shares // 1000} 張 @ {price}:這張 IOC 已經算了 {p2.get('ioc_got', 0) // 1000} 張,再加會超過下單的 {p2['ioc_want'] // 1000} 張,而且同書號同量同價的成交已經收過 = 重複的回報 → 不再併"); return
                            self.rt_mark(order_no, qty_shares // 1000)   # 2026-11-21(檢查 T7):補單結束合併時算成交金額,這裡先記成已處理
                            p2["pre_filled"] += qty_shares; p2["pre_cost"] = p2.get("pre_cost", 0.0) + qty_shares * price
                            self.log(f"[交易] {p2['code']} IOC 晚到的成交 {qty_shares // 1000} 張 @ {price} → 算進部位(補單還掛著)")
                            # 2026-11-21 使用者「全改」(檢查 T6):IOC 結束回報比成交先到 → 補單是照「IOC 0 張成交」掛的;晚到的 IOC 成交 + 補單張數超過原本要買的張數(鐵律 ⑤)→ 取消補單剩下的
                            fo = p2.get("order"); iw = p2.get("ioc_want") or 0
                            if fo and fo.get("fallback") and not fo.get("dead") and iw and p2["pre_filled"] + fo["want"] > iw:
                                if fo.get("no") and not fo.get("cancel_sent"): fo["cancel_sent"] = True; self.gw.cancel(fo["no"], p2["code"], fo["side"], fo["typ"])
                                else: fo["cancel_after"] = True
                                self.log(f"[交易] {p2['code']} IOC 晚到成交 {p2['pre_filled'] // 1000} 張 + 補單 {fo['want'] // 1000} 張 > 原本 {iw // 1000} 張 → 取消補單剩下的(鐵律 ⑤ 不超過張數 / 額度)")
                            return
                        if p2 and p2.get("add_tag") and str(basket).strip() == p2["add_tag"] and p2["state"] in (HOLDING, EXITING):   # 2026-12-18 速單合併加碼的成交
                            if self.dup_fill(p2, "add", order_no, qty_shares, price):
                                self.log(f"[交易] !! {p2['code']} 加碼單({str(basket).strip()})成交 {qty_shares // 1000} 張 @ {price}:重複的回報,不再併"); return
                            self.rt_mark(order_no, qty_shares // 1000)
                            if not p2.get("add_no") and order_no: p2["add_no"] = str(order_no).strip()
                            self.imp_add_fill(p2, qty_shares // 1000, price); return
                        if p2 and str(basket).strip() in (p2.get("entry_tag"), p2.get("ioc_tag")) and p2["state"] in (HOLDING, EXITING):   # 2026-11-21(檢查 T6):補單已轉持倉後才到的 IOC 成交(ioc_tag)也併進部位(原本只認 entry_tag = 補單,IOC 的只記錄 → 元大多出來的張數沒人管)
                            # 2026-10-29 稽核 #5:IOC 進場已部分成交轉持倉後,同一張進場單剩下的晚到成交 → 併進部位(張數、均價)
                            # 2026-11-21 使用者「全改」(檢查 T10):併之前先看這張單的成交加起來有沒有超過它下單的張數 → 超過 = 重複的回報(同一筆回兩次),不再併(冪等)
                            k_ = "ioc" if str(basket).strip() == p2.get("ioc_tag") else "entry"
                            if self.dup_fill(p2, k_, order_no, qty_shares, price):
                                self.log(f"[交易] !! {p2['code']} 進場單({str(basket).strip()})晚到的成交 {qty_shares // 1000} 張 @ {price}:這張單已經算了 {p2.get(k_ + '_got', 0) // 1000} 張,再加會超過下單的 {p2[k_ + '_want'] // 1000} 張,而且同書號同量同價的成交已經收過 = 重複的回報 → 不再併")
                                return
                            self.rt_mark(order_no, qty_shares // 1000)
                            lots = qty_shares // 1000; tot = p2["qty"] + lots
                            p2["entry"] = (p2["entry"] * p2["qty"] + price * lots) / tot if tot else p2["entry"]; p2["qty"] = tot; self.amount_today += price * lots * 1000
                            self.log(f"[交易] {p2['code']} 進場單({str(basket).strip()})晚到的成交 {lots} 張 @ {price} → 併進部位,共 {tot} 張 均價 {p2['entry']:.2f}")
                            if p2.get("ioc_want") and tot * 1000 > p2["ioc_want"]:   # 2026-11-21(檢查 T6):補單已經成交完才到 → 只能併進來管,推手機
                                self.alert(f"⚠ {self.name_of(p2['code'])} {p2['code']} 進場多了 {tot - p2['ioc_want'] // 1000} 張", f"IOC 成交回報晚到(補單已成交),部位 {tot} 張 > 原本 {p2['ioc_want'] // 1000} 張;已併進程式一起管(停損 / 13:20 照常)")
                            if p2["state"] == HOLDING: self.oco_refresh(p2, "進場晚到成交併入")
                            if p2["state"] == EXITING:
                                self.resize_exit(p2, "平倉中又收到進場單晚到的成交")
                            return
                        self.log(f"[交易] {code} 程式舊委託({str(basket).strip()})晚到的成交 {qty_shares // 1000} 張 @ {price},只記錄(13:22 複查以元大為準)")
                        return
                    self.on_other_fill(str(code).strip(), bs, qty_shares, price, str(order_no or "").strip(), typ, tm=tm)
                elif rpt_type == 50 and code and (self.positions.get(str(code).strip()) or {}).get("add_tag") == str(basket or "").strip() and str(basket or "").strip():
                    p_ = self.positions[str(code).strip()]
                    if order_no and not p_.get("add_no"): p_["add_no"] = str(order_no).strip()
                    if status == 1 and p_.pop("_ans_rej", None) and not p_.get("add_done") and not p_.get("add_got"):   # 2027-01-02 加碼空單無券:30 秒內再送
                        now_ = time.time(); t0_ = p_.setdefault("_ans0", float(p_.get("add_at") or now_))
                        if now_ - t0_ < NS_RETRY_S - 0.5 and p_.get("state") == HOLDING:
                            p_["_ans_next"] = min(now_ + NS_RETRY_GAP, t0_ + NS_RETRY_S); self.log(f"[交易] {p_['code']} 加碼無券可空(第 {p_.get('_ans_n', 0) + 1} 次)→ {max(0.0, p_['_ans_next'] - now_):.0f} 秒後再送"); return
                        self.no_short(p_["code"], f"元大 21352(無券可空,加碼 {NS_RETRY_S} 秒內都沒有)")
                    if status in (1, 2, 24, 25) and not p_.get("add_done"):
                        p_["add_done"] = True; self.log(f"[交易] {code} 速單加碼委託結束 狀態 {status}(已成交 {p_.get('add_got', 0) // 1000} 張)")
                    return
                elif rpt_type == 50 and code and (str(basket or "").strip().lower().startswith("smart") or str(order_no or "").strip().upper().startswith("YA")):
                    # ⑦ 2026-11-11 20:25 使用者「123478改」:元大條件單(OCO)觸發後送出的平倉委託(書號 YA…、編號 smart-…)不是手動預掛 →
                    #   不刪條件單、不讓位;成交(51)照「條件單平倉」處理(on_other_fill)。原本被當成手動預掛,把條件單刪掉(和益 11/11 10:22)
                    p_ = self.positions.get(str(code).strip())
                    if status == 0 and p_ and not p_.get("_oco_fire_log"):
                        p_["_oco_fire_log"] = True; self.log(f"[交易] {code} 元大條件單觸發,送出平倉委託 {qty_shares // 1000} 張 @ {price}(書號 {str(order_no).strip()})→ 等成交,不當成手動預掛")
                    return
                elif rpt_type == 50 and code and str(basket or "").strip()[:1] not in ("T", "F", "R"):
                    self.man_order(str(code).strip(), str(order_no or "").strip(), status, qty_shares, price, bs, typ)
                return
            o = p["order"]
            if order_no and str(order_no).strip() and basket and str(basket).strip() == o["tag"]:
                o["no"] = str(order_no).strip()                 # 回報(用自訂編號對上的)的委託書號最準,蓋掉下單回應給的
            elif not o["no"] and order_no:
                o["no"] = str(order_no).strip()
            self.pending_cancel(p)
            if rpt_type == 51 and qty_shares > 0:
                o["filled"] += qty_shares; o["cost"] += qty_shares * price
                o.setdefault("sigs", []).append([self._no(order_no), int(qty_shares), round(float(price), 4)])   # 2026-11-21 使用者「全改」(檢查 T10):認重複的晚到回報用
                o.setdefault("ff", time.time())   # 2026-11-13 14:30 使用者「開始」(Cloudflare 第二輪 1 延遲紀錄):第一筆成交的時間
                self.log(f"[交易] 成交 {p['code']} {o['purpose']} {o['side']} {qty_shares // 1000} 張 @ {price}(累計 {o['filled'] // 1000}/{o['want'] // 1000})")
            elif rpt_type == 50 and status in (1, 2, 24, 25):
                o["dead"] = True; o["end_status"] = status
                self.log(f"[交易] {p['code']} 委託結束 狀態 {status}({ {1: '委託失敗', 2: '取消成功', 24: '委託失效', 25: '價穩失效'}[status] })")
            self.after_report(p)

    def ns_reject(self, code, tag):
        """2027-01-02 19:53 使用者「要再發送 以30秒為限 再沒有 就不再做」:元大 21352 退單(中繼在 on_report 之前叫)。
           是程式自己的空單(進場 / 加碼)→ 記在那張單上,on_report 收到失敗時決定等下一次再送還是放棄,回 True;不是程式的單(手動)→ 回 False,中繼照舊記今天無券"""
        code, tag = str(code or "").strip(), str(tag or "").strip()
        with self.lock:
            p = self.positions.get(code)
            if not p or p.get("dir") != -1: return False
            o = p.get("order") or {}
            if tag and tag == o.get("tag") and o.get("purpose") == "進場": o["ns"] = True; return True
            if tag and tag == p.get("add_tag") and not p.get("add_done"): p["_ans_rej"] = True; return True
            return bool(p.get("_ns_next") or p.get("_ans_next"))   # 正在等券重送:同一張單重複的回報 / 手動單被退,不提早放棄

    def ns_wait(self, p, o):
        """進場空單無券被退:30 秒內 → 部位留著(占名額 / 額度),回 True;到 30 秒 → 記今天無券,回 False(照沒成交放棄)"""
        now = time.time(); t0 = p.setdefault("_ns0", float(o.get("at") or now))
        if (now - t0 >= NS_RETRY_S - 0.5 or p.get("close_after_entry") or p.get("exit_pending") or p.get("ssm_x") or p.get("man_lots")):
            p.pop("_ns_next", None); self.no_short(p["code"], f"元大 21352(無券可空,{NS_RETRY_S} 秒內送 {p.get('_ns_n', 0) + 1} 次都沒有)"); return False
        p["order"] = o; p["_ns_next"] = min(now + NS_RETRY_GAP, t0 + NS_RETRY_S)
        self.log(f"[交易] {p['code']} 無券可空(第 {p.get('_ns_n', 0) + 1} 次)→ {max(0.0, p['_ns_next'] - now):.0f} 秒後再送,到 {NS_RETRY_S} 秒還沒有就不做")
        return True

    def ns_stop(self, p, why):
        """等券重送中碰到不能再送的情形(追價 / 全平 / 太晚 …)→ 放棄這筆"""
        p.pop("_ns_next", None); c = p["code"]; self.log(f"[交易] {c} 無券重送停止:{why}")
        if self.man_only(p, "進場單無券"): return
        p["order"] = None; self.positions.pop(c, None); self.mark_skip(p); self.no_short(c, f"元大 21352(無券可空),{why}")

    def ns_px(self, p, sig):
        """重送價:自動進場照現價讓價檔數(和第一次一樣),追價超過 / 沒有新的即時價 → 不送。回 (價, 不送的原因)"""
        c = p["code"]
        if self.killed: return 0, "今天已全部平倉過"
        if self.hm() >= self.last_entry: return 0, f"已過最後進場時間 {self.last_entry}"
        if not self.last_px.get(c) or (self.px_age(c) or 0) > self.tick_stale: return 0, "缺資料:即時價"
        why = self.imp_chase(c, -1, sig) or self.force_block(c, -1, p.get("ref"), None, "imp")
        return (0, why) if why else (shift(self.last_px[c], -self.slip), "")

    def ns_tick(self, p):
        """step 每秒叫:時間到了把無券被退的空單再送一次(進場 / 加碼)。回 True = 這檔這輪處理完了"""
        now = time.time(); c = p["code"]
        if p.get("_ns_next"):
            if p["state"] != ENTERING: p.pop("_ns_next", None); return False
            o = p.get("order") or {}
            if p.get("close_after_entry") or p.get("exit_pending") or p.get("ssm_x"): self.ns_stop(p, "已收到平倉"); return True
            if p.get("man_lots"): self.ns_stop(p, "手動已經成交"); return True
            if now < p["_ns_next"]: return True
            px, why = (o.get("price"), "") if not p.get("imp_auto") else self.ns_px(p, p.get("imp_e0"))
            if not why and (self.killed or self.hm() >= self.last_entry): why = "今天已全部平倉過 / 已過最後進場時間"
            if why: self.ns_stop(p, why); return True
            p.pop("_ns_next", None); p["_ns_n"] = p.get("_ns_n", 0) + 1
            try: self.send(p, "進場", "S", o["want"] // 1000, px, o["typ"], o.get("flag", " "), o.get("tif", "0"))
            except Exception as e: self.ns_stop(p, f"送單出錯 {e!r}"[:80])
            return True
        if p.get("_ans_next"):
            if p.get("add_done") or p["state"] != HOLDING: p.pop("_ans_next", None); return False
            if now < p["_ans_next"]: return False
            px, why = self.ns_px(p, p.get("_ans_sig")); p.pop("_ans_next", None)
            if why: p["add_done"] = True; self.log(f"[交易] {c} 加碼無券重送停止:{why}"); self.no_short(c, f"元大 21352(無券可空),{why}"); return False
            p["_ans_n"] = p.get("_ans_n", 0) + 1; self.seq = getattr(self, "seq", 0) + 1; tag = f"F{self.now().strftime('%H%M%S')}{self.seq:03d}"
            p["add_tag"], p["add_no"], p["add_at"] = tag, None, now; lots = p["add_want"] // 1000
            self.log(f"[交易] {c} 加碼 {lots} 張 無券重送 限價 {px:.2f}")
            try: no = self.gw.send(c, p["mkt"], "S", lots, px, p["typ"], "0", tag, " ")
            except Exception as e: p["add_done"] = True; self.log(f"[交易] {c} 加碼重送出錯 {e!r}"); return False
            if no: p["add_no"] = str(no).strip()
        return False

    def no_short(self, code, why):
        """2026-11-06 做空被元大 21352 擋(程式或手動):這檔今天不再送空單,手機提醒一次"""
        with self.lock:
            if self.noshort.get(code): return
            self.noshort[code] = why; self.save_state()
        self.log(f"[交易] {code} {why} → 今天不再送這檔的空單")
        try: self.alert(f"⚠ {self.name_of(code)} {code} 無券可空", f"{why};今天這檔的做空訊號只通知、不下單")
        except Exception: pass

    def man_order(self, code, no, status, qty_shares, price, bs, typ=""):
        """2026-11-06 11:32 使用者「大聯大 預掛 程式沒有提示」→ 選「程式讓位給預掛」:程式持倉中,元大手動掛了平倉方向的單 →
           記成預掛(prehang)、通知手機;預掛還在時程式的停利 / 停損 / ±% / 平倉通知都先不平(只靠預掛出場),13:20 / 13:24 照舊處理;
           預掛取消 / 失效 → 拿掉、通知手機,程式恢復盯停利停損。手機強平不受影響(先取消預掛再平)"""
        if not no: return
        if code in self.ignore: return   # 2026-11-16 13:10 使用者「和益 卷買 程式不用管」→「不管 怎麼程式還提示」:不管名單(ignore_codes.txt 留倉 / 借券)的手動委託 / 成交完全不理:不發預掛卡、不跳通知、不接元三
        p = self.positions.get(code); lst = self.prehang.get(code) or []
        # 2026-11-06 14:26 使用者「元大這邊 … 進場通知欄 可以看到我在程式裡強平 或是在元大手動交易 … 手動預掛 進場通知欄也可以看到預掛卡」:
        #   不是平程式部位的手動預掛(新進場 / 加碼)也發預掛卡;取消 / 失效 / 被退回再發一張;成交照舊變元三進場卡
        if no not in lst and not (p and p["state"] == HOLDING and bs == close_side(p["dir"])):
            mc = self.man_cards.get(no)
            if status == 0 and mc is None:
                lots = qty_shares // 1000; d = 1 if bs == "B" else -1
                what = ("預掛加碼" if p and p["dir"] == d else "預掛") + ("做多" if d > 0 else "做空")
                self.man_cards[no] = {"lots": lots, "px": price, "d": d, "fl": 0, "code": code}
                self.log(f"[交易] {code} 看到手動{what} {lots} 張 @ {price or '市價'}(書號 {no})→ 進場欄發預掛卡,成交後變元三")
                if self.hm() >= self.force_exit:   # 2026-11-26 使用者「全改」(稽核 6):13:20 以後(含 13:25~13:30 收盤集合競價)的手動新進場 / 加碼預掛 → 直接取消、推手機(不等成交後再平)
                    self.man_cards[no]["late"] = True
                    self.log(f"[交易] !! {code} {self.hm()} 手動{what}(已過 {self.force_exit})→ 直接取消這張預掛(書號 {no})")
                    try: self.gw.cancel(no, code, bs, typ)
                    except Exception as e: self.log(f"[交易] 取消 {self.force_exit} 後預掛失敗 {e!r}")
                    try: self.alert(f"⏰ {self.name_of(code)} {code} {self.force_exit} 後手動{what},已取消", f"{lots} 張 @ {price or '市價'};{self.force_exit} 以後不接新進場")
                    except Exception: pass
                    return
                _iw = self.man_iron_why(code, d, lots, price)
                if not _iw and not (self.ref_of(code) or 0) > 0 and Trader.IRON_LOTS and code not in self.ignore:   # 2026-11-26 使用者「全改」(稽核 8):還沒有昨收(中繼在背景查)→ 記著,昨收來了(on_tick)再檢查 ①
                    self.__dict__.setdefault("_ph_ref", {})[no] = {"code": code, "d": d, "lots": lots, "px": price, "bs": bs, "typ": typ, "at": self.now().timestamp()}   # 2026-11-26 缺資料改擋:at = 開始等昨收(ph_ref_timeout 等太久就取消)
                if _iw:   # 2026-11-12 11:40 使用者「如果以後發現手動單違規 程式這邊就直接取消預掛」:新進場 / 加碼預掛一看到就檢查鐵律,違反 → 直接取消(不等成交後整個部位平掉)
                    self.man_cards[no]["iron"] = _iw
                    self.log(f"[交易] !! {code} 手動{what} {lots} 張 @ {price or '市價'} 違反鐵律({_iw})→ 直接取消這張預掛(書號 {no})")
                    try: self.gw.cancel(no, code, bs, typ)
                    except Exception as e: self.log(f"[交易] 取消違規預掛失敗 {e!r}")
                    try: self.alert(f"⛔ {self.name_of(code)} {code} 手動{what}違反鐵律,已取消", f"{lots} 張 @ {price or '市價'}:{_iw}")
                    except Exception: pass
                    return
                try: self.post(f"{self.name_of(code)} {code} {what} {price:g}" if price else f"{self.name_of(code)} {code} {what} 市價",
                               f"{self.hm()} {'做多' if d > 0 else '做空'} · {lots}張 · 預掛 · 元三", "warn")
                except Exception as e: self.log(f"[交易] 預掛卡發送失敗 {e!r}")
                try: self.alert(f"📌 {self.name_of(code)} {code} {what} {price:g}" if price else f"📌 {self.name_of(code)} {code} {what} 市價", f"{lots} 張,成交後變元三由程式管")   # 2026-11-07 10:36 使用者「改」:新進場 / 加碼預掛手機也跳通知
                except Exception as e: self.log(f"[交易] 預掛通知失敗 {e!r}")
                if p and p["state"] == HOLDING and p["dir"] == d:   # 2026-12-07 加碼預掛等成交 → 暫停程式平倉、撤條件單
                    self.log(f"[交易] {code} 加碼預掛 {no} 等成交 → 暫停程式停利 / 停損 / 移平 / 總平(±6.5% / {self.force_exit} / 全平 / 強平照平)")
                    try: self.alert(f"⏸ {self.name_of(code)} {code} 加碼預掛等成交,程式暫停平倉", f"成交後停利停損照新均價重算、照程式走;取消 / 失效就恢復原本的停利停損(±6.5% / {self.force_exit} 照平)")
                    except Exception: pass
                    self.oco_refresh(p, "加碼預掛等成交,先撤條件單")
            elif status in (1, 2, 24, 25) and mc and not mc.get("end"):
                mc["end"] = status; why = {1: "被元大退回", 2: "已取消", 24: "失效", 25: "價穩失效"}[status]
                if p and p["state"] == HOLDING and p["dir"] == mc.get("d") and not self.add_pending(code):   # 2026-12-07 加碼預掛沒成交就結束 → 程式恢復平倉、補回條件單
                    self.log(f"[交易] {code} 加碼預掛 {no} {why} → 程式恢復盯停利 {p['tp']} / 停損 {p['sl']}")
                    try: self.alert(f"▶ {self.name_of(code)} {code} 加碼預掛{why},程式恢復平倉", f"停利 {p['tp']} / 停損 {p['sl']}")
                    except Exception: pass
                    self.oco_refresh(p, "加碼預掛結束 → 條件單補回")
                try: self.post(f"{self.name_of(code)} {code} 預掛{why}", f"{self.hm()} {'做多' if mc['d'] > 0 else '做空'} · {mc['lots']}張 @ {mc['px'] or '市價'} · 預掛 · 元三", "warn")
                except Exception as e: self.log(f"[交易] 預掛卡發送失敗 {e!r}")
            return
        if status in (1, 2, 24, 25):
            if no in lst:
                lst.remove(no)
                if not lst: self.prehang.pop(code, None)
                self.man_meta.pop(no, None)
                if p and p["state"] == HOLDING and lst:   # 2026-12-04 12:09 使用者「台塑化 掛85.7 後來我掛85.8 再取消85.7 結果 監控區 預掛不見了」:取消的只是其中一筆,還有別的預掛 → 不發「預掛已取消」卡、不跳「預掛單沒了」
                    self.log(f"[交易] {code} 手動預掛 {no} 結束(狀態 {status}),還有 {len(lst)} 筆預掛({', '.join(lst)})→ 程式照舊讓位"); self.ph_still(p, lst)
                elif p and p["state"] == HOLDING and self.ph_late_close(p, f"手動預掛 {no} 結束(狀態 {status})"): pass   # 2026-12-10 使用者「改」:13:20 後預掛沒了 → 立刻平
                elif p and p["state"] == HOLDING:
                    self.log(f"[交易] {code} 手動預掛 {no} 結束(狀態 {status})→ 程式恢復盯停利 {p['tp']} / 停損 {p['sl']}")
                    self.alert(f"↩ {self.name_of(code)} {code} 預掛單沒了", f"程式恢復盯停利 {p['tp']} / 停損 {p['sl']}")
                    if not lst: self.oco_refresh(p, "預掛撤除 → 條件單補回")   # 2026-11-08 00:55 使用者「預掛撤除 條件單再補上去」
                    # 2026-11-07 10:14 使用者「好」:平倉預掛取消 / 失效也發一張卡,手機進場卡上的黃色「預掛」標籤跟著拿掉
                    try:
                        why = {1: "被元大退回", 2: "已取消", 24: "失效", 25: "價穩失效"}.get(status, "已取消")
                        self.post(f"{self.name_of(code)} {code} 預掛{why}", f"{self.hm()} {'做多' if p['dir'] > 0 else '做空'} {p.get('t0') or ''} 進 {p['entry']:.2f} · 預掛 · {p.get('judge') or ''} · 元大中繼", "warn")
                    except Exception as e: self.log(f"[交易] 預掛卡發送失敗 {e!r}")
            return
        if status != 0 or not p or p["state"] != HOLDING or bs != close_side(p["dir"]) or no in lst: return
        lst.append(no); self.prehang[code] = lst; self.man_meta[no] = {"bs": bs, "typ": typ, "lots": qty_shares // 1000, "fl": 0, "px": price or 0, "t": self.now().timestamp()}   # t:掛出的時間(成交時判斷是預掛還是直接平)
        self.oco_refresh(p, "手動預掛:預掛的張數不掛條件單")   # 2026-11-08 00:55 使用者「預掛當下 條件單直接撤除」;18:30 只預掛一部分 → 刪掉重掛沒預掛的張數
        lots = qty_shares // 1000
        self.log(f"[交易] {code} 看到手動預掛平倉 {'買回' if bs == 'B' else '賣出'} {lots} 張 @ {price}(書號 {no})→ 程式讓位:停利 / 停損先不平,等預掛成交({self.prehang_deadline} 前沒成交由程式平)")
        self.alert(f"✅ {self.name_of(code)} {code} 看到你的預掛", f"{'買回' if bs == 'B' else '賣出'} {lots} 張 @ {price}(程式部位 {p['qty']} 張);程式停利 / 停損先不動,{self.prehang_deadline} 前沒成交由程式平")
        # 2026-11-06 11:34 使用者「程式在進場那邊 要出現大聯大 預掛 如果成交 就改成元三」:訊息欄發一張預掛卡;成交平倉時(finish_pos)再發一張元三平倉卡
        try: self.post(f"{self.name_of(code)} {code} 預掛{'買回' if bs == 'B' else '賣出'} {price:g}",
                       f"{self.hm()} {'做多' if p['dir'] > 0 else '做空'} {p.get('t0') or ''} 進 {p['entry']:.2f} · {lots}張 · 預掛 · {p.get('judge') or ''} · 元大中繼", "warn")   # 結尾「元大中繼」:Worker 當真實卡(看盤版看不到),虛擬也不列
        except Exception as e: self.log(f"[交易] 預掛卡發送失敗 {e!r}")
        if lots != p["qty"]: self.alert(f"⚠ {code} 預掛張數 {lots} 和程式部位 {p['qty']} 張不一樣", "成交後剩下的(或多出來的)請自己確認")

    def on_other_fill(self, code, bs, qty_shares, price, order_no="", typ="", tm=""):
        """不是這支程式送的單成交了:手動開新部位(元三)、手動加碼、手動 / 條件單平倉,或程式平倉時條件單也同時觸發(多平了)"""
        if code in self.ignore and code not in self.positions:   # 2026-11-16 13:10 使用者「和益 卷買 程式不用管」→「不管 怎麼程式還提示」:不管名單(ignore_codes.txt 留倉 / 借券)的手動委託 / 成交完全不理:不發預掛卡、不跳通知、不接元三
            self.log(f"[交易] {code} 不管名單的手動成交 {'買' if bs == 'B' else '賣'} {qty_shares // 1000} 張 @ {price}(書號 {order_no})→ 不理"); return
        p = self.positions.get(code)
        close_side = lambda d: "B" if d < 0 else "S"
        lots = qty_shares // 1000
        mc = self.man_cards.get(order_no) if order_no else None
        if mc is not None: mc["fl"] = mc.get("fl", 0) + lots   # 2026-11-08 16:00 預掛扣額度:手動預掛(新進場 / 加碼)成交的張數不再算掛著
        if order_no and lots > 0 and self.rc_skip(order_no, lots, price, tm):   # 2026-11-21「改 A」(A4):加比成交時間
            # 2026-11-21 使用者「全改」(檢查 T9):對帳已經照元大的成交把這筆處理掉了(例如部位已經對帳入帳平掉、條件單 YA… 的回報才到)→
            #   不再當成新的成交(原本找不到部位就開一個反向元三,下一次對帳又照現價平倉入帳 = 假損益算進當天虧損上限)
            self.log(f"[交易] {code} 成交回報 {'買' if bs == 'B' else '賣'} {lots} 張 @ {price}(書號 {order_no})晚到:對帳已經照元大處理過 → 不重複處理"); return
        # 2026-11-07 23:34 使用者「如果真的出現這樣情況 電腦需要再次出手強平」:強平時程式取消的手動預掛,取消前還是成交了 →
        #   不接成元三,多出來的部位馬上再強平(做多跌停賣、做空漲停買)
        if order_no and order_no in self.ph_cancel and lots > 0 and not (p and p["state"] in (HOLDING, EXITING) and bs == close_side(p["dir"])):
            d = 1 if bs == "B" else -1
            self.log(f"[交易] !! {code} 強平時取消的手動委託 {order_no} 還是成交了 {lots} 張 @ {price} → 多出 {lots} 張{'多' if d > 0 else '空'}單,馬上再強平")
            self.alert(f"⚠ {self.name_of(code)} {code} 預掛取消前成交了", f"多出 {lots} 張{'多' if d > 0 else '空'}單,程式已再強平({'跌停賣出' if d > 0 else '漲停買回'})")
            self.amount_today += price * lots * 1000; self.rt_mark(order_no, lots)   # 2026-11-21 使用者「全改」(檢查 T7):這幾張也是元大的成交(再強平那筆另外算)
            self.flatten_later(code, d, lots, price, typ or None); return
        if p and bs != close_side(p["dir"]) and p["state"] in (HOLDING, EXITING) and lots > 0:
            # 平倉檢查 #5:元三同方向再成交(同一張分批成交,或另外下一張加碼)→ 併進去、成本平均,停利 / 停損照新均價
            # 2026-11-02 11:43 使用者「新做空的股票我需要程式一併接手可以嗎」:判一~四 / 強三的部位,元大手動同方向加碼也併進去一起管
            #   (張數加總、均價重算;停利 / 停損從新均價重算(判一~四照原本離進場價的 %,強三 / 元三照設定 %);平倉時全部一起平)
            tot = p["qty"] + lots; e0 = p["entry"]
            p["entry"] = (p["entry"] * p["qty"] + price * lots) / tot; p["qty"] = tot; self.amount_today += price * lots * 1000; self.rt_mark(order_no, lots)   # 2026-11-21(檢查 T7):記下已算過
            # 2026-11-20 10:37 🔓→🔒 鐵律 ⑥ 修改(使用者「移平也要重算 改鐵律」):手動加碼 → 移平的最有利價重設成新均價(從加碼這刻重新記最高 / 最低),
            #   原本沿用第一筆進場以來的最有利價(世紀 11/20 做空最低約 19.12,加碼後移平線還是 19.70 附近);3% 幅度不變
            mt0 = p.get("mt_px"); p["mt_px"] = p["entry"]; p.pop("mt_a", None); self.prot_save(p)
            self.log(f"[交易] {code} 手動加碼 → 移平重算:最有利價 {mt0 if mt0 is not None else '—'} → 新均價 {p['entry']:.2f}(鐵律 ⑥)")
            p["y3_lots"] = max(p.get("y3_lots") or 0, tot); p["y3_px"] = p["entry"]
            _rb = [k for k in ("nwr_e", "nzb_e", "npu_e", "ndz_e", "fwk_e", "ncs_e") if p.get(k)]   # 2026-12-22 10:45 使用者「手動加碼 加上原有的部位 平均之後 再統一由程式接管 平倉部位要重算」:各種回本出的「進場價」改成新均價
            if _rb:
                self.log(f"[交易] {code} 手動加碼 → 回本出的進場價改成新均價 {p['entry']:.2f}(" + "、".join(f"{k} {p[k]}" for k in _rb) + ")")
                for k in _rb: p[k] = round(float(p["entry"]), 4)
            if False and p.get("judge") not in (MANUAL, FORCED):   # 2026-11-30 17:54 🔓→🔒 使用者「判七2做空 加碼判七2的股票 則加碼也受判七2管束而非判三 手動進場是沒有部位時進場才受判三管束」→「改」:
                #   判別式部位被手動加碼 → 照原判別式管(停利 / 停損照原本 % 從新均價重算、移平照鐵律 ⑥ 重設),不再改元三;沒部位時的手動進場才是元三
                # (舊)2026-11-11 16:49 使用者「手動進場或加碼 … 都受判三管轄」:判別式部位被手動加碼 → 整個部位改由判三管(記「元三」,停利 / 停損照判三 % 從新均價算)
                self.log(f"[交易] {code} {p.get('judge')} 部位被手動加碼 → 改由判三管(元三,停利 {self.y3_tp:g}% / 停損 {self.y3_sl:g}%)")
                p.update({"judge0": p.get("judge"), "judge": MANUAL, "tp_pct": self.y3_tp, "sl_pct": self.y3_sl,
                          "y3_posted": True})   # 2026-11-18 11:46 寶成:判二被手動加碼改元三後沒標 y3_posted → oco_refresh 一直當成「元三開倉還沒發卡」不掛新條件單(11 張沒有元大條件單)
            if p.get("judge") in (MANUAL, FORCED) and (p.get("tp_pct") or p.get("sl_pct")): self.set_forced_tpsl(p, p["entry"])
            elif self.sig_rebase(p, p["entry"]): pass   # 2026-11-23 有訊號那份:從訊號 % 照新均價重算
            elif e0 > 0:   # 2026-11-02 11:45 使用者「這邊需要重新再算過停利跟停損」:判一~四照原本停利 / 停損離進場價的 % 不變,從新均價重算
                if p.get("tp"): p["tp"] = px_tick(p["entry"] * p["tp"] / e0, p["entry"])   # 2026-11-22 取到升降單位
                if p.get("sl"): p["sl"] = self.cap_sl(p["code"], p["dir"], p["judge"], px_tick(p["entry"] * p["sl"] / e0, p["entry"]))
            self.log(f"[交易] {p['judge']} {code} 元大手動同方向成交 {lots} 張(委託 {order_no})→ 併進程式部位,共 {tot} 張 均價 {p['entry']:.2f} 停利 {p['tp']} 停損 {p['sl']}")
            if p.get("judge0") and p.get("judge") in (MANUAL, FORCED): self.real_ent_save(p)   # 2026-11-30 中環 2323:告訴引擎這檔已手動接管(新均價 / 停利停損)
            if p.get("y3_card") and p.get("judge") == MANUAL:
                # 2026-11-10 13:37(實際時間)使用者「改」:元三進場卡發出後同一張 / 另一張同方向又成交(友達 10:22 卡寫 2 張、實際 8 張)
                #   → 用同一個鍵(同一分鐘 + 同標題去掉數字)重寫那張卡:總張數、新均價、新停利停損;Worker 同鍵覆蓋,不會多一張
                try:
                    dd = p["dir"]; self.post(f"{self.name_of(code)} {code} {'做多' if dd > 0 else '做空'}進場 {p['entry']:.2f}",
                                             f"{p.get('t0', '')} 元大 · 停利 {(p.get('tp') or 0):.2f} 停損 {(p.get('sl') or 0):.2f} · {p['qty']}張 · {MANUAL}", "long" if dd > 0 else "short", t=p["y3_card"]["t"])
                    self.log(f"[交易] 元三 {code} 進場卡改寫:{p['qty']} 張 均價 {p['entry']:.2f}")
                except Exception as e: self.log(f"[交易] 元三 {code} 進場卡改寫失敗 {e}")
            if p["state"] == HOLDING: self.oco_refresh(p, "手動加碼")
            if p["state"] == HOLDING and self.iron_manual(p, price, lots, "手動加碼"): return   # 2026-11-11 20:53 加碼後違反鐵律 → 整個部位平掉
            if self.prehang.get(code):   # 2026-11-08 01:00 預掛期間又加碼 → 預掛張數不夠了,提醒
                ph = sum((self.man_meta.get(n) or {}).get("lots", 0) - (self.man_meta.get(n) or {}).get("fl", 0) for n in self.prehang[code])
                self.alert(f"ℹ {self.name_of(code)} {code} 加碼後預掛只蓋住一部分", f"部位 {tot} 張、預掛 {ph} 張;沒預掛的 {max(0, tot - ph)} 張程式管(條件單已照這個張數重掛),預掛的等成交({self.prehang_deadline} 前沒成交由程式平)")   # 2026-11-08 18:58 跟著 18:30 部分預掛規則改字
            if p.get("judge") != MANUAL or p.get("judge0"):
                self.alert(f"✅ {self.name_of(code)} {code} 手動加碼 {lots} 張已交給程式{'(改由判三管)' if p.get('judge0') else ''}", f"共 {tot} 張 均價 {p['entry']:.2f}(停利 {p['tp']} / 停損 {p['sl']}),平倉時全部一起平")
            # 2026-11-05 12:33 使用者「我是永久會員 這手動單 要加入進場」(宏碁手動加買 3 張,當沖有、進場沒有):手動加碼也在進場欄發一張卡(標「加碼」,張數 = 這次加的);
            #   同一張委託分批成交等 3 秒併成一張卡
            try:
              if not (order_no and str(order_no) == str(p.get("y3_no") or "")):   # 元三開倉那張委託分批成交的後幾筆不算加碼(開倉卡已經寫總張數)
                # 2026-11-18 11:46 使用者「短時間內加碼做空兩張 進場欄位只顯示一張」(寶成 11:45 兩張委託各 1 張):原本一張委託一張卡,同一分鐘同標題在 Worker 是同一個鍵 →
                #   第二張蓋掉第一張、卡上只寫 1 張。改:同一檔同一分鐘的加碼累計成一張卡(張數 / 均價是這分鐘加的總和),最後一次加碼重發同一個鍵蓋掉前面那張
                A = self.__dict__.setdefault("_add_post", {})
                for k_ in [k for k in A if k[0] == code and k[1] != self.hm()]: A.pop(k_, None)   # 換分鐘了,舊的累計不要
                ak = (code, self.hm()); a0 = A.setdefault(ak, {"lots": 0, "cost": 0.0, "t": self.hm(), "dir": p["dir"], "n": 0})
                a0["lots"] += lots; a0["cost"] += price * lots; a0["n"] += 1; nseq = a0["n"]
                def _post_add(ak=ak, code=code, nseq=nseq):
                    with self.lock:
                        x = dict(self.__dict__.get("_add_post", {}).get(ak) or {}); q = self.positions.get(code) or {}
                        if not x or x["lots"] <= 0 or x.get("n") != nseq: return   # 後面又有加碼 → 交給最後那次發(累計的)
                    px = x["cost"] / x["lots"]
                    self.post(f"{self.name_of(code)} {code} {'做多' if x['dir'] > 0 else '做空'}進場 {px:.2f}",
                              f"{x['t']} 元大 · 加碼 · 共 {q.get('qty', '?')} 張 均價 {float(q.get('entry') or 0):.2f} · {x['lots']}張 · {q.get('judge') or MANUAL}", "long" if x["dir"] > 0 else "short")
                threading.Timer(max(0.0, self.y3_post_delay), _post_add).start()
            except Exception as e: self.log(f"[交易] 手動加碼發卡失敗 {e!r}")
            self.save_state()
            if p["state"] == EXITING:
                self.resize_exit(p, "平倉中又手動加碼")                 # 平倉單張數不夠了 → 取消重送全部
            return
        if p and bs != close_side(p["dir"]) and p["state"] == ENTERING and lots > 0:
            # 2026-11-02 11:47 使用者「不管是誰做的 只要有成交 程式一律接管」:程式的進場單還在送時手動同方向成交 → 先記著,進場單結束時一起併成同一個部位
            #   (程式的進場單沒成交也照樣把手動這幾張接成部位,停利 / 停損照訊號的 % 從手動均價算)
            p["man_lots"] = p.get("man_lots", 0) + lots; p["man_cost"] = p.get("man_cost", 0.0) + price * lots * 1000
            p.setdefault("man_fills", []).append((self.hm(), price))   # 2026-11-11 22:20 併進去後檢查鐵律
            self.rt_mark(order_no, lots)   # 2026-11-21 使用者「全改」(檢查 T7):成交金額在併進部位(after_report / man_only)時算,這裡先記成「即時回報處理過」
            self.log(f"[交易] {p['judge']} {code} 進場中又有手動同方向成交 {lots} 張 @ {price}(委託 {order_no})→ 進場單結束時一起併進程式部位")
            return
        if p and bs == close_side(p["dir"]) and p["state"] == ENTERING and lots > 0:
            # 2026-11-21 使用者「全改」(檢查 輕c):程式的進場單還在送時,元大有一筆不是程式下的「反方向」成交(手動平 / 手動反向)→ 原本完全沒處理(悄悄丟掉)。
            #   改:先抵掉進場中記著的手動同方向張數(那幾張等於手動自己來回,損益 / 成交金額入帳);剩下的記著,進場單成交轉持倉時當成手動平倉先平掉那幾張
            ml = p.get("man_lots", 0); use = min(ml, lots)
            if use:
                am = p.get("man_cost", 0.0) / (ml * 1000); d0 = p["dir"]
                self.pnl += (price - am) * use * 1000 * d0 - (self.cost_amt(am, price, use) if d0 > 0 else self.cost_amt(price, am, use))
                # 2026-11-21 使用者「全改」(檢查 T7):手動同方向那幾張被抵掉後就不會再併進部位 → 它們開倉的成交金額在這裡算(原本只算了這筆反方向的)
                self.amount_today += price * use * 1000 + am * use * 1000; self.rt_mark(order_no, use)
                p["man_lots"] = ml - use; p["man_cost"] = am * (ml - use) * 1000
                if not p["man_lots"]: p.pop("man_lots", None); p.pop("man_cost", None); p.pop("man_fills", None)
            rest = lots - use
            if rest:
                p["man_close"] = p.get("man_close", 0) + rest; p["man_close_cost"] = p.get("man_close_cost", 0.0) + price * rest
                p.setdefault("man_close_nos", []).append((order_no, rest))   # 2026-11-21(檢查 T7):轉持倉入帳時(man_close_apply)才記成「已算過」
            self.log(f"[交易] !! {p['judge']} {code} 進場中有不是程式下的反方向成交 {lots} 張 @ {price}(委託 {order_no})→ 抵掉手動同方向 {use} 張"
                     + (f",剩 {rest} 張等進場單成交後當成手動平倉" if rest else ""))
            self.alert(f"⚠ {self.name_of(code)} {code} 進場中有手動反方向成交 {lots} 張", f"@ {price};程式會照元大扣掉(進場單成交後先平掉這幾張,對帳 / 13:22 複查以元大為準)")
            return
        if p and bs != close_side(p["dir"]):
            self.log(f"[交易] !! {code} 程式已有部位({p['judge']}),又有一筆不是程式下的同方向成交 {lots} 張 @ {price} → 不合併,請自己處理")
            self.alert(f"⚠ {code} 手動同方向成交 {lots} 張", f"程式已有這檔的部位({p['judge']}),手動這 {lots} 張沒有交給程式管,請自己處理(13:22 複查會以元大為準平掉)")
            return
        if not p and self.y3 and self.enabled and lots > 0 and self.hm() >= "09:00":
            if self.broker_stop and self.flat_watch.get(code) and time.time() < self.flat_watch[code]["until"] and bs == close_side(self.flat_watch[code]["dir"]):
                pass                                                # 有掛條件單時,剛平倉又來的同方向平倉成交 = 多平(下面處理)
            else:
                d = 1 if bs == "B" else -1
                why = self.y3_skip(d, typ, code)
                if why:
                    self.log(f"[交易] {code} 手動{'買' if d > 0 else '賣'} {lots} 張 @ {price}:{why},不接成元三")
                    return
                p = self.new_pos(code, d, MANUAL, f"元大手動{'做多' if d > 0 else '做空'} {code}", forced=True); self.prot_clear(code)   # 2026-11-21(檢查 T3):新部位,清掉上一筆的移平存檔
                if str(typ or "").strip(): p["typ"] = str(typ).strip()      # 平倉用跟開倉同一種委託種類
                p.update({"qty": lots, "entry": price, "state": HOLDING, "t0": self.hm(), "tp_pct": self.y3_tp, "sl_pct": self.y3_sl, "y3_no": order_no})
                # 2026-11-03 13:03 使用者(群創跌超過 6.5% 才手動做多,程式一接手就被 ±6.5% 平掉)選 1:手動單進場時已經超過 ±6.5%(做多跌超過、做空漲超過)→ 這筆不套 ±6.5%,只用停利 / 停損管
                ref0 = self.ref_of(code) or 0
                #   群創實際是 −6.4% 進場(還差一點才到 −6.5%)、20 秒後跌到 −6.6% 被平 → 「已經接近」也算:進場時往不利方向已經超過 ±(6.5 − 1.5)= ±5%(TRADE_Y3_NEAR_PCT)就不套
                mv0 = self.max_move - self.y3_near
                if False and ref0 > 0 and self.max_move > 0 and ((price <= ref0 * (1 - mv0 / 100)) if d > 0 else (price >= ref0 * (1 + mv0 / 100))):   # 2026-11-11 15:36 沒有例外:元三一律套 ±6.5%
                    p["no_max_move"] = True; self.log(f"[交易] 元三 {code} 進場時已經離昨收 {(price / ref0 - 1) * 100:+.1f}%(超過 ±{mv0:g}%)→ 這筆不套 ±{self.max_move:g}%,只用停利 / 停損")
                self.set_forced_tpsl(p, price); self.amount_today += price * lots * 1000; self.rt_mark(order_no, lots); self.save_state()   # 2026-11-21(檢查 T7):記下已算過
                self.sub(p)
                if self.hm() >= self.force_exit:   # 2026-11-17 14:52 使用者「13.20手動入場 立即平倉」:13:20 以後的手動新進場接起來馬上平(不等下一輪)
                    self.log(f"[交易] 元三 {code} {self.hm()} 手動進場(已過 {self.force_exit})→ 立即平倉")
                    self.alert(f"⏰ {self.name_of(code)} {code} {self.force_exit} 後手動進場", f"{lots} 張 @ {price},已立即{'跌停賣出' if d > 0 else '漲停買回'}")
                    self.exit_pos(p, f"{self.force_exit} 強制平倉", price, force_limit=True, kill_ph=True); return
                if self.iron_manual(p, price, lots, "手動進場"): return   # 2026-11-11 20:53 鐵律沒有例外:元大手動單違反鐵律 → 接起來馬上全部平掉
                self.log(f"[交易] 元三:元大手動{'買進' if d > 0 else '賣出'} {code} {lots} 張 @ {price}(委託種類 {typ or '?'})→ 交給判三管(停利 {p['tp']} 停損 {p['sl']})")
                # 2026-11-03 13:00 使用者「我做多是5張 訊息寫一張」:同一張委託分批成交(1+1+1+2)時,原本第一筆成交就發卡(寫 1 張)→ 等 3 秒把分批成交併完再發,寫總張數 / 均價
                p["y3_lots"], p["y3_px"] = lots, price
                def _post_y3(p=p, code=code, d=d):
                    with self.lock:
                        if p.get("y3_posted"): return
                        p["y3_posted"] = True; n = p.get("y3_lots") or p.get("qty") or lots; px = p.get("y3_px") or price
                        tp, sl, t0 = p.get("tp") or 0, p.get("sl") or 0, p.get("t0", "")
                    tc = self.hm(); p["y3_card"] = {"t": tc}   # 2026-11-10 記下發卡那分鐘:之後又分批成交 → 用同一個鍵(同一分鐘)重寫這張卡
                    self.post(f"{self.name_of(code)} {code} {'做多' if d > 0 else '做空'}進場 {px:.2f}",
                              f"{t0} 元大 · 停利 {tp:.2f} 停損 {sl:.2f} · {n}張 · {MANUAL}", "long" if d > 0 else "short", t=tc)
                    with self.lock: self.oco_refresh(p, "元三進場")   # 2026-11-08 元三也掛元大停損停利條件單(分批成交併完才掛)
                if self.y3_post_delay > 0: threading.Timer(self.y3_post_delay, _post_y3).start()
                else: _post_y3()
                return
        if p and p["state"] in (HOLDING, EXITING) and bs == close_side(p["dir"]):
            ph_done = False
            if order_no and order_no in (self.prehang.get(code) or []):
                self.__dict__.setdefault("_ph_filled", set()).add(order_no)
                m = self.man_meta.get(order_no) or {}; m["fl"] = m.get("fl", 0) + lots
                try:   # 2026-12-05 13:23 使用者「改」(漢唐直接在元大賣掉,卡片寫「元大預掛成交」):掛出後 PH_REAL_SEC 秒以上才成交 = 真的預掛;馬上成交 = 手動直接平倉
                    if self.now().timestamp() - float(m.get("t") or 0) >= float(self.cfg.get("TRADE_PH_REAL_SEC", "5")): p["ph_fill"] = True
                except Exception: p["ph_fill"] = True
                if m.get("lots") and m["fl"] >= m["lots"]:            # 2026-11-08 01:00 預掛這張成交完了 → 從預掛清單拿掉(剩下的部位程式恢復盯 + 補條件單)
                    lst = self.prehang.get(code) or []; lst.remove(order_no); self.man_meta.pop(order_no, None); ph_done = not lst
                    if not lst: self.prehang.pop(code, None)
                    elif p["qty"] - lots > 0: self.ph_still(p, lst)   # 2026-12-04 好幾筆預掛其中一筆成交完、部位還有、別筆還掛著 → 預掛卡換成還掛著的那筆
            take = min(lots, max(p["qty"], 0)); extra = lots - take
            self.log(f"[交易] {code} 不是程式送的平倉單成交 {lots} 張 @ {price}(元大條件單 / 手動)")
            p["exit_why"] = p.get("exit_why") or "元大條件單 / 手動"
            # 2026-11-13 10:37 使用者「改」(還沒補上的 1):元大停損停利條件單自己成交 → 卡片寫「條件單停利 / 條件單停損」,不再寫成元平
            _otp = self.oco_tp(p)   # 2026-12-15 改進版沒有固定停利 → 用條件單的停利價(漲停 / 跌停)
            if p["exit_why"] == "元大條件單 / 手動" and p.get("oco_live") and _otp and p.get("sl") and not p.get("oco_why"):
                if (price >= _otp) if p["dir"] > 0 else (price <= _otp): p["oco_why"] = "停利"
                elif (price <= self.oco_sl(p)) if p["dir"] > 0 else (price >= self.oco_sl(p)): p["oco_why"] = "硬停" if self.oco_sl(p) != p["sl"] else "停損"
            # 2026-11-08 使用者「元三強三 變成 元平強平 條件單呢會自己消失嗎」→「改」:不是條件單自己觸發的平倉(元平:手動平倉 / 預掛成交)→
            #   元大的條件單不會自己消失 → 程式刪掉;只平一部分 → 照剩下張數重掛。價格到了停利 / 停損 = 條件單自己在平,不動它
            oco_hit = p.get("oco_live") and _otp and p.get("sl") and ((price >= _otp or price <= self.oco_sl(p)) if p["dir"] > 0 else (price <= _otp or price >= self.oco_sl(p)))
            self.book_close(p, take, price); self.rt_mark(order_no, take)   # 2026-11-21 使用者「全改」(檢查 T7):記下這幾張已算過(之後對帳不再算)
            if take > 0 and p["qty"] > 0 and not p.get("forced_close") and p.get("entry"):
                # 2026-12-05 13:27 使用者「要補發通知」(南亞科 2 張手動回補 1 張,通知欄沒有任何出場通知):手動只平一部分 → 發一則「部分平倉」通知
                #   kind = part:手機跳通知、明細對得到「元平」,但不當成平倉卡(部位還在,當沖 / 監控照舊);內文有「· 元平 ·」= 真實卡,看盤版看不到
                try:
                    d = p["dir"]; pl = (price - p["entry"]) / p["entry"] * 100 * d; ow = p.get("oco_why")
                    hw = f"元大條件單{ow}" if ow else ("元大預掛成交" if p.get("ph_fill") else "元大手動平倉")
                    self.post(f"{'✅ ' if pl >= 0 else '⚠ '}{self.name_of(code)} {code} 部分平倉 {take}張 {'+' if pl >= 0 else '−'}{abs(pl):.1f}%:{hw}",
                              f"{self.hm()} {'做多' if d > 0 else '做空'} {p.get('t0') or self.hm()} 進 {p['entry']:.2f} → 現價 {price:.2f} · {take}張 · 元平 · 剩 {p['qty']}張 · {p.get('judge') or ''}", "part")
                except Exception as e: self.log(f"[交易] 部分平倉通知發送失敗 {e!r}")
                p.pop("ph_fill", None); p["part_lots"] = p.get("part_lots", 0) + take; p["part_cost"] = p.get("part_cost", 0) + price * take
            if ph_done and p["state"] == HOLDING and p["qty"] > 0 and self.ph_late_close(p, "手動預掛成交完還剩張數"): pass   # 2026-12-10 使用者「改」:13:20 後預掛沒了 → 立刻平
            elif ph_done and p["state"] == HOLDING and p["qty"] > 0:
                self.log(f"[交易] {code} 手動預掛成交完,還剩 {p['qty']} 張 → 程式恢復盯停利 {p['tp']} / 停損 {p['sl']}")
                self.alert(f"↩ {self.name_of(code)} {code} 預掛成交完,還剩 {p['qty']} 張", f"程式恢復盯停利 {p['tp']} / 停損 {p['sl']}")
                self.oco_refresh(p, "預掛成交完 → 條件單補回剩下張數")
            if p.get("oco_live") and p["qty"] <= 0 and (str(order_no or "").strip().upper().startswith("YA") or p.get("_oco_fire_log")):
                # 2026-11-17 15:14 使用者「改」(國喬 10:45、啟碁 11:16「刪除條件單執行異常」):平倉的是條件單自己送出的委託(書號 YA… / 看過 smart- 回報)→ 條件單已經用掉,不再去刪
                p["oco_live"] = False; self.log(f"[交易] {code} 條件單 {p.get('oco_no')} 已觸發平倉完,元大那邊已結束,不用刪")
            if p.get("oco_live") and (not oco_hit or p["qty"] <= 0):   # 2026-11-08 00:55 部位歸零一律刪(條件單已觸發的刪了也無害;沒刪會留著開出反向新部位)
                if p["state"] == HOLDING and p["qty"] > 0 and self.positions.get(code) is p: self.oco_refresh(p, "元平一部分")
                else: self.gw.delete_oco(p["oco_no"]); p["oco_live"] = False; self.log(f"[交易] {code} 元平 → 刪除元大條件單 {p['oco_no']}")
            if extra > 0 and (p.get("forced_close") or (order_no and order_no in self.ph_cancel)):
                # 2026-11-07 23:34 強平中(預掛取消前成交 / 程式平倉單也成交)多出來的反向部位 → 程式自己再強平
                self.alert(f"⚠ {self.name_of(code)} {code} 平倉多了 {extra} 張", f"強平時預掛也成交,多出 {extra} 張反向部位,程式已再強平")
                self.amount_today += price * extra * 1000; self.rt_mark(order_no, extra)   # 2026-11-21 使用者「全改」(檢查 T5):多出來的張數也是成交,算進今天成交金額;(檢查 T7)記下已算過
                self.flatten_later(code, 1 if bs == "B" else -1, extra, price, typ or None)
            elif extra > 0 and p["state"] == EXITING and p.get("order") and not p["order"].get("dead"):
                # 2026-11-26 使用者「全改」(稽核 2):程式平倉單還在掛時手動多平 → 原本只推「請自己處理」、多出來的反向部位沒人管(要等對帳,別的手動單掛著時一直不接)。
                #   改:記在部位上,程式這筆結束(finish_pos)當下就照 11/17 規則接成反向元三(停利停損 / 條件單 / ① / 13:20 都照元三);成交金額 / 已算過在接的時候記(不重複)
                self.alert(f"⚠ {code} 手動平倉多了 {extra} 張", f"程式記 {take} 張,手動平了 {lots} 張,多出來的 {extra} 張反向部位,程式這筆平完後馬上接成元三管")
                p.setdefault("_man_extra", []).append((extra, price, order_no, typ, bs))
            o = p.get("order")
            if p["state"] == EXITING and o and not o.get("dead"):
                # 平倉檢查 #1:程式自己的平倉單也還在 → 取消;取消回來後照剩下的張數重送(剩 0 就結束);它若先成交,多出來的會自動反向補回
                self.resize_exit(p, "手動先平了一部分" if p["qty"] > 0 else "手動已經平完")
                return
            if p["qty"] <= 0:
                p["order"] = None; self.finish_pos(p)
                if extra > 0 and not (p.get("forced_close") or (order_no and order_no in self.ph_cancel)) and code not in self.positions:
                    # 2026-11-17 14:52 使用者「多出來二張 程式就照反向監管」:手動平倉 / 預掛比部位多 → 多出來的張數當下就當成手動新進場接成元三
                    #   (停利 / 停損照判三、掛元大條件單、只看 ① ±5%;13:20 後馬上平),不再等每分鐘對帳(原本 1~2 分鐘沒停損、別的手動單掛著時一直不接)
                    self.log(f"[交易] {code} 手動平倉多了 {extra} 張 @ {price} → 多出來的當成反向手動進場,接成元三")
                    self.flat_watch.pop(code, None)   # 剛平完的「多平補回」保護不套在這幾張(是手動多下的,不是條件單同時觸發)
                    self.on_other_fill(code, bs, extra * 1000, price, f"{order_no or ''}+x", typ)
                    q = self.positions.get(code)
                    if q and q["state"] in (HOLDING, EXITING):
                        self.alert(f"↔ {self.name_of(code)} {code} 多出 {extra} 張{'多' if bs == 'B' else '空'}單,已由程式接管", f"手動平倉 {lots} 張、原部位 {take} 張;多出來的照判三管(停利 {q.get('tp')} / 停損 {q.get('sl')})")
            return
        fw = self.flat_watch.get(code) if self.broker_stop else None   # 多平補回只在有掛元大條件單時才需要(獨立檢查 #5)
        if fw and bs == close_side(fw["dir"]) and time.time() < fw["until"] and code not in self.positions:
            lots = qty_shares // 1000
            self.log(f"[交易] !! {code} 已經平倉了又有 {lots} 張平倉成交(條件單同時觸發)→ 馬上反向補回")
            self.rebuy(code, -fw["dir"], lots, price, fw["mkt"], fw["typ"])

    def pending_cancel(self, p):
        """二次檢查 A:要取消的單(手動先平 / 加碼 shrink、進場中按強平 cancel_after)委託書號一知道就馬上取消(回報、下單回應、30 秒複查哪個先到都算)"""
        o = p.get("order")
        if o and o.get("no") and not o.get("dead") and (o.get("shrink") or o.get("cancel_after")) and not o.get("cancel_sent"):
            o["cancel_sent"] = True; self.gw.cancel(o["no"], p["code"], o["side"], o["typ"])
            self.log(f"[交易] {p['code']} 委託書號 {o['no']} 回來了 → 取消({'張數要改' if o.get('shrink') else '進場中按了強平'})")

    def resize_exit(self, p, why):
        """平倉單張數跟部位對不上了(手動先平一部分 / 元三又加碼)→ 取消程式的平倉單;取消回報回來時 after_report 照剩下的張數重送(不算重送次數)"""
        o = p.get("order")
        if not o or o.get("dead"):
            return
        o["shrink"] = True
        if o.get("no") and not o.get("cancel_sent"):
            o["cancel_sent"] = True; self.gw.cancel(o["no"], p["code"], o["side"], o["typ"])
        self.log(f"[交易] {p['code']} {why} → 取消程式的平倉單{' ' + o['no'] if o.get('no') else '(等委託書號回來再取消)'},之後照剩下 {max(p['qty'], 0)} 張處理")

    def flatten_later(self, code, d, lots, price, typ=None, tries=20):
        """2026-11-07 多出來的部位要再強平:這檔程式還有部位在收尾時先等它結束(每 1.5 秒看一次,最多 30 秒),再用 rebuy 漲停 / 跌停平掉"""
        def go(n=tries):
            with self.lock:
                q = self.positions.get(code)
                if q and n > 0:
                    threading.Timer(1.5, go, (n - 1,)).start(); return
                if q:
                    self.alert(f"⚠⚠ {code} 多出的 {lots} 張還沒平", "程式部位一直沒結束,請立刻到投資先生手動平倉"); return
                self.rebuy(code, d, lots, price, None, typ); self.save_state()
        go()

    def recon_card(self, c, d, lots, trades, px):
        """2026-11-13 10:37 使用者「改」(還沒補上的 4):對帳發現元大有、程式沒管到的部位被自動平掉 → 進場欄也發一張平倉卡"""
        try:
            ent = self.fills_avg(self.pos_fills(trades, c, d)[0], px or 0)   # 2026-11-21(檢查 T4):只算這個部位的成交
            self.post(f"⚠ {self.name_of(c)} {c} 出場:對帳平倉",
                      f"{self.hm()} {'做多' if d > 0 else '做空'} {self.hm()} 進 {ent:.2f} → 現價 {float(px or ent):.2f} · {lots}張 · 對帳({'跌停賣出' if d > 0 else '漲停買回'})", "exit")
        except Exception as e: self.log(f"[交易] 對帳平倉發卡失敗 {e!r}")

    def rebuy(self, code, d, lots, price, mkt=None, typ=None):
        """多平了 → 反向的張數馬上用漲停 / 跌停平掉(補回)"""
        p = self.new_pos(code, d, "補回", "多平補回", forced=True); self.prot_clear(code)   # 2026-11-21(檢查 T3):新部位,清掉上一筆的移平存檔
        p.update({"qty": lots, "entry": price, "state": HOLDING, "t0": self.hm()})
        if mkt: p["mkt"] = mkt
        if typ: p["typ"] = typ
        self.exit_pos(p, "多平補回", price, force_limit=True)

    def cost_amt(self, buy, sell, lots):
        """2026-10-28 18:29 使用者「改」(對元大明細 10/28 −3,371):手續費 = 每邊 成交金額 × 0.1425% × 2.5 折 無條件捨去(沒另收證手費),
           證交稅 = 賣出金額 × 0.15% 無條件捨去;折扣用 TRADE_FEE_DISCOUNT(沒設 = 0.25,原 0.3)"""
        r = 0.001425 * float(self.cfg.get("TRADE_FEE_DISCOUNT", "0.25")); tx = 0.0015
        # 2026-11-07 20:41 使用者同意「元大真單的手續費估算跟設定走」:主導機設定頁的 證商費 × 手續折扣 + 證手費、證交稅(cap=get 的 set,開盤前讀);讀不到才用上面的固定值
        try:
            pc = lambda k: float(re.sub(r"[^\d.]", "", str(CLOUD_SET[k]))) / 100
            if all(k in CLOUD_SET for k in ("broker", "disc", "tax")): r = pc("broker") * pc("disc") + (pc("exch") if "exch" in CLOUD_SET else 0); tx = pc("tax")
        except Exception: pass
        return math.floor(buy * lots * 1000 * r + 1e-6) + math.floor(sell * lots * 1000 * r + 1e-6) + math.floor(sell * lots * 1000 * tx + 1e-6)   # +1e-6:浮點誤差

    def book_close(self, p, lots, avg):
        if not lots:
            return
        pnl = (avg - p["entry"]) * lots * 1000 * p["dir"]
        net = pnl - (self.cost_amt(p["entry"], avg, lots) if p["dir"] > 0 else self.cost_amt(avg, p["entry"], lots)); self.pnl += net
        self.amount_today += avg * lots * 1000                  # 2026-10-27 今天成交金額(買 + 賣)
        p["qty"] -= lots; p["closed_lots"] += lots; p["closed_cost"] += avg * lots
        self.journal.append({"code": p["code"], "dir": p["dir"], "entry": p["entry"], "exit": avg, "lots": lots, "net": round(net),
                             "why": p.get("exit_why"), "judge": p.get("judge"), "forced_close": bool(p.get("forced_close"))})
        self.log(f"[交易] 平倉 {p['code']} {lots} 張 @ {avg:.2f} 淨 {net:+,.0f}(今天累計 {self.pnl:+,.0f})")
        if not p.get("forced_close") and p.get("exit_why") != "元大條件單 / 手動" and p.get("judge"):   # 2026-11-03 程式自己平掉的 → 手機照常顯示平倉卡
            self.closed_ok.add(f"{p['code']}|{p['judge']}"); self.save_state()

    def finish_pos(self, p):
        c = p["code"]
        self.flat_watch[c] = {"mkt": p["mkt"], "dir": p["dir"], "typ": p["typ"], "until": time.time() + 120}
        try: self._finish_pos(p)
        finally: self.man_extra_adopt(p)

    def man_extra_adopt(self, p):
        """2026-11-26 使用者「全改」(稽核 2):程式平倉單掛著時手動多平的張數(_man_extra)→ 程式部位結束當下接成反向元三(和 11/17「多出來二張 程式就照反向監管」同一條路)"""
        ex = p.pop("_man_extra", None); c = p["code"]
        if not ex: return
        if c in self.positions:   # 還有別的部位(例如多平補回)→ 等它結束再接
            self.positions[c].setdefault("_man_extra", []).extend(ex); return
        for lots, px, no, typ, bs in ex:
            self.log(f"[交易] {c} 程式部位結束,平倉中手動多平的 {lots} 張 @ {px} → 當成反向手動進場,接成元三")
            self.flat_watch.pop(c, None)   # 是手動多下的,不是條件單同時觸發
            try: self.on_other_fill(c, bs, lots * 1000, px, f"{no or ''}+x", typ)
            except Exception as e: self.log(f"[交易] !! {c} 手動多平接成元三失敗 {e!r}")
            q = self.positions.get(c)
            if q and q.get("judge") == MANUAL and q["state"] in (HOLDING, EXITING):
                self.alert(f"↔ {self.name_of(c)} {c} 多出 {lots} 張{'多' if bs == 'B' else '空'}單,已由程式接管", f"照判三管(停利 {q.get('tp')} / 停損 {q.get('sl')})")
            elif not q:   # 沒接成(例如不接元三的時段)→ 成交金額 / 已算過照原本記
                self.amount_today += px * lots * 1000; self.rt_mark(no, lots)

    def _finish_pos(self, p):
        c = p["code"]
        self.positions.pop(c, None)
        self.prot_clear(c)   # 2026-11-21 使用者「全改」(檢查 T3):部位結束 → 這筆的移平最有利價 / 進場寬度存檔清掉(下一筆同一檔不會接到)
        for no in self.prehang.pop(c, []) if self.hm() < self.force_exit else []:   # 2026-12-17 原寫死 "13:20" → 跟鐵律平倉時間
            # 2026-11-08 00:55 部位已經結束(條件單 / 程式平掉)還掛著的手動預掛 → 取消;取消前成交的照「強平取消的預掛」再強平,不接成元三
            m = self.man_meta.pop(no, {}) or {}
            if no not in self.__dict__.setdefault("_ph_filled", set()):
                self.gw.cancel(no, c, m.get("bs") or ("B" if p["dir"] < 0 else "S"), m.get("typ") or p["typ"]); self.ph_cancel[no] = time.time()
                self.log(f"[交易] {c} 部位結束 → 取消還掛著的手動預掛 {no}")   # 2026-11-06 部位沒了,盤中記的預掛跟著清(13:20 後的由 prehang_pick / expire 管)
        # 2026-12-05 13:33 使用者「平一張寫一張 都平了 也是一張 只是數量不同而已」:前面發過部分平倉通知的張數,最後這則平倉卡不再算進去(只寫這次平的張數 / 價格)
        if p.get("imp"):   # 2026-12-12 17:06 使用者「改」:改進版拖曳下單的出場也記(收盤後和通知比:做的實際輸贏 vs 沒做的模擬)
            self.imp_log({"ev": "exit", "code": c, "dir": p["dir"], "entry": p.get("entry"), "exit": round(p["closed_cost"] / p["closed_lots"], 4) if p.get("closed_lots") else None,
                          "lots": p.get("closed_lots", 0), "why": "強平" if p.get("forced_close") else (p.get("exit_why") or ""), "t0": p.get("t0")})
        _pl0 = p.get("part_lots", 0); _cl0 = _cc0 = None
        if _pl0 and p["closed_lots"] > _pl0: _cl0, _cc0 = p["closed_lots"], p["closed_cost"]; p["closed_lots"] -= _pl0; p["closed_cost"] -= p.get("part_cost", 0)
        try: self._exit_cards(p, c)
        finally:
            if _cl0 is not None: p["closed_lots"], p["closed_cost"] = _cl0, _cc0

    def _exit_cards(self, p, c):
        # 2026-10-28 強三的出場、任何部位的強平 → 寫一則平倉訊息到手機訊息欄(判一 / 二 / 三自己的平倉訊息照舊由手機發)
        if (p.get("forced") or p.get("forced_close") or p.get("over3")) and p.get("judge") in JUDGES_ALL + (FORCED, MANUAL) and p["closed_lots"]:   # 2026-11-13 10:37 超額補進場(強三)程式平倉也發卡   # 2026-11-13 10:27 使用者「頎邦已經強平 進場還沒顯示強平」:判六 / 判七強平原本不寫卡(清單只到判五)→ 改用全部判別式   # 2026-11-02 判四強平也要寫訊息(使用者「強制平倉 訊息欄要顯示」;欣銓 3264 判四強平沒出現)
            ex = p["closed_cost"] / p["closed_lots"]; d = p["dir"]
            pl = (ex - p["entry"]) / p["entry"] * 100 * d if p["entry"] else 0
            why = "強平" if p.get("forced_close") else (p.get("exit_why") or "出")
            body = f"{self.hm()} {'做多' if d > 0 else '做空'} {p.get('t0') or self.hm()} 進 {p['entry']:.2f} → 現價 {ex:.2f} · {p['closed_lots']}張" + (" · 強平" if p.get("forced_close") else "") + f" · {p['judge']}"
            # 2026-11-04 使用者「強平 還是要通知比較好吧」→「直接 富喬 1815 強平 +1.1%」:強平的標題改成「名稱 代碼 強平 ±x.x%」(手機收到會跳通知)
            ttl = f"{self.name_of(c)} {c} 強平 {'+' if pl >= 0 else '−'}{abs(pl):.1f}%" if p.get("forced_close") else f"{self.name_of(c)} {c} 出場 {'+' if pl >= 0 else '−'}{abs(pl):.1f}%:{why}"
            self.post(ttl, body, "exit")

        elif p.get("judge") in JUDGES_ALL + (MANUAL,) and p["closed_lots"] and not p.get("forced_close") and p.get("exit_why") and p.get("exit_why") != "元大條件單 / 手動" and not re.match(r"^(手機平倉通知|接回)", str(p.get("exit_why"))):
            # 2026-11-30 17:36 使用者「改」(中環 11:10 移平、大聯大 13:20 平倉,進場沒有平倉卡):元三(手動進場 / 判別式被手動加碼)由程式平掉(停利 / 停損 / 移平 / 13:20…)也發平倉卡,格式同判別式
            # 2026-11-13 10:37 使用者「改」(還沒補上的 2):程式自己平掉的判別式部位(停利 / 停損 / 13:20 平倉 / 鐵律 / 總平 / 移平 / 超 x%)都發平倉卡;
            #   部位鍵用訊號時間(和電腦引擎同一把)→ 引擎也發的話雲端只留一則
            # 2026-11-13 10:30 使用者「所有判別式 元平,強平,總平,移平 也是要補上去」:中繼自己因鐵律(總平 / 移平 / 超 x%)平掉判別式部位,也寫一張平倉卡
            #   (格式和電腦引擎一樣、帶部位鍵 pos;引擎也發的話雲端同一部位只留一則,不會兩張)
            ex = p["closed_cost"] / p["closed_lots"]; d = p["dir"]; why = p.get("exit_why")
            pl = (ex - p["entry"]) / p["entry"] * 100 * d if p["entry"] else 0
            ttl = f"⚠⚠ {self.name_of(c)} {c} {why} {pl:+.1f}% 立即平倉" if pl < 0 else f"{self.name_of(c)} {c} 出場 {pl:+.1f}%:{why}"
            body = f"{self.hm()} {'做多' if d > 0 else '做空'} {p.get('t0') or self.hm()} 進 {p['entry']:.2f} → 現價 {ex:.2f} · {p['closed_lots']}張 · {p['judge']}"
            try: self.post(ttl, body, "loss" if pl < 0 else "exit", pos=f"{p['judge']}|{c}|{p.get('t_sig') or p.get('t0') or ''}")
            except TypeError: self.post(ttl, body, "loss" if pl < 0 else "exit")

        elif p.get("exit_why") == "元大條件單 / 手動" and p["closed_lots"] and not p.get("forced_close"):
            ex = p["closed_cost"] / p["closed_lots"]; d = p["dir"]
            pl = (ex - p["entry"]) / p["entry"] * 100 * d if p["entry"] else 0
            ow = p.get("oco_why")   # 2026-11-13 條件單自己成交 → 標「條件單停利 / 停損」
            self.post(f"{'✅ ' if pl >= 0 else '⚠ '}{self.name_of(c)} {c} 出場 {'+' if pl >= 0 else '−'}{abs(pl):.1f}%:" + (f"元大條件單{ow}" if ow else "元大預掛成交" if p.get("ph_fill") else "元大手動平倉"),   # 2026-12-05 13:23 直接平倉不再寫預掛成交
                      f"{self.hm()} {'做多' if d > 0 else '做空'} {p.get('t0') or self.hm()} 進 {p['entry']:.2f} → 現價 {ex:.2f} · {p['closed_lots']}張 · " + (f"條件單{ow}" if ow else "元平") + f" · {p.get('judge') or ''}",   # 2026-11-07 10:36 使用者「元大手動平倉是不是應該叫做元平」→「改」   # 標原判別式才會和那張進場卡配成同一筆、算進輸贏;「· 強平 ·」讓手機藏掉之後引擎的虛擬出場
                      "profit" if pl >= 0 else "loss")

        elif p.get("judge") == "補回" and p["closed_lots"]:
            # 2026-11-13 10:49 使用者「改3」:多平自動補回平掉後也發一張平倉卡
            ex = p["closed_cost"] / p["closed_lots"]; d = p["dir"]
            self.post(f"⚠ {self.name_of(c)} {c} 出場:多平補回",
                      f"{self.hm()} {'做多' if d > 0 else '做空'} {p.get('t0') or self.hm()} 進 {p['entry']:.2f} → 現價 {ex:.2f} · {p['closed_lots']}張 · 多平補回", "exit")

    def add_pending(self, c):
        """2026-12-07 🔓→🔒 使用者「只有預掛加碼還沒成交 才需要暫停程式平倉 成交後平倉點位重算 之後 還是照程式走」:
           程式持倉中、元大手動掛了同方向加碼還沒(全部)成交 → 回傳書號清單;成交 / 取消 / 失效後就是空的"""
        p = self.positions.get(c)
        if not p or p.get("state") != HOLDING: return []
        return [n for n, m in (getattr(self, "man_cards", None) or {}).items() if str(m.get("code")) == str(c) and m.get("d") == p.get("dir")
                and not m.get("end") and not m.get("late") and not m.get("iron") and int(m.get("fl", 0) or 0) < int(m.get("lots", 0) or 0)]

    def add_exit_ok(self, why, kill_ph=False):
        """加碼預掛等成交期間還是照平的:±6.5%(超N%)、13:20 強制平倉、虧損全平 / 緊急全平(kill_ph)、手機強平、多平補回、鐵律"""
        w = str(why or "")
        if kill_ph or w.startswith(("強平", "多平補回", "鐵律")) or "強制平倉" in w: return True
        return bool(re.match(r"超過?\s*[\d.]+\s*%", w))

    def oco_ok(self, c):
        """2026-11-08 00:55 使用者:13:20 以後一律處在平倉狀態(接回 / 加碼都不再掛條件單);手動預掛跟條件單不會同時存在(有預掛就不掛)
           2026-11-08 18:30 使用者「取消4張條件單 再改掛6張條件單」:預掛只蓋住一部分 → 沒預掛的張數照掛條件單(同一張不會同時有預掛和條件單)"""
        if self.add_pending(c): return False   # 2026-12-07 加碼預掛還沒成交:先撤元大停利停損條件單(成交後照新均價重掛)
        if (self.positions.get(c) or {}).get("carry"): return False   # 留倉部位不掛條件單(條件單是當沖委託種類),程式自己盯
        return self.broker_stop and self.hm() < self.force_exit and self.oco_lots(c) > 0

    def oco_lots(self, c):
        """條件單該掛幾張 = 部位 − 還沒成交的預掛張數;預掛張數不知道 → 0(整個交給預掛)"""
        p = self.positions.get(c)
        if not p: return 0
        lst = self.prehang.get(c) or []
        if any(not (self.man_meta.get(n) or {}).get("lots") for n in lst): return 0
        return max(0, p["qty"] - self.ph_lots(c)) if lst else p["qty"]

    def oco_refresh(self, p, why=""):
        """2026-11-08 元大停損停利條件單跟著部位走:張數 / 停利停損變了 → 刪掉舊的照現在的重掛;部位沒了(元平平完)→ 只刪。
           元三開倉分批成交還沒併完(發卡前)先不掛,_post_y3 併完再掛;條件單還在等元大回應時,回來後再重掛一次"""
        if not self.broker_stop or not p: return
        c = p["code"]
        if p.get("judge") == MANUAL and not p.get("y3_posted") and p["state"] == HOLDING and p["qty"] > 0 and not p.get("oco_live"): return
        if p.get("oco_no") is None and c in self.oco_q:
            p["oco_redo"] = True; return
        if p.get("oco_del"): return                    # 舊條件單還在等元大確認刪掉 → 確認後(on_strategy_delete_reply)照當時的張數再掛
        if p.get("oco_live"):
            p["oco_live"] = False
            self.log(f"[交易] {c} 刪除元大條件單 {p['oco_no']}({why or '部位變了'})")
            # 2026-11-08 20:50 使用者「改」:等元大確認舊的刪掉才掛新的(避免刪單失敗時新舊兩張同時在、碰到停損一起平 → 多平);等的這段沒條件單,程式自己盯停損停利
            if p["state"] == HOLDING and p["qty"] > 0 and self.positions.get(c) is p and self.oco_ok(c):
                p["oco_del"] = {"no": p["oco_no"], "at": time.time(), "tries": 1, "why": why}; self.del_q.append(p["oco_no"])
                self.log(f"[交易] {c} 等元大確認刪掉 {p['oco_no']} 再掛新的條件單(這段由程式盯停損停利)")
                self.gw.delete_oco(p["oco_no"]); return
            self.gw.delete_oco(p["oco_no"])
        self.save_state()   # 2026-11-10 刪掉的條件單編號從狀態檔拿掉
        if p["state"] == HOLDING and p["qty"] > 0 and self.oco_tp(p) and p.get("sl") and self.positions.get(c) is p and self.oco_ok(c):
            p["oco_no"] = None; self.oco_q.append(c); p.pop("oco_noted", None); p.pop("oco_hit_at", None)
            n = self.oco_lots(c); self.gw.place_oco(c, p["mkt"], p["dir"], n, self.oco_tp(p), self.oco_sl(p))
            self.log(f"[交易] {c} 掛元大停損停利條件單 {n} 張(停利 {p['tp']} / 停損 {self.oco_sl(p)}{'(硬停,原停損 ' + str(p['sl']) + ' 程式盯量)' if self.oco_sl(p) != p['sl'] else ''}){'(預掛 ' + str(p['qty'] - n) + ' 張不掛)' if n < p['qty'] else ''}")

    def on_strategy_delete_reply(self, strategy_no, status, msg=""):
        """2026-11-08 20:50 元大刪除條件單的回應:是程式在等的那張 → 成功就照現在的張數掛新的;失敗(9 / 911 / 無法刪除)最多再刪 3 次"""
        with self.lock:
            no = str(strategy_no or "").strip()
            if no and no in self.del_q: self.del_q.remove(no)
            elif self.del_q:   # 回應沒帶編號 / 編號對不上(元大刪除回應的欄位還沒實盤看過)→ 照送出順序對最早那張
                self.log(f"[交易] 刪除條件單回應編號 {no or '(空)'} 對不上,照順序當成 {self.del_q[0]}"); no = self.del_q.pop(0)
            else: return
            p = next((x for x in self.positions.values() if (x.get("oco_del") or {}).get("no") == no), None)
            if not p: return
            w = p["oco_del"]; bad = status in (9, 911) or any(k in str(msg) for k in ("失敗", "無法", "錯誤"))
            if bad:
                self.log(f"[交易] !! {p['code']} 刪除條件單 {no} 失敗(狀態 {status} {msg})")
                if w["tries"] < 3:
                    w["tries"] += 1; w["at"] = time.time(); self.del_q.append(no); self.gw.delete_oco(no); return
                p.pop("oco_del", None)
                self.alert(f"⚠ {self.name_of(p['code'])} {p['code']} 元大條件單刪不掉", f"舊條件單 {no} 刪除失敗 3 次,先不掛新的(程式自己盯停損停利);請在投資先生確認條件單")
                return
            p.pop("oco_del", None); self.log(f"[交易] {p['code']} 元大確認刪掉條件單 {no} → 掛新的")
            self.oco_refresh(p, w.get("why") or "")

    def on_strategy_reply(self, strategy_no, ok, msg, code=None):
        """元大新增條件單回應(只有 TRADE_BROKER_STOP=1 才會掛)。
           2026-11-08 01:25 稽核:回應有股票代碼就照代碼對(原本只照送出順序,送出當下就失敗的那筆會把排在前面那檔的回應吃掉 → 條件單編號張冠李戴)"""
        with self.lock:
            code = str(code or "").strip() or None
            if code and code in self.oco_q: self.oco_q.remove(code); c = code
            else: c = self.oco_q.pop(0) if self.oco_q else None
            p = self.positions.get(c) if c else None
            if not p or p.get("oco_no") is not None:
                # 2026-11-26 使用者「全改」(稽核 5):條件單掛成功的回應到的時候部位已經平掉(或對不到在等的部位)→ 原本直接不理,元大那張條件單留著(之後可能開出反向新部位)。
                #   改:這個策略編號不是任何部位現在的條件單 → 馬上刪掉
                sn = str(strategy_no or "").strip()
                if ok and sn and not any(str(x.get("oco_no") or "") == sn for x in self.positions.values()):
                    self.gw.delete_oco(sn); self.log(f"[交易] {c or '?'} 條件單 {sn} 掛好時部位已經不在 → 刪除")
                return
            if ok and strategy_no:
                p["oco_no"] = str(strategy_no).strip(); p["oco_live"] = True
                self.log(f"[交易] {c} 元大條件單(OCO)已掛:策略編號 {p['oco_no']}(停利 {p['tp']} / 停損 {p['sl']})")
                self.save_state()   # 2026-11-10 條件單編號存檔(重開接回用)
                if p.pop("oco_redo", False): self.oco_refresh(p, "等回應時部位變了")
                elif p["state"] != HOLDING or p["qty"] <= 0 or self.positions.get(c) is not p or not self.oco_ok(c):   # 掛上去前部位已經在平 / 平完了 / 有預掛 / 過 13:20 → 刪掉
                    self.gw.delete_oco(p["oco_no"]); p["oco_live"] = False; self.log(f"[交易] {c} 條件單掛好時部位已經不在持倉 → 刪除 {p['oco_no']}")
            else:
                p["oco_no"] = ""; p["oco_live"] = False
                self.log(f"[交易] !! {c} 元大條件單掛失敗:{msg} → 改由程式自己盯停利停損")

    def on_order_reply(self, order_no, ok, msg, tag=None):
        """元大下單回應。tag = 這筆回應對應的自訂編號(bridge 照送單順序對好;取消單是空字串);沒給就找最近一張還沒拿到委託書號的單"""
        with self.lock:
            pa = next((x for x in self.positions.values() if tag and x.get("add_tag") == tag), None)   # 2026-12-18 速單加碼單的回應
            if pa:
                if ok:
                    pa["add_no"] = str(order_no).strip()
                    if pa.get("add_done") and pa.get("add_got", 0) < pa.get("add_want", 0):   # 2026-12-19 找漏洞:60 秒到 / 部位已在平倉時書號還沒回 → 拿到書號補送取消
                        self.gw.cancel(pa["add_no"], pa["code"], "B" if pa["dir"] > 0 else "S", pa["typ"]); self.log(f"[交易] {pa['code']} 加碼單書號晚到,已在取消狀態 → 補送取消 {pa['add_no']}")
                elif not pa.get("add_done"):
                    pa["add_done"] = True; self.log(f"[交易] {pa['code']} 速單加碼被拒:{msg}"); self.alert(f"⚠ {self.name_of(pa['code'])} {pa['code']} 速單加碼被元大拒絕", str(msg))
                return
            if tag is not None:
                p = self.find_order("", tag) if tag else None
            else:
                cand = [x for x in self.positions.values() if x.get("order") and not x["order"].get("no") and not x["order"].get("dead")]
                p = max(cand, key=lambda x: x["order"]["at"]) if cand else None
            c = p["code"] if p else None
            o = p.get("order") if p else None
            if not o or o.get("no") or o.get("dead"):
                return
            if ok:
                o["no"] = str(order_no).strip()
                self.pending_cancel(p)
                return
            lots = o["want"] // 1000
            # 2026-10-27 22:05 使用者:元大回的原因跟金額 / 額度有關才退 1 張再掛;其他原因(沒券源、不能放空、沒當沖資格、處置股…)張數再少也沒用 → 直接放棄
            amt = amount_reject(msg)
            if o["purpose"] == "進場" and lots > 1 and p["state"] == ENTERING and amt:
                self.log(f"[交易] {c} 委託被拒:{msg} → 額度 / 金額問題,退 1 張,改掛 {lots - 1} 張")
                self.send(p, "進場", o["side"], lots - 1, o["price"], o["typ"], o.get("flag", " "), o.get("tif", "3"))
                return
            o["dead"] = True; self.log(f"[交易] {c} 委託被拒:{msg}" + ("" if amt or o["purpose"] != "進場" else "(不是額度 / 金額問題,不退張數重掛,這個訊號放棄)"))
            if o["purpose"] == "進場" and not amt and elig_reject(msg) and c not in self.brk_block:
                # 2026-10-31 開盤後真正的資格檢查:元大說這檔今天不能做 → 今天不再自動進場,推手機
                self.brk_block[c] = str(msg)[:80]; self.save_state()
                self.log(f"[交易] {c} 元大以資格原因拒絕進場 → 今天不再自動進場")
                if not p.get("forced"):
                    self.alert(f"⚠ {c} 元大拒絕進場,今天不再自動做這檔", f"{msg} · 名單 / 複檢沒擋到,元大說今天不能做")
            if p.get("forced") and o["purpose"] == "進場":
                self.alert(f"⚠ 強制進場 {c} 被元大拒絕", str(msg))
            if o["purpose"] == "平倉":   # 2026-11-26 使用者「全改」(稽核 1):被拒 → after_report 隔幾秒再送(不放棄);手機提醒由 exit_retry 發(最多 5 分鐘一次)
                o["rej"] = str(msg)[:60] or "被元大拒絕"
            self.after_report(p)

    # ── 每秒呼叫一次 ──
    def step(self, signals=None):
        self.check_kill()
        with self.lock:
            hm = self.hm()
            if not getattr(self, "_carry_done", False) and "09:00" <= hm < self.force_exit: self._carry_done = True; self.load_carry()
            if not getattr(self, "_ign_noted", False) and "08:30" <= hm < self.force_exit:   # 2026-11-11 22:25 使用者「改13」:設定檔的開關不能關掉鐵律保護:不管名單(留倉 / 借券)每天開盤前提醒一次,不會悄悄關掉保護
                self._ign_noted = True; ig = sorted(c for c in self.ignore if c != "YY0070")
                if ig: self.alert(f"ℹ 今天不受程式管的股票:{'、'.join(ig)}", "在 ignore_codes.txt(留倉 / 借券);程式自己接管的部位照鐵律管,其他手動單不接;處理完請把這行刪掉")
                if self.y3_cfg_off: self.log("[交易] 設定檔 TRADE_Y3=0 無效:元大手動單一律由程式接手(鐵律)")
            for p_ in list(self.positions.values()):   # 2026-12-18 加碼單 60 秒沒成交完 → 取消剩下的;2026-12-19 部位已不在持倉中(條件單觸發平倉等)也取消
                if p_.get("add_tag") and not p_.get("add_done") and (time.time() - p_.get("add_at", 0) > 60 or p_.get("state") != HOLDING):
                    self.add_cancel(p_, "加碼 60 秒沒成交完" if p_.get("state") == HOLDING else "部位已在平倉")
            fe = self.force_exit
            if self.cancel_all:                                   # 13:20 由 bridge 先取消全部掛單再平倉;這裡晚 1 分鐘當備援
                h, m = map(int, fe.split(":")); fe = f"{h + (m + 1) // 60:02d}:{(m + 1) % 60:02d}"
            for c_, L_ in list((getattr(self, "late_exits", None) or {}).items()):   # 2026-12-07 晚到的平倉通知:現價不再比出場價有利 → 照平(條件又成立)
                q_ = self.positions.get(c_)
                if not q_ or q_["state"] != HOLDING or hm >= self.force_exit: self.late_exits.pop(c_, None); continue
                x_ = self.last_px.get(c_)
                ok_, m_ = self.live_recheck(q_, L_["title"], L_["x"], L_.get("rk"), L_.get("t"))
                self.rc_note(q_, L_["title"], L_.get("t"), ok_, m_)
                if x_ and ok_:
                    self.late_exits.pop(c_, None); self.log(f"[交易] {c_} 晚到的平倉通知:現在再算成立({m_})→ 平倉")
                    self.exit_pos(q_, "手機平倉通知:" + L_["title"], x_)
            for p in list(self.positions.values()):
              try:   # 2026-11-12 00:24 使用者「還有什麼漏洞」:一筆部位出錯不能讓其他部位(和 13:20 平倉)整個停掉
                  if (p.get("_ns_next") or p.get("_ans_next")) and self.ns_tick(p): continue   # 2027-01-02 無券可空 → 30 秒內再送
                  ip = p.get("_iron_pending")   # 2026-11-11 22:20 使用者「手動依舊受程式管束」:手動單併入 / 接回後檢查鐵律(違反 → 整個部位平掉)
                  if ip and p["state"] == HOLDING:
                      p.pop("_iron_pending", None)
                      fills = [(t_, px_) for t_, px_ in ip["fills"]] if ip.get("fills") else None
                      if self.iron_manual(p, ip["px"], ip["lots"], ip["what"], fills=fills): continue
                  o = p.get("order")   # 2026-11-11 22:20 強制進場指定限價 ROD:過了 12:30 還沒成交完 → 取消剩下的(成交的照常接手);12/12 16:38 改到最後進場 13:10
                  if (p["state"] == ENTERING and p.get("forced") and o and o["purpose"] == "進場" and not o.get("dead") and o.get("no")
                          and (hm >= self.last_entry or (p.get("imp") and time.time() - o.get("at", time.time()) > IMP_FILL_WAIT)) and (not o.get("exp_cut") or (o["exp_cut"] < 4 and time.time() - o.get("exp_at", 0) > 10))):   # 2026-11-11 22:44 使用者「全改」 12:取消 10 秒還沒結束 → 再送(最多 4 次)
                      o["exp_cut"] = (o.get("exp_cut") or 0) + 1; o["exp_at"] = time.time(); self.gw.cancel(o["no"], p["code"], o["side"], o["typ"])
                      if o["exp_cut"] > 1: self.log(f"[交易] {p['code']} 強制進場單 {o['no']} 取消還沒結束 → 再取消一次(第 {o['exp_cut']} 次)"); continue
                      if hm < self.last_entry:   # 改進版 60 秒沒成交完
                          self.log(f"[交易] {p['code']} 改進版進場單 {o['no']} 送出 {IMP_FILL_WAIT} 秒還沒成交完(已成交 {o['filled'] // 1000}/{o['want'] // 1000} 張)→ 取消剩下的不追")
                          self.alert(f"⏰ {self.name_of(p['code'])} {p['code']} 改進版進場 {IMP_FILL_WAIT} 秒沒成交完", f"已成交 {o['filled'] // 1000}/{o['want'] // 1000} 張,剩下的已取消"); continue
                      self.log(f"[交易] {p['code']} 強制進場單 {o['no']} 到了最後進場 {self.last_entry} 還沒成交完 → 取消")   # 2026-12-12 16:38 強制進場不受鐵律 ③ → 改到最後進場時間才取消(原 12:30)
                      self.alert(f"⏰ {self.name_of(p['code'])} {p['code']} 強制進場到了 {self.last_entry}", f"還沒成交的張數已取消(最後進場時間 {self.last_entry})")
                  w = p.get("oco_del")
                  if w and time.time() - w["at"] > 5:   # 2026-11-08 20:50 刪條件單 5 秒沒回應 → 再刪一次(最多 3 次);還是沒回應就不掛新的,程式自己盯
                      if w["tries"] < 3:
                          w["tries"] += 1; w["at"] = time.time()
                          if w["no"] not in self.del_q: self.del_q.append(w["no"])
                          self.gw.delete_oco(w["no"]); self.log(f"[交易] {p['code']} 刪條件單 {w['no']} 沒回應,再刪一次(第 {w['tries']} 次)")
                      else:
                          p.pop("oco_del", None)
                          self.alert(f"⚠ {self.name_of(p['code'])} {p['code']} 元大條件單刪除沒回應", f"舊條件單 {w['no']} 刪了 3 次沒回應,先不掛新的(程式自己盯停損停利);請在投資先生確認條件單")
                  if (p["state"] == HOLDING and p.get("oco_live") and p.get("oco_hit_at") and self.oco_grace > 0
                          and time.time() - p["oco_hit_at"] >= self.oco_grace and hm < fe):
                      # 2026-11-08 01:26 條件單保險:碰到停利 / 停損 N 秒了部位還在 → 條件單沒觸發,程式先刪條件單再自己平(漲停 / 跌停)
                      w = p.pop("oco_hit_why", "停利停損"); p.pop("oco_hit_at", None)
                      self.log(f"[交易] !! {p['code']} 碰到{w} {self.oco_grace:g} 秒元大條件單還沒平 → 程式刪條件單自己平")
                      self.alert(f"⚠ {self.name_of(p['code'])} {p['code']} 元大條件單沒觸發", f"碰到{w} {self.oco_grace:g} 秒還沒平,程式已自己平倉")
                      self.exit_pos(p, f"{w}(條件單沒觸發)", self.last_px.get(p["code"], p["entry"]), force_limit=True)
                  if (p["state"] == HOLDING and p.get("judge") in self.nm_judges and not p.get("sub") and not p.get("fb") and self.nm_min > 0 and p.get("t_sig") and not p.get("nm_done")
                          and p.get("entry") and minutes_of(p["t_sig"]) is not None and minutes_of(hm) is not None
                          and minutes_of(hm) >= minutes_of(p["t_sig"]) + self.nm_min + 1):
                      # 2026-11-23 使用者「所有的停損 都必須照真正的進場價來算」:沒走 = 訊號那根後 nm_min 分鐘(那根收完、下一根開盤)時,
                      #   進場後最有利價(鐵律 ⑥ 記的 mt_px,起點 = 成交均價)離成交均價不到 nm_pct% → 平倉。只判斷一次(最有利只會變大,過了就不會再觸發)
                      p["nm_done"] = True
                      if minutes_of(hm) <= minutes_of(p["t_sig"]) + self.nm_min + 3:   # 重開接回時早就過了很久 → 不補判(最有利價可能沒記到)
                          b_ = p.get("mt_px")
                          if b_ is None: b_ = self.prot_get(p, "mt_px")
                          b_ = float(b_ or p["entry"]); fav = (b_ - p["entry"]) / p["entry"] * 100 * p["dir"]
                          if fav < self.nm_pct - 1e-9:
                              self.log(f"[交易] {p['code']} {p['judge']} 沒走:訊號 {p['t_sig']} 後 {self.nm_min} 分鐘,照成交均價 {p['entry']:.2f} 最有利只 {fav:+.2f}%(< {self.nm_pct:g}%)→ 平倉")
                              self.exit_pos(p, "沒走", self.last_px.get(p["code"], p["entry"])); continue
                  if self.iron_resend(p): continue   # 2026-11-26 使用者「全改」(稽核 4)
                  if p["state"] == HOLDING and p.get("_xwhy") and time.time() - p.get("_xfail", 0) >= (p.get("_xwait") or 5):
                      # 2026-11-26 使用者「全改」(稽核 1):平倉單被拒退回持倉中 → 等滿 2 / 5 / 10 秒照原本的出場原因再送(漲停 / 跌停 ROD)
                      try: self.exit_pos(p, p["_xwhy"], self.last_px.get(p["code"], p["entry"]), force_limit=True)
                      except Exception as e: self.log(f"[交易] !! {p['code']} 平倉重送送不出去 {e!r} → 之後再送")
                      if p["state"] != HOLDING: continue
                  if p["state"] == HOLDING and hm >= fe and time.time() - p.get("_xfail", 0) > (p.get("_xwait") or 5):   # 2026-11-21「改 A」(A6):送不出去的 5 秒後再試(不每秒洗紀錄)
                      self.exit_pos(p, f"{self.force_exit} 強制平倉", self.last_px.get(p["code"], p["entry"]), force_limit=True)
                  o = p.get("order")
                  if (o and not o.get("dead") and o.get("fallback") and o["purpose"] == "進場" and not o.get("fb_cut")
                          and time.time() - o["at"] > self.fill_wait):
                      # 2026-11-08 15:57 使用者「改」:進場補單(漲停買 / 跌停賣 ROD)N 秒沒成交完 → 剩下的取消不追(鎖漲跌停時排隊,晚很久才成交、價格早就離訊號很遠)
                      #   取消回報回來 → after_report 照已成交的張數(IOC + 補單)轉持倉,0 張就放棄;回報沒來由 30 秒複查(verify)照元大處理
                      o["fb_cut"] = True
                      if o.get("no") and not o.get("cancel_sent"): o["cancel_sent"] = True; self.gw.cancel(o["no"], p["code"], o["side"], o["typ"])
                      else: o["cancel_after"] = True
                      self.log(f"[交易] {p['code']} 進場補單 {self.fill_wait:.0f} 秒沒成交完(已成交 {o['filled'] // 1000}/{o['want'] // 1000} 張),取消剩下的不追")
                  if o and not o.get("dead") and o.get("tif") != "0" and time.time() - o["at"] > self.fill_wait:
                      if o.get("no"):
                          self.log(f"[交易] {p['code']} {o['purpose']} 委託 {self.fill_wait:.0f} 秒沒成交完,取消剩餘"); self.gw.cancel(o["no"], p["code"], o["side"], o["typ"])
                      if o["purpose"] == "進場":
                          o["timeout"] = True                            # 2026-10-29 稽核 #5:是程式自己等到逾時(不是元大回報結束)→ after_report 改「等確認」
                      o["dead"] = True; self.after_report(p)
                  if p.get("wait_confirm") and p["state"] == ENTERING and time.time() - p["wait_confirm"] > self.confirm_wait:
                      oo = p.get("order")
                      if not (oo and oo.get("filled")):
                          if not self.man_only(p, "進場單等確認逾時沒成交"):
                              self.log(f"[交易] {p['code']} 進場單等確認 {self.confirm_wait:.0f} 秒還是沒有成交回報 → 確定沒成交,放棄(對帳 / 13:22 複查仍以元大為準)")
                              p["order"] = None; self.positions.pop(p["code"], None); self.mark_skip(p)
              except Exception as e_:
                self.log(f"[交易] !! {p.get('code')} 每秒檢查出錯 {e_!r},跳過這筆、其他部位照常")
                if time.time() - getattr(self, "_step_err_at", 0) > 300: self._step_err_at = time.time(); self.alert(f"⚠ 電腦檢查部位出錯 {p.get('code')}", f"{e_!r}"[:120] + ";其他部位照常,這檔請在投資先生確認")
            if signals is not None and not self.primed:               # 2026-10-29 稽核 #1:啟動時沒讀到通知 → 第一次讀成功的這批先當「啟動時已有」,不拿來進場
                self.prime(signals); signals = None
            for it in (signals or []):
                self.on_signal(it)
            self.over_check()
            self.ov_go()
            self.late_check()
            try: self.data_watch()   # 2026-11-26 缺資料改擋:持倉保護缺資料 > 2 分鐘 → 高優先手機通知(只通知不平倉);手動預掛等不到昨收 → 取消
            except Exception as e_: self.log(f"[交易] !! 缺資料檢查出錯 {e_!r}")

    def data_watch(self, force=False):
        """2026-11-26 缺資料改擋(使用者:持倉的保護缺資料 → 高優先手機通知,「只通知不平倉」):
           每 30 秒看一次(09:00~13:25)持倉中(含進場中已成交 ≥ 1 張)的部位:
             ① 沒有昨收 → ② 離昨收 ±6.5%(元三 / 強三 ±8.5%、判七 / 四 / 五 ±8%)強平沒作用(手動 / 強制進場的 ① 也還沒檢查)
             ② 超過 TRADE_MISS_ALERT_S(120)秒沒有任何即時價(元大逐筆 / 中繼證交所備援都沒有)→ 停利 / 停損 / ② / ⑥ 移平 / ④ 總平都沒作用
             ③ 大盤寬度沒有 / 超過 3 分鐘沒更新 → ④ 總平沒作用(全部持倉)
           同一檔同一種資料缺超過 120 秒才推(kind = TRADE_MISS_KIND,預設 lv4),之後最多 5 分鐘一次;不自動平倉,其他不需要這份資料的保護照常。資料回來 → 記錄 + 一般提醒一次"""
        try: n_ = self.now(); ts = n_.timestamp(); t900 = n_.replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
        except Exception: return
        self.ph_ref_timeout(ts)
        if not force and ts - self._dw_at < 30: return
        self._dw_at = ts; hm = self.hm(); cur = set()
        if "09:00" <= hm < "13:25":
            held = []
            for p in list(self.positions.values()):
                o = p.get("order") or {}
                if p.get("state") == HOLDING or (p.get("state") == ENTERING and (o.get("filled", 0) + (p.get("pre_filled") or 0)) >= 1000 and not o.get("dead")):
                    if p["code"] not in self.ignore: held.append(p)
            for p in held:
                code = p["code"]; man = p.get("judge") in (MANUAL, FORCED) and self.man_move > 0
                mm = self.man_move if man else self.j7_move if p.get("judge") in ("判七", "判四", "判五") and self.j7_move > 0 else self.max_move
                if mm > 0 and (man or not p.get("no_max_move")) and not ((self.ref_of(code) or 0) > 0 or (p.get("ref") or 0) > 0):
                    self.ref_ask(code); cur.add((code, "昨收"))
                    self._miss_note(code, "昨收", f"② 離昨收 ±{mm:g}% 強平" + ("、手動 / 強制進場 ① 範圍檢查" if p.get("_iron_retry") else ""), ts, t900)
                age = self.px_age(code)
                if age is not None and age >= self.miss_s and ts - (getattr(self, "_quiet", {}).get(code) or 0) < 90:   # 2026-11-30 證交所確認這段沒成交(冷門股)→ 不推缺價、恢復也不推
                    if getattr(self, "_quiet_noted", {}).get(code) != hm[:4]:
                        self.__dict__.setdefault("_quiet_noted", {})[code] = hm[:4]; self.log(f"[交易] {code} 元大 {age:.0f} 秒沒逐筆,證交所確認這段沒有成交(不是斷線)→ 不推缺價通知")
                    age = -1   # 不推
                if age is None or age >= self.miss_s:
                    cur.add((code, "即時價"))
                    self._miss_note(code, "即時價", "停利 / 停損 / ② / ⑥ 移平 / ④ 總平(都要現價)", ts, t900, since=(ts - age) if age is not None else None,
                                    extra=f"最後一筆 {age:.0f} 秒前" if age is not None else "今天還沒收到任何即時價")
            # 2026-11-26 使用者「都修正」(情境回放 3):空單 ⑨ 反轉平 / ⑧ 急彈贏單、多單 ⑧ 急殺贏單是引擎用台指期 / 加權算的 → 這兩份斷了 > 2 分鐘也要通知(只通知不平倉)
            if held:
                _sh = [p["code"] for p in held if p.get("dir", 0) < 0]; _lg = [p["code"] for p in held if p.get("dir", 0) > 0]
                _pr = "、".join(([ "空單 ⑨ 反轉平 / ⑧ 急彈贏單"] if _sh else []) + (["多單 ⑧ 急殺贏單"] if _lg else []))
                for datum, kind in (("台指期", "txf"), ("加權", "ix")):
                    if kind == "ix" and hm < "09:03": continue   # 加權 09:00 才有第一根
                    last, since = self.tx_last(kind)
                    if since is None or ts - since >= self.miss_s:
                        cur.add(("全部", datum))
                        self._miss_note("全部", datum, _pr, ts, t900, since=since, codes=_sh + _lg,
                                        extra=f"{datum}只到 {last}" if last else f"今天沒有{datum}資料")
            if held and self.brx_l > 0 and hm >= "09:03":
                b = self.br_now()
                if b is None or self.br_stale():
                    cur.add(("全部", "寬度"))
                    self._miss_note("全部", "寬度", "④ 總平", ts, t900, codes=[p["code"] for p in held],
                                    extra="今天沒有寬度資料" if b is None else f"已 {self._br_lag} 分鐘沒更新")
        for k in [k for k in self._dmiss if k not in cur]:
            m = self._dmiss.pop(k)
            if m.get("last"):
                self.log(f"[交易] {k[0]} {k[1]} 恢復 → {m.get('prot')} 恢復作用")
                try: self.alert(f"✅ {'' if k[0] == '全部' else self.name_of(k[0]) + ' '}{k[0]} {k[1]}恢復", f"{m.get('prot')} 恢復作用")
                except Exception: pass

    def _miss_note(self, code, datum, prot, ts, t900, since=None, extra="", codes=None):
        """2026-11-26 缺資料改擋:記這檔這種資料從什麼時候開始缺;缺超過 miss_s 秒 → 高優先手機通知(同一檔同一種資料最多 miss_rep 秒一次),不平倉"""
        m = self._dmiss.get((code, datum))
        if m is None: m = self._dmiss[(code, datum)] = {"since": max(since if since is not None else ts, t900), "last": 0.0, "prot": prot}
        elif since is not None: m["since"] = max(min(m["since"], since), t900)
        m["prot"] = prot; dur = ts - m["since"]
        if dur < self.miss_s or ts - m["last"] < self.miss_rep: return
        m["last"] = ts; mins = int(dur // 60)
        who = "持倉 " + "、".join(f"{self.name_of(c)} {c}" for c in (codes or [])) if code == "全部" else f"{self.name_of(code)} {code}"
        self.log(f"[交易] !!!! {who} 缺{datum} {mins} 分鐘({extra or '查不到'})→ {prot} 沒作用;只通知不平倉")
        try: self.alert(f"🚨 {who} 缺{datum} {mins} 分鐘:{prot} 沒作用",
                        f"{extra + ';' if extra else ''}{datum}拿不到,{prot} 現在不會觸發;程式不會自動平倉,請自己盯盤 / 到投資先生處理(其他保護照常)", self.miss_kind)
        except Exception as e: self.log(f"[交易] 缺資料通知送不出去 {e!r}")

    def ph_ref_timeout(self, ts):
        """2026-11-26 缺資料改擋:手動新進場預掛還沒有昨收(① 沒辦法檢查)→ 中繼背景查;等 TRADE_PH_REF_WAIT_S(30)秒還是沒有 → 取消這張預掛(新進場缺資料不做)"""
        for no, x in list((self.__dict__.get("_ph_ref") or {}).items()):
            if (self.ref_of(x["code"]) or 0) > 0: self.ph_ref_check(x["code"]); continue
            if ts - x.get("at", ts) < self.ph_ref_wait: continue
            self._ph_ref.pop(no, None); mc = self.man_cards.get(no)
            if not mc or mc.get("end") or mc.get("iron") or mc.get("fl", 0) >= mc.get("lots", 0): continue
            code = x["code"]; mc["iron"] = "缺資料:昨收"
            self.log(f"[交易] !! {code} 手動預掛 {no} 等 {self.ph_ref_wait:g} 秒還是沒有昨收(① 沒辦法檢查)→ 缺資料:昨收,取消")
            try: self.gw.cancel(no, code, x["bs"], x["typ"])
            except Exception as e: self.log(f"[交易] 取消缺昨收預掛失敗 {e!r}")
            try: self.alert(f"⛔ {self.name_of(code)} {code} 手動預掛缺昨收,已取消", f"{x['lots']} 張 @ {x['px'] or '市價'}:缺資料:昨收(鐵律 ① 沒辦法檢查;已成交的部分照常由程式管)", self.miss_kind)
            except Exception: pass

    def over_ok(self, code, w):
        """超額訊號現在能不能補進(回 (能?, 現價, 取消原因))"""
        if code in self.positions: return False, None, "已經有部位"
        if self.hm() >= self.last_entry: return False, None, f"已過最後進場時間 {self.last_entry}"
        if w.get("until_hm") and self.hm() >= w["until_hm"]: return False, None, f"超過原訊號發布後 {self.over_min:g} 分鐘({w['until_hm']} 失效)"   # 2026-11-11 22:22 使用者「超額 補進 照程式最初發布時間為準的10分鐘內 10分鐘後自動取消 假設12.29發布 12.39即失效」
        last = self.last_px.get(code)
        if not last or self.cap <= 0: return False, last, ""
        if not ((w["sl"] < last < w["tp"]) if w["kind"] == "long" else (w["tp"] < last < w["sl"])):
            return False, last, f"現價 {last} 已不在停利 {w['tp']} / 停損 {w['sl']} 之間"
        return last * 1000 <= self.cap_lim(), last, ""

    def over_check(self):
        """超額訊號(見 over_redo):每一輪 step 看一次;條件到了標 ready、發提醒到手機,等手機按「確認補進場」"""
        for code, w in list(self.over_wait.items()):
            ok, last, why = self.over_ok(code, w)
            if why:
                self.over_wait.pop(code, None); self.log(f"[交易] {code} 超額等補進場取消:{why}"); continue
            if ok and not w.get("ready"):
                w["ready"] = time.time(); self.log(f"[交易] {code} 現價 {last} 一張 ≤ 多空上限,等手機確認補進場(原訊號 {w['px']})")
                self.alert(f"↩ {self.name_of(code)} {code} 可以補進場", f"原訊號 {'做多' if w['kind'] == 'long' else '做空'} {w['px']} 超額沒進,現價 {last} 回到多空上限內,打開 App 按確認")
            elif not ok and w.get("ready"):
                w["ready"] = None                                  # 又超過上限:收回確認

    def late_check(self):
        """太晚了沒進的訊號(見 late_redo_min):現價回到訊號價附近就自動補進場"""
        for code, w in list(self.late_wait.items()):
            last = self.last_px.get(code)
            why = ""
            if code in self.positions: why = "已經有部位"
            elif time.time() > w["until"] or (w.get("until_hm") and self.hm() >= w["until_hm"]): why = f"超過原訊號發布後 10 分鐘({w.get('until_hm', '')} 失效),價格沒回來"
            elif self.hm() >= self.last_entry: why = f"已過最後進場時間 {self.last_entry}"
            elif last and not ((w["sl"] < last < w["tp"]) if w["kind"] == "long" else (w["tp"] < last < w["sl"])):
                why = f"現價 {last} 已碰到停利 {w['tp']} / 停損 {w['sl']}"
            if why:
                self.late_wait.pop(code, None); self.log(f"[交易] {code} 太晚了等補進場取消:{why}"); continue
            if not last or abs(last - w["px"]) / w["px"] * 100 > self.max_dev: continue
            self.late_wait.pop(code, None)
            it = w["it"]; it2 = dict(it); it2["_late"] = True
            it2["_k"] = (it.get("_k") or (it.get("t", "") + it.get("title", ""))) + "|晚補"
            self.log(f"[交易] {code} 價格回到訊號價:現價 {last}(訊號 {w['px']},±{self.max_dev:g}% 內)→ 自動補進場")
            self.on_signal(it2)
            if code in self.positions: self.alert(f"↩ {self.name_of(code)} {code} 補進場", f"原訊號 {'做多' if w['kind'] == 'long' else '做空'} {w['px']} 太晚沒進,現價 {last} 回來了,已自動進場")

    def over_list(self):
        with self.lock:
            out = []
            for code, w in self.over_wait.items():
                if not w.get("ready"): continue
                last = self.last_px.get(code) or 0
                out.append({"code": code, "name": self.name_of(code), "dir": 1 if w["kind"] == "long" else -1, "px": w["px"], "tp": w["tp"], "sl": w["sl"], "judge": w["judge"],
                            "last": last, "lots": self.lots_for(last) if last and self.cap > 0 else 1, "until": w.get("until_hm", "")})
            return out

    def over_confirm(self, code, cmd_id=None):
        """手機按「確認補進場」"""
        with self.lock:
            if cmd_id and cmd_id in self.cmd_seen: return self.cmd_seen[cmd_id]
            w = self.over_wait.get(code)
            if not w: r = (False, "這檔已經不能補進場(判別式平倉了 / 過了停利停損 / 時間過了)")
            elif not self.enabled: r = (False, "電腦的自動交易沒有開")
            else:
                ok, last, why = self.over_ok(code, w)
                if not ok: r = (False, why or f"現價 {last} 一張又超過多空上限了")
                else:
                    self.over_wait.pop(code, None)
                    it = w["it"]; it2 = dict(it); it2["body"] = re.sub(r"·\s*超額\s*·", "·", it.get("body", "")); it2["_over"] = True
                    it2["_k"] = (it.get("_k") or (it.get("t", "") + it.get("title", ""))) + "|補"; it2["t"] = self.now().strftime("%H:%M")
                    self.log(f"[交易] {code} 手機確認補進場:現價 {last}(原訊號 {w['px']},超額沒進)")
                    self.on_signal(it2)
                    r = (True, "已送出補進場") if code in self.positions else (False, "沒有進場(可能額度 / 檔數上限 / 緊急停止,看電腦紀錄)")
            if cmd_id: self.cmd_seen[cmd_id] = r
            return r

    def over_drop(self, code):
        with self.lock:
            w = self.over_wait.pop(code, None)
            if w: self.log(f"[交易] {code} 手機按「不要」:不補進場")
            return (True, "不補進場")

    def need_verify(self):
        """有漲停 / 跌停單(ROD)送出超過 30 秒還沒成交完 → bridge 要查元大(查詢有次數限制,同一張單 30 秒最多查一次)"""
        with self.lock:
            now = time.time()
            for p in self.positions.values():
                o = p.get("order")
                if o and not o.get("dead") and o.get("tif") == "0" and now - o["at"] > self.verify_wait and now - o.get("vat", 0) > self.verify_wait:
                    return True
            return False

    def verify(self, working, trades, tags=None):
        """2026-10-28 使用者:30 秒沒成交 → 查元大:單子還掛著(未成交 / 部分成交)→ 再等;元大沒有這張單(沒送到 / 被拒)→ 再掛一次。
        working = 還掛著的委託 [{no, tag, code, bs, lots}];trades = 今天的成交 [{code, bs, lots, price, order_no}]。
        只看「這張單自己」的成交(委託書號對得上的),不拿整檔淨部位算 —— 同一檔的手動交易不會被算進來(獨立檢查 #1 #2)"""
        with self.lock:
            now = time.time()
            for c, p in list(self.positions.items()):
                o = p.get("order")
                if not o or o.get("dead") or o.get("tif") != "0" or now - o["at"] <= self.verify_wait or now - o.get("vat", 0) <= self.verify_wait:
                    continue
                o["vat"] = now
                ws = [w for w in working if (o["no"] and w.get("no") == o["no"]) or (w.get("tag") and w.get("tag") == o["tag"])]
                alive = bool(ws)
                if ws and not o["no"] and ws[0].get("no"):
                    o["no"] = str(ws[0]["no"]).strip(); self.log(f"[交易] {c} 下單回應沒回來,從元大委託清單拿到委託書號 {o['no']}")
                    self.pending_cancel(p)
                if alive:
                    self.log(f"[交易] {c} {o['purpose']}單送出 {now - o['at']:.0f} 秒:元大顯示還掛著沒成交完(鎖漲跌停 / 暫緩撮合?),繼續等")
                    continue
                # 這張單在元大的成交:委託書號對得上的,或(委託書號沒回來時)用自訂編號對(平倉檢查 #2)
                tags = tags or {}
                mine = [t for t in trades if (o["no"] and str(t.get("order_no", "")).strip() == o["no"]) or (o.get("tag") and tags.get(str(t.get("order_no", "")).strip()) == o["tag"])]
                f_lots = sum(t["lots"] for t in mine) if mine else o["filled"] // 1000
                f_cost = sum(t["price"] * t["lots"] for t in mine) * 1000 if mine else o["cost"]
                if not mine and not o["no"] and o["purpose"] == "平倉" and not tags:
                    # 委託書號、自訂編號都對不到(斷線掉了回應)→ 不盲目重送:看元大這檔的淨部位還剩多少
                    net = sum(t["lots"] * (1 if t["bs"] == "B" else -1) for t in self.with_carry(trades) if t["code"] == c)   # 2026-11-22 使用者選 B(留倉對帳):加上留倉期初張數
                    have = abs(net) if net and (net > 0) == (p["dir"] > 0) else 0
                    gone = max(0, min(o["want"] // 1000, p["qty"] - have))
                    if gone * 1000 > o["filled"]:
                        cs = [t for t in trades if t["code"] == c and t["bs"] == o["side"]][-gone:] if gone else []
                        f_lots = gone; f_cost = (sum(t["price"] * t["lots"] for t in cs) / max(1, sum(t["lots"] for t in cs))) * gone * 1000 if cs else self.last_px.get(c, p["entry"]) * gone * 1000
                        self.log(f"[交易] {c} 平倉單對不到委託書號,元大這檔淨部位剩 {have} 張 → 當作已平 {gone} 張")
                if f_lots * 1000 > o["filled"]:
                    self.log(f"[交易] {c} 元大顯示這張{o['purpose']}單已成交 {f_lots} 張(回報只收到 {o['filled'] // 1000} 張)→ 照元大")
                    o["filled"], o["cost"] = f_lots * 1000, f_cost
                o["dead"] = True                                    # 元大沒有在掛了:這張單結束,照成交多少處理
                if o["purpose"] == "平倉":
                    want = o["want"] // 1000
                    if f_lots < want:
                        # 2026-11-26 使用者「全改」(稽核 1):失敗次數只在 after_report 算一次(原本這裡也加 → 一次失敗算兩次),這裡不再加
                        self.log(f"[交易] !! {c} 平倉單元大那邊沒在掛了,只成交 {f_lots}/{want} 張(沒送到 / 被拒)→ 剩下的重送(第 {p.get('resend', 0) + 1} 次)")
                        self.alert(f"⚠ {c} 平倉單重送", f"30 秒沒成交完、元大查不到這張單 → 重送 {want - f_lots} 張{'漲停買回' if p['dir'] < 0 else '跌停賣出'}")
                    self.after_report(p)                            # 記成交的部分;還有剩 → after_report 會再送(有次數上限)
                else:                                               # 強制進場(漲停 / 跌停 ROD)
                    if f_lots == 0:
                        self.log(f"[交易] !! {c} 強制進場單元大那邊沒有、也沒成交 → 不重送(避免重複進場),請確認")
                        self.alert(f"⚠ 強制進場 {c} 沒有送到元大", "元大查不到這張單、也沒有成交;沒有自動重送,要進場請再長按一次")
                        p["order"] = None; self.positions.pop(c, None)
                    else:
                        self.log(f"[交易] {c} 強制進場:元大顯示成交 {f_lots} 張 → 照元大接上")
                        self.after_report(p)

    def imp_hit(self, p, code, price):
        """2026-12-13 18:48 使用者「改」(找漏洞 5):改進版出場狀態(最好價、啟動、Kb 有沒有轉、kb_from)跟著總停損 / 移動停損利一起存檔;
           中繼重開接回同一筆(代碼 + 均價 + 方向一樣)就接回,不從頭算"""
        if "imp_st" not in p:
            st0 = self.prot_get(p, "imp_st"); p["imp_st"] = dict(st0) if isinstance(st0, dict) else {}
        if p.get("dir", 1) < 0 or p.get("impn"): return None   # 2026-12-16 新進場多也只看停損 3% / 停利 4% / 13:20   # 2026-12-15 00:52 使用者「改這個」:改進版做空只看停損 3% / 停利 4% / 13:20,不用改進版出場
        b = dict(p["imp_st"]); r = self._imp_hit0(p, code, price)
        if p.get("imp_st") != b: self.prot_save(p)
        return r

    def _imp_hit0(self, p, code, price):
        """2026-12-12 15:44 使用者「2 要換」:改進版出場(硬停損 2% 由 sl 管)。回傳出場原因或 None
        ① 走 4% 後最好價回 1%(盤中)② 每分鐘收完:Kb(28)5 分鐘斜率 —— 進場時已往有利方向 → 轉不利就出;進場時不利 → 10 分鐘內要轉,沒轉就出、轉了再轉回不利也出(18:38:進場時 Kb 還算不出來 → 10 分鐘從算得出來那分鐘起算)
        ③ 30 分鐘內沒啟動(浮贏 +0.5%,扣成本)就出 ④ 啟動後收盤離 Ka(10)超過 max(0.4%, 3 檔)就出。分 K 收盤 = self._mc(每分鐘最後一個價)"""
        d = p["dir"]; e = float(p.get("entry") or 0)
        if not (e > 0 and price > 0): return None
        def nv(why, hm=None):   # 2026-12-14 13:10 使用者「好 解鎖 改」:改進版除了 13:20 總平、鐵律 ② 以外,出場遇台指期無量(停損加量能同一把尺 slvol)一律先暫緩;2% 硬停由停損加量能延到硬停 4%(v1zk_live.imp_sim 同步)
            sv = self.slvol(); hm = hm or self.hm()
            if not sv or self.sl_vol_ok(hm, sv[0], sv[1]): return False
            if st.get("nov") != why: st["nov"] = why; self.log(f"[交易] {code} 改進版{why}:台指期近 {sv[1]} 分量不到前 10 天平均 {sv[0]:g} 倍 → 無量先不出")
            return True
        st = p.setdefault("imp_st", {}); best = st.get("best", e); best = max(best, price) if d > 0 else min(best, price); st["best"] = best
        if (best / e - 1) * 100 * d >= IMP_PT:
            stp = px_tick(best * (1 - IMP_PP / 100 * d), best)
            if ((price <= stp) if d > 0 else (price >= stp)) and not nv(f"走{IMP_PT:g}%回{IMP_PP:g}%"): return f"改進版:走{IMP_PT:g}%回{IMP_PP:g}%"
        if not st.get("act") and ((d > 0 and best * (1 - IMP_ACT / 100) >= e * 1.00221) or (d < 0 and best * (1 + IMP_ACT / 100) <= e * (1 - 0.00221))): st["act"] = True
        _fk = (self.now().strftime("%Y-%m-%d"), code); _fs = self.__dict__.setdefault("_mcfill", set())
        if len(self._mc.get(code) or {}) < 40 and _fk not in _fs: _fs.add(_fk); self.mc_fill(code)   # 2026-12-15 01:53 使用者「全修正」(停損漏洞 3):盤中重開 → 從中繼存的 1 分 K 補回前面的分 K 收盤(Kb 要 33 根)
        mc = self._mc.get(code) or {}; now = self.hm(); ks = sorted(k for k in mc if k < now)
        if not ks or st.get("last") == ks[-1]: return None
        st["last"] = ks[-1]; t0 = str(p.get("imp_t0") or p.get("t0") or "")   # 2026-12-19 imp_t0 = 訊號那根(重開接回也從存檔拿)
        if not t0:   # 2026-12-19 找漏洞:接回的部位沒有進場時間(舊存檔)→ 從現在起算,不要整個改進版出場都不判
            t0 = p["imp_t0"] = ks[-1]; self.log(f"[交易] {code} 改進版出場:沒有進場時間(接回)→ 30 分 / 10 分 Kb 從 {t0} 起算")
        if not t0 or ks[-1] < t0[:5]: return None
        cl = [mc[k] for k in ks]; c = cl[-1]; mins = (int(ks[-1][:2]) * 60 + int(ks[-1][3:5])) - (int(t0[:2]) * 60 + int(t0[3:5]))
        if len(cl) >= 33:
            kb = lambda j: sum(cl[len(cl) - j - 28:len(cl) - j]) / 28
            fav = d * (kb(0) - kb(5))
            if "kbok" not in st:
                st["kbok"] = fav > 0; st["turned"] = fav > 0
                st["kb_from"] = ks[-1] if st.get("nokb") else t0[:5]   # 2026-12-12 18:38 使用者「好 改」:進場時 Kb 還算不出來(今天不到 33 根)→ 10 分鐘從 Kb 算得出來那分鐘起算
            if fav > 0: st["turned"] = True
            _ka, _kb = sum(cl[-10:]) / 10, sum(cl[-28:]) / 28
            if st["turned"] and fav < 0 and ((_ka < _kb) if d > 0 else (_ka > _kb)) and not nv("Kb轉向", ks[-1]): return "改進版:Kb轉向"   # 2026-12-19 11:33 使用者「改」(Kb轉向 必要性測試 D):Kb 轉向還要 Ka 已在 Kb 不利側(做多 Ka < Kb)才出;22 天 16 天 +5,653、前 6 天 +1,997、0 天變差
            kf = str(st.get("kb_from") or t0[:5]); mkb = (int(ks[-1][:2]) * 60 + int(ks[-1][3:5])) - (int(kf[:2]) * 60 + int(kf[3:5]))
            if not st["turned"] and mkb >= IMP_KBN and not nv(f"{IMP_KBN}分Kb沒轉", ks[-1]): return f"改進版:{IMP_KBN}分Kb沒轉"
        elif not st.get("nokb"):
            st["nokb"] = True; self.log(f"[交易] {code} 改進版出場:分K 只有 {len(cl)} 根(Kb 要 33 根),Kb 規則先不判,其他出場照常")
        if not st.get("act") and mins >= 30 and not nv("30分未啟動", ks[-1]): return "改進版:30分未啟動"
        if st.get("act") and len(cl) >= 10:
            ka = sum(cl[-10:]) / 10; g = max(0.004, 3 * tick_size(ka) / ka)
            kbv = sum(cl[-28:]) / 28 if len(cl) >= 28 else None   # 2026-12-13 09:52 使用者「都改」(00:12「再加一個ka必須穿kb」):收盤離 Ka 還要 Ka 已穿過 Kb(做多 Ka < Kb、做空 Ka > Kb)才出場
            if kbv is not None and ((c < ka * (1 - g) and ka < kbv) if d > 0 else (c > ka * (1 + g) and ka > kbv)) and not nv("收盤離Ka且Ka穿Kb", ks[-1]): return "改進版:收盤離Ka且Ka穿Kb"
        return None

    # ── 手機的強制指令 ──
    def set_forced_tpsl(self, p, avg):
        if Trader.Y3_IMPX and p.get("judge") in (MANUAL, FORCED) and not p.get("imp") and not p.get("carry"):   # 2026-12-15 15:59 使用者「手動進場 強制進場 都改讓 改進版接管」:元三 / 強三停損停利改照改進版(做多:停損 2% + 改進版出場;做空:停損 3% / 停利 4% / 抱到 13:20);鐵律 ±8.5% / ④ / ⑥ 照舊。手動空單 64 筆回測:判三 3% / 4.5% +58,304 → +84,565
            p["impx"] = True; p["tp_pct"], p["sl_pct"] = IMP_SHORT_TP, IMP_SHORT_SL   # 2026-12-17 20:33 使用者「手動 多空 都比照 新多」:元三 / 強三 做多也改停損 3% / 停利 4% / 13:24(不套 Kb 轉向等原多出場、不套無量暫緩)
            if p["dir"] > 0: p["impn"] = True
        d = p["dir"]; tpp, slp = p.get("tp_pct"), p.get("sl_pct")
        p["tp"] = px_tick(avg * (1 + float(tpp) / 100 * d), avg) if tpp else 0.0   # 2026-11-22 取到升降單位(做多停利往上、停損往下;做空相反)
        p["sl"] = px_tick(avg * (1 - float(slp) / 100 * d), avg) if slp else 0.0
        if p["sl"]: p["sl"] = self.cap_sl(p["code"], d, p.get("judge"), p["sl"])   # 2026-11-11 15:36 元三 / 強三停損也收到 ±6.5% 線
        if p["tp"] and (p.get("imp") or p.get("impx")):   # 2026-12-19 12:13 使用者「做空跌停 做多漲停 只要讓1檔就好」:停利最遠到 漲停 − 1 檔 / 跌停 + 1 檔(程式盯的、元大條件單都一樣)
            _r = self.ref_of(p["code"]) or p.get("ref") or 0
            if d > 0 and (_lu := limit_up(_r)): p["tp"] = min(p["tp"], round(_lu - tick_size(_lu - 1e-9), 2))
            if d < 0 and (_ld := limit_down(_r)): p["tp"] = max(p["tp"], round(_ld + tick_size(_ld), 2))
        if p["sl"] and (p.get("imp") or p.get("impx")):   # 2026-12-15 00:52 改進版停損(程式盯的)也不超過「跌停 + 3 檔 / 漲停 − 3 檔」(同條件單);2026-12-19 改成最終停損 ±9% 線(比較近的那條)
            g = final_guard(self.ref_of(p["code"]) or p.get("ref") or 0, d)
            if g: p["sl"] = max(p["sl"], g) if d > 0 else min(p["sl"], g)
        if IMP_TS_S and p.get("ts_on") and d < 0 and p.get("imp") and avg:   # 2026-12-28 停損已縮到成本 +1.5%(接回 / 重算)
            _ts = px_tick(avg * (1 + IMP_TS_S[1] / 100), avg)
            if not p["sl"] or _ts < p["sl"]: p["sl"] = _ts
        if p.get("be_on") and d < 0 and p.get("imp") and avg:   # 2026-12-19 保本已啟動(接回 / 重算):停損照成本
            _be = round(math.floor(avg / tick_size(avg) + 1e-9) * tick_size(avg), 2)
            if not p["sl"] or _be < p["sl"]: p["sl"] = _be

    def force_enter(self, code, d, lots, tp_pct=None, sl_pct=None, mkt=None, cmd_id=None, ref=None, px=None, mode=None, sig=None, nl=None, card=None, sig_t=None, fast=None, ob=None, dly=None, ssm=None, ssm_typ=None):
        """2026-10-28 強制進場:做多掛漲停買、做空掛跌停賣(ROD,一定成交);不佔 5 檔名額、不受虧損上限 / STOP 檔限制。回傳 (成功?, 訊息)"""
        with self.lock:
            if cmd_id and cmd_id in self.cmd_seen:
                return self.cmd_seen[cmd_id]
            lots = int(lots or 0)
            if not self.enabled:
                r = (False, "電腦的自動交易沒有開(TRADE_ENABLE / TRADE_ALLOW_PROD)")
            elif self.hm() < "09:00":     # 2026-12-12 16:38 使用者「手動跟強制 又不受鐵律9.30-12.30的管束」「解鎖 改」:強制進場不受鐵律 ③(原 11/11 15:38 只在 09:30~12:30);只擋開盤前,最後進場 13:10 照舊
                r = (False, f"還沒開盤(現在 {self.hm()})")
            elif self.hm() >= self.last_entry:                         # 2026-10-29 稽核 #8:強制進場原本沒有時間限制(13:20 前一刻進場馬上又被平)
                r = (False, f"已過最後進場時間 {self.last_entry}(TRADE_LAST_ENTRY),不接受強制進場")
            elif mode == "imp" and Trader.ZP_FADE_BLOCK and d in (getattr(self, "zp_blk", None) or set()):   # 2026-12-28 13:59 使用者「改」:浮平後同方向的改進版新倉當天不進(加碼走 imp_add 不擋;App 手動強制進場不擋)
                r = (False, f"浮平後同方向({'做多' if d > 0 else '做空'})今天不再開新倉")
            elif mode == "imp" and Trader.ZP_NOREV and (str(code), d) in (getattr(self, "zp_rev", None) or set()):   # 2026-12-29 01:37 使用者「改」:回落類平倉收掉的股票當天不開反方向新倉
                r = (False, f"這檔今天被回落類平倉收掉,不開反方向({'做多' if d > 0 else '做空'})新倉")
            elif code in self.positions:
                r = (False, "這檔已經有部位(只能強制平倉)")
            elif code in self.ignore:
                r = (False, "這檔庫存有留倉 / 借券(不管的名單),不給強制進場,請在元大自己處理")
            elif d not in (1, -1) or lots < 1:
                r = (False, "方向或張數不對")
            elif not self.last_px.get(code):   # 2026-11-11 23:05 使用者「全改」(第三輪) 4:還沒有元大即時價 → 不給強制進場(不再用手機的價格判斷 ±5%)
                r = (False, "缺資料:即時價(電腦還沒收到這檔的元大即時價,沒辦法確認鐵律 ±5%,請過幾秒再試)")
            elif (self.px_age(code) or 0) > self.tick_stale:   # 2026-11-26 缺資料改擋:最後一筆價太舊(逐筆斷了)→ 不拿舊價判斷 ±5%
                r = (False, f"缺資料:逐筆(這檔最後一筆即時價是 {self.px_age(code):.0f} 秒前,沒辦法確認鐵律 ±5%,請稍後再試)")
            elif (px in (None, "") or not float(px or 0)) and not (px := shift(self.last_px[code], self.slip * d)):   # 2026-11-12 00:16 第四輪檢查:沒指定價 → 先算好「現價讓 2 檔」當委託價,後面 ±5% / 一張上限 / 張數 / 額度都用它算(原本張數和上限用現價)
                r = (False, "算不出委託價")
            elif mode == "imp" and (ch_ := self.imp_chase(code, d, sig)):
                r = (False, ch_)
            elif (fb_ := self.force_block(code, d, ref, px, mode, nl=nl if (mode == "imp" and d > 0) else None, fast=fast if (mode == "imp" and d > 0) else None)):   # 2026-11-26 只算一次(缺昨收時會請中繼查);2026-12-19 新多上限 +7%
                r = (False, fb_)
            elif self.force_lots_why(code, d, lots, px, 2 if mode == "imp" else 1):   # 2026-11-11 19:59 使用者「分級張數 鎖定 監控所有判別式的進場」:強制進場也照鐵律 ⑤(超額不做、額度不夠不進)
                r = (False, self.force_lots_why(code, d, lots, px, 2 if mode == "imp" else 1))
            else:
                lots = self.force_lots(code, d, lots, px, 2 if mode == "imp" else 1)   # 鐵律 ⑤:張數收到分級 / 剩餘額度(12/13 改進版加單:分級 2 倍)
                if mkt: self.mkt_of[code] = mkt
                p = self.new_pos(code, d, FORCED, f"強制{'做多' if d > 0 else '做空'} {code}", forced=True)
                p["tp_pct"], p["sl_pct"] = tp_pct, sl_pct
                if mode == "imp":   # 2026-12-12 15:44 / 15:47 使用者:改進版彈出視窗拖曳下單 → 沒有固定停利、硬停損 2%,其餘照改進版出場(imp_hit)
                    p["imp_e0"] = float(sig) if isinstance(sig, (int, float)) and sig > 0 else None   # 2026-12-27 18:50 使用者「改好」:改進版訊號價(時時監控版後到加碼算離進場 1% 用,和回測一樣)
                    if sig_t and re.match(r"^\d\d:\d\d", str(sig_t)): p["imp_t0"] = str(sig_t)[:5]   # 2026-12-19 02:04 使用者「改」(同步測試):30 分未啟動 / 10 分 Kb 沒轉從訊號那根算(和回測一樣),不從成交那分鐘
                    if fast: p["imp_fast"] = True   # 2026-12-19 速單一建立就標(成交後範圍檢查用速多 +6%)
                    p["imp"] = True; p["tp_pct"], p["sl_pct"] = (IMP_LONG_TP, IMP_HARD_SL) if d > 0 else (IMP_SHORT_TP_S, IMP_SHORT_SL)   # 2026-12-19 做空停利 6%   # 2026-12-15 00:52 做空:停利 4% / 停損 3%
                    if card: p["imp_card"] = card   # 2026-12-17 使用者「要元大確定已經成交 再發通知 監控區」:成交後才推
                    if nl and d > 0 and ob and not fast: p["impnlob"] = True   # 2026-12-20 10:33 使用者「改」:突破開盤路新多標記,15 分轉弱就出(中繼 imp_ns_warn_tick 判)
                    if nl and d < 0 and not fast: p["impns"] = True   # 2026-12-20 00:17 使用者「改」:新空(非速空)標記,10 分警訊回本出只套新空
                    if nl and d < 0 and dly and not fast: p["impnsdl"] = True   # 2026-12-20 11:50 使用者「改」:等破低新空標記,第 8 分反彈 ≥0.4% 就出(中繼 imp_ns_fb_tick 判)
                    if nl and d > 0: p["impn"] = True; p["tp_pct"], p["sl_pct"] = IMP_SHORT_TP, IMP_SHORT_SL   # 2026-12-16 00:51 使用者「改」:改進版新進場多(寬度 ≥ 85%)停利 4% / 停損 3% / 13:20
                    if ssm:   # 2026-12-22 20:00 時時監控版:只有停損 3%(不套無量暫緩)/ 最終停損 ±8.5% / 13:24,沒有固定停利;條件出場 / 加碼由中繼 ssm_auto_tick 依引擎指令做
                        for _nk in ("impns", "impnlob", "impnsdl"): p.pop(_nk, None)
                        p["ssm"], p["ssm_typ"] = str(ssm), ssm_typ; p["tp_pct"], p["sl_pct"] = None, IMP_SHORT_SL
                        if d > 0: p["impn"] = True   # 做多也走固定出場(imp_hit 不套原多出場、不套無量暫緩 / ④ / ⑥)
                    self.imp_log({"ev": "enter", "code": code, "dir": d, "lots": lots, "px": px, "last": self.last_px.get(code), "id": cmd_id})   # 2026-12-12 17:06 使用者「改」:做 / 沒做紀錄
                try: p["ref"] = float(ref) if ref else None          # 手機帶來的昨收(電腦這檔沒有昨收時 ±6.5% 用)
                except Exception: p["ref"] = None
                # 2026-11-03 11:20 使用者「需要加上下調整價格的功能 漲停價跟跌停價」:手機指定委託價(px)→ 限價 ROD(沒到價不成交,成交後照樣接手);沒指定 = 原本的漲停買 / 跌停賣
                try: lp = round(float(px), 2) if px not in (None, "") else 0.0
                except Exception: lp = 0.0
                if lp > 0:
                    self.send(p, "進場", "B" if d > 0 else "S", lots, lp, p["typ"], " ", "0")
                    how = f"限價 {lp:.2f}"
                else:   # 2026-11-11 23:05 使用者「全改」(第三輪) 3:原「漲停買 / 跌停賣」(成交價可能超過 ±5%)→ 現價讓 2 檔限價 ROD(和一般進場一樣,超過 ±5% 前面已擋)
                    lp = shift(self.last_px[code], self.slip * d)
                    self.send(p, "進場", "B" if d > 0 else "S", lots, lp, p["typ"], " ", "0")
                    how = f"限價 {lp:.2f}(現價讓 {self.slip} 檔)"
                self.save_state()
                self.log(f"[交易] 強制進場 {code} {'做多' if d > 0 else '做空'}({how}){lots} 張")
                r = (True, f"已送出強制{'做多' if d > 0 else '做空'} {lots} 張({how})")
            if cmd_id: self.cmd_seen[cmd_id] = r
            return r

    def imp_add(self, code, d, lots, nl=None, sig=None, card=None, fast=False, sig_t=None, pb=False, gg=False, ssm=False, sxa=False):
        """2026-12-18 21:35 使用者「原多直接加碼進場」「加碼不能算超過 12 單」「要」「週一就實盤加碼」:速單(速多 / 速空)還抱著、同檔同方向一般改進版訊號來了
           → 同一筆部位加碼(不另開部位、不佔名額;500 萬額度照算):現價讓 2 檔限價 ROD,60 秒沒成交完取消剩下的;
           成交後均價、出場改照這筆一般單的規則(新多 → 停損 3% / 停利 4%;原多 / 原空 / 新空照原本),出場從加碼那一刻重新算,條件單照新張數重掛。回傳 (成功?, 訊息)"""
        with self.lock:
            p = self.positions.get(code); lots = int(lots or 0)
            if not self.enabled: return False, "電腦的自動交易沒有開"
            # 2026-12-19 00:20 使用者「B 改」:fast=True → 一般單(改進版自動、非速單、非元三 / 強三)抱著,速單訊號來了加碼,出場改照速單規則
            ok_p = p and p.get("dir") == d and p.get("state") == HOLDING and p.get("qty", 0) > 0 and (
                (pb and d > 0 and p.get("impn") and not p.get("imp_fast") and not p.get("impx")) or   # 2026-12-20 13:32 新多回本加碼
                (gg and d < 0 and p.get("impns") and p.get("imp") and not p.get("imp_fast") and not p.get("impx")) or   # 2026-12-20 15:21 使用者「改」:新空抱著、同檔原空訊號 → 加碼(出場照新空)
(ssm and p.get("ssm")) or   # 2026-12-22 20:00 時時監控版加碼(同一筆、同張數、出場照原單)
                (sxa and p.get("imp") and p.get("imp_auto") and not p.get("impx")) or   # 2026-12-27 13:52 使用者「改」IMP_SSM_ADD:改進版抱著、時時監控版才出同向訊號 → 加碼(出場照原單)
                (not pb and not gg and not sxa and not fast and p.get("imp_fast")) or (not pb and not gg and fast and p.get("imp") and not p.get("imp_fast") and not p.get("impx")))
            if not ok_p: return False, "沒有可以加碼的部位"
            if p.get("add_tag"): return False, "這筆已經加碼過"
            if d < 0 and self.noshort.get(code): return False, "這檔今天無券可空"   # 2027-01-02
            if self.prehang.get(code) or any(str(m.get("code")) == code and not m.get("end") for m in (getattr(self, "man_cards", None) or {}).values()):
                return False, "這檔有手動預掛 / 委託還沒結束"   # 2026-12-19 02:16 使用者「改」(隔壁找漏洞 1)
            if p.get("order") and not p["order"].get("dead"): return False, "這檔有委託在處理"
            if self.hm() >= self.last_entry: return False, f"已過最後進場時間 {self.last_entry}"
            if lots < 1: return False, "張數不對"
            if not self.last_px.get(code) or (self.px_age(code) or 0) > self.tick_stale: return False, "缺資料:即時價"
            why = self.imp_chase(code, d, sig) or self.force_block(code, d, None, None, "imp", nl=(nl if d > 0 else None) if not ssm else (1 if (d > 0 and p.get("ssm_typ") == "新多") else None), fast=(fast if d > 0 else None) if not ssm else (1 if (d > 0 and p.get("ssm_typ") == "速多") else None))
            if why: return False, why
            px = shift(self.last_px[code], self.slip * d)
            why = self.force_lots_why(code, d, lots, px, 2)
            if why: return False, why
            lots = self.force_lots(code, d, lots, px, 2)
            self.seq = getattr(self, "seq", 0) + 1; tag = f"F{self.now().strftime('%H%M%S')}{self.seq:03d}"
            p["_ans_sig"] = sig   # 2027-01-02 無券重送算追價用
            p.update(add_tag=tag, add_want=lots * 1000, add_got=0, add_sigs=[], add_at=time.time(), add_nl=bool(nl and d > 0 and not ssm), add_ns=bool(nl and d < 0 and not fast and not pb and not gg and not ssm), add_fast=bool(fast) and not ssm, add_pb=bool(pb), add_gg=bool(gg), add_ssm=bool(ssm), add_sxa=bool(sxa), gg_e0=p.get("entry") if (gg or sxa) else None, add_card=card, add_done=False, add_sig_t=str(sig_t)[:5] if sig_t and re.match(r"^\d\d:\d\d", str(sig_t)) else None, add_sig=float(sig) if sig else None, pb_e0=p.get("entry") if pb else None)   # 2026-12-22 15:33 add_sig / pb_e0 給 加碼後轉弱出(IMP_FA_WK / IMP_PBA_WK)用
            self.log(f"[交易] {'時時監控版後到加碼' if sxa else '新多回本加碼' if pb else '原空加碼新空' if gg else '一般單加碼(速單訊號)' if fast else '速單加碼'} {code} {'做多' if d > 0 else '做空'} {lots} 張 限價 {px:.2f}(現有 {p['qty']} 張 均價 {p['entry']:.2f})")
            no = self.gw.send(code, p["mkt"], "B" if d > 0 else "S", lots, px, p["typ"], "0", tag, " ")
            if no: p["add_no"] = str(no).strip()
            self.imp_log({"ev": "add", "code": code, "dir": d, "lots": lots, "px": px, "last": self.last_px.get(code)})
            self.save_state()
            return True, f"已送出速單加碼 {lots} 張(限價 {px:.2f})"

    def imp_add_fill(self, p, lots, price):
        """速單加碼成交併進部位(均價 / 張數);第一筆成交時換成一般單的出場規則、出場從現在重新算,推監控區卡;條件單照新張數重掛"""
        if lots <= 0: return
        tot = p["qty"] + lots; p["entry"] = (p["entry"] * p["qty"] + price * lots) / tot if tot else p["entry"]; p["qty"] = tot
        self.amount_today += price * lots * 1000
        first = not p.get("add_filled"); p["add_filled"] = p.get("add_filled", 0) + lots
        if first: p["add_hm"] = self.hm()   # 2026-12-22 15:33 第一筆加碼成交的分鐘(回本加碼轉弱從這根算)
        if first and p.get("add_ssm") and getattr(self, "post_card", None):   # 2026-12-23 13:18 使用者「找到的問題現在開始改」:時時監控版加碼成交也推監控區卡(張數變了要知道)
            try:
                _sd = "做多" if p["dir"] > 0 else "做空"
                self.post_card({"d": self.now().strftime("%Y-%m-%d"), "t": self.hm(), "kind": "sig", "key": f"時時監控版|{p['code']}|{self.hm()}|加碼",
                                "title": f"{self.name_of(p['code'])} {p['code']} 時時監控版加碼 {_sd} {price:.2f}",
                                "body": f"元大成交加碼 {lots} 張 · 共 {p['qty']} 張 均價 {p['entry']:.2f}"})
                self.log(f"[交易] {p['code']} 時時監控版加碼成交 {lots} 張 @ {price:.2f} → 推監控區通知")
            except Exception as e: self.log(f"[交易] {p['code']} 時時監控版加碼通知出錯 {e!r}")
        if first and (p.get("add_pb") or p.get("add_gg") or p.get("add_sxa")) and getattr(self, "post_card", None):   # 2026-12-27 14:55 使用者「檢查一下還有什麼程式顯示進出場規則的漏洞」→「改」:回本加碼 / 原空加碼新空 / 時時監控版後到加碼成交原本不發卡(App 看不到加碼)→ 推監控區卡
            try:
                _sd = "做多" if p["dir"] > 0 else "做空"; _w = "回本加碼" if p.get("add_pb") else "原空加碼新空" if p.get("add_gg") else "時時監控版後到加碼"
                self.post_card({"d": self.now().strftime("%Y-%m-%d"), "t": self.hm(), "kind": "sig", "key": f"改進版|{p['code']}|{self.hm()}|加碼",
                                "title": f"{self.name_of(p['code'])} {p['code']} 改進版加碼 {_sd} {price:.2f}",
                                "body": f"元大加碼成交 {lots} 張 · 共 {p['qty']} 張 均價 {p['entry']:.2f} · {_w}"})
                self.log(f"[交易] {p['code']} {_w}成交 {lots} 張 @ {price:.2f} → 推監控區通知")
            except Exception as e: self.log(f"[交易] {p['code']} 加碼成交通知出錯 {e!r}")
        if first and (p.get("add_pb") or p.get("add_gg") or p.get("add_ssm") or p.get("add_sxa")):   # 2026-12-22 時時監控版加碼:出場照原單   # 2026-12-20 15:21 原空加碼新空:同新多回本加碼,出場照原單(新空)、時間不重算   # 2026-12-20 13:32 新多回本加碼:出場照原單(停利 4% / 停損 3% / 13:24 以均價算;均價 ≈ 原進場價),時間不重算
            try: self.prot_save(p)
            except Exception: pass
        elif first:
            p["imp_st"] = {}; p["t0"] = self.hm(); p["imp_t0"] = p.get("add_sig_t") or self.hm(); p["be_on"] = False; p["ts_on"] = False   # 2026-12-28 縮停損一起重算   # 2026-12-19 加碼後均價變了,保本重新算   # 2026-12-19 改進版時間類出場從加碼訊號那根算(和回測一樣);出場從加碼那一刻重新算(Kb 轉向 / 30 分未啟動 / 走 4% 回 1% 都從這裡起)
            if p.get("add_nl"): p["impn"] = True; p["tp_pct"], p["sl_pct"] = IMP_SHORT_TP, IMP_SHORT_SL   # 加的是新多 → 停損 3% / 停利 4% / 13:24
            if p.get("add_ns") and p.get("dir", 1) < 0 and not p.get("impns"):   # 2026-12-20 21:00 使用者「你去處理就好」(回測 vs 實盤 2002 12/02):速空抱著、加的是新空 → 出場照新空(10 分警訊回本出,回到均價就出),同回測 _imp_pick(加碼後照加的那則訊號、不套 10 分轉強出)、同做多「加的是新多 → 照新多」
                p["impns"] = True; p["nrv_chk"] = True; self.log(f"[交易] {p['code']} 速空加碼新空 → 出場改照新空(10 分警訊回本出)")
            if p.get("add_fast") and (p.get("impns") or p.get("impnsdl")):   # 2026-12-20 新空加碼速空 → 改照速單規則,10 分警訊回本出 / 等破低假跌破不套
                for _nk in ("impns", "nwr_chk", "nwr_wf", "nwr_e", "impnsdl", "nfb_chk", "nfb_x", "nrv_chk", "nrv_x", "ndz_chk", "ndz_wf", "ndz_e", "nmk_chk", "nmk_x", "ncs_chk", "ncs_wf", "ncs_e", "ncs_up", "npu_chk", "npu_n", "npu_q", "nu2_n", "nu2_q", "npu_why", "npu_wf", "npu_e", "npu_up"): p.pop(_nk, None)
            if p.get("add_fast") and p.get("impnlob"):   # 2026-12-20 突破開盤路新多加碼速多 → 改照速單規則,15 分轉弱不套
                for _nk in ("impnlob", "nlw_chk", "nlw_x"): p.pop(_nk, None)
            if p.get("add_fast") and p.get("dir", 1) > 0:   # 2026-12-20 寬度路新多加碼速多 → 改照速單規則,10 分沒漲回本出不套
                for _nk in ("nzb_chk", "nzb_wf", "nzb_e"): p.pop(_nk, None)
            if p.get("add_fast") and p.get("dir", 1) > 0 and p.get("impn"):   # 2026-12-19「B 改」:新多抱著加速多 → 改照速多(= 原多)出場:停利 4.5%、原多出場
                p["impn"] = False; p["tp_pct"], p["sl_pct"] = IMP_LONG_TP, IMP_HARD_SL
            try: self.prot_save(p)
            except Exception: pass
            c = p.get("add_card")
            if c:
                try:
                    it = dict(c); it["t"] = self.hm(); it["title"] = re.sub(r"\s[0-9.]+$", "", str(c.get("title", ""))) + f" {price:.2f}"
                    it["body"] = f"元大加碼成交 {lots} 張 @ {price:.2f}(共 {tot} 張 均價 {p['entry']:.2f})· " + str(c.get("body", "")); self.post_card(it)
                except Exception as e: self.log(f"[交易] {p['code']} 加碼成交通知出錯 {e!r}")
        if p.get("tp_pct") or p.get("sl_pct"): self.set_forced_tpsl(p, p["gg_e0"] if ((p.get("add_gg") or p.get("add_sxa")) and p.get("gg_e0")) else p["entry"])   # 2026-12-20 原空加碼新空:停利 / 停損照新空原進場價(和回測一樣)
        if p.get("add_got", 0) >= p.get("add_want", 0): p["add_done"] = True
        self.log(f"[交易] {p['code']} {'一般單加碼(速單訊號)' if p.get('add_fast') else '速單加碼'}成交 {lots} 張 @ {price} → 共 {tot} 張 均價 {p['entry']:.2f}" + ("(出場改照新多 3% / 4%)" if p.get("add_nl") and first else "(出場改照速多 = 原多)" if p.get("add_fast") and p.get("dir", 1) > 0 and first else ""))
        if p["state"] == HOLDING: self.oco_refresh(p, "速單加碼")
        elif p["state"] == EXITING: self.resize_exit(p, "平倉中收到速單加碼成交")
        self.save_state()

    def imp_card_fill(self, p, lots, avg):
        """2026-12-17 20:5x 使用者「因為已經是自動交易 所以現在 先改 要元大確定已經成交 再發通知 監控區」:
           改進版自動進場:引擎不先推,元大回報成交(lots > 0)才把引擎做好的監控區卡推上去(同一個鍵),標題改成交均價、內文加張數;一個部位只推一次"""
        c = p.get("imp_card")
        if not c or p.get("imp_card_sent") or not lots: return
        p["imp_card_sent"] = True
        try:
            it = dict(c); side = "做多" if p["dir"] > 0 else "做空"
            it["t"] = self.hm(); it["title"] = re.sub(r"\s[0-9.]+$", "", str(c.get("title", ""))) + f" {avg:.2f}"
            it["body"] = f"元大成交 {lots} 張 均價 {avg:.2f} · " + str(c.get("body", ""))
            self.post_card(it); self.log(f"[交易] {p['code']} 改進版進場成交 {side} {lots} 張 @ {avg:.2f} → 推監控區通知")
        except Exception as e: self.log(f"[交易] {p['code']} 改進版成交通知出錯 {e!r}")

    def _force_px(self, code, d, px):
        try: lp = float(px) if px not in (None, "") else 0.0
        except Exception: lp = 0.0
        return lp if lp > 0 else (self.last_px.get(code) or 0)

    def imp_chase(self, code, d, sig):
        """2026-12-13 18:48 使用者「改」(找漏洞 1):改進版拖曳下單不追價 —— 現價比通知的訊號價不利超過 IMP_CHASE %(做多高、做空低)就擋;
           沒帶訊號價(舊版 App)不擋;沒有即時價交給後面的缺資料檢查。回擋下的原因(沒擋回空字串)"""
        try: sp = float(sig or 0)
        except Exception: sp = 0.0
        last = self.last_px.get(code) or 0
        if not (sp > 0 and last > 0): return ""
        w = (last / sp - 1) * 100 * d
        return f"現價 {last} 比訊號價 {sp} 不利 {w:.2f}%(超過 {IMP_CHASE:g}%),改進版不追" if w > IMP_CHASE + 1e-9 else ""

    def force_lots(self, code, d, lots, px=None, mul=1):
        """鐵律 ⑤(2026-11-11 19:59):強制進場張數 = min(手機送來的, 分級, 剩餘額度夠的張數)
        2026-12-13 12:24 使用者「解鎖改」:改進版拖曳下單(mode=imp)可加單,分級上限放寬到 mul=2 倍;剩餘 500 萬額度照樣檢查"""
        pr = self._force_px(code, d, px)
        if pr <= 0: return lots
        n = min(int(lots), (max(1, tier321(pr, self.cap_lim())) if getattr(self, "lot_mode", 0) == 3 and self.cap > 0 else lot_tier_qty(pr, self.cap_lim())) * max(1, int(mul)) if Trader.IRON_LOTS else int(lots))   # 2026-11-30 分級縮 = 15 萬分級
        if Trader.IRON_LOTS and int(mul) >= 2:   # 2026-12-13 19:08 使用者「解鎖改」(找漏洞 6):改進版張數固定照「分級縮・多空上限 20 萬」(跟回測 NEW 同一套,不管主導機的張數模式 / 多空上限);加單到 2 倍;超額(一張 > 20 萬)下 1 張、不加單(17:32「解鎖改 1」);剩餘 500 萬額度照樣檢查
            b_ = tier321(pr, IMP_LOT_CAP); n = min(int(lots), b_ * max(1, int(mul))) if b_ >= 1 else min(int(lots), 1)   # 2026-12-22 21:37 回 20 萬分級
        if self.max_amount > 0 and Trader.IRON_LOTS:
            room = self.max_amount - self.amount_today - self.hold_reserve() - self.pend_reserve(); lu = self.lu_of(code, pr)
            n = min(n, int(room // ((pr + lu) * 1000)))
        return n

    def force_lots_why(self, code, d, lots, px=None, mul=1):
        pr = self._force_px(code, d, px)
        if not Trader.IRON_LOTS: return ""
        if pr <= 0: return "還沒有這檔的元大即時價,算不出鐵律張數,不給強制進場"
        # 2026-12-15 15:16 🔓→🔒 使用者「解鎖改」(國巨 12:15 強制做空被超額擋):一般強制進場一張超過上限(超額)也給下 1 張(同 12/13 改進版拖曳),今天 500 萬剩餘額度照樣檢查(下面 force_lots)
        if self.force_lots(code, d, lots, px, mul) < 1: return f"今天 500 萬額度剩下的不夠 1 張(鐵律 ⑤)"
        return ""

    def force_block(self, code, d, ref=None, px=None, mode=None, nl=None, fast=None):
        """2026-11-03 13:21 使用者「加 強制進場 該股票-6.5%不做多 反之亦然」:現價離昨收 ≤ −6.5% 不給強制做多、≥ +6.5% 不給強制做空;回擋下的原因(沒擋回空字串)"""
        try: y = float(ref) if ref else 0.0
        except Exception: y = 0.0
        y = (self.ref_of(code) or 0) or y; last = self.last_px.get(code) or 0; lim = self.force_block_pct   # 2026-11-11 22:35 使用者「改 1 2 3 4 5」 3:先用元大 / 電腦的昨收,手機的只在電腦沒有時用
        # 2026-11-11 23:05 使用者「全改」(第三輪) 4:不再用手機指定價代替元大即時價(force_enter 沒有即時價就不給進)
        if not lim > 0: return ""
        if not y > 0: self.ref_ask(code)   # 2026-11-26 缺資料改擋:順便請中繼背景查證交所昨收(過幾秒再按就有)
        if not (y > 0 and last > 0): return f"缺資料:{'昨收' if not y > 0 else '即時價'}(還沒有{'昨收' if not y > 0 else '元大即時價'},沒辦法確認鐵律 ±{lim:g}%,不能強制{'做多' if d > 0 else '做空'})"   # 2026-11-11 16:28 鐵律檢查「改」:確認不了就不給進
        ch = (last / y - 1) * 100
        # 2026-11-25 使用者「強制進場也一樣」(同手動進場):做多只擋低於 −lim%、做空只擋高於 +lim%
        _bad = lambda r: self.pct_bad(d, r / 100, lim)   # 2026-11-25 統一範圍(做多 −5%~+7%、做空 −7%~+5%)
        _tx = self.pct_txt(d, lim) + f",不能強制{'做多' if d > 0 else '做空'}"
        if mode == "imp":   # 2026-12-13 15:27 使用者「解鎖 改」:改進版(拖曳下單)不套鐵律 ① ±5%,範圍照改進版:做多 −9.5%~+7%、做空 ±7%(台玻 12/11 10:57 −8.0% 爆量做多)
            _hi = IMP_NEW_LONG_HIGH if nl else IMP_FAST_LONG_HIGH if fast else IMP_LONG_HIGH   # 2026-12-19 新多到 +7%、速多到 +6%、原多到 +5%
            _bad = lambda r: not ((IMP_LONG_LOW <= r < _hi) if d > 0 else (IMP_SHORT_LOW <= r <= IMP_SHORT_HIGH))   # 2026-12-14 23:41 做多上限 +5%;2026-12-19 做多最低 −7.5%、做空 −7%~+6.5%
            _tx = f"改進版{f'做多 {IMP_LONG_LOW:g}%~+{_hi:g}%' if d > 0 else f'做空 {IMP_SHORT_LOW:g}%~+{IMP_SHORT_HIGH:g}%'},不能{'做多' if d > 0 else '做空'}"
        if _bad(ch): return f"現價 {last} 離昨收 {ch:+.1f}%({_tx})"
        try: lp = float(px) if px not in (None, "") else 0.0
        except Exception: lp = 0.0
        _badp = _bad
        if mode == "imp":   # 2026-12-20 19:44 使用者「開放」:改進版指定價(現價 + 追價 2 檔)兩邊各多留追價 0.5%(和成交後檢查同一套;回測只看進場價,貼近上下限的單原本實盤會被擋 —— 22 天 12 筆,回測 16 天約 +32,000)
            _badp = lambda r: not ((IMP_LONG_LOW - 0.5 <= r <= _hi + 0.5) if d > 0 else (IMP_SHORT_LOW - 0.5 <= r <= IMP_SHORT_HIGH + 0.5))
        if lp > 0 and _badp((lp / y - 1) * 100): return f"指定價 {lp} 離昨收 {(lp / y - 1) * 100:+.1f}%({_tx},含追價 0.5%)"   # 2026-11-11 22:20 指定限價也要在範圍內
        return ""

    def force_close(self, code, cmd_id=None):
        """2026-10-28 強制平倉:全部平倉,做多跌停賣、做空漲停買;之後今天這檔判一 / 二 / 三不再自動進場"""
        with self.lock:
            if cmd_id and cmd_id in self.cmd_seen:
                return self.cmd_seen[cmd_id]
            p = self.positions.get(code)
            if not self.enabled:
                r = (False, "電腦的自動交易沒有開(TRADE_ENABLE / TRADE_ALLOW_PROD)")
            elif not p:
                r = (False, "程式這邊沒有這檔的部位")
            elif p["state"] == ENTERING:
                # 平倉檢查:進場單還沒成交完 → 取消剩下的,已成交的部分一成交就馬上平掉
                p["forced_close"] = True; p["close_after_entry"] = True; self.locked.add(code); self.save_state()
                o = p.get("order")
                if o and not o.get("dead"):
                    if o.get("no") and not o.get("cancel_sent"): o["cancel_sent"] = True; self.gw.cancel(o["no"], code, o["side"], o["typ"])
                    else: o["cancel_after"] = True
                r = (True, "進場單取消中,已成交的會馬上平倉")
            elif p["state"] == EXITING:
                p["forced_close"] = True; self.locked.add(code); self.save_state()
                if self.prehang.get(code): self.cancel_ph(p, "強平")   # 2026-11-08 20:45 檢查:只平沒預掛那幾張的途中按強平 → 預掛先取消,平倉單成交後剩下的照強平送出
                o = p.get("order")
                if not o or o.get("dead") or p.get("stuck"):
                    # 平倉檢查 #4:重送 3 次失敗(stuck)/ 沒有在掛的平倉單 → 強平重新送出,次數歸零
                    p["stuck"] = False; p["resend"] = 0; p["order"] = None; p["force_limit"] = True
                    self.send_exit(p, p["qty"], self.last_px.get(code, p["entry"]))
                    r = (True, f"已重新送出強制平倉 {p['qty']} 張")
                else:
                    r = (True, "已經在平倉中")
            else:
                p["forced_close"] = True; self.locked.add(code)
                self.exit_pos(p, "強平", self.last_px.get(code, p["entry"]), force_limit=True)
                self.save_state()
                r = (True, f"已送出強制平倉 {p['qty']} 張")
            if cmd_id: self.cmd_seen[cmd_id] = r
            return r

    def force_close_manual(self, code, trades, working, tags=None, types=None, cmd_id=None):
        """2026-11-07 23:30 使用者「改」(長按當沖平倉碰到電腦還沒接手的元大手動單):立刻接成元三再強平;
           這檔還掛著的手動單(預掛)先全部取消。程式已經有這檔部位 → 照一般強平"""
        tags = tags or {}; types = types or {}
        with self.lock:
            if cmd_id and cmd_id in self.cmd_seen:
                return self.cmd_seen[cmd_id]
            if code in self.positions or not self.enabled:
                return self.force_close(code, cmd_id)
            if code in self.ignore:
                return (False, "這檔在 TRADE_IGNORE_CODES(不管的股票)")
            n, otyp = 0, ""
            for t in sorted((t for t in trades if t["code"] == code), key=lambda x: (Trader._tsec(x.get("time")) if Trader._tsec(x.get("time")) is not None else -1)):   # 2026-11-26 12 小時制
                n0 = n; n += t["lots"] * (1 if t["bs"] == "B" else -1)
                if n != 0 and (n0 == 0 or (n0 > 0) != (n > 0)): otyp = str(types.get(t.get("order_no"), "") or "").strip()
            mytags = {q["order"]["tag"] for q in self.positions.values() if q.get("order")}
            for w in working:
                if w.get("code") == code and w.get("tag") not in mytags and w.get("no"):
                    self.gw.cancel(w["no"], code, w.get("bs") or "", w.get("typ") or ""); self.ph_cancel[w["no"]] = time.time()
                    self.log(f"[交易] {code} 強平(還沒接手的手動單):先取消手動委託 {w['no']}")
            if n == 0:
                r = (False, "元大已經沒有這檔部位")
                if cmd_id: self.cmd_seen[cmd_id] = r
                return r
            d = 1 if n > 0 else -1
            avg = self.fills_avg(self.pos_fills(trades, code, d)[0], self.last_px.get(code) or 0.0)   # 2026-11-21 使用者「全改」(檢查 T4):只算這個部位的成交(不含今天更早已經來回平掉的)
            p = self.new_pos(code, d, MANUAL, "元大手動(強平接回)", forced=True); self.prot_clear(code)   # 2026-11-21(檢查 T3):新部位,清掉上一筆的移平存檔
            if otyp: p["typ"] = otyp
            p.update({"qty": abs(n), "entry": avg, "state": HOLDING, "t0": self.hm(), "tp_pct": self.y3_tp, "sl_pct": self.y3_sl})
            self.set_forced_tpsl(p, avg); self.sub(p)
            self.log(f"[交易] {code} 長按強平:元大有手動 {abs(n)} 張{'多' if d > 0 else '空'}單、程式還沒接手 → 接成元三(均價 {avg:.2f})馬上強平")
            return self.force_close(code, cmd_id)

    def live_orders(self):
        """2026-11-19 13:42 使用者「改」(友達 12:10 預掛掛了又取消,手機一直顯示預掛中):元大現在還掛著的手動預掛委託,給手機直接對
        kind = new(新進場 / 加碼預掛)/ close(平倉預掛);成交完 / 取消 / 失效的不列"""
        # 2026-12-18 01:31 使用者「所以手機最後還是要再問一次電腦」(力積電收盤後還亮「預」):元大 ROD 單收盤就失效、不會再回報,電腦這邊一直當它還掛著
        #   → 13:31 之後(到隔天 07:59)一律回「沒有掛單」
        try:
            _n = self.now(); _hm = _n.hour * 60 + _n.minute
            if _hm > 13 * 60 + 30 or _hm < 8 * 60: return []
        except Exception: pass
        out = []
        with self.lock:
            for no, mc in list(self.man_cards.items()):
                if mc.get("end") or (mc.get("lots") and mc.get("fl", 0) >= mc["lots"]): continue
                out.append({"code": mc.get("code", ""), "no": no, "kind": "new", "side": "long" if mc.get("d", 0) > 0 else "short", "px": mc.get("px") or 0, "lots": mc.get("lots", 0) - mc.get("fl", 0)})
            for code, lst in list(self.prehang.items()):
                for no in lst or []:
                    m = self.man_meta.get(no) or {}
                    out.append({"code": code, "no": no, "kind": "close", "bs": m.get("bs", ""), "px": m.get("px") or 0, "lots": (m.get("lots") or 0) - (m.get("fl") or 0)})
        return out

    def positions_view(self):
        with self.lock:
            return [{"code": p["code"], "dir": p["dir"], "qty": p["qty"], "entry": round(p["entry"], 2), "judge": p["judge"], "state": p["state"],
                     "tp": p["tp"], "sl": p["sl"], "t0": p.get("t0", ""), "xp": self.exit_px(p),
                     "xl": self.exit_lines(p), "br0": p.get("br0"), "brn": self._br[1] if hasattr(self, "_br") else None, "bxl": self.brx_l, "bxe": self.brx_e, "ph": bool(self.prehang.get(p["code"]))} for p in self.positions.values()]   # 2026-11-25 11:36 使用者「一般應該顯示 預贖」:有手動預掛的平倉單還沒成交 → ph,手機平倉卡標「預贖」   # 2026-11-24 持倉提示(續抱 / 小心 / 反轉 / 快平)用:三條出場線分開給 + 總平的寬度,只是顯示

    def exit_lines(self, p):
        """2026-11-24 持倉提示用:停損 sl / 移平 mt / 強平 fx 三條線分開給手機(和 exit_px 同一套算法,只是顯示,不改任何平倉判斷)"""
        out = {}
        try:
            d = p["dir"]
            if p.get("sl"): out["sl"] = round(float(p["sl"]), 4)
            if self.mtsl > 0 and p.get("entry"):
                th = max(self.mtsl, IRON_MTSL_EX.get(p.get("judge"), 0)) if p.get("judge") in IRON_MTSL_EX else self.mtsl
                a = float(p.get("mt_px") or p["entry"]); out["mt"] = round(a * (1 - th / 100) if d > 0 else a * (1 + th / 100), 4)
            ref = self.ref_of(p["code"]) or p.get("ref") or 0
            man = p.get("judge") in (MANUAL, FORCED) and self.man_move > 0
            mm = self.man_move if man else self.j7_move if p.get("judge") in ("判七", "判四", "判五") and self.j7_move > 0 else self.max_move
            if (man or not p.get("no_max_move")) and ref > 0 and mm > 0 and not p.get("imp"): out["fx"] = round(ref * (1 - mm / 100) if d > 0 else ref * (1 + mm / 100), 4)   # 2026-12-14 改進版不套 ±6.5% 強平(12/13),紫色提示也不看
            # 2026-12-14 13:46 使用者「平倉有很多方式 都是接近任何平倉前二檔 才顯示」:手機紫色提示也要看停利價(順向)和元大條件單的硬停價(只給手機看,不改平倉判斷)
            if p.get("tp"): out["tp"] = round(float(p["tp"]), 4)
            if p.get("oco_live") and p.get("sl"):
                o = self.oco_sl(p)
                if o and abs(float(o) - float(p["sl"])) > 1e-9: out["os"] = round(float(o), 4)
        except Exception: pass
        return {k: v for k, v in out.items() if v > 0}

    def exit_px(self, p):
        """2026-11-20 10:25 使用者「每張卡片 在最右下面 輸 的前面 顯示一個 平倉價 進場時 就加上 接近時 變色提示」→ 選「最先會碰到的反向價」:
           只給手機顯示用(不改任何平倉判斷):停損、移平(⑥ 最有利價 × (1 ∓ 3%))、離昨收 ±x% 三個裡,做空取最低、做多取最高 = 股價往反方向走最先碰到的那個價"""
        try:
            d = p["dir"]; c = []
            if p.get("sl"): c.append(float(p["sl"]))
            if self.mtsl > 0 and p.get("entry"):
                th = max(self.mtsl, IRON_MTSL_EX.get(p.get("judge"), 0)) if p.get("judge") in IRON_MTSL_EX else self.mtsl
                a = float(p.get("mt_px") or p["entry"]); c.append(a * (1 - th / 100) if d > 0 else a * (1 + th / 100))
            ref = self.ref_of(p["code"]) or p.get("ref") or 0
            man = p.get("judge") in (MANUAL, FORCED) and self.man_move > 0
            mm = self.man_move if man else self.j7_move if p.get("judge") in ("判七", "判四", "判五") and self.j7_move > 0 else self.max_move
            if (man or not p.get("no_max_move")) and ref > 0 and mm > 0: c.append(ref * (1 - mm / 100) if d > 0 else ref * (1 + mm / 100))
            c = [x for x in c if x > 0]
            return round(max(c) if d > 0 else min(c), 4) if c else 0
        except Exception: return 0

    # ── 訊號 ──
    def exit_match(self, p, judge):
        """平倉通知對不對得上這個部位:同一份判別式(強三 / 元三 跟判三);
        2026-10-29 稽核 #6:沒有判別式的平倉通知只給「接回」(不知道判別式)的部位用,免得把另一份判別式剛開的新部位平掉"""
        if judge is None:
            return p["judge"] == "接回"
        return judge == p["judge"] or p["judge"] == "接回" or (p["judge"] in (FORCED, MANUAL) and judge == "判三")

    def late_exit_why(self, p, title, body, judge=None):
        """2026-12-07 🔓→🔒 使用者「所有的平倉 … 當條件觸發 到 真正執行時 都要再檢查條件是否全部成立」→「補齊這些指標的即時數值」:
           平倉通知的出場時間(內容開頭 HH:MM)比現在早 > 2 分 = 晚到 → live_recheck 用中繼手上的即時數值重算。
           成立 / 硬門檻 → None(照平);不成立 → (通知出場價 X, 說明, 種類) 先不平,step 每輪再算"""
        t = f"{title or ''} {body or ''}"
        if re.search(r"強制平倉|鐵律|訊號重算消失|13:20", t): return None   # 2026-12-07 13:26 使用者「硬停 也要再平倉前再次驗證」:硬停 / 超 N% 也走 live_recheck(看現價還在線外)
        mb = RE_BAR.match(body or ""); mx = re.search(r"現價\s*([\d.]+)", body or "")
        if not mb: return None
        m0 = minutes_of(mb.group(1).zfill(5)); n_ = self.now(); m1 = n_.hour * 60 + n_.minute
        if m0 is None or m1 - m0 <= 2: return None
        x = float(mx.group(1)) if mx else 0.0; rk = rs_key(judge, body)
        ok_, m_ = self.live_recheck(p, title, x, rk, mb.group(1).zfill(5))
        self.rc_note(p, title, mb.group(1).zfill(5), ok_, m_)
        if ok_: return None
        return x, f"出場 {mb.group(1)}、晚 {m1 - m0} 分,現在再算不成立:{m_}", rk, mb.group(1).zfill(5)

    def rc_note(self, p, title, xt, ok_, m_):
        """平倉再檢查的結果記到 engine_data/recheck_<日期>.jsonl(中繼雲端備份 rechecks);同一檔同一結果只記一次"""
        k = (ok_, str(m_)[:40])
        if p.get("_rc_nt") == k: return
        p["_rc_nt"] = k
        try:
            import recheck as rc
            rc.note(self.flag_file().parent, self.now().strftime("%Y-%m-%d"), {"src": "中繼", "code": p["code"], "judge": p.get("judge"), "dir": p["dir"], "entry": p.get("entry"), "title": title, "xt": xt, "now": self.hm(), "ok": ok_, "msg": m_, "px": self.last_px.get(p["code"])})
        except Exception: pass

    def rc_env(self, rk):
        try: return (((json.loads(self.flag_file().read_text(encoding="utf-8")) or {}).get("rc") or {}).get(rk)) or {}
        except Exception: return {}

    def live_recheck(self, p, title, x, rk, t_exit):
        """晚到的平倉通知:用中繼即時數值重算這種出場現在成不成立。回 (成立?, 說明)
           停利 / 停損 / ④ 總平 / ⑥ 移平 / 浮平:中繼自己即時盯的那一套(現價、寬度、最有利價、量能)
           ⑨ 反轉平 / ⑧ 急彈 · 急殺平 / 創高平 / 創低平:中繼存的台指期 + 加權 1 分 K(recheck.py,和引擎、模擬器同一套,參數 = 引擎寫的 iron_flags rc)
           判別式自己的出場(OBV / 量縮轉折 / 反向 / 沒走 / 保本 / 破Kb / 大盤起跌 / 出):只有模擬器算得出 → 看現價沒比通知出場價有利才成立"""
        import recheck as rc
        c = p["code"]; d = p["dir"]; px = self.last_px.get(c); ent = float(p.get("entry") or 0); w = str(title or "")
        if not px: return False, "沒有現價"
        if "硬停" in w:
            h = self.oco_sl(p); v = self.slvol()
            if v and ent > 0 and h == p.get("sl"):
                h = px_tick(ent * (1 - d * v[2] / 100), ent); h = self.cap_sl(c, d, p.get("judge"), h)
            if not h: return True, "沒有硬停價"
            return (px - h) * d <= 0, f"現價 {px:g} / 硬停 {h:g}"
        mv_ = re.search(r"超過?\s*([\d.]+)\s*%", w)
        if mv_:
            ref = self.ref_of(c) or p.get("ref") or 0; n_ = float(mv_.group(1))
            if not ref: return True, "沒有昨收"
            ln = ref * (1 - d * n_ / 100)
            return (px - ln) * d <= 0, f"現價 {px:g} / 昨收 {ref:g} {'−' if d > 0 else '+'}{n_:g}% = {ln:.2f}"
        e = self.rc_env(rk); day = self.now().strftime("%Y-%m-%d"); tm = self.hm()
        here = Path(__file__).resolve().parent; txf = here / "kline_futures" / "TXF" / f"{day}.csv"; ixf = Path(os.environ.get("ENGINE_DIR") or (here / "engine_data")) / "ix" / f"{day}.csv"
        k0 = str(p.get("t_sig") or p.get("t0") or "")[:5]
        def _vol(key):
            v = str(e.get(key) or "")
            if not v: return True
            r_, w_ = (v.split(":") + ["15"])[:2]; return self.sl_vol_ok(tm, float(r_), int(w_))
        if "反轉平" in w:
            fr, md = (float(y) for y in str(e.get("VRV") or "0.6:0.5").split(":"))
            tx, ix = rc.rd_map(txf, day), rc.rd_map(ixf, day)
            if not tx or not ix or not k0: return False, "加權或台指期資料缺"
            a_, am = rc.vrv_now(ix, k0, tm, fr, md); b_, bm = rc.vrv_now(tx, k0, tm, fr, md)
            if not (a_ and b_): return False, f"加權{am or '不成立'} / 台指期{bm or '不成立'}"
            return (True, f"加權{am} / 台指期{bm}") if _vol("VRVVOL") else (False, "台指期量不夠")
        if "急彈" in w or "急殺" in w:
            if (px - ent) * d <= 0: return False, f"現價 {px:g} 已不是贏單"
            th = e.get("TXBOUNCEW" if d < 0 else "TXDROPW")
            if not th: return True, "沒設門檻"
            return rc.tx_burst(rc.rd_map(txf, day, "08:45", "13:45"), tm, d, th)
        if "創高平" in w or "創低平" in w:
            up = "創高平" in w; pct = e.get("EXNH" if up else "EXNL")
            if pct in (None, "") or not k0: return True, "沒設門檻"
            ok_, m_ = rc.nh_now(rc.rd_map(ixf, day), k0, tm, pct, up)
            return (ok_ and _vol("EXNHVOL")), m_
        if re.search(r"停利", w) and p.get("tp"): return (px - p["tp"]) * d >= 0, f"現價 {px:g} / 停利 {p['tp']}"
        if re.search(r"總平|總停損", w):
            b0 = p.get("br0") if p.get("br0") is not None else self.prot_get(p, "br0")
            return rc.brx_now(d, ent, px, b0, self.br_now(), self.brx_l, self.brx_e)
        if re.search(r"移平|移動停損利", w):
            a = p.get("mt_px") if p.get("mt_px") is not None else self.prot_get(p, "mt_px")
            th = max(self.mtsl, IRON_MTSL_EX.get(p.get("judge"), 0)) if p.get("judge") in IRON_MTSL_EX else self.mtsl
            ok_, m_ = rc.mt_now(d, ent, a, px, th); _m6 = self.mt6vol()
            if ok_ and _m6 and not self.sl_vol_ok(tm, _m6[0], _m6[1]): return False, m_ + ",台指期量不夠"
            return ok_, m_
        if "浮平" in w:
            cf = self.fp_cfg().get(p.get("sub"))
            if not cf: return True, "沒設浮平"
            b = p.get("fp_best") if p.get("fp_best") is not None else self.prot_get(p, "fp_best")
            return rc.fp_now(d, ent, b, px, cf[0], cf[1])
        if re.search(r"停損", w) and p.get("sl"): return (px - p["sl"]) * d <= 0, f"現價 {px:g} / 停損 {p['sl']}"
        if not x: return True, "通知沒有出場價"
        better = (px - x) * d > 0
        return (not better), f"判別式自己的出場,看現價 {px:g} {'比' if better else '沒比'}通知出場價 {x:g} 有利"

    def sig_age(self, t):
        """通知時間 t(HH:MM 台灣)離現在幾分鐘;沒有 / 看不懂回 None"""
        ms = minutes_of(t) if t else None
        if ms is None:
            return None
        n = self.now(); return n.hour * 60 + n.minute - ms

    def on_signal(self, it):
        # 2026-11-02 13:53 使用者選「標未交易 不寫原因」:進場訊號沒變成程式的部位(太晚、超額、強平過、額度不夠、已有部位…)→ 記「代碼|判別式|訊號那根」,
        #   手機問部位(?trade=pos)時一起給,訊息欄那張進場卡和之後同一筆的平倉卡標「未交易」;送了單但沒成交(放棄)也記
        title, body, kind = it.get("title", ""), it.get("body", ""), it.get("kind", "")
        code = code_of(title) if kind in ("long", "short") else None
        before = self.positions.get(code) if code else None
        seen0 = (it.get("_k") or (it.get("t", "") + title)) in self.seen and not it.get("_ovgo")   # 2026-12-07 超額讓位後再進:同一則通知再走一次
        self._ov_held_now = False
        cap = []; lg = self.log; t_seen = time.time()
        if code and self.primed and not seen0: self.log = lambda m, *a, _lg=lg: (cap.append(str(m)), _lg(m, *a))[1]   # 2026-11-13 記下不進場原因(給通知標「未進場」)
        try: self._on_signal(it)
        finally: self.log = lg
        if code and self.primed and not seen0 and not self._ov_held_now:   # 超額單讓位中:等真的進 / 不進再記
            after = self.positions.get(code)
            sk = self.sig_key(code, judge_of(body), body)
            if after is not None and after is not before:
                after["sigkey"] = sk; self.traded_keys.add(sk); self.skipped.discard(sk)
            elif sk not in self.traded_keys:   # 同一個訊號(本機 + 雲端各來一次)已經進場過的不算未交易
                self.skipped.add(sk)
            # 2026-11-13 11:20 使用者選 A(和益在不管名單沒進場,手機卻跳「進場」):每個新的進場訊號記下有沒有進場 + 原因,
            #   中繼寫到 engine_data/verdict_<日期>.jsonl,電腦引擎推雲端前等它(最多幾秒),沒進場的通知改寫「未進場:原因」
            if it.get("_k"):
                ok = after is not None and after is not before
                self.__dict__.setdefault("verdicts", []).append({"_k": it["_k"], "ok": ok, "why": "" if ok else why_short(title, cap)})
                # 2026-11-13 14:30 延遲紀錄:引擎推出(ts)→ 中繼讀到(seen)→ 送單(sent)→ 第一筆成交(ff,回報晚到也會補上:記的是委託本身)
                try:
                    if len(self.__dict__.setdefault("lat_rec", {})) < 400:
                        self.lat_rec[it["_k"]] = {"code": code, "ts": it.get("ts"), "seen": round(t_seen, 3), "ok": ok, "o": (after.get("order") if ok else None)}
                except Exception: pass

    def lat_rows(self):
        """2026-11-13 14:30 延遲紀錄(給中繼每分鐘備份到雲端):每個進場訊號各階段的時間(epoch 秒)"""
        out = []
        for k, r in list(getattr(self, "lat_rec", {}).items()):
            o = r.get("o") or {}
            out.append({"k": k, "code": r["code"], "ts": r.get("ts"), "seen": r["seen"], "ok": r["ok"], "sent": round(o["at"], 3) if o.get("at") else None, "ff": round(o["ff"], 3) if o.get("ff") else None})
        return out

    def sig_key(self, code, judge, body):
        mb = RE_BAR.search(body or "")
        return f"{code}|{judge or ''}|{mb.group(1) if mb else ''}"

    def mark_skip(self, p):
        if p and p.get("sigkey"): self.traded_keys.discard(p["sigkey"]); self.skipped.add(p["sigkey"])

    def _on_signal(self, it):
        if not self.primed:                                       # 2026-10-29 稽核 #1:還沒成功讀過一次通知 → 什麼都不做(也不標看過)
            return
        k = it.get("_k") or (it.get("t", "") + it.get("title", ""))
        if k in self.seen and not it.get("_ovgo"):
            return
        self.seen.add(k)
        title, body, kind = it.get("title", ""), it.get("body", ""), it.get("kind", "")
        code = code_of(title)
        if not code:
            return
        judge = judge_of(body)
        # 平倉通知:同一檔、同一份判別式(強三跟判三)、持倉中 → 出場
        if kind in EXIT_KINDS:
            if re.search(r"·\s*已強平\s*·", body):   # 2026-11-04 強平過的部位,引擎照算的虛擬出場(只給看盤版看)→ 不理(強平後又強制進場 / 元大手動的部位不能被它平掉)
                return
            w = self.over_wait.get(code)
            if w and (judge is None or judge == w["judge"] or (w["judge"] in ("強三", "元三") and judge == "判三")):
                self.over_wait.pop(code, None); self.log(f"[交易] {code} 超額等補進場取消:{w['judge']} 已發平倉通知")
            h = self.ov_hold.get(code)
            if h and (judge is None or judge == judge_of(h["it"].get("body", ""))):
                self.ov_hold.pop(code, None); self.log(f"[交易] {code} 超額單讓位中取消:已發平倉通知")
            w = self.late_wait.get(code)
            if w and (judge is None or judge == w["judge"]):
                self.late_wait.pop(code, None); self.log(f"[交易] {code} 太晚了等補進場取消:{w['judge']} 已發平倉通知")
            p = self.positions.get(code)
            # 2026-11-24 使用者選 B(「停利停損沒走選 B」):判別式部位的停利 / 停損 / 沒走已經由中繼照元大成交均價自己算(sig_rebase / 沒走自己盯),
            #   引擎照「訊號價」算的這三種出場通知不理(不然訊號價比較近時會比使用者要的早平);其他引擎出場(移平、總平、反轉平、超6.5%、判別式自訂出場、13:20)照收
            if (p and p.get("px_sig") and (p.get("tp_sig") or p.get("sl_sig")) and not p.get("forced") and not p.get("over3")
                    and p.get("judge") not in (MANUAL, FORCED) and self.exit_match(p, judge)):
                mx = re.search(rf"{re.escape(code)}\s+(?:出場[^:]*:\s*)?(停利|停損|沒走)", title or "")
                if mx and not RE_IRON_EXIT.search(title or ""):
                    if mx.group(1) != "沒走" or p.get("judge") in self.nm_judges:   # 沒走:只有中繼自己有盯的判別式才不理
                        self.log(f"[交易] {code} {p['judge']} 引擎照訊號價的「{mx.group(1)}」通知不理(停利 {p.get('tp')} / 停損 {p.get('sl')} 照成交均價 {p.get('entry')} 由中繼自己判斷):{title}")
                        return
            p = self.positions.get(code)
            if p and (self.exit_match(p, judge) or (p.get("over3") and judge and judge == p.get("judge0") and RE_IRON_EXIT.search(title or ""))):   # 2026-11-12 00:20 使用者「加」:超額補進場(記強三)的部位,原判別式的鐵律平倉通知(超 6.5% / 總平 / 移平)也照平;一般停利停損照判三
                if p["state"] == HOLDING:
                    _lw = self.late_exit_why(p, title, body, judge)
                    if _lw:   # 2026-12-07 🔓→🔒 使用者「所有的平倉 … 觸發到執行 都要再檢查條件是否全部成立」「都要改」:晚到的平倉通知,現價已經比通知的出場價對部位有利 → 先不平,每輪再看
                        self.__dict__.setdefault("late_exits", {})[code] = {"title": title, "x": _lw[0], "judge": judge, "rk": _lw[2], "t": _lw[3]}; self.save_state()
                        self.log(f"[交易] {code} 平倉通知晚到({_lw[1]})→ 先不平,每輪再算、成立再平;停利 / 停損 / ±6.5% / 13:20 照管:{title}")
                        return
                    self.exit_pos(p, "手機平倉通知:" + title, self.last_px.get(code, p["entry"]))
                elif p["state"] == ENTERING:
                    # 2026-10-29 稽核 #2:進場單還沒回報就來了平倉通知 → 記下來,進場成交轉持倉時馬上平(原本整則丟掉)
                    p["exit_pending"] = "手機平倉通知:" + title
                    self.log(f"[交易] {code} 進場中收到平倉通知 → 等進場成交後馬上平倉")
                # 平倉中:已經在平,不理
            return
        if kind not in ("long", "short"):
            return
        _rk = rs_key(judge, body)   # 2026-12-06 🔓→🔒 主導$ 只做前 14 個(放在超額 / 太晚補之前:不做的判別式也不記著等補)
        if _rk and _rk in getattr(self, "skip_rs", ()):
            self.log(f"[交易] 不進場 {title}:主導$ 不做{_rk}" + ("(極端日)" if _rk == "七2" else "") + "(只做前 14 個判別式)"); return
        if kind == "short" and self.noshort.get(code):
            self.log(f"[交易] 不進場 {title}:{self.noshort[code]},今天這檔不能空"); return
        if re.search(r"·\s*超額\s*·", body):                   # 2026-11-11 23:05 使用者「全改」(第三輪) 2:超額訊號一樣要在時段內(訊號那根 09:30~12:30、收到 ≤ 12:32)才記著等補
            mb = RE_BAR.match(body or ""); bar = (mb.group(1).zfill(5) if mb else "")
            _gh = judge == "判十" and "開高走低" in body   # 2026-12-05 十2 鐵律 ③ 例外 09:01~09:29
            if (_gh and ((bar and not (GH_FROM <= bar <= GH_TO_SIG)) or not (GH_FROM <= self.hm() <= GH_TO_RECV))) or (not _gh and ((bar and not (self.j_from <= bar <= IRON_TO)) or not (self.j_from <= self.hm() <= self.j_to))):
                self.log(f"[交易] 不進場 {title}:超額訊號不在進場時段(訊號 {bar or '?'}、現在 {self.hm()};鐵律 ③ {self.j_from}~{IRON_TO}),不記著補"); return
        if re.search(r"·\s*超額\s*·", body):                   # 2026-12-07 🔓→🔒 使用者「解鎖 改 用同時1檔的版本 … 超額要讓位」:持倉不足 4 檔、沒有其他超額 → 先讓一般訊號 OV1_YIELD_S 秒再進 1 張
            mp0 = RE_PX_END.search(title); ow = self.ov1_why(code, num(mp0.group(1)) if mp0 else 0)
            if not ow and code not in self.ov_hold:
                self.ov_hold[code] = {"it": dict(it), "at": self.now().timestamp()}; self._ov_held_now = True
                self.log(f"[交易] {code} 超額單:判別式持倉 {self.auto_count()} 檔(< {OV1_K})、沒有其他超額 → 先讓一般訊號 {OV1_YIELD_S} 秒,再進 1 張(一張 ≤ {OV1_CAP:,.0f})"); return
            if ow != "超額單關閉": self.log(f"[交易] {code} 超額單不能直接進:{ow or '已在讓位等'}")
        if re.search(r"·\s*超額\s*·", body):                   # 2026-10-30 使用者「超過限額的股票 … 只是註記“超額”不交易」:只通知,要做請用手機強制進場
            self.log(f"[交易] 不進場 {title}:超額(一張就超過多空上限),只通知;要做請用強制進場")
            tpsl = RE_TPSL.search(body); mp = RE_PX_END.search(title)
            if self.over_redo and self.cap > 0 and tpsl and mp and code not in self.positions:
                m0 = minutes_of(it.get("t")) if it.get("t") else None
                if m0 is None: n_ = self.now(); m0 = n_.hour * 60 + n_.minute
                m1 = min(m0 + int(self.over_min), OVER_END_M)   # 2026-11-26 使用者「全改」(稽核 7)「超額補進有10分鐘 所以應該12.39分.59秒止」:最晚 12:39:59   # 2026-11-11 22:22 使用者「超額 補進 照程式最初發布時間為準的10分鐘內 10分鐘後自動取消 假設12.29發布 12.39即失效」
                self.over_wait[code] = {"it": dict(it), "judge": judge, "kind": kind, "px": num(mp.group(1)), "tp": num(tpsl.group(1)), "sl": num(tpsl.group(2)),
                                        "until_hm": f"{m1 // 60:02d}:{m1 % 60:02d}"}
                self.log(f"[交易] {code} 超額先記著:現價回到一張 ≤ 多空上限 {self.cap:,.0f} 時補進場(停利 {num(tpsl.group(1))} / 停損 {num(tpsl.group(2))})")
            return
        age = self.sig_age(it.get("t"))
        if age is not None and age > self.sig_max_age and not it.get("_late"):   # 太晚補進場:原訊號本來就舊了,時間由 late_redo_min 管          # 2026-10-29 稽核 #1:太舊的進場通知(例如重開 / 讀取延遲才看到)不進
            self.log(f"[交易] 不進場 {title}:通知時間 {it.get('t')} 已經過 {age:.0f} 分鐘(上限 {self.sig_max_age:g},TRADE_SIGNAL_MAX_AGE_MIN)"); return
        mb_ = RE_BAR.match(body or ""); self._bar_now = mb_.group(1).zfill(5) if mb_ else ""   # 2026-11-11 23:05 使用者「全改」(第三輪) 8
        self._gh_now = judge == "判十" and "開高走低" in (body or "")   # 2026-12-05 十2(開高走低):鐵律 ③ 例外 09:01~09:29
        why = self.can_enter(code, judge, kind, over=bool(it.get("_over") or it.get("_late")))
        if why:
            self.log(f"[交易] 不進場 {title}:{why}"); return
        # 2026-10-30 11:08(實際時間)使用者「2道都做」第 2 道:送單前最後一關 — 電腦開盤前向證交所 / 櫃買查的今天資格(elig.py),
        #   處置股 / 注意股 / 不可現股當沖 / 做空但暫停先賣後買 → 不進場(名單再怎麼漏也進不了單;沒有複檢檔就不擋)
        try:
            import elig; eb = elig.blocked(code, kind)
        except Exception as e_: eb = f"缺資料:資格複檢(讀取失敗 {e_!r})"[:80]   # 2026-11-26 缺資料改擋:原本讀不到 = 不擋
        if not eb: eb = self.elig_missing()   # 2026-11-26 缺資料改擋:今天沒有複檢檔(原本「沒有複檢檔就不擋」)→ 不進
        if eb:
            self.log(f"[交易] 不進場 {title}:{eb}(電腦開盤前複檢)"); return
        mb = RE_BAR.search(body); ekey = f"{code}|{judge}|{mb.group(1)}" if mb else None
        if ekey and ekey in self.entered_keys:                  # 2026-10-29 稽核 #3:同一個訊號(代碼 + 判別式 + K 棒時間)換了發送分鐘重送 → 不再進
            self.log(f"[交易] 不進場 {title}:同一個訊號({ekey})今天已經進場過"); return
        tpsl = RE_TPSL.search(body); mp = RE_PX_END.search(title); px_sig = num(mp.group(1)) if mp else 0
        if not tpsl or not px_sig:
            self.log(f"[交易] 不進場 {title}:通知裡找不到進場價 / 停利 / 停損"); return
        tp_sig, sl_sig = num(tpsl.group(1)), num(tpsl.group(2))
        if not ((sl_sig < px_sig < tp_sig) if kind == "long" else (tp_sig < px_sig < sl_sig)):   # 2026-10-29 稽核 #7:價格順序不合理(解析錯 / 通知錯)不進
            self.log(f"[交易] 不進場 {title}:停利 {tp_sig} / 進場 {px_sig} / 停損 {sl_sig} 順序不合理({'做多要 停損<進場<停利' if kind == 'long' else '做空要 停利<進場<停損'})"); return
        last = self.last_px.get(code)
        if not last:
            self.log(f"[交易] 不進場 {title}:缺資料:逐筆(還沒收到 {code} 的元大即時價)"); return
        _pa = self.px_age(code)   # 2026-11-26 缺資料改擋:最後一筆價太舊(逐筆斷了)→ 不拿舊價判斷 ±5% / 離訊號價,不進
        if _pa is not None and _pa > self.tick_stale:
            self.log(f"[交易] 不進場 {title}:缺資料:逐筆({code} 最後一筆即時價是 {_pa:.0f} 秒前,超過 {self.tick_stale:g} 秒)"); return
        if not it.get("_over") and abs(last - px_sig) / px_sig * 100 > self.max_dev:   # 超額補進場:本來就是價格變了才補,不看離訊號價多遠(停利 / 停損之間另外檢查)
            self.log(f"[交易] 不進場 {title}:現價 {last} 離訊號價 {px_sig} 超過 {self.max_dev}%(太晚了)")
            if self.late_redo_min > 0 and not it.get("_late") and code not in self.positions:
                m0 = minutes_of(it.get("t")) if it.get("t") else None   # 2026-11-11 22:23 使用者「12.超額 補進 照程式最初發布時間為準的10分鐘內 10分鐘後自動取消」:太晚補進場也照原訊號發布時間 + 10 分鐘
                if m0 is None: n_ = self.now(); m0 = n_.hour * 60 + n_.minute
                m1 = min(m0 + int(min(self.late_redo_min, 10)), OVER_END_M)   # 2026-11-26 使用者「全改」(稽核 7):最晚 12:39:59
                self.late_wait[code] = {"it": dict(it), "judge": judge, "kind": kind, "px": px_sig, "tp": tp_sig, "sl": sl_sig, "until": time.time() + self.late_redo_min * 60,
                                        "until_hm": f"{m1 // 60:02d}:{m1 % 60:02d}"}
                self.log(f"[交易] {code} 太晚了先記著:{self.late_redo_min:g} 分鐘內現價回到 {px_sig} ±{self.max_dev:g}% 且沒碰停利 {tp_sig} / 停損 {sl_sig} → 自動補進場")
            return
        ref_e = self.ref_of(code) or 0
        if self.ent_pct > 0 and not ref_e > 0:   # 2026-11-11 16:28 鐵律檢查(使用者「檢查 鐵律」→「改」):沒有昨收就沒辦法確認 ±5%(也沒有 6.5% 保護)→ 不進
            self.ref_ask(code)   # 2026-11-26 缺資料改擋:順便請中繼背景查證交所昨收(下一個訊號就有)
            self.log(f"[交易] 不進場 {title}:缺資料:昨收(還沒有 {code} 的昨收,沒辦法確認鐵律 ±{self.ent_pct:g}%)"); return
        lim = OV1_CAP if it.get("_ovgo") else self.cap_lim()   # 2026-12-07 超額單:一張上限 40 萬   # 2026-11-11 21:34 使用者「一定要在主導機的多空限額裡面才能交易」:一張超過主導機多空上限 = 超額,不進(原本只看通知有沒有標「超額」)
        pck = last if it.get("_over") else max(last, px_sig)   # 超額補進場:本來就是現價回到上限內才補,看現價
        if lim > 0 and pck * 1000 > lim + 1e-6:
            self.log(f"[交易] 不進場 {title}:一張 {pck * 1000:,.0f} 超過多空上限 {lim:,.0f}(超額,鐵律 ⑤)"); return
        # 2026-11-11 14:17 使用者「做多做空都一樣 解鎖 全改」:現價離昨收超過 ±TRADE_ENTRY_PCT(5)% 不進
        _d = 1 if kind == "long" else -1
        if self.ent_pct > 0 and ref_e > 0 and self.pct_bad(_d, last / ref_e - 1, self.ent_pct):
            self.log(f"[交易] 不進場 {title}:現價 {last} 離昨收 {ref_e} {(last / ref_e - 1) * 100:+.2f}%,{self.pct_txt(_d, self.ent_pct)}"); return
        if not ((sl_sig < last < tp_sig) if kind == "long" else (tp_sig < last < sl_sig)):   # 2026-11-08 15:57 使用者「改」:現價已經碰到停利 / 停損就不進(太晚 / 超額補進場本來就有這關)
            self.log(f"[交易] 不進場 {title}:現價 {last} 已不在停利 {tp_sig} / 停損 {sl_sig} 之間"); return
        d = 1 if kind == "long" else -1
        price = shift(last, self.slip * d)                     # 買進往上讓、賣出往下讓
        # 2026-11-22 使用者(判別式聊天轉達)「訊號在 ±5% 內,降二檔不管有沒有超出 ±5% 都算」:±5% 只看現價(上面那關),委託價(現價讓 2 檔)不再檢查 ±5%
        #   (原 2026-11-11 22:44「讓 2 檔超過就不進」→ 同日 21:57 改掛界線價 → 再改成照讓 2 檔送單)
        if lim > 0 and price * 1000 > lim + 1e-6:   # 2026-11-11 23:06 使用者「全改」(第三輪) 6:一張上限也看委託價(現價讓 2 檔)
            self.log(f"[交易] 不進場 {title}:委託價 {price} 一張 {price * 1000:,.0f} 超過多空上限 {lim:,.0f}(超額,鐵律 ⑤)"); return
        lots = self.lots_for(max(px_sig, price))   # 2026-11-11 22:44 使用者「全改」 10:張數分級照訊號價和委託價較高的算(金額不超過 16 萬 / 25 萬)   # 2026-11-11 14:49 張數分級   # 原 max(1, int(self.cap // (px_sig * 1000)))   # 2026-10-30 張數照多空上限(訊號價算,和通知上的張數一樣)
        if it.get("_over") and self.cap > 0: lots = self.lots_for(max(last, price))
        if it.get("_ovgo"): lots = 1   # 2026-12-07 超額單固定 1 張   # 超額補進場:照現價(和委託價較高的)算張數
        if self.max_amount > 0:                                 # 2026-10-27 一天成交總金額上限(買 + 賣都算):剩的額度夠幾張就掛幾張
            hold = self.hold_reserve(); lu = self.lu_of(code, price); pend = self.pend_reserve()
            room = self.max_amount - self.amount_today - hold - pend   # 2026-11-02 照元大:持倉的部位先用漲停價扣贖回額度;2026-11-08 手動預掛還掛著的也先扣
            fit = int(room // ((price + lu) * 1000))                    #   新單每張 = 進場價 + 漲停價(元大一樣這樣先扣)
            if fit < 1:
                self.log(f"[交易] 不進場 {title}:今天成交 {self.amount_today:,.0f} + 持倉漲停預留 {hold:,.0f} + 預掛 {pend:,.0f},剩 {room:,.0f} 不夠 1 張(進場 {price} + 漲停 {lu};上限 {self.max_amount:,.0f})"); return
            if fit < lots:
                self.log(f"[交易] 額度只夠 {fit} 張(今天成交金額 {self.amount_today:,.0f} / 上限 {self.max_amount:,.0f}),{lots} 張改掛 {fit} 張"); lots = fit
        p = self.new_pos(code, d, judge, title, tp=tp_sig, sl=sl_sig)
        if it.get("_ovgo"): p["ov1"] = True   # 2026-12-07 超額單(在線時同時上限扣 1;停利停損照原判別式)
        if it.get("_over"):   # 2026-11-11 16:49 使用者「超額補進場 手動進場或加碼 強制進場 都受判三管轄」:超額補進場改由判三管(停利 / 停損照判三 %,成交後從實際均價算;記「強三」)
            p.update({"judge0": judge, "judge": FORCED, "tp_pct": self.y3_tp, "sl_pct": self.y3_sl, "over3": True})
        p["t_sig"] = (RE_BAR.match(body or "") and RE_BAR.match(body or "").group(1).zfill(5)) or it.get("t") or ""   # 2026-11-13 訊號時間(平倉卡部位鍵,和引擎同一把)
        if it.get("_late"): p["late"] = True                      # 2026-11-13 太晚補進場:成交後發一張補進場卡
        p["px_sig"] = px_sig                                       # 2026-10-31 改 C:補單前檢查現價離訊號價多遠
        p["tp_sig"], p["sl_sig"] = tp_sig, sl_sig                  # 2026-11-23 停利 / 停損照成交均價重算用(sig_rebase)
        if "判新" in (body or ""): p["sub"] = "三2"                  # 2026-11-24 判三第二套(判新)/ 判七第二套(極端日):標記,沒走等判三 / 判七專屬規則不套
        elif "極端" in (body or ""): p["sub"] = "七2"
        elif "空 大跌" in (body or ""): p["sub"] = "七3"   # 2026-11-25 判七第三套(大跌日順勢空)
        elif "恐慌翻紅" in (body or ""): p["sub"] = "六4"   # 2026-11-25 判六第四套(恐慌反轉翻紅做多):⑥ 移平不套
        elif "強回" in (body or ""): p["sub"] = "六5"   # 2026-11-28 #36 判六第五套(強勢股回檔做多):標記,鐵律照一般多單(⑥ 照套)
        elif "多 強勢" in (body or ""): p["sub"] = "六6"   # 2026-11-29 #45 判六第六套(強勢股做多・補空檔):標記,鐵律照一般多單(⑥ 照套)
        elif "多 強者" in (body or ""): p["sub"] = "六7"   # 2026-12-01 六7「強者恆強」:標記,鐵律照一般多單
        elif "急彈空" in (body or ""): p["sub"] = "一2"   # 2026-12-05 稽核:子判別式標記補齊(判一不在沒走名單,目前不影響)
        elif "開高走低" in (body or ""): p["sub"] = "十2"   # 2026-12-05 程式聊天室稽核(使用者「檢查 所有判別式的漏洞」):十2 漏標 → 被當判十套 45 分 0.3% 沒走,sim J102 沒有 TGNM → 標 sub 不套
        if "✓破" in (body or ""): p["fb"] = True   # 2026-12-05 稽核:判三假突破空單 sim 不走沒走(sim_day「假突破空單自己的出場(不走判三的 4.5% / 6.5% / 沒走 / OBV)」)
        p["no_max_move"] = False   # 2026-11-11 14:17 使用者「全改」:假突破空單也套 ±6.5%(進場已限 ±5%)   # 原 "✓破" in body   # 2026-10-28 使用者選「元大那邊對假突破空單不套 6.5%」:判三「假突破跌破 Ka 空」(通知帶「空✓破」)常在離昨收 +6.5% 以上才進場,不套 ±6.5% 強制平倉(停利 / 停損 / 13:20 / 手機平倉通知照舊)
        if ekey:
            self.entered_keys.add(ekey); self.save_state()      # 2026-10-29 稽核 #3:送單就記(沒成交也不再追同一個訊號)
        self.send(p, "進場", "B" if d > 0 else "S", lots, price, p["typ"])

    def carry_base(self):
        """2026-11-22 使用者選 B(留倉對帳):留倉部位前一天開倉的張數 {code: 有號張數(多 +、空 −)},當成元大今天成交之前的「期初部位」。
           只算寫明今天(或沒寫日期、還沒 done)的留倉;nofill = 開倉成交今天明細裡本來就有 → 不算(不然算兩次)。
           date 是今天、已經 done(回補過)的也算:今天的回補成交還在明細裡,要和它配成 0。檔案改了(時間不同)才重讀"""
        f = Path(self.cfg.get("TRADE_CARRY_FILE", str(Path(__file__).with_name("carry_positions.json"))))
        td = self.now().strftime("%Y-%m-%d")
        try: key = (td, f.stat().st_mtime_ns) if f.exists() else (td, None)
        except Exception: key = (td, None)
        cb = self.__dict__.get("_carry_base")
        if cb and cb[0] == key: return dict(cb[1])
        out = {}
        try:
            if key[1] is not None:
                for it in json.loads(f.read_text(encoding="utf-8")) or []:
                    try:
                        c = str(it["code"]); d = 1 if int(it["dir"]) > 0 else -1; n = int(it["lots"])
                        if n < 1 or it.get("nofill"): continue
                        if it.get("date") and it["date"] != td: continue
                        if not it.get("date") and it.get("done"): continue
                        out[c] = out.get(c, 0) + d * n
                    except Exception as e_: self.log(f"[交易] !! 留倉檔有一筆看不懂,跳過 {it!r}({e_!r})")
        except Exception as e: self.log(f"[交易] !! 讀留倉檔失敗 {e!r}(對帳先不加留倉期初部位)")
        out = {c: n for c, n in out.items() if n}
        self._carry_base = (key, out)
        return dict(out)

    def with_carry(self, trades):
        """2026-11-22 使用者選 B(留倉對帳):元大今天的成交前面加上留倉的期初部位(假的一筆成交,書號 CARRY、時間 00:00:00)
           → 對帳 / 複查 / 30 秒檢查 / 接回算的淨部位 = 留倉張數 + 今天成交(原本只看今天成交,留倉沒在不管名單 → 淨 0 → 兩次對帳後被當成「元大已經沒有這個部位」結束,
           之後沒有停損 / 13:20 平倉)。已經有 CARRY 那筆的(呼叫兩次)不再加"""
        trades = list(trades or [])
        if any(str(t.get("order_no", "")) == "CARRY" for t in trades): return trades
        cb = self.carry_base()
        if not cb: return trades
        ent = {}
        try:
            for it in json.loads(Path(self.cfg.get("TRADE_CARRY_FILE", str(Path(__file__).with_name("carry_positions.json")))).read_text(encoding="utf-8")) or []:
                ent.setdefault(str(it.get("code")), float(it.get("entry") or 0))
        except Exception: pass
        return [{"code": c, "bs": "B" if n > 0 else "S", "lots": abs(n), "price": ent.get(c) or 0.0, "time": "00:00:00", "order_no": "CARRY", "carry": True}
                for c, n in cb.items()] + trades

    def load_carry(self):
        """2026-11-11 20:55 使用者「和益 明天由程式繼續接管」:前一天沒沖掉、留在庫存的部位寫在 carry_positions.json
           [{"code","dir","lots","entry","typ","judge"}] → 開盤接成程式部位(判三停利 / 停損 % 從原進場價算,停損收到今天昨收 ±6.5%),
           照鐵律盯(停利 / 停損 / 6.5% / 總停損 / 移動停損利 / 13:20);平倉委託種類照檔案(和益借券 → 0 現股買回)。不掛元大條件單。"""
        try:
            f = Path(self.cfg.get("TRADE_CARRY_FILE", str(Path(__file__).with_name("carry_positions.json"))))
            if not f.exists(): return
            for it in json.loads(f.read_text(encoding="utf-8")) or []:
                c = str(it["code"]); d = int(it["dir"]); n = int(it["lots"]); e = float(it["entry"])
                if c in self.positions or n < 1: continue
                if it.get("done") or (it.get("date") and it["date"] != self.now().strftime("%Y-%m-%d")): continue
                rem = (self.__dict__.get("carry_rem") or {}).get(c)
                if rem is not None and not it.get("nofill"):   # 2026-11-22 使用者選 B(留倉對帳):重開接回時已經照「留倉 + 今天成交」算過 → 回補完了不再接(不再平);部分回補 → 只接剩下的張數
                    if rem == 0 or (rem > 0) != (d > 0):
                        self.log(f"[交易] 留倉 {c} 今天已經回補完(留倉 + 今天成交 = {rem:+d})→ 不再接回"); continue
                    if abs(rem) != n: self.log(f"[交易] 留倉 {c} 今天已經部分回補,元大剩 {abs(rem)} 張(原本 {n} 張)→ 接回剩下的"); n = abs(rem)   # done = 已經回補過(電腦重開也不會再接、再買)   # 2026-11-12 09:01 只接寫明「今天」的留倉(和益 11/12 回補過了,明天不再接、不再買)
                p = self.new_pos(c, d, FORCED, f"留倉接回 {c}", forced=True)
                p.update({"qty": n, "entry": e, "state": HOLDING, "t0": self.hm(), "tp_pct": self.y3_tp, "sl_pct": self.y3_sl, "carry": True, "carry0": 0 if it.get("nofill") else n, "judge0": it.get("judge", "")})   # 2026-11-12 09:25 nofill = 今天自己的成交(元大明細裡已經有)→ 複查不再加一次(不然和益會算成 2 張、平 2 張)
                if it.get("typ") is not None: p["typ"] = str(it["typ"])
                self.set_forced_tpsl(p, e); self.sub(p)
                self.log(f"[交易] 留倉接回 {c} {'多' if d > 0 else '空'} {n} 張 均價 {e}(委託種類 {p['typ']})→ 程式照判三 / 鐵律管:停利 {p['tp']} 停損 {p['sl']},13:20 前平掉")
                self.alert(f"↪ {self.name_of(c)} {c} 留倉部位交給程式", f"{'多' if d > 0 else '空'} {n} 張 均價 {e},停利 {p['tp']} / 停損 {p['sl']},13:20 前一定平掉")
        except Exception as ex:
            self.log(f"[交易] 留倉接回失敗 {ex!r}")

    def pct_bad(self, d, r, lim=None):
        """2026-11-25 使用者「統一定義 所有進場 做多範圍 -5%到+7% 做空範圍-7%到+5%」(程式 / 手動 / 強制進場一樣):r = 價 / 昨收 − 1;
           做多 −lim% ~ +ent_fav%、做空 −ent_fav% ~ +lim% 以外 = 不行"""
        lim = (self.ent_pct if lim is None else lim) / 100; fav = self.ent_fav / 100; e = 1e-11
        return (r < -lim - e or r > fav + e) if d > 0 else (r > lim + e or r < -fav - e)

    def pct_txt(self, d, lim=None):
        lim = self.ent_pct if lim is None else lim
        return f"做多範圍 −{lim:g}%~+{self.ent_fav:g}% 以外" if d > 0 else f"做空範圍 −{self.ent_fav:g}%~+{lim:g}% 以外"

    def man_pct_bad(self, d, r):
        """2026-11-25 🔓→🔒 使用者「手動進場 做多不受+5%限制 只受-5%限制 做空不受-5%限制 只受+5%限制」:手動進場鐵律 ① 只擋單邊
           做多:比昨收跌超過 ent_pct% 才擋(漲多少都可以);做空:比昨收漲超過 ent_pct% 才擋(跌多少都可以)。r = 價 / 昨收 − 1"""
        return self.pct_bad(d, r)   # 2026-11-25 改統一範圍(做多 −5%~+7%、做空 −7%~+5%)

    def man_pct_txt(self, d):
        return self.pct_txt(d)

    def man_iron_why(self, code, d, lots, price):
        """2026-11-12 11:40 手動新進場 / 加碼預掛(還沒成交)照鐵律先檢查:③ 09:30~12:30 ① 委託價離昨收 ±5% ⑤ 成交後整個部位張數分級 / 一張 25 萬 / 500 萬額度;
           回違反原因(空字串 = 沒違反)。不管名單(ignore_codes)裡的股票不檢查"""
        try:
            if not Trader.IRON_LOTS or code in self.ignore: return ""
            why = []; hm = self.hm(); ref = self.ref_of(code) or 0
            if not ref > 0 and getattr(self, "ref_need", None):   # 2026-11-26 富喬:名單外股票預掛時還沒有昨收 → 當場請中繼查(證交所),查到才能判 ①;2026-11-26 使用者「全改」(稽核 8):ref_need 只叫中繼背景查、不在交易鎖裡等(沒查到的預掛記在 _ph_ref,昨收來了 on_tick 再檢查)
                try: self.ref_need(code); ref = self.ref_of(code) or 0
                except Exception: pass
            px = float(price or 0) or float(self.last_px.get(code) or 0)
            p0 = self.positions.get(code)
            if p0 and p0["dir"] == d:   # 2026-11-12 11:55 「解鎖 改:只有手動加碼」:加碼預掛只看 500 萬額度
                return ""   # 2026-11-16 10:59 🔓→🔒 使用者「手動加碼 不受管500萬 跟25分級管束」→「解鎖 改」:手動加碼預掛不看鐵律 ⑤(500 萬額度、25 萬分級都不看);加碼金額照算進今天成交
            # 2026-11-16 12:30 🔓→🔒 使用者「手動進場 鐵律3,5,不能管 解鎖改」:手動進場不檢查 ③ 時間、⑤(一張 25 萬上限 / 分級張數 / 500 萬額度),只剩 ① ±5%;進場後元三管理照舊、金額照算進 500 萬(預掛也一樣)
            ex = self.mon_excluded(code, px, d)
            if ex: why.append(f"被監控排除({ex})")
            dm = self.man_data_why(code)   # 2026-11-26 缺資料改擋:資格複檢 / 選股規則檔沒有 → 原本不擋,改擋
            if dm: why.append(dm)
            if ref > 0 and px > 0 and self.man_pct_bad(d, px / ref - 1): why.append(f"價格離昨收 {(px / ref - 1) * 100:+.1f}%({self.man_pct_txt(d)})")
            elif ref > 0 and not px > 0: why.append("缺資料:即時價(市價預掛、還沒有元大即時價,① 沒辦法檢查)")   # 2026-11-26 缺資料改擋:原本沒價 = 不檢查 ①
            return "、".join(why)
        except Exception as e:
            self.log(f"[交易] 預掛鐵律檢查失敗 {e!r}"); return f"缺資料:鐵律檢查出錯({e!r})"[:80]   # 2026-11-26 缺資料改擋:原本出錯 = 不擋

    def man_data_why(self, code):
        """2026-11-26 缺資料改擋:手動新進場要用的資料(資格複檢檔、選股規則檔)缺哪一個;都有回空字串"""
        return self.elig_missing()   # 2026-12-11 13:23 使用者「像這種 只擋不能當沖的部分」:手動單不看選股 → 不需要選股規則檔

    def mon_excluded(self, code, px=0.0, d=0):
        """2026-12-11 13:23 使用者(所羅門 2359 掛空被「不合選股條件」取消)「像這種 只擋不能當沖的部分」:
           手動新進場只擋「今天不能當沖」—— 不可現股當沖;做空另擋不可先賣後買(元大會退單)。處置 / 注意 / 選股條件(量、K 棒、連續天數)都不擋。"""
        try:
            import elig; e = elig.load_today() or {}; c = str(code)
            if c in e.get("nodt", []): return "今天不可現股當沖"
            if d < 0 and c in e.get("noshort", []): return "今天不可先賣後買(暫停放空)"
        except Exception: pass
        return ""

    def mon_excluded_old(self, code, px=0.0):
        """2026-11-17 15:07 使用者「如果有這種 被監控排除的 一預掛就取消」(華邦電不可先賣、手動放空被元大退單):
           開盤前複檢排除監控的股票(處置 / 注意 / 不可現股當沖 / 不可先賣)→ 手動新進場做多做空都不接(預掛直接取消、成交了馬上平);回原因,可以做回空字串"""
        try:
            import elig; eb = elig.blocked(code, "short")
        except Exception: eb = ""
        return eb or self.sel_why(code, px)

    def sel_why(self, code, px=0.0):
        """2026-11-17 15:10 使用者「不合選股邏輯的也一預掛就取消,合乎的才補進監控」→「好」:照電腦引擎寫的 pool_today.json(sel / mon / R)判斷
           在監控 → 可以;名單裡沒選上 → 照引擎記的原因(空 = 合乎,只是名額沒排到 → 可以,成交後補進監控);
           名單外 → 只看得到的:4 碼普通股、價格範圍、金融保險、一檔跳動(振幅 / 成交量沒資料不擋)。讀不到檔 → 不擋"""
        try:
            c = str(code)
            if c in self.ignore: return ""
            import os as _os
            f = Path(_os.environ.get("ENGINE_DIR") or (Path(__file__).resolve().parent / "engine_data")) / "pool_today.json"
            mt = f.stat().st_mtime
            if getattr(self, "_sel_mt", None) != mt: self._sel_j = json.loads(f.read_text(encoding="utf-8")); self._sel_mt = mt
            j = self._sel_j or {}; R = j.get("R")
            if not R: return ""
            if c in set(map(str, j.get("mon") or [])): return ""
            sel = j.get("sel") or {}
            if c in sel: return f"不合選股條件:{sel[c]}" if sel[c] else ""
            if any(str(x.get("code")) == c and x.get("extra") for x in (j.get("pool") or [])): return ""   # 今天已補進監控的名單外股票
            if not re.fullmatch(r"[1-9]\d{3}", c): return "不合選股條件:非 4 碼普通股"
            if c.startswith("28") or c in ("5820", "5871", "5876", "5878", "5880", "6005", "6024", "2820"): return "不合選股條件:金融保險"
            p = float(px or 0) or float(self.last_px.get(c) or 0) or float(self.ref_of(c) or 0)
            if p > 0 and not (float(R["lo"]) <= p <= float(R["hi"])): return f"不合選股條件:價格 {p:g} 不在 {float(R['lo']):g}~{float(R['hi']):g}"
            if p > 0 and tick_size(p) / p * 100 > float(R.get("tick") or 99) + 1e-9: return "不合選股條件:一檔跳動太大"
            return ""
        except Exception: return ""

    def iron_manual(self, p, price, lots, what, fills=None):
        """2026-11-11 20:53 使用者「5.6不是沒做」(⑥ 元大 App 自己下的單也不能例外):手動進場 / 加碼成交後檢查鐵律
           ① 離昨收 ±5% ③ 09:30~12:30 ⑤ 張數分級(整個部位)/ 500 萬額度 —— 違反任何一項 → 推通知 + 整個部位馬上漲停 / 跌停平掉。回 True = 已平"""
        try:
            if not Trader.IRON_LOTS: return False
            why = []; hm = self.hm(); ref = self.ref_of(p["code"]) or 0
            if not ref > 0 and getattr(self, "ref_need", None):   # 2026-11-26 成交當下沒有昨收 → 當場請中繼查;還是沒有才記著等(_iron_retry);2026-11-26 使用者「全改」(稽核 8):ref_need 只叫中繼背景查、不在交易鎖裡等
                try: self.ref_need(p["code"]); ref = self.ref_of(p["code"]) or 0
                except Exception: pass
            if str(what).startswith("手動加碼"):   # 2026-11-12 11:55 使用者「手動加碼 不受鐵律進場管制 但是進場之後 就要接受程式管轄」→「解鎖 改:只有手動加碼」:加碼不看 ③ 時間 / ① ±5% / ⑤ 分級、一張 25 萬,只看 500 萬額度
                return False   # 2026-11-16 10:59 🔓→🔒 使用者「手動加碼 不受管500萬 跟25分級管束」→「解鎖 改」:手動加碼不檢查鐵律 ⑤(500 萬額度、25 萬分級);加碼張數併進部位,停利 / 停損 / 移平 / 6.5% / 總停損 / 13:20 照舊一起平;加碼金額照算進今天成交(程式新單照 500 萬扣)
            # 2026-11-11 22:20 使用者「手動依舊受程式管束」:併入 / 對帳接回 / 重開接回也檢查;fills = [(成交時間, 成交價)],時間看不懂的不看時間(重開接回不能拿現在時間誤判)
            if fills is None: fl = [(hm, price)]
            else:
                fl = []
                for t_, px_ in fills:
                    m_ = minutes_of(t_) if t_ else None
                    fl.append((f"{m_ // 60:02d}:{m_ % 60:02d}" if m_ is not None else None, float(px_ or 0)))
            # 2026-11-16 12:30 🔓→🔒 使用者「手動進場 鐵律3,5,不能管 解鎖改」:手動進場不檢查 ③ 時間、⑤(一張 25 萬上限 / 分級張數 / 500 萬額度),只剩 ① ±5%;進場後元三管理照舊、金額照算進 500 萬
            if not ref > 0 and not p.get("_iron_retry"):   # 2026-11-26 富喬:名單外股票成交當下還沒有昨收 → ① 先記著,昨收補上後(on_tick)再檢查一次
                p["_iron_retry"] = {"px": price, "lots": lots, "what": what, "fills": fills}; self.log(f"[交易] {p['code']} {what}:還沒有昨收,① 等昨收補上再檢查")
            ex = self.mon_excluded(p["code"], price, p["dir"]) if p.get("judge") == MANUAL else ""
            if ex: why.append(f"被監控排除({ex})")
            _ih = (IMP_NEW_LONG_HIGH if p.get("impn") else IMP_FAST_LONG_HIGH if p.get("imp_fast") else IMP_LONG_HIGH) + 0.5   # 2026-12-19 新多 +7%、速多 +6%(+ 追價 0.5%)
            _pb = (lambda d_, r_: not ((IMP_LONG_LOW - 0.5 <= r_ * 100 <= _ih) if d_ > 0 else (IMP_SHORT_LOW - 0.5 <= r_ * 100 <= IMP_SHORT_HIGH + 0.5))) if p.get("imp") else self.man_pct_bad   # 2026-12-19 範圍照改進版新上下限(兩邊各留追價 0.5%)   # 2026-12-14 01:33 使用者問「手動進場會被馬上平倉嗎」→ 查到:改進版拖曳進場成交後還照鐵律 ① ±5% 檢查,超過就整個平掉(12/13 15:27「解鎖 改」只改了進場前的 force_block)→ 改進版成交價照改進版範圍(做多 −9.5%~+7%、做空 ±7%)
            bad_p = [px_ for _, px_ in fl if ref > 0 and px_ > 0 and _pb(p["dir"], px_ / ref - 1)]   # 2026-11-25 手動進場 / 強制進場(使用者「強制進場也一樣」)同一套單邊
            if bad_p: why.append(f"成交價離昨收 {(bad_p[0] / ref - 1) * 100:+.1f}%({(f'改進版做多 {IMP_LONG_LOW - 0.5:g}%~+{(IMP_NEW_LONG_HIGH if p.get("impn") else IMP_LONG_HIGH) + 0.5:g}%(含追價 0.5%)' if p['dir'] > 0 else f'改進版做空 {IMP_SHORT_LOW - 0.5:g}%~+{IMP_SHORT_HIGH + 0.5:g}%(含追價 0.5%)') if p.get('imp') else self.man_pct_txt(p['dir'])})")
            if not why and p.get("judge") == MANUAL and not p.get("_dm_noted"):   # 2026-11-26 缺資料改擋:已經成交的手動單缺資料 → 只通知不平倉(使用者「只通知不平倉」)
                dm = self.man_data_why(p["code"])
                if dm:
                    p["_dm_noted"] = True; self.log(f"[交易] !! {p['code']} {what} {lots} 張:{dm} → 監控排除 / 選股檢查沒辦法做,只通知不平倉")
                    try: self.alert(f"🚨 {self.name_of(p['code'])} {p['code']} {what}{dm}", f"{lots} 張 @ {price}:監控排除 / 選股檢查沒辦法做;程式不會因此平倉,停利 / 停損 / ② / ⑥ / ④ 照常", self.miss_kind)
                    except Exception: pass
            if not why: return False
            w = "、".join(why); code = p["code"]
            if ex and len(why) == 1:
                # 2026-12-11 13:26 使用者「不可當沖的股票 … 成交了也會馬上平倉 你也無法平倉」:不能當沖的股票今天賣不掉 / 買不回 → 不送平倉單,
                #   交給使用者自己處理(加進不管名單:程式不管停損停利 / 13:20 / 對帳),發通知
                self.ignore.add(code); self.positions.pop(code, None)
                self.log(f"[交易] !! {code} 元大{what} {lots} 張 @ {price}:{w} → 今天不能當沖,程式沒辦法平倉,不接手、請自行處理")
                try: self.alert(f"🚨 {self.name_of(code)} {code} 今天不能當沖,程式無法平倉", f"{what} {lots} 張 @ {price}:{ex};程式不接手(不停損停利、不 13:20 平倉),請自行處理", "lv4")
                except Exception: pass
                return True
            self.log(f"[交易] !! {code} 元大{what} {lots} 張 @ {price} 違反鐵律({w})→ 整個部位 {p['qty']} 張馬上平掉")
            self.alert(f"⛔ {self.name_of(code)} {code} 手動單違反鐵律,已全部平倉", f"{what} {lots} 張 @ {price}:{w}")
            # 2026-11-25 09:36 使用者「查 台玻手動進場2次 這邊只有一次」(09:13 手動做多 1 張 @ 67.7 離昨收 +5.9% → 馬上平):違反鐵律的手動進場原本直接平掉、
            #   沒發進場卡 → 進場欄看不到這筆(平倉卡沒有對應的進場卡)。先補發進場卡(和一般元三進場同格式),再平倉;只是顯示,平倉照舊
            if what == "手動進場" and p.get("judge") in (MANUAL, FORCED) and not p.get("y3_posted"):
                try:
                    p["y3_posted"] = True; tc = self.hm(); p["y3_card"] = {"t": tc}; d = p["dir"]; tp, sl = p.get("tp") or 0, p.get("sl") or 0
                    self.post(f"{self.name_of(code)} {code} {'做多' if d > 0 else '做空'}進場 {float(price):.2f}",
                              f"{p.get('t0', tc)} 元大 · 停利 {tp:.2f} 停損 {sl:.2f} · {lots}張 · {p['judge']}", "long" if d > 0 else "short", t=tc)
                except Exception as e: self.log(f"[交易] 違反鐵律的手動進場補發進場卡失敗 {e!r}")
            # 2026-11-26 使用者「全改」(稽核 4):原本平倉單送不出去(元大沒登入)時例外被下面吞掉、違反就忘了 → 先記在部位上(iron_exit),
            #   送不出去由 on_tick / step 每 5 秒再送「鐵律」平倉,直到平倉中 / 平完
            p["iron_exit"] = w
            try: self.exit_pos(p, "鐵律", self.last_px.get(code, price), force_limit=True)
            except Exception as e: self.log(f"[交易] !! {code} 鐵律平倉單送不出去 {e!r} → 5 秒後再送")
            return True
        except Exception as e:
            self.log(f"[交易] 鐵律檢查手動單失敗 {e!r}"); return False

    def iron_resend(self, p):
        """2026-11-26 使用者「全改」(稽核 4):違反鐵律的部位平倉單沒送出去 → 每 5 秒再送一次(持倉中才送)"""
        if p.get("iron_exit") and p["state"] == HOLDING and time.time() - p.get("_xfail", 0) > 5:
            try: self.exit_pos(p, "鐵律", self.last_px.get(p["code"], p["entry"]), force_limit=True)
            except Exception as e: self.log(f"[交易] !! {p['code']} 鐵律平倉單還是送不出去 {e!r} → 5 秒後再送")
            return p["state"] != HOLDING
        return False

    def slvol(self):
        """2026-11-27 使用者「解鎖 改 4%」:個股停損加量能 + 硬停。引擎載入私人庫 rs_env 時把 SLVOL(倍數:分鐘:硬停%)寫進 engine_data/iron_flags.json;
           沒有這個檔 / 沒有 slvol(判別式聊天還沒合 main)= 不開 → 停損照舊。60 秒重讀一次。回傳 (倍數, 分鐘, 硬停%) 或 None"""
        v, at = self._slv
        if time.time() - at < 60: return v
        v = None
        try:
            j = json.loads(self.flag_file().read_text(encoding="utf-8")) or {}
            x = str(j.get("slvol") or "").split(":")
            if x and x[0] and float(x[0]) > 0: v = (float(x[0]), int(float(x[1])) if len(x) > 1 else 15, float(x[2]) if len(x) > 2 else 4.0)
        except Exception: v = None
        if v != self._slv[0]: self.log(f"[交易] 停損加量能:{'開(台指期量 ≥ ' + format(v[0], 'g') + ' 倍才停、無量續抱、硬停 ' + format(v[2], 'g') + '%)' if v else '關(停損照舊)'}")
        self._slv = (v, time.time()); return v

    def mt6vol(self):
        """2026-11-27 #20 使用者「解鎖 改」:⑥ 移動停損利加量能(引擎寫 iron_flags.json 的 mt6vol = 倍數:分鐘);沒有 = 關 → (倍數, 分鐘) 或 None"""
        c = getattr(self, "_mt6", (None, 0.0))
        if time.time() - c[1] < 60: return c[0]
        v = None
        try:
            x = str((json.loads(self.flag_file().read_text(encoding="utf-8")) or {}).get("mt6vol") or "").split(":")
            if x and x[0] and float(x[0]) > 0: v = (float(x[0]), int(float(x[1])) if len(x) > 1 else 15)
        except Exception: v = None
        if v != c[0]: self.log(f"[交易] ⑥ 移平加量能:{'開(台指期量 ≥ ' + format(v[0], 'g') + ' 倍才移平)' if v else '關(照舊)'}")
        self._mt6 = (v, time.time()); return v

    def flag_file(self):
        return Path(os.environ.get("ENGINE_DIR") or (Path(__file__).resolve().parent / "engine_data")) / "iron_flags.json"

    def sl_vol_ok(self, hm, ratio, win):
        """台指期近 win 分 1 分 K 量合計(不含 t−win、含 t)≥ 前 10 個交易日同時段平均 × ratio(rs_env.vrv_vol_ok 同一套,讀中繼寫的 kline_futures/TXF/<日期>.csv);
           缺資料(今天的檔沒有 / 最後一根離現在 > 3 分 / 前面 0 天)→ True(照舊停損)"""
        try:
            day = self.now().strftime("%Y-%m-%d")
            mi = lambda t: int(t[:2]) * 60 + int(t[3:5]); t1 = mi(hm); t0 = t1 - win
            def rd(d):
                f = self.txf_dir / f"{d}.csv"; k = (d, f.stat().st_mtime if f.exists() else 0)
                if k not in self._slvv:
                    m = {}
                    try:
                        with open(f, encoding="utf-8") as fh:
                            for r in csv.DictReader(fh):
                                if r.get("date") == d and r.get("volume") not in (None, ""): m[r["time"][:5]] = float(r["volume"])
                    except Exception: pass
                    self._slvv = {kk: vv for kk, vv in self._slvv.items() if kk[0] != d}; self._slvv[k] = m
                return self._slvv[k]
            T = rd(day)
            if not T or t1 - mi(max(T)) > 3: return True
            prev = sorted(f.stem for f in self.txf_dir.glob("????-??-??.csv") if f.stem < day)[-10:]
            P = [m for m in (rd(x) for x in prev) if m]
            if not P: return True
            sw = lambda m: sum(v for t, v in m.items() if t0 < mi(t) <= t1)
            avg = sum(sw(m) for m in P) / len(P)
            return avg <= 0 or sw(T) >= avg * ratio - 1e-9
        except Exception: return True

    def _oco_sl0(self, p):
        """元大條件單的停損價:停損加量能開著、判別式部位 → 掛硬停價(進場均價 ∓ 硬停%,再收到 ±6.5% 線);一般停損改由程式盯(量夠才停)+ 引擎平倉通知"""
        if self.imp_fixed(p): return p["sl"]   # 2026-12-15 00:52 改進版做空停損 3% 不套無量暫緩 → 條件單就掛 3%(再收到漲停 − 3 檔)
        try:
            v = self.slvol(); e = float(p.get("entry") or 0)
            if v and e > 0 and (str(p.get("judge") or "").startswith("判") or p.get("judge") in (MANUAL, FORCED)) and p.get("sl"):   # 2026-12-07 元三 / 強三停損也加量能 → 條件單一樣掛硬停價
                d = p["dir"]; h = px_tick(e * (1 - d * v[2] / 100), e); h = self.cap_sl(p["code"], d, p.get("judge"), h)
                return min(h, p["sl"]) if d > 0 else max(h, p["sl"])   # 不比原停損還近
        except Exception: pass
        return p["sl"]

    def mc_fill(self, code):
        """從中繼本機 1 分 K(bars_yuanta/<今天>.csv)補 self._mc[code] 沒有的分鐘收盤(只補今天、現在以前,留最後 60 分鐘)"""
        try:
            day = self.now().strftime("%Y-%m-%d"); now = self.hm()
            f = self.bars_dir / f"{day}.csv"
            if not f.exists(): return 0
            mc = self._mc.setdefault(code, {}); n = 0
            with open(f, encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r.get("code") == code and r.get("date") == day and r.get("time", "")[:5] < now and r["time"][:5] not in mc:
                        mc[r["time"][:5]] = float(r["close"]); n += 1
            for k_ in sorted(mc)[:-60]: mc.pop(k_, None)
            if n: self.log(f"[交易] {code} 改進版:從中繼 1 分 K 補回 {n} 分鐘收盤(重開後 Kb 不用再等 33 分鐘)")
            return n
        except Exception as e: self.log(f"[交易] {code} 補分 K 失敗 {e!r}"); return 0

    def imp_fixed(self, p):
        """改進版固定出場(停損 3% / 停利 4% / 13:20,不套無量暫緩、④、⑥、改進版出場):做空,或 2026-12-16 新進場多(impn)"""
        return bool((p.get("imp") or p.get("impx")) and (p.get("dir", 1) < 0 or p.get("impn")))

    def fix_sl_pct(self, p, m, c):
        """2026-12-15 01:53 使用者「全修正」(停損漏洞 2):接回強制部位讀不到停損 %(狀態檔壞 / 沒存到)→ 先套 2%(改進版做空 3% / 停利 4%)並推高優先通知"""
        try:
            if p.get("sl_pct"): return
            if m.get("imp") and (p.get("dir", 1) < 0 or m.get("impn")): p["tp_pct"], p["sl_pct"] = (p.get("tp_pct") or (IMP_SHORT_TP_S if p.get("dir", 1) < 0 else IMP_SHORT_TP)), IMP_SHORT_SL   # 2026-12-19 做空停利 6%、新多 4%
            else:
                p["sl_pct"] = IMP_HARD_SL
                if m.get("imp") and p.get("dir", 1) > 0 and not p.get("tp_pct"): p["tp_pct"] = IMP_LONG_TP   # 2026-12-17 原多停利 4.5%
            self.log(f"[交易] !! 接回 {c}:狀態檔沒有停損 %,先套 {p['sl_pct']:g}%")
            self.alert(f"⚠ 接回 {self.name_of(c)} {c} 沒有停損設定", f"狀態檔讀不到,先套停損 {p['sl_pct']:g}%,請在元大確認", "lv4")
        except Exception: pass

    def oco_tp(self, p):
        """2026-12-15 00:00 使用者「解鎖改」(改進版也要掛條件單):條件單的停利價;改進版沒有固定停利 → 做多掛漲停價、做空掛跌停價(碰到才觸發,等於只守停損)"""
        if p.get("tp"): return p["tp"]
        if p.get("imp") or p.get("impx"):
            ref = self.ref_of(p["code"]) or p.get("ref") or 0
            return (limit_up(ref) if p["dir"] > 0 else limit_down(ref)) or 0.0
        return p.get("tp")

    def oco_sl(self, p):
        """2026-12-15 00:00 使用者「解鎖改」(防跌停鎖死):改進版的元大條件單停損價不低於跌停 + 3 檔(做空不高於漲停 − 3 檔)"""
        h = self._oco_sl0(p)
        try:
            if (p.get("imp") or p.get("impx")) and h:
                g = final_guard(self.ref_of(p["code"]) or p.get("ref") or 0, p["dir"])   # 2026-12-19 條件單停損也不超過最終停損 ±9%
                if g: h = max(h, g) if p["dir"] > 0 else min(h, g)
        except Exception: pass
        return h

    def cap_sl(self, code, d, judge, sl):
        """2026-11-11 14:57 使用者「缺口 一樣要跟剛剛設定的進出場範圍一樣」:判別式部位的停損價不超過昨收 ±強平線(6.5%),
           元大條件單也掛在這條線上(電腦斷線時一樣在 6.5% 停損);做空往下取、做多往上取到升降單位"""
        try:
            if not sl or not (str(judge or "").startswith("判") or judge in (MANUAL, FORCED)): return sl   # 2026-11-11 15:36 元三 / 強三也收
            ref = self.ref_of(code) or 0
            mm = self.man_move if judge in (MANUAL, FORCED) and self.man_move > 0 else self.j7_move if judge in ("判七", "判四", "判五") and self.j7_move > 0 else self.max_move
            if ref <= 0 or mm <= 0: return sl
            v = ref * (1 - d * mm / 100); t = tick_size(v)
            lim = round(math.floor(v / t + 1e-6) * t if d < 0 else math.ceil(v / t - 1e-6) * t, 2)
            _p = self.positions.get(code) or {}
            if _p.get("imp"): return sl   # 2026-12-13 18:52 使用者「解鎖改」(找漏洞 3):改進版停損一律不收到 ±6.5% 線上(原本只限進場價已在線外;線內近線會把 2% 停損收成 0.3%)   # 2026-12-13 15:27 使用者「解鎖 改」:改進版進場價已在 ±6.5% 線外 → 停損不收到線上(照硬停損 2%)
            nsl = min(sl, lim) if d < 0 else max(sl, lim)
            if abs(nsl - sl) > 1e-9: self.log(f"[交易] {code} {judge} 停損 {sl} 超過昨收 {ref} ±{mm:g}% → 改 {nsl}(元大條件單同一價)")
            return nsl
        except Exception:
            return sl

    def mt_px_hit(self, p, price, d, entry):
        """2026-11-13 02:37 鐵律 ⑥ 移動停損利改版(使用者「進場後最高價 246.0 × (1 − 3.5%) … 股價一跌破就出場 … 就是這樣」「3.5% 改成 3%」→「解鎖 改」):
           用股價不用 Ka。最有利價 mt_px 起點 = 進場均價(不含進場前),做多 = 進場後最高價、做空 = 最低價;
           現價跌破 mt_px × (1 − 3%)(空:漲破 mt_px × (1 + 3%))→ 平倉;先用之前的最有利價判斷,再把這個價算進去。重開接回用存檔的 mt_px"""
        try:
            if not (self.mtsl > 0) or not entry or not price: return False
            th = max(self.mtsl, IRON_MTSL_EX.get(p.get("judge"), 0)) if p.get("judge") in IRON_MTSL_EX else self.mtsl   # 2026-11-15 判五 4%
            a = p.get("mt_px")
            if a is None: a = self.prot_get(p, "mt_px")
            if a is None: a = float(entry)
            hit = (price <= a * (1 - th / 100) + 1e-12) if d > 0 else (price >= a * (1 + th / 100) - 1e-12)
            na = max(a, float(price)) if d > 0 else min(a, float(price))
            if p.get("mt_px") != na: p["mt_px"] = na; self.prot_save(p)
            return hit
        except Exception: return False

    def fp_cfg(self):
        """2026-11-30 13:30 七2 / 六4 浮平(A:G,例 1:100):引擎照私人庫 rs_env(J11 / J64 EXFP)寫進 iron_flags.json 的 fp;沒有 = 不開。60 秒重讀。回 {sub: (A, G)}"""
        v, at = getattr(self, "_fpc", ({}, 0.0))
        if time.time() - at < 60: return v
        v = {}
        try:
            for k, x in ((json.loads(self.flag_file().read_text(encoding="utf-8")) or {}).get("fp") or {}).items():
                a, g = (float(y) for y in str(x).split(":")[:2])
                if a > 0: v[k] = (a, g)
        except Exception: v = {}
        if v != getattr(self, "_fpc", ({}, 0.0))[0]: self.log(f"[交易] 浮平:{'開 ' + ', '.join(f'{k} 浮贏 ≥ {a:g}% 後回吐 {g:g}% 就平' for k, (a, g) in v.items()) if v else '關'}")
        self._fpc = (v, time.time()); return v

    def fp_hit(self, p, price, d, entry):
        """浮平:個股自己的浮贏(進場均價起算,進場後最有利價)曾 ≥ A%,之後價格回吐到只剩 (1 − G%) 的最大浮贏(1:100 = 回到進場價)→ 平。
           和模擬器 sim_day ext / rev 迴圈同一套:先用之前的最有利價判斷,再把這個價算進去;最有利價存檔(重開接回同一筆照用)"""
        try:
            c = self.fp_cfg().get(p.get("sub"))
            if not c or not entry or not price: return False
            a, g = c; b = p.get("fp_best")
            if b is None: b = self.prot_get(p, "fp_best")
            if b is None: b = float(entry)
            pk = (b / entry - 1) * 100 * d
            hit = False
            if pk >= a - 1e-9:
                lv = entry * (1 + d * pk * (1 - g / 100) / 100)
                hit = (price <= lv + 1e-9) if d > 0 else (price >= lv - 1e-9)
            nb = max(b, float(price)) if d > 0 else min(b, float(price))
            if p.get("fp_best") != nb: p["fp_best"] = nb; self.prot_save(p)
            if hit: self.log(f"[交易] {p['code']} 浮平:進場 {entry} 最有利 {b}(浮贏 {pk:.2f}% ≥ {a:g}%),現價 {price} 回到 {lv:.2f} → 平")
            return hit
        except Exception: return False

    def prot_get(self, p, k):
        """③ 2026-11-11 20:25:總停損的進場寬度 a(br0)/ 移動停損利的 a(mt_a)存檔,重開接回同一筆(代碼 + 均價一樣)才用
        2026-11-21 使用者「全改」(檢查 T3):原本只比代碼 + 均價,部位結束也沒清 → 同一天再進同一檔、均價一樣就接到上一筆的最有利價。
          改:部位結束(finish_pos)/ 新開部位(new_pos,不是接回)就清掉這檔的存檔;另外方向也要一樣(有存方向的才比)"""
        try:
            m = (self._prot0 if self._prot0 is not None else self.load_state().get("prot") or {}).get(p["code"]) or {}
            if self._prot0 is None: self._prot0 = self.load_state().get("prot") or {}
            if m and m.get("d") is not None and p.get("dir") is not None and int(m["d"]) != int(p["dir"]): return None
            return m.get(k) if m and abs(float(m.get("e") or 0) - float(p.get("entry") or 0)) < 1e-6 else None
        except Exception: return None

    def prot_clear(self, code):
        """2026-11-21 使用者「全改」(檢查 T3):這檔的移平 / 總停損存檔清掉(記 None,存檔時連狀態檔裡的一起拿掉)"""
        try:
            if self._prot0 is None: self._prot0 = self.load_state().get("prot") or {}
            if self._prot0.get(code) is not None or code in (self.load_state().get("prot") or {}):
                self._prot0[code] = None; self.save_state()
        except Exception: pass

    def real_ent_save(self, p):
        """2026-11-24 16:10 使用者「改鐵律」(台塑化 11/18:訊號 88.50、元大成交 88.20,中繼 11:12 總平、引擎用訊號價算到 11:36 才發):
           真實部位的元大成交均價記到 engine_data/real_ent.json(今天、代碼 → 方向 / 均價 / 成交時間 / 判別式),電腦引擎算鐵律 ④ 總平時用它;
           整天保留(平倉後也留著,引擎重算不會又退回訊號價);只是給引擎讀,中繼自己的平倉判斷不變"""
        try:
            if not p.get("entry") or (p.get("judge") in (MANUAL, FORCED) and not p.get("judge0")): return   # 2026-11-30 判別式部位被手動加碼改元三(有 judge0)照記,標 man
            d = self.now().strftime("%Y-%m-%d"); f = self.re_file
            try: js = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
            except Exception: js = {}
            # 2026-11-24 17:10 判別式聊天室「同一檔先平倉、又同方向再進場,第二筆對不上」→ 一檔一天存多筆清單:同方向、成交時間一樣(同一個部位加碼 / 分批)
            #   或相差 20 分鐘內 → 同一筆(時間留第一筆、均價用最新);否則加一筆新的。平倉後照樣留著
            day = js.get(d) or {}; L = day.get(p["code"]) or []
            if isinstance(L, dict): L = [L]
            dr, e, t = int(p["dir"]), round(float(p["entry"]), 4), (p.get("t0") or self.hm())[:5]
            m = lambda x: int(x[:2]) * 60 + int(x[3:5])
            hit = next((r for r in reversed(L) if r.get("d") == dr and r.get("t") and abs(m(t) - m(r["t"])) < 20), None)
            man = 1 if p.get("judge") in (MANUAL, FORCED) and p.get("judge0") else 0   # 2026-11-30 中環 2323:手動加碼改元三 → 引擎 / 手機不再發原判別式的停利停損通知(中繼自己照元三管)
            if hit:
                if hit.get("e") == e and int(hit.get("man") or 0) == man and hit.get("sl") == p.get("sl"): return
                hit["e"] = e; hit["j"] = p.get("judge")
                if man: hit.update({"man": 1, "j0": p.get("judge0"), "sl": p.get("sl"), "tp": p.get("tp")})
            elif man: L.append({"d": dr, "e": e, "t": t, "j": p.get("judge"), "man": 1, "j0": p.get("judge0"), "sl": p.get("sl"), "tp": p.get("tp")})
            else: L.append({"d": dr, "e": e, "t": t, "j": p.get("judge")})
            day[p["code"]] = L; f.parent.mkdir(parents=True, exist_ok=True); tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps({d: day}, ensure_ascii=False), encoding="utf-8"); os.replace(tmp, f)
        except Exception: pass

    def prot_save(self, p):
        self.real_ent_save(p)
        try:
            if self._prot0 is None: self._prot0 = self.load_state().get("prot") or {}
            self._prot0[p["code"]] = {"e": p.get("entry"), "d": p.get("dir"), "br0": p.get("br0"), "mt_a": p.get("mt_a"), "mt_px": p.get("mt_px"), "fp_best": p.get("fp_best"), "imp_st": p.get("imp_st")}   # 2026-11-21(檢查 T3)加方向 d
            # 2026-11-22 使用者「全部做」(U5):原本先記時間再存 → 存失敗也要等 20 秒;改成存成功才記,失敗 5 秒後再存
            if time.time() - self._prot_t > 20: self._prot_t = time.time() if self.save_state() else time.time() - 15
        except Exception: pass

    def iron_hit_part(self, p, code, price, avg):
        """2026-11-11 22:35 使用者「改 1 2 3 4 5」 2:進場中已成交部分的鐵律出場(6.5% / 移動停損利 / 總停損);回原因或空字串"""
        try:
            d = p["dir"]; ref = self.ref_of(code) or p.get("ref") or 0; mm = self.man_move if self.man_move > 0 else self.max_move
            if not p.get("forced") and p.get("judge") not in (MANUAL, FORCED):   # 2026-11-26 使用者「全改」(稽核 9):判別式部位進場中用和持倉中一樣的 ② 幅度(判七 / 四 / 五 j7_move、其他 max_move)
                mm = self.j7_move if p.get("judge") in ("判七", "判四", "判五") and self.j7_move > 0 else self.max_move
            if not (p.get("imp") or p.get("impx")) and ref > 0 and mm > 0 and ((price <= ref * (1 - mm / 100)) if d > 0 else (price >= ref * (1 + mm / 100))): return f"超{mm:g}%"   # 2026-12-15 改進版不套 ±6.5%(同持倉中)
            if (p.get("imp") or p.get("impx")) and avg > 0 and p.get("sl_pct"):   # 2026-12-15 01:53 使用者「全修正」(停損漏洞 1):改進版進場中已成交的張數也照改進版停損(做多 2% / 做空 3%,收到跌停 + 3 檔 / 漲停 − 3 檔)
                sl_ = avg * (1 - d * float(p["sl_pct"]) / 100); g_ = lim_guard(ref, d)
                if g_: sl_ = max(sl_, g_) if d > 0 else min(sl_, g_)
                if (price <= sl_) if d > 0 else (price >= sl_): return "停損"
            if self.imp_fixed(p): return ""   # 2026-12-15 00:59 使用者「解鎖改」:改進版做空進場中也不套 ⑥ / ④
            if self.mtsl > 0 and p.get("sub") != "六4" and self.mt_px_hit(p, price, d, avg): return "移平"   # 2026-11-13 02:37 ⑥ 改用股價(六4 不套)
            if self.brx_l > 0 and avg > 0:
                if p.get("br0") is None: p["br0"] = self.br_now()
                if p.get("br0") is not None and (avg - price) / avg * 100 * d > self.brx_l + 1e-9:
                    b = self.br_now()
                    if b is not None and ((p["br0"] - b) if d > 0 else (b - p["br0"])) >= self.brx_e - 1e-9: return "總平"
        except Exception as e: self.log(f"[交易] 進場中鐵律檢查失敗 {e!r}")
        return ""

    def seed_mc(self, code, rows):
        """2026-11-11 22:44 使用者「全改」 11:補今天的 1 分 K 收盤(元大 GetKLine)→ 移動停損利不用等 10 分鐘(盤中重開 / 臨時訂閱)。rows = [(日期, HH:MM, o, h, l, c, 量)]"""
        with self.lock:
            mc = self._mc.setdefault(code, {}); n = 0
            for r in rows or []:
                if r[1] not in mc: mc[r[1]] = float(r[5]); n += 1
            if len(mc) > 60:   # 2026-12-12 改進版出場要 Kb(28 根)+ 5 分鐘斜率 → 留 60 分鐘(原 40)
                for k_ in sorted(mc)[:-60]: mc.pop(k_, None)
            if n: self.log(f"[交易] {code} 補今天 1 分 K {n} 根(移動停損利馬上有 Ka)")

    def ka_now(self, code):
        """鐵律 ⑥:Ka = 最近 10 個「已收完」分鐘的收盤平均(這分鐘還在形成的不算);不到 10 分鐘回 None"""
        try:
            mc = self._mc.get(code) or {}; hm = self.hm(); ks = sorted(k for k in mc if k < hm)[-10:]
            return sum(mc[k] for k in ks) / 10 if len(ks) >= 10 else None
        except Exception: return None

    def lots_for(self, px):
        """2026-11-11 14:49 張數分級:≤ 70 元 3 張、≤ 150 元 2 張、其他 1 張(TRADE_LOT_TIER=0 → 原本 多空上限 ÷ 一張)"""
        # 自動當沖夥伴版(2026-11-17 使用者「多空限額 要有幾種分組方式 … 三種分級的選項設定 來定義該夥伴要使用哪一種進場」→「改 照比例縮」):
        #   lot_mode 只有夥伴中繼(FAMILY)的 acfg_sync 會設;主導$ 這份沒有 lot_mode(= 0)→ 下面原本的算法完全不變
        #   1 = 多空上限內能買幾張就幾張;2 = 上限內只買 1 張;3 = 分級縮(2026-11-30 起 15 萬分級:≤ 50 元 3 張、≤ 75 元 2 張、≤ 150 元 1 張、> 150 元超額,見 tier321)
        #   一張就超過上限 = 超額,照原本的超額規則另外管(這裡不改)
        lm = getattr(self, "lot_mode", 0)
        if lm and self.cap > 0:
            px = float(px or 0)
            if px <= 0 or lm == 2: return 1
            c = float(self.cap)
            if lm == 3: return max(1, tier321(px, c))   # 2026-11-30 16:37 🔓→🔒 分級縮改 15 萬分級 3/2/1(超額由 cap_lim 那關擋;原 ≤80×k 元 3 張且 ≤0.64×上限、其他 2 張)
            return max(1, int(c // (px * 1000)))
        if self.cap <= 0: return min(self.qty, lot_tier_qty(px, self.cap_lim())) if Trader.IRON_LOTS else self.qty   # 鐵律 ⑤:固定張數也不能超過分級(IRON_LOTS 只有測試程式能關,設定檔關不掉)
        # 2026-11-11 16:43 使用者「股價10-80元最多一筆買3張且金額不超過16萬 80到250最多不超過2張且金額不超過25萬」→「改」(10 元以下同 10~80;超過 250 元照舊超額)
        if self.lot_tier: return lot_tier_qty(px, self.cap_lim())   # 2026-11-17 23:45 照多空上限算張數
        return max(1, int(self.cap // (px * 1000)))

    def can_enter(self, code, judge, kind=None, over=False):
        if not self.enabled:
            return "自動交易關閉"
        if code in self.ignore:   # 2026-11-11 20:44 庫存裡有留倉 / 借券的股票不自動進場(和庫存混在一起)
            return "這檔在不管的名單(庫存留倉 / 借券,TRADE_IGNORE_CODES / ignore_codes.txt)"
        if not self.auto:
            return "自動進場關閉(使用者指定只出訊號跟通知,說「開通」才恢復)" if getattr(self, "auto_off_day", "") else "自動進場關閉(TRADE_AUTO=0,只管元三 / 強制模式)"
        if self.stop_file.exists():
            return "緊急停止(STOP 檔案存在)"
        if not judge:   # 2026-11-11 22:25 使用者「改13」:設定檔的開關不能關掉鐵律保護:通知裡找不到判別式 → 不知道套哪條規則,不進
            return "通知裡找不到判別式,不進場"
        if self.judges and judge not in self.judges:
            return f"{judge} 不在 TRADE_JUDGES"
        if code in self.positions:
            return f"這檔已經有部位({self.positions[code]['judge']} {self.positions[code]['state']})"
        _mp = [n for n, m in (getattr(self, "man_cards", None) or {}).items() if str(m.get("code")) == str(code) and not m.get("end") and not m.get("late") and not m.get("iron") and int(m.get("fl", 0) or 0) < int(m.get("lots", 0) or 0)]
        if _mp:   # 2026-12-05 22:29 使用者「漏洞 修正」:12/02 敬鵬 2355 09:30 手動預掛做空 2 張還沒成交、09:31 一2 訊號中繼又進 2 張 → 同檔 4 張一起硬停 −12,837;這檔有掛著的手動新進場 / 加碼預掛 → 判別式不進
            return f"這檔有手動預掛還沒成交(書號 {_mp[0]}),判別式不進"
        if code in self.locked:
            return "今天強平過這檔,判一 / 二 / 三不再自動進場"
        if code in getattr(self, "brk_block", {}):
            return f"元大今天拒絕過這檔({self.brk_block[code]})"
        _mp = self.max_pos - (OV1_DEDUCT if self.max_pos > 0 and self.ov_count() else 0)   # 2026-12-07 超額在線:同時上限扣 1(7 → 6)
        if self.max_pos > 0 and self.auto_count() >= _mp:
            return f"已經有 {self.auto_count()} 檔部位(上限 {_mp}" + (",超額在線扣 1" if _mp != self.max_pos else "") + ")"
        if getattr(self, "killed", False):
            return f"今天已虧到 {self.kill_loss:,.0f} 全部平倉過,不再自動進場"
        _tot = self.pnl + self.unreal_pnl()   # 2026-11-17 15:20 使用者「浮虧也是虧」:停止新進場看 已平倉 + 持倉帳面
        if _tot <= -self.max_loss:
            return f"今天已虧 {-_tot:,.0f}(已平倉 {self.pnl:+,.0f}、帳面 {_tot - self.pnl:+,.0f};上限 {self.max_loss:,.0f})"
        hm = self.hm()
        if not ("09:00" <= hm < self.last_entry):
            return f"不在 09:00~{self.last_entry}"
        _gh = bool(getattr(self, "_gh_now", False))   # 2026-12-05 十2:訊號那根 09:01~09:29、收到 09:01~09:31(鐵律 ③ 只對十2 放寬)
        if _gh and getattr(self, "_bar_now", "") and not (GH_FROM <= self._bar_now <= GH_TO_SIG):
            return f"十2 訊號那根 {self._bar_now} 不在 {GH_FROM}~{GH_TO_SIG}(鐵律 ③ 例外)"
        if _gh and not over and not (GH_FROM <= hm <= GH_TO_RECV):
            return f"十2(開高走低)只在 {GH_FROM}~{GH_TO_RECV} 進場"
        if not _gh and judge and judge.startswith("判") and getattr(self, "_bar_now", "") and not (self.j_from <= self._bar_now <= IRON_TO):   # 2026-11-11 23:05 使用者「全改」(第三輪) 8:訊號那根 K 的時間也要在 09:30~12:30
            return f"訊號那根 {self._bar_now} 不在 {self.j_from}~{IRON_TO}(鐵律 ③)"
        if judge and judge.startswith("判") and over and minutes_of(hm) is not None and minutes_of(hm) >= OVER_END_M:   # 2026-11-26 使用者「全改」(稽核 7)「超額補進有10分鐘 所以應該12.39分.59秒止」:訊號 ≤ 12:30 + 10 分鐘,12:40:00 起不補
            return f"超額 / 太晚補進場最晚 12:39:59(訊號 {IRON_TO} + 10 分鐘,鐵律 ③)"
        if not _gh and judge and judge.startswith("判") and not over and not (self.j_from <= hm <= self.j_to):   # 超額 / 太晚補進場:時間照原訊號發布後 10 分鐘(over_ok / late_check 管)   # 2026-11-11 14:49 判別式自動進場只在 09:30~12:30(訊號那根;推到這裡最晚 12:32)
            return f"判別式只在 {self.j_from}~{self.j_to} 進場"
        if judge == "判二" and kind in ("long", "short") and self.j2_brng.get(kind):   # 2026-11-10 01:45 判二第二十六次修改(使用者「解鎖 改」):大盤上漲家數要在 22 天贏單範圍內(空 4.4%~88.1%、多 10.6%~92%),取代 ≥ 92% 不做
            b = self.br_now(); lo_, hi_ = self.j2_brng[kind]
            if b is None or self.br_stale(): return f"缺資料:寬度(大盤上漲家數{'沒有' if b is None else f'{self._br_lag} 分鐘沒更新'},判二範圍沒辦法確認)"   # 2026-11-26 缺資料改擋:原本沒寬度 = 不擋
            if not (lo_ - 1e-9 <= b <= hi_ + 1e-9):
                return f"大盤上漲家數 {b:.1%} 不在判二{'做空' if kind == 'short' else '做多'}範圍 {lo_:.1%}~{hi_:.1%}"
        if judge == "判二" and self.j2_brcap:   # 2026-11-09 判二第二十四次修改:大盤上漲家數分級限制檔數
            b = self.br_now()
            if b is None or self.br_stale(): return f"缺資料:寬度(大盤上漲家數{'沒有' if b is None else f'{self._br_lag} 分鐘沒更新'},判二分級檔數沒辦法確認)"   # 2026-11-26 缺資料改擋:原本沒寬度 = 不擋
            if b is not None:
                n2 = sum(1 for k in self.traded_keys if k.split("|")[1:2] == ["判二"])
                for th, cap in self.j2_brcap:
                    if b >= th - 1e-9:
                        if n2 >= cap: return f"大盤上漲家數 {b:.0%} ≥ {th:.0%},判二不做" if cap == 0 else f"大盤上漲家數 {b:.0%} ≥ {th:.0%},判二今天已做 {n2} 檔(上限 {cap})"
                        break
        return None

    def br_now(self):
        """今天名單上漲家數比例(最新一筆);讀不到 / 今天沒資料 → None(不擋)。30 秒讀一次檔"""
        try:
            if time.time() - self._br[0] > 30:
                d = json.loads(self.br_file.read_text(encoding="utf-8")).get(self.now().strftime("%Y-%m-%d")) or {}
                hm = self.hm(); ks = [k for k in d if k <= hm and d[k] is not None]
                self._br = (time.time(), float(d[max(ks)]) if ks else None)
                try:   # ④ 2026-11-11 20:25 大盤寬度幾分鐘沒更新;2026-11-26 缺資料改擋:只記落後分鐘數(_br_lag),提醒改由 data_watch 發高優先通知(> 2 分鐘、5 分鐘一次)
                    self._br_lag = (int(hm[:2]) * 60 + int(hm[3:5])) - ((int(max(ks)[:2]) * 60 + int(max(ks)[3:5])) if ks else 9 * 60)
                except Exception: self._br_lag = None
            return self._br[1]
        except Exception:
            self._br = (time.time(), None); self._br_lag = None; return None

    def br_stale(self):
        """2026-11-26 缺資料改擋:寬度檔最新一筆落後現在超過 3 分鐘(09:03 起才算;br_now 讀檔時記的 _br_lag)"""
        lag = self.__dict__.get("_br_lag")
        return lag is not None and lag > 3 and "09:03" <= self.hm()

    def tx_last(self, kind):
        """2026-11-26 使用者「都修正」(情境回放 3):中繼寫的台指期(kind=txf,kline_futures/TXF/<日期>.csv)/ 加權(ix,engine_data/ix_live/<日期>.json)今天最後一根 → (HH:MM, 下一根應該到的時間戳);沒有 → (None, None)。20 秒讀一次檔"""
        try: n_ = self.now(); day = n_.strftime("%Y-%m-%d"); hm = self.hm()
        except Exception: return None, None
        c = self._txc.get(kind)
        if c and c[0] == day and 0 <= n_.timestamp() - c[1] < 20: last = c[2]
        else:
            ks = []
            try:
                if kind == "txf":
                    with open(self.txf_dir / f"{day}.csv", encoding="utf-8") as fh:
                        for r in csv.DictReader(fh):
                            if r.get("date") == day and r.get("time") and r.get("close"): ks.append(r["time"][:5])
                else: ks = list((json.loads((self.ixl_dir / f"{day}.json").read_text(encoding="utf-8")) or {}).get("m") or {})
            except Exception: ks = []
            ks = [k for k in ks if k <= hm]; last = max(ks) if ks else None
            self._txc[kind] = (day, n_.timestamp(), last)
        if not last: return None, None
        try: return last, n_.replace(hour=int(last[:2]), minute=int(last[3:5]), second=0, microsecond=0).timestamp() + 120   # 下一根該寫好的時間(last 那根收完 + 1 分鐘)起算缺
        except Exception: return None, None

    def mis_quiet(self, code, t=""):
        """2026-11-30 中繼問證交所即時行情:有回應但沒有新成交(z = -)→ 記下確認時間(90 秒內缺價不推:冷門股真的沒交易,不是訂閱斷)"""
        try: self.__dict__.setdefault("_quiet", {})[str(code)] = self.now().timestamp()
        except Exception: pass

    def px_age(self, code):
        """2026-11-26 缺資料改擋:這檔最後一筆即時價是幾秒前(沒記過回 None)"""
        t0 = self._px_at.get(code)
        if t0 is None: return None
        try: return self.now().timestamp() - t0
        except Exception: return None

    def ref_ask(self, code):
        """2026-11-26 缺資料改擋:沒有昨收 → 請中繼背景查證交所(不等;ensure_ref 自己 60 秒限一次)"""
        try:
            if getattr(self, "ref_need", None): self.ref_need(code)
        except Exception: pass

    def elig_missing(self):
        """2026-11-26 缺資料改擋:今天的開盤前資格複檢檔(elig)沒有 / 讀不到 → 回「缺資料:…」(原本沒有複檢檔就不擋);有就回空字串"""
        try:
            import elig; lt = getattr(elig, "load_today", None)
            if lt is None or lt(): return ""
            return "缺資料:資格複檢(今天的處置 / 注意 / 可當沖名單檔沒有)"
        except Exception as e: return f"缺資料:資格複檢(讀取失敗 {e!r})"[:80]

    def pool_missing(self):
        """2026-11-26 缺資料改擋:電腦引擎今天的選股名單 / 規則(pool_today.json 的 R)沒有 / 讀不到 / 不是今天的 → 回「缺資料:…」(原本讀不到檔 = 不擋手動單)"""
        try:
            import os as _os
            f = Path(_os.environ.get("ENGINE_DIR") or (Path(__file__).resolve().parent / "engine_data")) / "pool_today.json"
            if not f.exists(): return "缺資料:選股規則(今天的 pool_today.json 沒有)"
            import datetime as _dt
            if _dt.datetime.fromtimestamp(f.stat().st_mtime, self.now().tzinfo).date() != self.now().date(): return "缺資料:選股規則(pool_today.json 不是今天的)"
            if not (json.loads(f.read_text(encoding="utf-8")) or {}).get("R"): return "缺資料:選股規則(pool_today.json 沒有 R)"
            return ""
        except Exception as e: return f"缺資料:選股規則(讀取失敗 {e!r})"[:80]

    # 2026-11-02 16:16 使用者「500萬 就是買和賣的總和 當沖還未贖回 皆以漲停價 暗自計算 … 再扣除如果做空 就以漲停價贖回的價格 剩餘的 才是能再交易的資金」→「改」:
    #   元大可用額度 = 500 萬 − 已成交(買 + 賣)− 還沒平倉的部位 × 漲停價(多空都用漲停,使用者「皆以漲停價」);新單每張要預留 進場價 + 漲停價
    def lu_of(self, code, px=0.0):
        lu = limit_up(self.ref_of(code) or 0)
        return lu if lu > 0 else round((px or 0) * 1.1, 2)

    def hold_reserve(self, states=None):
        """還沒平倉的張數(進場中已成交的、持倉中、平倉中還沒賣 / 買回的)× 漲停價 × 1000;states 指定只算哪些狀態(額度推手機用:平倉單已掛在委託裡,不重算)"""
        s = 0.0
        for c, p in self.positions.items():
            if p.get("state") in (states or (ENTERING, HOLDING, EXITING)) and p.get("qty", 0) > 0:
                q = max(0, p["qty"] - self.ph_lots(c))           # 2026-11-08 16:00 有手動預掛平倉單的張數改照預掛價扣(pend_reserve),不重複用漲停扣
                s += q * self.lu_of(c, p.get("entry") or 0) * 1000
        return s

    def ph_lots(self, code):
        """這檔手動預掛平倉單還沒成交的張數"""
        return sum(max(0, (self.man_meta.get(no) or {}).get("lots", 0) - (self.man_meta.get(no) or {}).get("fl", 0)) for no in (self.prehang.get(code) or []))

    # 2026-11-08 16:00 使用者「預掛單 需要先扣資金額度」:元大掛單當下就扣額度 → 程式進場前算剩多少額度時,手動預掛還掛著的也要先扣:
    #   平倉預掛 = 剩下張數 × 預掛價(那幾張不再用漲停扣,見 hold_reserve);新進場 / 加碼預掛 = 剩下張數 ×(預掛價 + 漲停價),跟程式自己的新單一樣;市價單沒價格用漲停價
    def pend_reserve(self):
        s = 0.0
        for c, lst in self.prehang.items():
            lu = self.lu_of(c, self.last_px.get(c) or 0)
            for no in lst:
                m = self.man_meta.get(no) or {}; left = max(0, m.get("lots", 0) - m.get("fl", 0))
                s += left * (m.get("px") or lu) * 1000
        # 2026-11-08 16:04 使用者「掛空補單呢」:程式自己還在「進場中」的單也要先扣(原本要等轉持倉才算進成交 / 漲停預留):
        #   已成交的(IOC + 補單)= 成交金額 + 張數 × 漲停(之後買回 / 賣出的預留);還掛著的 = 剩下張數 ×(委託價 + 漲停),漲停買用漲停價、跌停賣用現價
        #   → IOC 成交一部分後補單算張數時,IOC 那幾張不會被當成沒用到額度;同時兩個訊號進場也不會重複用同一筆額度
        for c, p in self.positions.items():
            if p.get("state") != ENTERING: continue
            lu = self.lu_of(c, self.last_px.get(c) or p.get("px_sig") or 0); o = p.get("order") or {}
            f = (o.get("filled") or 0) + (p.get("pre_filled") or 0); cost = (o.get("cost") or 0.0) + (p.get("pre_cost") or 0.0)
            s += cost + f * lu
            if o and (not o.get("dead") or p.get("_ns_next")) and o.get("purpose") == "進場":   # 2027-01-02 等券重送中額度先留著
                left = max(0, (o.get("want") or 0) - (o.get("filled") or 0))
                px = o.get("price") or (lu if o.get("side") == "B" else (self.last_px.get(c) or p.get("px_sig") or lu))
                s += left * (px + lu)
        for no, mc in self.man_cards.items():
            if mc.get("end"): continue
            left = max(0, mc.get("lots", 0) - mc.get("fl", 0))
            if left:
                c = mc.get("code", ""); lu = self.lu_of(c, mc.get("px") or self.last_px.get(c) or 0)
                s += left * ((mc.get("px") or lu) + lu) * 1000
        return s

    # ── 下單 ──
    def ssm_rush(self, code, px):
        """2026-12-23 14:56 使用者「看主動賣」「急殺 1%」→「改」(全新 2455 12/23 09:19 賣單 302.5 被急殺甩掉):時時監控版進場單還沒成交(0 張)、
           中繼從逐筆判定急殺 / 急拉 → 取消原單,取消完成後重掛在 px(訊號價 ±SSM_RUSH_PCT%);每筆只重掛一次。回 (做了?, 說明)"""
        with self.lock:
            p = self.positions.get(code); o = p.get("order") if p else None
            if not p or p.get("state") != ENTERING or not p.get("ssm") or not o or o.get("purpose") != "進場" or o.get("dead") or not o.get("no"): return False, "沒有等成交的時時監控版進場單"
            if o.get("filled", 0) > 0: return False, "已經有成交"
            if p.get("_rp"): return False, "已經重掛過"
            p["_rp"] = {"px": round(float(px), 2), "lots": o["want"] // 1000, "side": o["side"], "at": time.time()}
            try: self.gw.cancel(o["no"], code, o["side"], o["typ"])
            except Exception as e: p.pop("_rp", None); return False, f"取消失敗 {e!r}"
            self.log(f"[交易] {code} 時時監控版進場單 {o['no']} 遇急殺 / 急拉 → 取消,等取消完成重掛 @ {float(px):.2f}")
            return True, f"取消原單,重掛 @ {float(px):.2f}"

    def send(self, p, purpose, side, lots, price, typ, flag=" ", tif="3"):
        self.seq = getattr(self, "seq", 0) + 1
        tag = f"{'F' if p.get('forced') else 'T'}{self.now().strftime('%H%M%S')}{self.seq:03d}"   # 自訂編號(BasketNo,限 32 英數字),回報會帶回來;F = 強制單(接回時認得)
        o = {"no": None, "tag": tag, "purpose": purpose, "side": side, "want": lots * 1000, "filled": 0, "cost": 0.0, "at": time.time(),
             "price": price, "typ": typ, "flag": flag, "tif": tif}
        p["order"] = o
        how = {"H": "漲停價", "L": "跌停價"}.get(flag, f"限價 {price}")
        self.log(f"[交易] 送單 {purpose} {p['code']} {'買' if side == 'B' else '賣'} {lots} 張 {how}(委託種類 {typ},{'ROD' if tif == '0' else 'IOC'})")
        no = self.gw.send(p["code"], p["mkt"], side, lots, price, typ, tif, tag, flag)
        if no:
            o["no"] = str(no).strip()

    def ph_still(self, p, lst):
        """2026-12-04 12:11 同一檔有好幾筆手動預掛平倉單,其中一筆沒了(取消 / 失效 / 對帳不在)、還有別筆 → 重發一張預掛卡(剩下最後掛的那筆的價格 / 張數),
           手機進場卡上的「預掛 價格」跟著換成還掛著的那筆;不跳「預掛單沒了」、程式照舊讓位"""
        try:
            no = lst[-1]; m = self.man_meta.get(no) or {}; code = p["code"]; bs = m.get("bs") or close_side(p["dir"]); px = m.get("px") or 0
            lots = max(0, (m.get("lots") or 0) - (m.get("fl") or 0)) or self.ph_lots(code) or p["qty"]
            self.post(f"{self.name_of(code)} {code} 預掛{'買回' if bs == 'B' else '賣出'} {px:g}" if px else f"{self.name_of(code)} {code} 預掛{'買回' if bs == 'B' else '賣出'} 市價",
                      f"{self.hm()} {'做多' if p['dir'] > 0 else '做空'} {p.get('t0') or ''} 進 {p['entry']:.2f} · {lots}張 · 預掛 · {p.get('judge') or ''} · 元大中繼", "warn")
        except Exception as e: self.log(f"[交易] 預掛卡發送失敗 {e!r}")

    def cancel_ph(self, p, why):
        """取消這檔所有手動預掛(強平 / 緊急全平用);取消前成交的照「強平取消的預掛」處理(多出來的再強平)"""
        for no in self.prehang.pop(p["code"], []):
            m = self.man_meta.pop(no, {}); self.gw.cancel(no, p["code"], m.get("bs") or close_side(p["dir"]), m.get("typ") or p["typ"]); self.ph_cancel[no] = time.time()
            self.log(f"[交易] {p['code']} {why}:先取消手動預掛 {no}")
        p["forced_close"] = True; p["force_limit"] = True

    def cap_lim(self):
        """鐵律 ⑤ 一張上限 = 主導機的多空上限(cap);cap = 0(固定張數)時用 25 萬(2026-11-11 22:24 使用者「針對 2項 改鐵律」:不再固定最多 25 萬)"""
        if not Trader.IRON_LOTS: return self.cap
        v = min(self.cap if self.cap > 0 else (self.master_cap or IRON_CAP), IRON_CAP_MAX)
        if getattr(self, "lot_mode", 0) == 3: v = min(v, TIER_MAX_PX * 1000)   # 2026-11-30 分級縮:一張 > TIER_MAX_PX 元 = 超額   # 2026-12-04 14:31 🔓→🔒 使用者「解鎖 改」(6 檔、200 元;報酬風險比 / 資金使用率最好):150 → 200
        return v   # 2026-11-11 22:46 使用者「最多上限改25萬」   # 2026-11-11 22:35 使用者「改 1 2 3 4 5」 4:固定張數模式也照主導機

    def prehang_wait(self, code):
        """這檔有保留的手動預掛平倉單、還沒到期限 → True(程式先不平)"""
        return bool(self.prehang.get(code)) and self.prehang_deadline not in ("", "0") and self.hm() < self.prehang_deadline

    def ph_late_close(self, p, why):
        """2026-12-10 13:56 使用者「改」(力積電 4 張:13:20 有 2 張預掛 → 程式只平沒預掛的 2 張;13:20:17 預掛取消後程式回去盯停利 / 停損,
           剩下 2 張沒平):已過強制平倉時間、這檔的預掛都沒了(取消 / 失效 / 對帳不在 / 成交完還剩張數)→ 剩下張數立刻強制平倉,不回去盯停利停損"""
        if not p or p.get("state") != HOLDING or not p.get("qty") or self.prehang.get(p["code"]) or self.hm() < self.force_exit: return False
        self.log(f"[交易] {p['code']} {why}:已過 {self.force_exit}、預掛都沒了 → 剩下 {p['qty']} 張立刻強制平倉(不回去盯停利停損)")
        try: self.alert(f"⏰ {self.name_of(p['code'])} {p['code']} 預掛沒了,已過 {self.force_exit}", f"剩下 {p['qty']} 張程式立刻平倉")
        except Exception: pass
        try: self.exit_pos(p, f"{self.force_exit} 強制平倉", self.last_px.get(p["code"], p["entry"]), force_limit=True)
        except Exception as e: self.log(f"[交易] !! {p['code']} 預掛沒了強制平倉送不出去 {e!r}(之後複查再平)")
        return True

    def add_cancel(self, p, why):
        """2026-12-19 找漏洞:加碼單還沒成交完就要平倉(停利 / 停損 / 13:24 / 全平)→ 取消加碼單剩下的,免得平倉後又成交變成沒人管的部位"""
        if p and p.get("add_tag") and not p.get("add_done") and p.get("add_tag") != "(接回)":
            p["add_done"] = True
            if p.get("add_no"): self.gw.cancel(p["add_no"], p["code"], "B" if p["dir"] > 0 else "S", p["typ"])
            self.log(f"[交易] {p['code']} {why}:加碼單還沒成交完(已成交 {p.get('add_got', 0) // 1000}/{p.get('add_want', 0) // 1000} 張)→ 取消剩下的")

    def exit_pos(self, p, why, px, force_limit=False, kill_ph=False):
        if not p or p["state"] != HOLDING:
            return
        self.add_cancel(p, f"出場({why})")
        _ap = self.add_pending(p["code"])
        if _ap and not self.add_exit_ok(why, kill_ph):   # 2026-12-07 🔓→🔒 使用者「只有預掛加碼還沒成交 才需要暫停程式平倉 成交後平倉點位重算 之後 還是照程式走」
            k = str(why).split()[0] if str(why).split() else ""
            if p.get("_ap_skip") != k: p["_ap_skip"] = k; self.log(f"[交易] {p['code']} 加碼預掛還沒成交(書號 {', '.join(_ap)})→ 暫停程式平倉,「{why}」先不平(±6.5% / {self.force_exit} / 全平 / 強平照平)")
            return
        iron = bool(RE_IRON_EXIT.search(str(why)))   # 2026-11-11 21:34 使用者「鐵律檢測到平倉訊息 有權取消預掛 立即平倉」:6.5% / 總停損 / 移動停損利 / 手動單違反鐵律 / 13:20 → 先取消預掛(含元大手動預掛)再平,不讓位
        if (str(why).startswith(f"{self.force_exit} 強制平倉") and not kill_ph and self.prehang.get(p["code"]) and getattr(self, "prehang_hard", "")
                and self.prehang_deadline <= self.hm() < self.prehang_hard):   # 期限到了先讓 bridge 取消預掛、確認後由複查平;bridge 沒處理到的下一分鐘這裡自己取消再平
            if not p.get("_ph_exp_log"): p["_ph_exp_log"] = True; self.log(f"[交易] {p['code']} 預掛到期限 {self.prehang_deadline} → 等 bridge 取消預掛確認後平倉({self.prehang_hard} 還在就程式自己取消再平)")
            return
        if iron and str(why).startswith(f"{self.force_exit} 強制平倉") and not kill_ph and self.prehang_wait(p["code"]): iron = False   # 2026-11-17 13:50 使用者「修改 13:20 預掛規則」:13:20 平倉不取消預掛,等到期限(13:25)
        stopx = Trader.SL_KILL_PH and str(why).startswith("停損")   # 2026-12-15 17:53 使用者「改1」(國巨 12/15 手動預掛 → 停損讓位給預掛,沒停):碰到停損不讓位給手動預掛 → 先取消預掛再平
        if self.prehang.get(p["code"]) and (str(why).startswith("強平") or kill_ph or iron or stopx):   # 2026-11-08 00:55 緊急 / 虧損全平也先取消預掛(條件單下面刪)   # 手機強平:先取消預掛再平,不讓位
            nos = self.prehang.pop(p["code"], [])
            for no in nos:
                m = self.man_meta.pop(no, {}); self.gw.cancel(no, p["code"], m.get("bs") or close_side(p["dir"]), m.get("typ") or p["typ"]); self.ph_cancel[no] = time.time()
                self.log(f"[交易] {p['code']} {why}:先取消手動預掛 {no}")
            if iron and nos: self.alert(f"⛔ {self.name_of(p['code'])} {p['code']} 鐵律平倉:{why}", f"已取消你的預掛 {len(nos)} 筆,程式立即平倉 {p['qty']} 張")
            elif stopx and nos: self.alert(f"⛔ {self.name_of(p['code'])} {p['code']} 停損:{why}", f"停損不讓位給預掛:已取消你的預掛 {len(nos)} 筆,程式立即平倉 {p['qty']} 張")
        if str(why).startswith("停利") and p.get("tp") and self.prehang.get(p["code"]):   # 2026-12-07 13:35 使用者「假設如果預掛4.5%超過停利 4% 那就以停利4%就好 取消預掛的4.5%」
            far = [no for no in self.prehang[p["code"]] if float((self.man_meta.get(no) or {}).get("px") or 0) > 0 and (float(self.man_meta[no]["px"]) - p["tp"]) * p["dir"] > 1e-9]
            for no in far:
                self.prehang[p["code"]].remove(no); m = self.man_meta.pop(no, {})
                self.gw.cancel(no, p["code"], m.get("bs") or close_side(p["dir"]), m.get("typ") or p["typ"]); self.ph_cancel[no] = time.time()
                self.log(f"[交易] {p['code']} 停利 {p['tp']}:手動平倉預掛 {no} @ {m.get('px')} 比停利遠 → 取消,照停利平")
            if not self.prehang.get(p["code"]): self.prehang.pop(p["code"], None)
            if far: self.alert(f"✂ {self.name_of(p['code'])} {p['code']} 停利 {p['tp']}", f"你的平倉預掛比停利遠,已取消 {len(far)} 筆,程式照停利平")
        if self.prehang_wait(p["code"]):
            # 2026-11-08 18:26 使用者「進場6張 我預掛兩張」→「改」:預掛只蓋住一部分 → 沒預掛的張數程式照停利 / 停損平掉,預掛的照樣留著等成交
            #   (不掛元大條件單,維持「預掛跟條件單不同時存在」;平完剩預掛張數 → 回持倉中繼續等預掛)
            free = p["qty"] - self.ph_lots(p["code"])
            if any(not (self.man_meta.get(n) or {}).get("lots") for n in self.prehang.get(p["code"]) or []): free = 0   # 預掛張數不知道 → 當作全部都有預掛,照舊等
            if free > 0:
                self.log(f"[交易] 出場 {p['code']}:{why}(現價 {px})→ 預掛 {p['qty'] - free} 張留著,只平沒預掛的 {free} 張")
                self.alert(f"✂ {self.name_of(p['code'])} {p['code']} {why}", f"平沒預掛的 {free} 張;預掛 {p['qty'] - free} 張照樣等成交({self.prehang_deadline} 前沒成交由程式平)")
                p["exit_why"] = why; p["ph_part"] = True
                if p.get("oco_live"):                       # 沒預掛那幾張的條件單先刪,免得和程式的平倉單一起成交
                    self.gw.delete_oco(p["oco_no"]); p["oco_live"] = False; self.log(f"[交易] 刪除元大條件單 {p['oco_no']}")
                p["force_limit"] = force_limit or self.hm() >= "13:25"
                p["state"] = EXITING
                try: self.send_exit(p, free, px)
                except Exception:   # 2026-11-21 使用者「改 A」(A6):沒送出去(元大沒登入)→ 退回持倉中,之後再送(原本卡在「平倉中、單還在送」永遠不再送)
                    p["order"] = None; p["state"] = HOLDING; p.pop("ph_part", None); p["_xfail"] = time.time(); raise
                return
            if not p.get("_ph_log"): p["_ph_log"] = True; self.log(f"[交易] 出場 {p['code']}:{why} → 有手動預掛的平倉單,{self.prehang_deadline} 前先等它成交")
            return
        self.log(f"[交易] 出場 {p['code']}:{why}(現價 {px})")
        p["exit_why"] = why
        if p.get("oco_live"):                                   # 先刪元大條件單,免得和程式的平倉單一起成交
            self.gw.delete_oco(p["oco_no"]); p["oco_live"] = False
            self.log(f"[交易] 刪除元大條件單 {p['oco_no']}")
        p["force_limit"] = force_limit or self.hm() >= "13:25"
        p["state"] = EXITING
        try: self.send_exit(p, p["qty"], px)
        except Exception:   # 2026-11-21 使用者「改 A」(A6):同上,退回持倉中,之後再送
            p["order"] = None; p["state"] = HOLDING; p["_xfail"] = time.time(); raise

    def send_exit(self, p, lots, px):
        side = "S" if p["dir"] > 0 else "B"
        if self.exit_mode == "limitup" or p.get("force_limit") or self.hm() >= "13:25":
            self.send(p, "平倉", side, lots, 0, p["typ"], "H" if side == "B" else "L", "0")      # 空單買回掛漲停、多單賣出掛跌停,ROD
        else:
            self.send(p, "平倉", side, lots, shift(px, -self.slip * p["dir"]), p["typ"])

    def entry_fallback_lots(self, p, left):
        """改 C:IOC 沒成交完的張數能不能補、補幾張;不能補回 0(原因寫 log)"""
        c = p["code"]; last = self.last_px.get(c); sig = p.get("px_sig") or p["entry"] or last
        why = ("自動交易關閉" if not self.enabled else "緊急停止" if self.stop_file.exists() else
               "今天已全部平倉過" if getattr(self, "killed", False) else f"已過 {self.last_entry}" if self.hm() >= self.last_entry else
               f"已過 {self.j_to}(鐵律 ③)" if (not p.get("forced") and self.hm() > self.j_to and not (p.get("until_hm") and self.hm() < p["until_hm"])) else   # 2026-11-11 23:05 使用者「全改」(第三輪) 7
               "沒有即時價" if not last else f"現價 {last} 離訊號價 {sig} 超過 {self.max_dev}%" if sig and abs(last - sig) / sig * 100 > self.max_dev else "")
        if why:
            self.log(f"[交易] {c} 進場 IOC 沒成交 {left} 張,不補單:{why}"); return 0
        if self.max_amount > 0:
            fit = int((self.max_amount - self.amount_today - self.hold_reserve() - self.pend_reserve()) // ((last + self.lu_of(c, last)) * 1000))   # 2026-11-02 照元大:持倉漲停預留 + 每張 進場 + 漲停
            if fit < 1:
                self.log(f"[交易] {c} 進場 IOC 沒成交 {left} 張,不補單:今天成交金額額度不夠"); return 0
            left = min(left, fit)
        return left

    def entry_fallback_send(self, p, o):
        """改 C:IOC 這張單(o)確定結束,沒成交的張數改掛漲停買 / 跌停賣 ROD;送出回 True"""
        left = self.entry_fallback_lots(p, (o["want"] - o["filled"]) // 1000)
        if left <= 0:
            return False
        side = "B" if p["dir"] > 0 else "S"
        sig = p.get("px_sig") or p["entry"] or self.last_px.get(p["code"])
        px = fb_price(sig, p["dir"], self.ref_of(p["code"]) or 0, self.fb_pct)
        rf = self.ref_of(p["code"]) or 0   # 2026-11-11 22:20 使用者「不管進場部位如何 都受程式管束」:補單限價最遠到昨收 ±5%(做多往下取、做空往上取)
        if rf > 0 and self.ent_pct > 0:
            v_ = rf * (1 + p["dir"] * self.ent_fav / 100); t_ = tick_size(v_)   # 2026-11-25 有利方向最遠 +7%(做多)/ −7%(做空)
            e_ = round(math.floor(v_ / t_ + 1e-6) * t_ if p["dir"] > 0 else math.ceil(v_ / t_ - 1e-6) * t_, 2)
            if (p["dir"] > 0 and px > e_) or (p["dir"] < 0 and px < e_): self.log(f"[交易] {p['code']} 補單限價 {px} 超過昨收 {p['dir'] * self.ent_fav:+g}% → 改 {e_}"); px = e_   # 2026-11-08 16:09 使用者「改」:補單不再掛漲停 / 跌停(買方 / 賣方很少時會一路吃下去),改掛訊號價 ±1% 限價
        # 2026-11-21 使用者「全改」(檢查 輕a / T6):補單價比 IOC 高(做多往上 1%)→ 張數照補單價重算:IOC 已成交的金額 + 補單 ≤ 多空上限(鐵律 ⑤,最多 25 萬),
        #   一筆不超過上限;IOC 已成交 + 補單也不超過原本要的張數
        lim = self.cap_lim() if (self.cap > 0 or Trader.IRON_LOTS) else 0
        if lim > 0 and px > 0:
            used = p.get("pre_cost", 0.0) + o["cost"]; f_l = (p.get("pre_filled", 0) + o["filled"]) // 1000
            fit = min(int((lim - used + 1e-6) // (px * 1000)), max(0, self.lots_for(px) - f_l) if self.cap > 0 else left)
            if fit < left:
                self.log(f"[交易] {p['code']} 補單價 {px}:IOC 已成交 {f_l} 張({used:,.0f})+ 補 {left} 張會超過多空上限 {lim:,.0f} → 改補 {max(fit, 0)} 張(鐵律 ⑤)")
                left = max(fit, 0)
            if left <= 0:
                return False
        p["pre_filled"] = p.get("pre_filled", 0) + o["filled"]; p["pre_cost"] = p.get("pre_cost", 0.0) + o["cost"]
        p.pop("wait_confirm", None)
        p["ioc_want"] = p.get("ioc_want") or o["want"]
        p["ioc_got"] = p.get("ioc_got", 0) + o["filled"]; p.setdefault("ioc_sigs", []).extend(o.get("sigs") or [])   # 2026-11-21 使用者「全改」(檢查 T10):這張 IOC 已經算進來的成交(晚到的回報認重複用)
        self.log(f"[交易] {p['code']} 進場 IOC 成交 {o['filled'] // 1000}/{o['want'] // 1000} 張 → 剩 {left} 張改掛{'買' if side == 'B' else '賣'} {px}(訊號 {sig} {'+' if side == 'B' else '−'}{self.fb_pct:g}%,ROD,{self.fill_wait:.0f} 秒沒成交完取消)補進場")
        p["ioc_tag"] = o["tag"]
        self.send(p, "進場", side, left, px, p["typ"], " ", "0")
        p["order"]["fallback"] = True
        return True

    def man_close_apply(self, p):
        """2026-11-21 使用者「全改」(檢查 輕c):進場中記著的手動反方向成交(man_close)→ 轉持倉當下照手動平倉入帳(損益 / 成交金額);
           全部抵完 → 部位結束回 True;多出來的(元大變反向部位)推手機,交給對帳 / 13:22 複查"""
        mcl = p.pop("man_close", 0); mcc = p.pop("man_close_cost", 0.0); nos = p.pop("man_close_nos", [])
        if not mcl or p["state"] != HOLDING: return False
        for no_, k_ in nos: self.rt_mark(no_, k_)   # 2026-11-21 使用者「全改」(檢查 T7):這幾張(平倉 + 多出來的)下面都算進成交金額了 → 記下已算過,之後對帳不再算
        xp = mcc / mcl; take = min(mcl, max(p["qty"], 0)); extra = mcl - take; w0 = p.get("exit_why")
        p["exit_why"] = "元大條件單 / 手動"; self.book_close(p, take, xp)
        self.log(f"[交易] {p['code']} 進場中的手動反方向成交 {mcl} 張 @ {xp:.2f} → 先平掉部位 {take} 張,剩 {p['qty']} 張")
        if extra > 0:
            self.amount_today += xp * extra * 1000
            self.alert(f"⚠ {self.name_of(p['code'])} {p['code']} 手動反方向多了 {extra} 張", "元大變成反向部位,對帳 / 13:22 複查會以元大為準處理")
        if p["qty"] <= 0:
            self.n_trades += 1; p["order"] = None; self.finish_pos(p); self.flat_watch.pop(p["code"], None); return True
        p["exit_why"] = w0
        return False

    def sig_rebase(self, p, avg):
        """2026-11-23 使用者「所有的停損 都必須照真正的進場價來算」「停利也是」:判別式部位的停利 / 停損 % 照訊號(通知上的停利 / 停損 ÷ 訊號價)不變,
           價位改從元大實際成交均價算(有加碼用加碼後均價);一律從訊號那份重算(不在上一次重算的結果上再乘,避免升降單位誤差累積)。回 True = 有重算"""
        ps = p.get("px_sig"); tps, sls = p.get("tp_sig"), p.get("sl_sig")
        if p.get("forced") or p.get("over3") or p.get("judge") in (MANUAL, FORCED) or not ps or not avg or not (tps or sls): return False
        tp0, sl0 = p.get("tp"), p.get("sl")
        if tps: p["tp"] = px_tick(avg * tps / ps, avg)
        if sls: p["sl"] = self.cap_sl(p["code"], p["dir"], p["judge"], px_tick(avg * sls / ps, avg))
        if (p.get("tp"), p.get("sl")) != (tp0, sl0):
            self.log(f"[交易] {p['code']} {p['judge']} 均價 {avg:.2f}(訊號 {ps})→ 照成交價重算 停利 {tp0} → {p.get('tp')}、停損 {sl0} → {p.get('sl')}")
        return True

    def man_only(self, p, why):
        """2026-11-02 程式的進場單確定沒成交,但進場中有手動同方向成交 → 只用手動那幾張接成部位(不拿掉);沒有手動成交回 False"""
        ml, mc = p.pop("man_lots", 0), p.pop("man_cost", 0.0)
        if not ml:
            return False
        avg = mc / (ml * 1000); base = p.get("px_sig") or avg
        p["order"] = None; p.pop("wait_confirm", None)
        if p.get("forced"): self.set_forced_tpsl(p, avg)
        elif self.sig_rebase(p, avg): pass   # 2026-11-23
        elif base:
            if p.get("tp"): p["tp"] = px_tick(avg * p["tp"] / base, avg)   # 2026-11-22 取到升降單位
            if p.get("sl"): p["sl"] = self.cap_sl(p["code"], p["dir"], p["judge"], px_tick(avg * p["sl"] / base, avg))
        self.prot_clear(p["code"])   # 2026-11-21(檢查 T3):新部位,清掉上一筆的移平存檔
        p.update({"qty": ml, "entry": avg, "state": HOLDING, "t0": self.hm()}); self.amount_today += mc; self.n_trades += 1; self.save_state()
        if self.man_close_apply(p): return True              # 2026-11-21(檢查 輕c)
        p["_iron_pending"] = {"px": avg, "lots": ml, "what": "手動進場", "fills": p.pop("man_fills", None)}   # 2026-11-11 22:20 使用者「手動依舊受程式管束」
        self.log(f"[交易] {p['code']} {why},但有手動同方向成交 {ml} 張 → 接成程式部位 {p['judge']} 均價 {avg:.2f} 停利 {p['tp']} 停損 {p['sl']}")
        self.alert(f"✅ {self.name_of(p['code'])} {p['code']} 手動 {ml} 張已交給程式", f"均價 {avg:.2f}(停利 {p['tp']} / 停損 {p['sl']})")
        return True

    def after_report(self, p):
        o = p.get("order")
        if not o:
            return
        done = o["filled"] >= o["want"] or o.get("dead")
        if not done:
            return
        own = o["filled"]   # 2026-11-21 使用者「全改」(檢查 T7 / T10):這張單自己的成交股數(下面補單會併進 IOC 的)
        if not o.get("_rt_done") and not o.get("_rc"):   # 對帳轉的(_rc)已經記在對帳帳本
            o["_rt_done"] = True; self.rt_mark(o.get("no"), own // 1000)
        # 2026-10-31 改 C:進場 IOC 確定結束(元大回報取消 / 失效 / 價穩失效,不是程式自己等逾時)還有沒成交的 → 剩下的改掛漲停 / 跌停 ROD 補一次
        if (o["purpose"] == "進場" and self.entry_fallback and o.get("dead") and not o.get("timeout") and not o.get("fallback") and o.get("tif") != "0"
                and o.get("end_status") in (2, 24, 25) and not p.get("forced") and not p.get("close_after_entry") and o["filled"] < o["want"]):
            if self.entry_fallback_send(p, o):
                return
        if o["purpose"] == "進場" and p.get("pre_filled") is not None:   # 補單結束:和 IOC 那次的成交合併成同一個部位
            o["filled"] += p.pop("pre_filled"); o["cost"] += p.pop("pre_cost", 0.0)
        lots = o["filled"] // 1000; avg = o["cost"] / o["filled"] if o["filled"] else 0
        p["order"] = None
        if o["purpose"] == "進場" and lots > 0 and avg > 0: self.sig_rebase(p, avg)   # 2026-11-23 停損 / 停利照元大成交均價
        if o["purpose"] == "進場" and lots > 0 and p.get("man_lots"):   # 2026-11-02 進場中的手動同方向成交一起併進來,停利 / 停損照原本 % 從新均價重算
            ml, mc = p.pop("man_lots"), p.pop("man_cost", 0.0); base = avg
            o["cost"] += mc; lots += ml; avg = o["cost"] / (lots * 1000)
            if not p.get("forced") and base and not self.sig_rebase(p, avg):   # 2026-11-23 有訊號那份就從訊號重算(照合併後均價)
                if p.get("tp"): p["tp"] = px_tick(avg * p["tp"] / base, avg)   # 2026-11-22 取到升降單位
                if p.get("sl"): p["sl"] = self.cap_sl(p["code"], p["dir"], p["judge"], px_tick(avg * p["sl"] / base, avg))
            self.log(f"[交易] {p['code']} 進場單成交 {lots - ml} 張 + 手動 {ml} 張 → 併成 {lots} 張 均價 {avg:.2f}")
            p["_iron_pending"] = {"px": mc / (ml * 1000), "lots": ml, "what": "手動加碼(進場中)", "fills": p.pop("man_fills", None)}   # 2026-11-11 22:20 整個部位(程式 + 手動)照鐵律檢查
            self.alert(f"✅ {self.name_of(p['code'])} {p['code']} 手動 {ml} 張已交給程式", f"共 {lots} 張 均價 {avg:.2f}")
        if o["purpose"] == "進場":
            if lots == 0:
                if o.get("timeout") and not p.get("close_after_entry"):
                    # 2026-10-29 稽核 #5:IOC 等 fill_wait 秒沒回報 ≠ 沒成交(回報可能晚到)→ 部位留著「等確認」,晚到的成交照樣接;
                    #   confirm_wait 秒後還是 0(step 檢查)才拿掉
                    p["order"] = o
                    if not p.get("wait_confirm"):
                        p["wait_confirm"] = time.time()
                        self.log(f"[交易] {p['code']} 進場 {self.fill_wait:.0f} 秒沒成交回報 → 等確認(再等 {self.confirm_wait:.0f} 秒,晚到的成交照樣接)")
                    return
                rp = p.get("_rp")
                if rp and not rp.get("sent") and not p.get("close_after_entry"):   # 2026-12-23 14:56 使用者「改」(急殺 1%):時時監控版進場單因急殺取消 → 重掛一次在訊號價 ±1%
                    rp["sent"] = True
                    try:
                        self.send(p, "進場", rp["side"], rp["lots"], rp["px"], p["typ"], " ", "0")
                        self.log(f"[交易] {p['code']} 急殺 / 急拉 → 原單取消,重掛 {rp['lots']} 張 @ {rp['px']:.2f}(訊號價 ±{SSM_RUSH_PCT:g}%,只重掛一次)")
                        return
                    except Exception as e: self.log(f"[交易] {p['code']} 急殺重掛失敗 {e!r}")
                if o.get("ns") and self.ns_wait(p, o): return   # 2027-01-02 無券:30 秒內再送
                if self.man_only(p, "進場單沒成交"): return
                self.log(f"[交易] {p['code']} 進場沒成交,放棄"); self.positions.pop(p["code"], None); self.mark_skip(p)
                if p.get("forced") and not o.get("ns"): self.alert(f"⚠ 強制進場 {p['code']} 沒有成交", "元大回報委託結束、沒有成交")
                return
            if p.pop("wait_confirm", None):
                self.log(f"[交易] {p['code']} 等確認中收到晚到的進場成交 {lots} 張 @ {avg:.2f} → 轉持倉")
            p["qty"], p["entry"], p["state"], p["t0"] = lots, avg, HOLDING, self.hm()
            self.imp_card_fill(p, lots, avg)
            if not p.get("mt_px"): self.prot_clear(p["code"])   # 2026-11-21 使用者「全改」(檢查 T3):新進場成交 → 這檔存的移平 / 進場寬度一定是上一筆的,清掉(強制進場中已成交那段自己記的 mt_px 不動)
            p["entry_tag"] = o["tag"]                           # 2026-10-29 稽核 #5:同一張進場單之後晚到的成交(on_report)認得、併進來
            p["entry_got"], p["entry_want"], p["entry_sigs"] = own, o["want"], list(o.get("sigs") or [])   # 2026-11-21 使用者「全改」(檢查 T10):晚到的成交超過下單張數 + 同一筆收過 = 重複回報,不再併
            self.amount_today += o["cost"]                      # 2026-10-27 今天成交金額(買 + 賣)
            if self.man_close_apply(p): return                  # 2026-11-21(檢查 輕c):進場中的手動反方向成交先扣掉;扣完沒部位了就結束
            if p.get("close_after_entry"):                      # 平倉檢查:進場中就按了強平 → 成交多少馬上全部平掉
                self.n_trades += 1; self.log(f"[交易] {p['code']} 進場成交 {lots} 張,之前已按強平 → 馬上平倉")
                self.exit_pos(p, p.get("iron_part") if p.get("iron_part") and not p.get("forced_close") else "強平", avg, force_limit=True); return   # 2026-11-26 使用者「全改」(稽核 9):判別式進場中碰到鐵律 → 照原因平
            if p.get("exit_pending"):                           # 2026-10-29 稽核 #2:進場中收到平倉通知 → 成交轉持倉後馬上平
                self.n_trades += 1; why = p.pop("exit_pending"); self.log(f"[交易] {p['code']} 進場成交 {lots} 張,進場中已收到平倉通知 → 馬上平倉")
                self.exit_pos(p, why, self.last_px.get(p["code"], avg)); return
            self.n_trades += 1
            if p.get("forced"):
                if not p.get("carry"): p["_iron_pending"] = {"px": avg, "lots": lots, "what": "強制進場", "fills": None}   # 2026-11-11 23:05 使用者「全改」(第三輪) 4:強制進場成交價也照鐵律檢查(離昨收 ±5%)
                self.set_forced_tpsl(p, avg); self.save_state()
                c = p["code"]
                self.post(f"{self.name_of(c)} {c} {'做多' if p['dir'] > 0 else '做空'}進場 {avg:.2f}",
                          f"{p['t0']} {'自動' if p.get('imp_card') else '強制'} · 停利 {p['tp']:.2f} 停損 {p['sl']:.2f} · {lots}張 · {FORCED}", "long" if p["dir"] > 0 else "short")   # 2026-12-18 10:29 使用者「通知裡面 為何顯示 強制 我又沒有強制進場」:改進版自動進場走的是強制進場那條路 → 寫「改進版自動」
            if p.get("over3"): self.set_forced_tpsl(p, avg)   # 2026-11-11 16:49 超額補進場:判三 % 從實際均價算
            if (p.get("over3") or p.get("late")) and not p.get("forced"):
                # 2026-11-13 10:37 使用者「改」(還沒補上的 3):超額補進場 / 太晚補進場成交 → 進場欄發一張「補進場」卡(實際成交價、張數)
                c = p["code"]
                try: self.post(f"{self.name_of(c)} {c} {'做多' if p['dir'] > 0 else '做空'}補進場 {avg:.2f}",
                               f"{p['t0']} 元大 · {'超額補進' if p.get('over3') else '太晚補進'} · 停利 {p['tp']:.2f} 停損 {p['sl']:.2f} · {lots}張 · {p['judge']}", "long" if p["dir"] > 0 else "short")
                except Exception as e: self.log(f"[交易] 補進場發卡失敗 {e!r}")
            self.log(f"[交易] 持倉 {p['code']} {p['judge']} {'多' if p['dir'] > 0 else '空'} {lots} 張 均價 {avg:.2f} 停利 {p['tp']} 停損 {p['sl']}")
            self.real_ent_save(p)
            if self.oco_ok(p["code"]) and self.oco_tp(p) and p["sl"]:
                p["oco_no"] = None; self.oco_q.append(p["code"])
                self.gw.place_oco(p["code"], p["mkt"], p["dir"], p["qty"] or lots, self.oco_tp(p), self.oco_sl(p))
            return
        # 平倉
        take = min(lots, max(p["qty"], 0)); extra = lots - take
        self.book_close(p, take, avg)
        if extra > 0: self.amount_today += avg * extra * 1000   # 2026-11-21 使用者「全改」(檢查 T5):多平的那幾張也是元大的成交,算進今天成交金額(book_close 只算部位那幾張)
        if extra > 0:
            # 平倉檢查 #1 #2:程式的平倉單成交得比部位多(手動先平了 / 重送重複)= 多平了 → 反向的張數馬上補回
            self.log(f"[交易] !! {p['code']} 平倉成交 {lots} 張,部位只剩 {take} 張 → 多平 {extra} 張,馬上反向補回")
            self.alert(f"⚠ {p['code']} 多平 {extra} 張,已自動補回", f"{'漲停買回' if p['dir'] > 0 else '跌停賣出'} {extra} 張 ROD")
            mx = p.pop("_man_extra", None)   # 2026-11-26 使用者「全改」(稽核 2):手動多平的張數等多平補回結束再接成元三(不要被補回部位蓋掉)
            self.finish_pos(p)
            self.rebuy(p["code"], -p["dir"], extra, avg, p["mkt"])
            if mx:
                q = self.positions.get(p["code"])
                if q: q.setdefault("_man_extra", []).extend(mx)
                else: p["_man_extra"] = mx; self.man_extra_adopt(p)
            return
        if (p.get("ph_part") or self.prehang_wait(p["code"])) and p["qty"] > 0 and self.prehang.get(p["code"]) and not p.get("forced_close"):   # 2026-11-08 20:50 檢查:重開接回時 ph_part 記號沒了,預掛期間一樣只補沒預掛的
            # 2026-11-08 18:26 只平沒預掛的那幾張:平完 → 回持倉中、剩下的等預掛;沒平完 → 只重送沒預掛的張數
            keep = self.ph_lots(p["code"]); px = self.last_px.get(p["code"], avg or p["entry"])
            if p["qty"] <= keep:
                p.pop("ph_part", None); p["order"] = None; p["state"] = HOLDING; p["_ph_log"] = True
                self.log(f"[交易] {p['code']} 沒預掛的張數平完,剩預掛 {p['qty']} 張 → 回持倉中等預掛成交({self.prehang_deadline} 前沒成交由程式平)"); return
            if o.get("rej") or p.get("resend", 0) >= self.max_resend:   # 2026-11-26 使用者「全改」(稽核 1):被拒 / 重送用完 → 退回持倉中隔幾秒再送(不再卡住放棄)
                self.exit_retry(p, o); return
            p["resend"] = p.get("resend", 0) + 1
            self.log(f"[交易] {p['code']} 沒預掛的還剩 {p['qty'] - keep} 張沒平,再送(第 {p['resend']} 次)")
            p["force_limit"] = True; self.send_exit(p, p["qty"] - keep, px); return
        p.pop("ph_part", None)
        if p["qty"] > 0:      # 還沒平完(委託失效 / 被取消)→ 再送
            px = self.last_px.get(p["code"], avg or p["entry"])
            if o.get("shrink") or o.get("partial"):              # 是程式自己取消(手動先平一部分 / 加碼 / 接回時只掛一部分)→ 重送剩下的,不算失敗次數
                self.log(f"[交易] {p['code']} 平倉單已取消 / 成交 {lots} 張,剩 {p['qty']} 張重新送出")
                p["force_limit"] = True; self.send_exit(p, p["qty"], px); return
            # 2026-10-28 獨立檢查 #8:元大一直拒絕 → 不無限重送(原本重送 3 次後標 stuck 放棄)
            # 2026-11-26 使用者「全改」(稽核 1):被拒(或重送用完)→ 不馬上連送、也不放棄:退回持倉中,隔 2 / 5 / 10 秒(之後每 10 秒)再送,
            #   等的時候 ② / ④ / ⑥ 停利停損、13:20 平倉照常會觸發(exit_retry);失敗次數只算一次(verify 不再另外加)
            if o.get("rej") or p.get("resend", 0) >= self.max_resend:
                self.exit_retry(p, o); return
            p["resend"] = p.get("resend", 0) + 1
            self.log(f"[交易] {p['code']} 還剩 {p['qty']} 張沒平,再送(第 {p['resend']} 次)")
            if self.exit_mode == "limitup" or p.get("force_limit") or self.hm() >= "13:25":
                self.send_exit(p, p["qty"], px)
            else:
                self.send(p, "平倉", "S" if p["dir"] > 0 else "B", p["qty"], shift(px, -(self.slip + 3) * p["dir"]), p["typ"])
            return
        self.finish_pos(p)

    def exit_retry(self, p, o):
        """2026-11-26 使用者「全改」(稽核 1):平倉單被元大拒絕 / 元大沒在掛了 → 原本馬上連送 3 次就標 stuck(之後整天沒保護、13:21 備援也跳過)。
           改:每次失敗只算一次,部位退回持倉中(_xfail 記號),隔 2 / 5 / 10 秒(之後每 10 秒)由 step 照原因再送;等的時候 on_tick 的 ② / ④ / ⑥ / 停利停損、
           13:20 / 13:21 備援平倉照常;卡住期間手機最多 5 分鐘提醒一次"""
        n = p["resend"] = p.get("resend", 0) + 1; w = (2, 5, 10)[min(n, 3) - 1]
        p["order"] = None; p["state"] = HOLDING; p.pop("ph_part", None); p.pop("stuck", None)
        p["_xfail"] = time.time(); p["_xwait"] = w; p["_xwhy"] = p.get("exit_why") or "平倉重送"
        self.log(f"[交易] !! {p['code']} 平倉單沒成功({o.get('rej') or '元大沒在掛了 / 沒成交完'})→ 還剩 {p['qty']} 張,{w} 秒後再送(第 {n} 次失敗,不放棄;等的時候停損停利 / 13:20 照常)")
        if time.time() - p.get("_xalert", 0) >= 300:
            p["_xalert"] = time.time()
            self.alert(f"⚠⚠ {p['code']} 平倉失敗 {p['qty']} 張,自動重送中", f"{o.get('rej') or '元大沒在掛了'} · 程式每 {w} 秒重送(第 {n} 次),請到投資先生確認")


def _replace_retry(src, dst, tries=8):
    """2026-11-22 使用者「全部做」(U5):os.replace 遇到 Windows 檔案鎖(PermissionError)等一下重試;最後一次還失敗就丟出去"""
    for i in range(tries):
        try:
            os.replace(src, dst); return
        except PermissionError:
            if i == tries - 1: raise
            time.sleep(0.05 * (i + 1))


AMT_YES = ("額度", "金額", "上限", "限額", "超過", "不足")
IRON_MAX_POS = 12; IRON_MAX_POS_LO, IRON_MAX_POS_HI = 4, 30   # 2026-12-17 00:39 🔓→🔒 使用者「解鎖 改」(改進版現規 11/27 起 14 天主導$:7 檔 +355,207 → 12 檔 +465,252、輸天 0、盤中最深 −18,342 沒碰 2.8 萬停進 / 4 萬全平):上限 7 → 12(主導機「進場檔數」滾輪要自己調到 12 才生效)   # 2026-12-06 🔓→🔒 使用者「7檔 解鎖 改」(主導$ 只做前 14 個後:6 檔 +650,018 報酬風險比 44.8 → 7 檔 +743,665 / 46.6、輸天 4→3):預設 6 → 7   # 2026-12-04 使用者「監控檔數…原位置 改成 進場檔數 目前是7」「這就是同時進場上限 區間是4-30 中繼必須也要讀取這個設定」:⑩ 預設 7,主導機 App「進場檔數」滾輪(雲端 set.pos,4~30)由中繼 cap_sync 套用   # 舊:鐵律 ⑩:判別式自動進場同時最多 6 檔(只收緊不放寬)   # 2026-12-03 21:39 🔓→🔒 使用者「4檔改六檔 解鎖改」(原 4;39 天主導$ 4 檔 +386,673 / 6 檔 +527,226)   # 2026-12-04 14:31 🔓→🔒 使用者「解鎖 改」(6 檔、200 元;報酬風險比 / 資金使用率最好):預設 7 → 6(主導機「進場檔數」滾輪有設照滾輪)
OV1_CAP, OV1_K, OV1_N, OV1_DEDUCT, OV1_YIELD_S = 400000.0, 4, 1, 1, 15   # 2026-12-07 00:1x 🔓→🔒 使用者「解鎖 改 用同時1檔的版本 但是如果超額跟一般訊號同時出現 超額要讓位」:超額單(一張 > 多空上限)判別式持倉不足 4 檔、手上沒有其他超額 → 進 1 張(一張 ≤ 40 萬);超額在線時同時上限 7 → 6;先讓一般訊號 15 秒再進(雲端簡測 38 天 7 檔:+744,532 → +790,005、報酬風險比 46.7 → 49.5、最高同時本金 118.1 萬 → 116.6 萬)
AMT_NO = ("券", "庫存", "資格", "暫停", "停止", "處置", "全額", "注意股", "漲停", "跌停", "價格", "未開放", "權限")
def stop_path(cfg):
    """2026-10-31 緊急停止檔:這個檔案存在 = 不再自動進場(已有部位照常平倉、手機強制進場照常)。
       使用者「長按名揚四海。自動當沖 啟動緊急停止」:手機長按標題 → 電腦建立 / 刪除這個檔。
       預設放在程式資料夾(Windows = C:\\Yuanta\\bridge\\STOP);舊 bridge.env 寫的 Linux 路徑 /opt/... 在 Windows 上也改用程式資料夾"""
    import os
    v = str(cfg.get("TRADE_STOP_FILE", "") or "").strip()
    if not v or (os.name == "nt" and v.startswith("/")):
        return Path(__file__).resolve().parent / "STOP"
    return Path(v)


ELIG_NO = ("當沖", "先賣", "處置", "資格", "暫停", "停止", "全額", "注意股", "未開放", "權限", "券", "分盤", "預收")
def elig_reject(msg):
    """2026-10-31 元大拒絕原因是不是「這檔今天不能做」(資格類);價格 / 額度 / 金額這類不算(換個價、少張數還可能成交)"""
    m = str(msg or "")
    return any(k in m for k in ELIG_NO)


def amount_reject(msg):
    """2026-10-27 元大回的拒絕原因是不是跟金額 / 額度有關(是 → 退 1 張再掛);券源不足、沒資格、處置股、價格不對這些不算"""
    m = str(msg or "")
    return any(k in m for k in AMT_YES) and not any(k in m for k in AMT_NO)


CLOUD_SET = {}   # 2026-11-07 主導機的整組設定(手續費估算用);fetch_cap 讀到就更新


def fetch_cap(worker_url, push_key=""):
    """2026-11-02 多空上限主控(使用者:「金鑰裡面有5861的為主導機」):讀 5861 主導機設定的每筆上限(元);讀不到 / 沒設過 / 超出 5萬~50萬 → None(維持原值)"""
    global CAP_FROM_CACHE
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cloud_cap_last.json")   # 2026-11-20 使用者「改1234」 4:讀到就存一份,雲端讀不到用最後一次的
    try:
        r = urllib.request.urlopen(urllib.request.Request(f"{worker_url.rstrip('/')}/?cap=get&_={int(time.time())}", headers={"X-Push-Key": push_key or "", "User-Agent": "yuanta-bridge/1"}), timeout=8)
        j = json.loads(r.read().decode("utf-8")); CAP_FROM_CACHE = False
        try:
            with open(f + ".tmp", "w", encoding="utf-8") as fh: json.dump({"cap": j.get("cap"), "set": j.get("set"), "at": time.strftime("%Y-%m-%d %H:%M", time.gmtime(time.time() + 8 * 3600))}, fh, ensure_ascii=False)
            os.replace(f + ".tmp", f)
        except Exception: pass
    except Exception:
        try:
            with open(f, encoding="utf-8") as fh: j = json.load(fh)
            CAP_FROM_CACHE = True
        except Exception: return None
    if isinstance(j.get("set"), dict): CLOUD_SET.clear(); CLOUD_SET.update(j["set"])
    try: v = int(j.get("cap") or 0)
    except Exception: return None
    return v if 50000 <= v <= 500000 else None
CAP_FROM_CACHE = False   # fetch_cap 這次是不是用電腦存的(雲端讀不到)


def fetch_signals(worker_url, day, push_key=""):
    """抓手機今天的通知(雲端紀錄,新的在前)→ 回傳舊到新。2026-10-29 鑰匙:帶中繼金鑰(以後 Worker 全面要鑰匙時照樣讀得到)"""
    try:
        r = urllib.request.urlopen(urllib.request.Request(f"{worker_url.rstrip('/')}/?log=get&d={day}", headers={"X-Push-Key": push_key or ""}), timeout=10)
        js = json.loads(r.read().decode("utf-8"))
        return list(reversed(js)) if isinstance(js, list) else None
    except Exception:
        return None     # 2026-10-29 稽核 #1:讀取失敗回 None(跟「今天還沒有通知」的 [] 分開),prime 才不會把失敗當成「沒有舊通知」
