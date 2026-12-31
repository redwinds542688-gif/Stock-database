"""趨勢多空回測(雲端簡測):python3 bt_day.py 2026-12-30 [到 2026-12-30];KBMIN = kb 5 根斜率(%,順方向)門檻
進場 A = 6 條件成立的那根收盤;B = 之後破當天最低(空)/最高(多)才進(價 = 那個高低點,跳空就用開盤)
平倉 = 進場後第一根黃底(乖離同時縮小 + 5 根內 oa 穿 oc + kb/ob 順原方向斜率放緩)的收盤;沒有就 13:24 收盤
同股同方向一次一筆;成本 = 手續費 0.1425%×0.5 雙邊 + 當沖稅 0.15%"""
import sys, csv, glob, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import tl2
day = sys.argv[1]; wk = None
def conv_set(R, L, I, sd=0):
    if os.environ.get("YDEF", "cross") == "cross":   # 2026-12-31 使用者「Ka 穿 kb 且 oa 穿 ob 就是黃區」(5 根內兩個交叉都發生)
        # 12/31 修正:要往「反方向」穿(空單 = 往上穿回,多單 = 往下穿回),不然進場訊號自己的交叉會馬上觸發黃區;YDIR=0 回到不分方向
        YD = int(os.environ.get("YDIR", "1")) and sd
        cx = lambda a, b, j: L[a][j-1] is not None and L[b][j-1] is not None and ((L[a][j] - L[b][j]) > 0) != ((L[a][j-1] - L[b][j-1]) > 0) and (not YD or (L[a][j] - L[b][j]) * sd < 0)
        return {i for i in I if any(cx("ka", "kb", j) for j in range(i - 4, i + 1)) and any(cx("oa", "ob", j) for j in range(i - 4, i + 1))}
    gk = {i: abs(L["ka"][i]-L["kb"][i])/L["kb"][i]*100 for i in range(len(R)) if L["kb"][i] is not None}
    go = {i: max(L["oa"][i],L["ob"][i],L["oc"][i])-min(L["oa"][i],L["ob"][i],L["oc"][i]) for i in range(len(R)) if L["oc"][i] is not None}
    sh = lambda G,i: (i-5) in G and G[i] < G[i-5] and sum(G[j] < G[j-1] for j in range(i-4,i+1) if (j-1) in G) >= 4
    XK = os.environ.get("XK", "oc"); sg = lambda j: L["oa"][j] - L[XK][j] > 0   # XK = oa 要穿的線(使用者原定 oc;ob 比較快)
    sl = lambda k, j: (L[k][j] - L[k][j-3]) if L[k][j-3] is not None else None
    slow = lambda k, i: sl(k, i) is not None and sl(k, i-5) not in (None, 0) and sl(k, i) * (1 if sl(k, i-5) > 0 else -1) < abs(sl(k, i-5))
    return {i for i in I if sh(gk,i) and sh(go,i) and any(L["oc"][j-1] is not None and sg(j) != sg(j-1) for j in range(i-4, i+1)) and slow("kb", i) and slow("ob", i)}
cost = lambda e, x: (e + x) * 0.0007125 + x * 0.0015   # 每股成本(空:x 是買回;多:x 是賣出,稅都收賣出那邊,近似)
T = {"A": [], "B": []}
BAOM = float(os.environ.get("BAOM", "-99"))   # 保利盤況:大盤(加權)從進場後往有利方向走 ≥ BAOM% 才用爆量 K 被收破出場
def _mok(d, te, t, sd):
    if BAOM <= -99: return True
    tl2._env(d, t); b = tl2._IX.get(d) or []
    a = [r[3] for r in b if r[1] <= te]; c = [r[3] for r in b if r[1] <= t]
    return bool(a and c) and (c[-1] / a[-1] - 1) * 100 * sd >= BAOM
