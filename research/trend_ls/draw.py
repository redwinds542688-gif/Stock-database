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
R = sorted(set(R)); L = tl2.lines(R)
I = [i for i, r in enumerate(R) if r[0] == day]
hits = []
for i in I:
    for sd in (-1, 1):
        k = tl2.check(R, L, i, sd)
        if k and all(k) and "09:00" <= R[i][1] <= "13:24": hits.append((i, sd))
NEAR = int(os.environ.get("NEAR", "1"))   # 2026-12-31 使用者「以後多空都要畫,不是只畫一種」:預設開,哪個方向沒有全成立就標最接近的那根(不管差幾個)   # 2026-12-31 使用者「多空都要畫」:另外標「差 1~2 個條件」的點(空心三角,寫缺哪幾個),每個方向只標第一個最接近的
near = []
if NEAR:
    CN = "①②③④⑤⑥"
    for sd in (1, -1):
        if any(h[1] == sd for h in hits): continue   # 這個方向已經有全成立的點
        best = None
        for i in I:
            if not ("09:00" <= R[i][1] <= "13:24"): continue
            k = tl2.check(R, L, i, sd)
            if k and NEAR <= sum(k) < 6 and (best is None or sum(k) > best[1]): best = (i, sum(k), "".join(CN[j] for j in range(6) if not k[j]))
        if best: near.append((best[0], sd, best[1], best[2]))
CONV = int(os.environ.get("CONV", "0"))   # 2026-12-31 使用者「oa、ob、oc 乖離、ka、kb 乖離逐漸變小的位置」:兩邊同時收斂的根塗黃底
conv = set()
if CONV:
    gk = {i: abs(L["ka"][i] - L["kb"][i]) / L["kb"][i] * 100 for i in range(28, len(R))}
    go = {i: max(L["oa"][i], L["ob"][i], L["oc"][i]) - min(L["oa"][i], L["ob"][i], L["oc"][i]) for i in range(28, len(R))}
    shrink = lambda G, i: (i - 5) in G and G[i] < G[i - 5] and sum(G[j] < G[j - 1] for j in range(i - 4, i + 1) if (j - 1) in G) >= 4
    conv = {i for i in I if shrink(gk, i) and shrink(go, i)}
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
     f'<text x="{Lm}" y="58" fill="{MUTE}" font-size="12.5">趨勢空:① ka、kb、oa、ob、oc 都往下 ② ka 剛穿 kb ③ oa 剛穿(或貼著)ob ④ 綠 K 壓著 ka ⑤ ka、kb 很近(≤ 0.15%) ⑥ kb、ob、oc 已往下一小段</text>',
     f'<text x="{Lm}" y="78" fill="{MUTE}" font-size="12.5">趨勢多(鏡像):① ka、kb、oa、ob、oc 都往上 ② ka 剛上穿 kb ③ oa 剛上穿(或貼著)ob ④ 紅 K 撐在 ka 上 ⑤ ka、kb 很近(≤ 0.15%) ⑥ kb、ob、oc 已往上一小段</text>']
for k in range(6):
    v = lo + (hi - lo) * k / 5; y = Y1(v); s.append(f'<line x1="{Lm}" x2="{W-Rm}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}"/><text x="{Lm-8}" y="{y+4:.1f}" fill="{MUTE}" font-size="12" text-anchor="end">{v:.2f}</text>')
for t in ("09:00", "10:00", "11:00", "12:00", "13:00", "13:30"):
    x = Lm + (mn(t) - 540) / 271 * pw; s.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{T1}" y2="{T2+H2}" stroke="{GRID}" stroke-dasharray="2 4"/><text x="{x:.1f}" y="{T2+H2+22}" fill="{MUTE}" font-size="12" text-anchor="middle">{t}</text>')
for i in conv:
    x = X(i); s.append(f'<rect x="{x - pw/271/2:.1f}" y="{T1}" width="{pw/271:.2f}" height="{T2+H2-T1}" fill="#FFD54F" opacity="0.16"/>')
for (i, sd) in hits:
    x = X(i); col = "#2EE59D" if sd < 0 else "#FF5252"
    s.append(f'<rect x="{x-5:.1f}" y="{T1}" width="10" height="{T2+H2-T1}" fill="{col}" opacity="0.13"/>')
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
seen = set()
for (i, sd) in hits:
    x = X(i); c = R[i][4]; first = sd not in seen; seen.add(sd)
    if sd < 0:
        y = Y1(R[i][2]) - 10; s.append(f'<path d="M{x-8:.1f},{y-14:.1f} L{x+8:.1f},{y-14:.1f} L{x:.1f},{y:.1f} Z" fill="#2EE59D"/>')
        first and s.append(f'<text x="{x+12:.1f}" y="{y-16:.1f}" fill="{INK}" font-size="14" font-weight="700">{R[i][1]} 趨勢空 收 {c:.2f}</text>')
    else:
        y = Y1(R[i][3]) + 10; s.append(f'<path d="M{x-8:.1f},{y+14:.1f} L{x+8:.1f},{y+14:.1f} L{x:.1f},{y:.1f} Z" fill="#FF5252"/>')
        first and s.append(f'<text x="{x+12:.1f}" y="{y+28:.1f}" fill="{INK}" font-size="14" font-weight="700">{R[i][1]} 趨勢多 收 {c:.2f}</text>')
for (i, sd, n_, miss) in near:
    x = X(i); col = "#2EE59D" if sd < 0 else "#FF5252"; nm = "空" if sd < 0 else "多"
    if sd < 0:
        y = Y1(R[i][2]) - 10; s.append(f'<path d="M{x-8:.1f},{y-14:.1f} L{x+8:.1f},{y-14:.1f} L{x:.1f},{y:.1f} Z" fill="none" stroke="{col}" stroke-width="2"/>')
        s.append(f'<line x1="{x:.1f}" x2="{x+30:.1f}" y1="{y-14:.1f}" y2="{y-60:.1f}" stroke="{MUTE}"/><text x="{x+34:.1f}" y="{y-62:.1f}" fill="{INK}" font-size="13">{R[i][1]} 接近{nm}點 {n_}/6 · 缺{miss}</text>')
    else:
        y = Y1(R[i][3]) + 10; s.append(f'<path d="M{x-8:.1f},{y+14:.1f} L{x+8:.1f},{y+14:.1f} L{x:.1f},{y:.1f} Z" fill="none" stroke="{col}" stroke-width="2"/>')
        s.append(f'<line x1="{x:.1f}" x2="{x-30:.1f}" y1="{y+14:.1f}" y2="{y+60:.1f}" stroke="{MUTE}"/><text x="{x-34:.1f}" y="{y+72:.1f}" fill="{INK}" font-size="13" text-anchor="end">{R[i][1]} 接近{nm}點 {n_}/6 · 缺{miss}</text>')
s.append(f'<text x="{W-Rm}" y="{T1-12}" fill="{MUTE}" font-size="12" text-anchor="end">6 個條件全成立:{len(hits)} 根(綠底 = 空、紅底 = 多;只在每個方向第一根寫字;空心 = 最接近但沒全成立)' + (f';黃底 = ka/kb 和 oa/ob/oc 乖離同時在縮小({len(conv)} 根)' if CONV else '') + '</text></svg>')
open(out, "w").write('<html><body style="margin:0;background:#101317">' + "".join(s) + "</body></html>")
print("hits", [(R[i][1], sd) for i, sd in hits])
