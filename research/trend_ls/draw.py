"""(2026-12-31 使用者:以後多空都要畫 —— 每張圖多、空都要出現,沒有全成立就標最接近的)
畫「趨勢多空」條件在個股 1 分 K 上(K 線 + ka/kb、OBV + ob/oc,標出 6 個條件全成立的那根)。用法:python3 draw.py 代號 日期 輸出.html"""
import sys, csv, glob, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import tl2
cd, day, out = sys.argv[1], sys.argv[2], sys.argv[3]
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
R = []
for f in sorted(glob.glob(f"{ROOT}/kline_yuanta/{cd}/2026-W*.csv")):
    for r in csv.DictReader(open(f)):
        if "09:00" <= r["time"] <= "13:30": R.append((r["date"], r["time"], float(r["high"]), float(r["low"]), float(r["close"]), float(r["volume"]), float(r["open"])))
R = sorted(set(R)); L = tl2.lines(R, day)
I = [i for i, r in enumerate(R) if r[0] == day]
hits = []; HK = {}   # HK = 訊號種類(原 / 甲 回壓 / 乙 剛轉)
for i in I:
    for sd in (-1, 1):
        kd = tl2.kind(R, L, i, sd)
        if kd and "09:00" <= R[i][1] <= "13:24": hits.append((i, sd)); HK[(i, sd)] = kd
NEAR = int(os.environ.get("NEAR", "1"))   # 2026-12-31 使用者「以後多空都要畫,不是只畫一種」:預設開,哪個方向沒有全成立就標最接近的那根(不管差幾個)   # 2026-12-31 使用者「多空都要畫」:另外標「差 1~2 個條件」的點(空心三角,寫缺哪幾個),每個方向只標第一個最接近的
near = []
if NEAR:
    CN = "①②③④⑤⑥⑦"
    for sd in (1, -1):
        if any(h[1] == sd for h in hits): continue   # 這個方向已經有全成立的點
        best = None
        for i in I:
            if not ("09:00" <= R[i][1] <= "13:24"): continue
            k = tl2.check(R, L, i, sd)
            if k and NEAR <= sum(k) < len(k) and (best is None or sum(k) > best[1]): best = (i, sum(k), "".join(CN[j] for j in range(len(k)) if not k[j]))
        if best: near.append((best[0], sd, best[1], best[2]))
CONV = int(os.environ.get("CONV", "0"))   # 2026-12-31 使用者「oa、ob、oc 乖離、ka、kb 乖離逐漸變小的位置」:兩邊同時收斂的根塗黃底
conv = set(); convlo = set(); convhi = set()
if CONV:
    gk = {i: abs(L["ka"][i] - L["kb"][i]) / L["kb"][i] * 100 for i in range(28, len(R)) if L["kb"][i] is not None}
    go = {i: max(L["oa"][i], L["ob"][i], L["oc"][i]) - min(L["oa"][i], L["ob"][i], L["oc"][i]) for i in range(28, len(R)) if L["oc"][i] is not None}
    shrink = lambda G, i: (i - 5) in G and G[i] < G[i - 5] and sum(G[j] < G[j - 1] for j in range(i - 4, i + 1) if (j - 1) in G) >= 4
    conv = {i for i in I if shrink(gk, i) and shrink(go, i)}
    YDEF = os.environ.get("YDEF", "cross")   # 2026-12-31 使用者「Ka 穿 kb 且 oa 穿 ob 就是黃區」
    if YDEF == "cross":
        cx = lambda a, b, j, sd: L[a][j-1] is not None and L[b][j-1] is not None and ((L[a][j] - L[b][j]) > 0) != ((L[a][j-1] - L[b][j-1]) > 0) and (not int(os.environ.get("YDIR", "1")) or (L[a][j] - L[b][j]) * sd < 0)
        CV = {sd: {i for i in I if any(cx("ka", "kb", j, sd) for j in range(i - 4, i + 1)) and any(cx("oa", "ob", j, sd) for j in range(i - 4, i + 1))} for sd in (-1, 1)}   # 12/31 黃區要往反方向穿
        conv = CV[-1] | CV[1]
    # 2026-12-31 使用者「黃色區域再加上 oa 必須穿越 oc」:這根或前 XN 根內 oa 和 oc 交叉過(oa−oc 變號)
    XN = int(os.environ.get("XN", "5")) if YDEF != "cross" else 0
    if XN:
        XK = os.environ.get("XK", "oc"); sg = lambda j: (L["oa"][j] - L[XK][j]) > 0   # XK = oa 要穿的線(使用者原定 oc;ob 比較快)
        conv = {i for i in conv if any(L["oc"][j-1] is not None and sg(j) != sg(j-1) for j in range(i - XN + 1, i + 1))}
    # 2026-12-31 使用者「加上 ob、kb 傾斜角度放緩」:ob、kb 近 3 根的斜率(絕對值)都比 5 根前小
    if YDEF != "cross" and int(os.environ.get("SLOW", "1")):
        # 順著 5 根前的方向看:原本往下的線現在跌得比較慢或已經往上,都算放緩(轉向不算變陡)
        sl = lambda k, j: (L[k][j] - L[k][j-3]) if L[k][j-3] is not None else None
        slow = lambda k, i: sl(k, i) is not None and sl(k, i-5) not in (None, 0) and sl(k, i) * (1 if sl(k, i-5) > 0 else -1) < abs(sl(k, i-5))
        conv = {i for i in conv if slow("kb", i) and slow("ob", i)}
    # 2026-12-31 使用者「有創新低或新高的地方才算」:黃底那根或前 LOOK(15)根有當天到當時的最低 / 最高才留(新低 = 藍、新高 = 黃)
    LOOK = int(os.environ.get("LOOK", "15")); convlo, convhi = set(), set()
    for i in conv:
        w = [j for j in range(i - LOOK, i + 1) if j in I]   # 先創低 / 高、之後才收斂 → 往前看 LOOK 根
        dlo = min(R[j][3] for j in I if j <= i); dhi = max(R[j][2] for j in I if j <= i)
        nlo = any(R[j][3] <= min(R[q][3] for q in I if q <= j) for j in w) and min(R[j][3] for j in w) == dlo
        nhi = any(R[j][2] >= max(R[q][2] for q in I if q <= j) for j in w) and max(R[j][2] for j in w) == dhi
        if nlo: convlo.add(i)
        elif nhi: convhi.add(i)
    if int(os.environ.get("CONVNH", "0")): conv = convlo | convhi   # 預設不篩(使用者:新高新低是指多空點位)
    else: convlo, convhi = set(), set()