XMKT = int(os.environ.get("XMKT", "1"))
day2 = sys.argv[2] if len(sys.argv) > 2 else day
KBMIN = float(os.environ.get("BTKBMIN", "0"))   # (舊的單根門檻,現在用 tl2 的 ⑦)   # 2026-12-31 使用者「必須算出 kb 傾斜角度多少以上才做多空,太平不用做」
for d in sorted(os.listdir("kline_yuanta")):
    R = []
    for f in sorted(glob.glob(f"kline_yuanta/{d}/2026-W*.csv")):
        for r in csv.DictReader(open(f)):
            if day <= r["date"] <= day2 or r["date"] < day:
                if "09:00" <= r["time"] <= "13:30": R.append((r["date"], r["time"], float(r["high"]), float(r["low"]), float(r["close"]), float(r["volume"]), float(r["open"])))
    R = sorted(set(R))
    for dd in sorted({r[0] for r in R if day <= r[0] <= day2}):
        I = [i for i, r in enumerate(R) if r[0] == dd]
        if len(I) < 200 or I[0] < 80: continue
        L = tl2.lines(R, dd)
        last = max(i for i in I if R[i][1] <= "13:24")
        for sd in (-1, 1):
            C = conv_set(R, L, I, sd)
            sig = [i for i in I if R[i][1] <= "13:24" and tl2.kind(R, L, i, sd)]   # 原 / 甲 / 乙 三種
            kbs = lambda i: (L["kb"][i] - L["kb"][i-5]) / L["kb"][i-5] * 100 * sd
            sig = [i for i in sig if kbs(i) >= KBMIN]
            for mode in ("A", "B"):
                busy = -1
                for i in sig:
                    if i <= busy: continue
                    if mode == "A": e_i, ep = i, R[i][4]
                    else:
                        ext = min(R[j][3] for j in I if j <= i) if sd < 0 else max(R[j][2] for j in I if j <= i)
                        e_i = next((j for j in I if i < j <= last and (R[j][3] < ext if sd < 0 else R[j][2] > ext)), None)
                        if e_i is None: busy = last; continue
                        o = R[e_i][6]; ep = min(o, ext) if sd < 0 else max(o, ext)
                    # 2026-12-31 使用者:一個多空點只對應它後面最近的那一段黃區
                    j0 = min((q for q in C if q > i), default=None); z = set()
                    if j0 is not None:
                        z = {j0}
                        while (max(z) + 1) in C: z.add(max(z) + 1)
                    x_i = min((j for j in z if e_i < j <= last), default=last)
                    # 12/31 使用者「平倉也加環境元素」:黃區那根台指期還順著方向走(空:還在跌)= 掙扎,不平;整段都是掙扎就看下一段黃區
                    if XMKT:
                        x_i = next((j for j in sorted(C) if e_i < j <= last and j >= (j0 or 0) and not tl2.mkt_ok(R[j][0], R[j][1], sd)), last)
                    # 12/31 保利候選 BAO="G,V":浮盈曾 ≥ G% 後,最近一根順方向爆量 K(量倍 ≥ V)反向端被收盤穿過 → 收盤出(爆量 K 被收破)
                    if os.environ.get("BAO"):
                        G, V = map(float, os.environ["BAO"].split(",")); mfe = 0; bv = None
                        for j in range(e_i + 1, x_i + 1):
                            r = R[j]; mfe = max(mfe, ((r[2] - ep) if sd > 0 else (ep - r[3])) / ep * 100)
                            if bv is not None and mfe >= G and ((r[4] < bv) if sd > 0 else (r[4] > bv)) and _mok(dd, R[e_i][1], r[1], sd): x_i = j; break
                            pv = [R[q][5] for q in range(max(0, j - 30), j)]; qb = r[5] / (sum(pv) / len(pv) or 1) if pv else 0
                            if qb >= V and (r[4] - r[6]) * sd > 0: bv = r[3] if sd > 0 else r[2]
                    xp = R[x_i][4]; g = (xp - ep) * sd
                    T[mode].append(dict(day=dd, code=d, sd=sd, sig=R[i][1], ent=R[e_i][1], ep=ep, ext=R[x_i][1], xp=xp, gross=g/ep*100, net=(g - cost(ep, xp))/ep*100, yellow=x_i in C, bao=bool(os.environ.get('BAO')) and x_i not in C and x_i != last, kbs=kbs(i), kind=tl2.kind(R, L, i, sd)))
                    busy = x_i
json.dump(T, open(os.environ.get("OUT", "/dev/null"), "w"))
for mode, nm in (("A", "A 訊號就進"), ("B", "B 破當天高低才進")):
    t = T[mode]
    for sd, sn in ((-1, "空"), (1, "多"), (0, "合計")):
        u = [x for x in t if sd == 0 or x["sd"] == sd]
        if not u: print(nm, sn, "0 筆"); continue
        w = sum(x["net"] > 0 for x in u); y = sum(x["yellow"] for x in u)
        print(f"{nm} {sn}: {len(u)} 筆, 勝 {w} ({w/len(u)*100:.0f}%), 平均毛 {sum(x['gross'] for x in u)/len(u):+.2f}%, 平均淨 {sum(x['net'] for x in u)/len(u):+.2f}%, 淨合計 {sum(x['net'] for x in u):+.1f}%, 黃底平倉 {y} / 13:24 平 {len(u)-y}")