W, Lm, Rm = 1200, 70, 20; pw = W - Lm - Rm; T1, H1, T2, H2 = 110, 380, 560, 220; H = T2 + H2 + 50
mn = lambda t: int(t[:2]) * 60 + int(t[3:]); X = lambda i: Lm + (mn(R[i][1]) - 540 + 0.5) / 271 * pw
vs = [x for i in I for x in (R[i][2], R[i][3], L["ka"][i], L["kb"][i]) if x is not None]; lo, hi = min(vs), max(vs); p = (hi - lo) * 0.06; lo -= p; hi += p
Y1 = lambda v: T1 + (hi - v) / (hi - lo) * H1
os_ = [L[k][i] for i in I for k in ("oa", "ob", "oc") if L[k][i] is not None]; olo, ohi = min(os_), max(os_); p = (ohi - olo) * 0.08; olo -= p; ohi += p
Y2 = lambda v: T2 + (ohi - v) / (ohi - olo) * H2
INK, MUTE, GRID, BG = "#E8E8E8", "#9AA0A6", "#2C3138", "#101317"
KA, KB, OA, OB, OC = "#E040FB", "#26C6DA", "#FF5252", "#26C6DA", "#FFD54F"
s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="Noto Sans CJK TC, sans-serif"><rect width="100%" height="100%" fill="{BG}"/>',
     f'<text x="{Lm}" y="34" fill="{INK}" font-size="22" font-weight="700">趨勢多空 · {cd} · {day} 1 分 K</text>',
     f'<text x="{Lm}" y="58" fill="{MUTE}" font-size="12.5">趨勢空:① ka、kb、oa、ob、oc 都往下 ② ka 剛穿 kb ③ oa 剛穿(或貼著)ob ④ 綠 K 壓著 ka ⑤ ka、kb 很近(≤ 0.15%) ⑥ kb、ob、oc 已往下一小段' + (f' ⑦ kb/ob/oc 連 {tl2.KBN} 根都夠斜' if tl2.KBMIN > 0 else '') + '</text>',
     f'<text x="{Lm}" y="78" fill="{MUTE}" font-size="12.5">趨勢多(鏡像):① ka、kb、oa、ob、oc 都往上 ② ka 剛上穿 kb ③ oa 剛上穿(或貼著)ob ④ 紅 K 撐在 ka 上 ⑤ ka、kb 很近(≤ 0.15%) ⑥ kb、ob、oc 已往上一小段' + (f' ⑦ kb/ob/oc 連 {tl2.KBN} 根都夠斜' if tl2.KBMIN > 0 else '') + '</text>']
for k in range(6):
    v = lo + (hi - lo) * k / 5; y = Y1(v); s.append(f'<line x1="{Lm}" x2="{W-Rm}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}"/><text x="{Lm-8}" y="{y+4:.1f}" fill="{MUTE}" font-size="12" text-anchor="end">{v:.2f}</text>')
for t in ("09:00", "10:00", "11:00", "12:00", "13:00", "13:30"):
    x = Lm + (mn(t) - 540) / 271 * pw; s.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{T1}" y2="{T2+H2}" stroke="{GRID}" stroke-dasharray="2 4"/><text x="{x:.1f}" y="{T2+H2+22}" fill="{MUTE}" font-size="12" text-anchor="middle">{t}</text>')
# 2026-12-31 使用者「要先有多空點再畫黃色區,多空點之前的黃區不用畫,一個多空點只對應後面最近的那個黃區」
ZONE = {}   # (訊號根, 方向) → 它後面最近那一段黃區(連續的根)
if CONV and int(os.environ.get("ZONEONLY", "1")):
    for (i, sd) in hits:
        cs = CV[sd] if "CV" in globals() else conv   # 依方向的黃區
        j = min((q for q in cs if q > i), default=None)
        if j is None: continue
        z = {j}
        while (max(z) + 1) in cs: z.add(max(z) + 1)
        ZONE[(i, sd)] = z
    conv = set().union(*ZONE.values()) if ZONE else set()
for i in conv:
    x = X(i); s.append(f'<rect x="{x - pw/271/2:.1f}" y="{T1}" width="{pw/271:.2f}" height="{T2+H2-T1}" fill="{"#4FC3F7" if i in convlo else "#FFD54F"}" opacity="0.2"/>')
# 2026-12-31 使用者「多空點像黃色區那樣畫出來」:全成立 = 深色整條帶(紅 = 多、綠 = 空);差 1 個條件 = 淡色帶
FIVE = {}
for i in I:
    if not ("09:00" <= R[i][1] <= "13:24"): continue
    for sd in (-1, 1):
        k = tl2.check(R, L, i, sd)
        if k and sum(k) == len(k) - 1: FIVE[(i, sd)] = 1
bwid = pw / 271
for (i, sd) in FIVE:
    x = X(i); col = "#2EE59D" if sd < 0 else "#FF5252"
    s.append(f'<rect x="{x - bwid/2:.1f}" y="{T1}" width="{bwid:.2f}" height="{T2+H2-T1}" fill="{col}" opacity="0.14"/>')
for (i, sd) in hits:
    x = X(i); col = "#2EE59D" if sd < 0 else "#FF5252"
    s.append(f'<rect x="{x - max(bwid, 6)/2:.1f}" y="{T1}" width="{max(bwid, 6):.2f}" height="{T2+H2-T1}" fill="{col}" opacity="0.45"/>')
bw = pw / 271 * 0.62
for i in I:
    d, t, h, l, c, v, o = R[i]; col = "#FF4D5E" if c > o else "#1FD18A" if c < o else "#DDDDDD"; x = X(i)
    s.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{Y1(h):.1f}" y2="{Y1(l):.1f}" stroke="{col}" stroke-width="1"/><rect x="{x-bw/2:.1f}" y="{min(Y1(o),Y1(c)):.1f}" width="{bw:.1f}" height="{max(1,abs(Y1(o)-Y1(c))):.1f}" fill="{col}"/>')
def line(k, Y, col, w=1.6):
    s.append(f'<polyline fill="none" stroke="{col}" stroke-width="{w}" points="' + " ".join(f"{X(i):.1f},{Y(L[k][i]):.1f}" for i in I if L[k][i] is not None) + '"/>')
line("ka", Y1, KA); line("kb", Y1, KB); line("oa", Y2, OA); line("ob", Y2, OB); line("oc", Y2, OC)
s.append(f'<line x1="{Lm}" x2="{W-Rm}" y1="{T2-8}" y2="{T2-8}" stroke="{GRID}"/>')
lg = lambda x, y, col, lab: s.append(f'<line x1="{x}" x2="{x+22}" y1="{y-4}" y2="{y-4}" stroke="{col}" stroke-width="2.5"/><text x="{x+28}" y="{y}" fill="{INK}" font-size="13">{lab}</text>')
lg(Lm, T1 - 16, KA, "ka 價均 10"); lg(Lm + 130, T1 - 16, KB, "kb 價均 28")
lg(Lm, T2 + 12, OA, "oa OBV"); lg(Lm + 110, T2 + 12, OB, "ob OBV 均 10"); lg(Lm + 250, T2 + 12, OC, "oc OBV 均 28")
# 2026-12-31 使用者「有創新低或新高的地方才算」(指多空點位):6 條件成立只是訊號,之後破當天最低(空)/ 最高(多)才進場;13:24 前沒破就不進場
BRK = int(os.environ.get("BRK", "1")); brk = {}
if BRK:
    for (i, sd) in hits:
        ext = min(R[j][3] for j in I if j <= i) if sd < 0 else max(R[j][2] for j in I if j <= i)
        k = next((j for j in I if j > i and R[j][1] <= "13:24" and (R[j][3] < ext if sd < 0 else R[j][2] > ext)), None)
        brk[(i, sd)] = (k, ext)
    done = set()
    for (i, sd), (k, ext) in brk.items():
        col = "#2EE59D" if sd < 0 else "#FF5252"; nm = "空" if sd < 0 else "多"; y = Y1(ext)
        xe = X(k) if k is not None else X(I[-1])
        s.append(f'<line x1="{X(i):.1f}" x2="{xe:.1f}" y1="{y:.1f}" y2="{y:.1f}" stroke="{col}" stroke-width="1.2" stroke-dasharray="5 4" opacity="0.8"/>')
        if k is None:
            if (None, sd) not in done:
                done.add((None, sd)); s.append(f'<text x="{X(i)+12:.1f}" y="{y + (-8 if sd < 0 else 18):.1f}" fill="{INK}" font-size="13">{"低" if sd < 0 else "高"} {ext:g} 沒破,不進</text>')
        elif (k, sd) not in done:
            done.add((k, sd)); x = X(k)
            s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{col}" stroke="#101317" stroke-width="2"/>')
            s.append(f'<text x="{x+12 if x < W-Rm-160 else x-12:.1f}" text-anchor="{"start" if x < W-Rm-160 else "end"}" y="{y + (-12 if sd < 0 else 22):.1f}" fill="{INK}" font-size="12.5" font-weight="700">{R[k][1]} 破{"低" if sd < 0 else "高"}進 {ext:g}</text>')
# 2026-12-31 使用者「畫多空點跟平倉點」:A = 訊號那根收盤進、B = 破當天高低進;平倉 = 進場後第一根黃底收盤,沒有就 13:24 收盤(同 bt_day.py)
if CONV:
    last = max(i for i in I if R[i][1] <= "13:24"); tr = []
    for mode in ("A", "B"):
        for sd in (-1, 1):
            busy = -1
            for (i, s_) in hits:
                if s_ != sd or i <= busy: continue
                if mode == "A": e_i, ep = i, R[i][4]
                else:
                    k, ext = brk.get((i, sd), (None, None)) if BRK else (None, None)
                    if k is None: busy = last; continue
                    o = R[k][6]; e_i, ep = k, (min(o, ext) if sd < 0 else max(o, ext))
                zz = ZONE.get((i, sd), set()) if int(os.environ.get("ZONEONLY", "1")) else conv   # 平倉只看這個訊號對應的那段黃區
                x_i = min((j for j in zz if e_i < j <= last), default=last); xp = R[x_i][4]
                net = ((xp - ep) * sd - ((ep + xp) * 0.0007125 + xp * 0.0015)) / ep * 100
                tr.append((mode, sd, e_i, ep, x_i, xp, net)); busy = x_i
    for n, (mode, sd, e_i, ep, x_i, xp, net) in enumerate(tr):
        x = X(x_i); y = Y1(xp); col = "#FFFFFF"
        s.append(f'<path d="M{x-6:.1f},{y-6:.1f} L{x+6:.1f},{y+6:.1f} M{x-6:.1f},{y+6:.1f} L{x+6:.1f},{y-6:.1f}" stroke="{col}" stroke-width="2.5"/>')
        s.append(f'<line x1="{X(e_i):.1f}" x2="{x:.1f}" y1="{Y1(ep):.1f}" y2="{y:.1f}" stroke="{"#2EE59D" if sd < 0 else "#FF5252"}" stroke-width="1" stroke-dasharray="2 3" opacity="0.9"/>')
        dy = (24 + 15 * (n % 3)) if sd < 0 else -(14 + 15 * (n % 3))   # 空單平倉文字放白叉下方、多單放上方,避免壓到進場文字
        s.append(f'<text x="{x+10 if x < W-Rm-150 else x-10:.1f}" text-anchor="{"start" if x < W-Rm-150 else "end"}" y="{y + dy:.1f}" fill="{INK}" font-size="13">{mode}平 {R[x_i][1]} {net:+.2f}%</text>')
    print("trades", [(m, sd, R[e][1], ep, R[x][1], xp, round(nt, 2)) for m, sd, e, ep, x, xp, nt in tr])
seen = set()
for (i, sd) in hits:
    x = X(i); c = R[i][4]; first = (sd, HK[(i, sd)]) not in seen; seen.add((sd, HK[(i, sd)])); kn = {"原": "", "甲": "(甲)", "乙": "(乙)"}[HK[(i, sd)]]
    if sd < 0:
        y = Y1(R[i][2]) - 10; s.append(f'<path d="M{x-8:.1f},{y-14:.1f} L{x+8:.1f},{y-14:.1f} L{x:.1f},{y:.1f} Z" fill="#2EE59D"/>')
        first and s.append(f'<text x="{x+12:.1f}" y="{y-16:.1f}" fill="{INK}" font-size="14" font-weight="700">{R[i][1]} 空{kn} {c:g}</text>')
    else:
        y = Y1(R[i][3]) + 10; s.append(f'<path d="M{x-8:.1f},{y+14:.1f} L{x+8:.1f},{y+14:.1f} L{x:.1f},{y:.1f} Z" fill="#FF5252"/>')
        first and s.append(f'<text x="{x+12:.1f}" y="{y+28:.1f}" fill="{INK}" font-size="14" font-weight="700">{R[i][1]} 多{kn} {c:g}</text>')
for (i, sd, n_, miss) in near:
    x = X(i); col = "#2EE59D" if sd < 0 else "#FF5252"; nm = "空" if sd < 0 else "多"
    if sd < 0:
        y = Y1(R[i][2]) - 10; s.append(f'<path d="M{x-8:.1f},{y-14:.1f} L{x+8:.1f},{y-14:.1f} L{x:.1f},{y:.1f} Z" fill="none" stroke="{col}" stroke-width="2"/>')
        s.append(f'<line x1="{x:.1f}" x2="{x+30:.1f}" y1="{y-14:.1f}" y2="{y-60:.1f}" stroke="{MUTE}"/><text x="{x+34:.1f}" y="{y-62:.1f}" fill="{INK}" font-size="13">{R[i][1]} 接近{nm}點 {n_}/{6 + (tl2.KBMIN > 0) + bool(tl2.NEWX)} · 缺{miss}</text>')
    else:
        y = Y1(R[i][3]) + 10; s.append(f'<path d="M{x-8:.1f},{y+14:.1f} L{x+8:.1f},{y+14:.1f} L{x:.1f},{y:.1f} Z" fill="none" stroke="{col}" stroke-width="2"/>')
        s.append(f'<line x1="{x:.1f}" x2="{x-30:.1f}" y1="{y+14:.1f}" y2="{min(y+60, T2-62):.1f}" stroke="{MUTE}"/><text x="{x-34:.1f}" y="{min(y+72, T2-50):.1f}" fill="{INK}" font-size="13" text-anchor="end">{R[i][1]} 接近{nm}點 {n_}/{6 + (tl2.KBMIN > 0) + bool(tl2.NEWX)} · 缺{miss}</text>')
_lg1 = f"訊號 {len(hits)} 根(原 = 全成立、甲 = 趨勢中回壓、乙 = 剛轉;深紅帶 = 多點、深綠帶 = 空點;淡色帶 = 差 1 個條件;空心 = 最接近;白叉 = 平倉)" + (";虛線 = 當天最低/最高,破了(圓點)才進場" if BRK else "")
_lg2 = (f"黃底 = {'5 根內 ka 反向穿 kb 且 oa 反向穿 ob(空單 = 往上穿回)' if os.environ.get('YDEF', 'cross') == 'cross' else '乖離縮小 + oa 穿 ' + os.environ.get('XK', 'oc') + ' + 斜率放緩'};只畫每個多空點後面最近的一段({len(conv)} 根)" if CONV else "")
s.append(f'<text x="{W-Rm-6}" y="{T2-34}" fill="{MUTE}" font-size="11.5" text-anchor="end">{_lg1}</text><text x="{W-Rm-6}" y="{T2-16}" fill="{MUTE}" font-size="11.5" text-anchor="end">{_lg2}</text></svg>')
open(out, "w").write('<html><body style="margin:0;background:#101317">' + "".join(s) + "</body></html>")
print("種類", sorted((R[i][1], sd, k) for (i, sd), k in HK.items())); print("差1", sorted((R[i][1], sd) for i, sd in FIVE)); print("hits", [(R[i][1], sd) for i, sd in hits], "進場", sorted({(R[k][1], sd, e) for (i, sd), (k, e) in brk.items() if k is not None}))
