# 2026-12-28 使用者「畫出大盤的 pl pt」「畫出 大盤 gl gt」:大盤(加權指數)乖離圖 GL/GT、壓力圖 PL/PT,照 App 畫法(只讀,產生 app_g.html / app_p.html)
import csv, json, sys
R = "/home/user/Stock-database/kline_index"; DAYS = ["2026-12-23", "2026-12-24", "2026-12-28"]; D = DAYS[-1]
px = {}
for f in ("2026-W52.csv", "2026-W53.csv"):
    for r in csv.DictReader(open(f"{R}/TAIEX/{f}")):
        if r["date"] in DAYS and "09:00" <= r["time"] <= "13:30": px[(r["date"], r["time"])] = float(r["close"])
B = []
for d in DAYS:
    vol = {r["time"]: float(r["vol"]) for r in csv.DictReader(open(f"{R}/MKTVOL/{d}.csv"))}
    for k in sorted(k for k in px if k[0] == d): B.append((k[0], k[1], px[k], vol.get(k[1], 0.0)))
n = len(B); CL = [b[2] for b in B]
KA = [sum(CL[i-9:i+1]) / 10 if i >= 27 else None for i in range(n)]; KB = [sum(CL[i-27:i+1]) / 28 if i >= 27 else None for i in range(n)]
GL = [(KA[i] - KB[i]) / KB[i] * 100 if KA[i] else None for i in range(n)]
GT = [None] * n
for i in range(n):
    w = GL[max(0, i-9):i+1]
    if GL[i] is not None and len(w) == 10 and None not in w: GT[i] = sum(w) / 10
tick = lambda p: 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5
PR = [None] * n
for i in range(30, n):
    if B[i-10][0] != B[i][0] or B[i][1] >= "13:25": continue
    vm = sum(b[3] for b in B[i-30:i]) / 30; vx = B[i][3] / vm if vm > 0 else 0
    sc = min(8, vx / (abs(CL[i] - CL[i-1]) / tick(CL[i]) + 1)); pre = CL[i] - CL[i-10]; PR[i] = sc if pre > 0 else -sc if pre < 0 else 0
def ma(a, k, mn):
    o = [None] * len(a); q = []
    for i, x in enumerate(a):
        if x is None: continue
        q.append(x); q = q[-k:]
        if len(q) >= mn: o[i] = sum(q) / len(q)
    return o
A_, B_ = ma(PR, 10, 5), ma(PR, 28, 10); PL = [a - b if a is not None and b is not None else None for a, b in zip(A_, B_)]; PT = ma(PL, 10, 5)
I = [i for i in range(n) if B[i][0] == D]
W, L, Rr, T, H = 1200, 80, 30, 100, 560; pw = W - L - Rr
mn = lambda t: int(t[:2]) * 60 + int(t[3:]); X = lambda t: L + (mn(t) - 540) / 270 * pw
INK, MUTE, GRID, BG = "#E8E8E8", "#9AA0A6", "#2C3138", "#14171A"
def chart(kind):
    if kind == "g":
        base, top, avg, bar = KB, (lambda i: KA[i]), (lambda i: KB[i] * (1 + GT[i] / 100) if GT[i] is not None else None), (lambda i: "#E0303F" if KA[i] >= KB[i] else "#2EE59D")
        title = "大盤(加權指數)乖離圖 GL / GT · 2026-12-28"; sub = "照 App 乖離圖畫法:柱 = Kb 到 Ka(GL,Ka 在 Kb 上紅、下綠)· 黃實線 = Kb(28 根均,跨日)· 紫虛線 = GT(Kb × (1 + GT%))"
        lg = [("rect", "#E0303F", "GL > 0"), ("rect", "#2EE59D", "GL < 0"), ("line", "#FFE14D", "Kb"), ("dash", "#B15CFF", "GT")]
        vals = lambda i: [KA[i], KB[i], avg(i)]
    else:
        base = KA; top = lambda i: KA[i] * (1 + PL[i] / 100) if PL[i] is not None else None; avg = lambda i: KA[i] * (1 + PT[i] / 100) if PT[i] is not None else None
        bar = lambda i: "#FFB300" if PL[i] >= 0 else "#00E5FF"
        title = "大盤(加權指數)壓力圖 PL / PT · 2026-12-28"; sub = "照 App 壓力圖畫法:柱 = Ka 到 Ka × (1 + PL%)(黃 = 壓力變大、藍 = 支撐變大)· 黃實線 = Ka(10 根均)· 紫虛線 = PT;量用大盤每分鐘成交量"
        lg = [("rect", "#FFB300", "PL > 0"), ("rect", "#00E5FF", "PL < 0"), ("line", "#FFE14D", "Ka"), ("dash", "#B15CFF", "PT")]
        vals = lambda i: [KA[i], top(i), avg(i), CL[i]]
    vs = [v for i in I for v in vals(i) if v is not None]; lo, hi = min(vs), max(vs); p = (hi - lo) * 0.05; lo -= p; hi += p
    Y = lambda v: T + (hi - v) / (hi - lo) * H
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{T+H+60}" font-family="Noto Sans CJK TC, sans-serif"><rect width="100%" height="100%" fill="{BG}"/>',
         f'<text x="{L}" y="34" fill="{INK}" font-size="22" font-weight="700">{title}</text><text x="{L}" y="58" fill="{MUTE}" font-size="12.5">{sub}</text>']
    for k in range(7):
        v = lo + (hi - lo) * k / 6; y = Y(v); s.append(f'<line x1="{L}" x2="{W-Rr}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}"/><text x="{L-8}" y="{y+4:.1f}" fill="{MUTE}" font-size="12" text-anchor="end">{v:,.0f}</text>')
    for t in ("09:00", "10:00", "11:00", "12:00", "13:00", "13:30"):
        x = X(t); s.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{T}" y2="{T+H}" stroke="{GRID}" stroke-dasharray="2 4"/><text x="{x:.1f}" y="{T+H+22}" fill="{MUTE}" font-size="12" text-anchor="middle">{t}</text>')
    bw = pw / 270 * 0.7
    for i in I:
        tp = top(i)
        if tp is None or base[i] is None: continue
        y0, y1 = Y(base[i]), Y(tp); s.append(f'<rect x="{X(B[i][1])-bw/2:.1f}" y="{min(y0,y1):.1f}" width="{bw:.1f}" height="{max(1,abs(y1-y0)):.1f}" fill="{bar(i)}"/>')
    pl = lambda f, col, dash: s.append(f'<polyline fill="none" stroke="{col}" stroke-width="2" {"stroke-dasharray=\"5 4\"" if dash else ""} points="' + " ".join(f"{X(B[i][1]):.1f},{Y(f(i)):.1f}" for i in I if f(i) is not None) + '"/>')
    pl(lambda i: base[i], "#FFE14D", False); pl(avg, "#B15CFF", True)
    x = W - Rr - 360
    for typ, col, lab in lg:
        if typ == "rect": s.append(f'<rect x="{x}" y="{T-24}" width="12" height="12" fill="{col}"/>')
        else: s.append(f'<line x1="{x-4}" x2="{x+18}" y1="{T-18}" y2="{T-18}" stroke="{col}" stroke-width="2" {"stroke-dasharray=\"5 4\"" if typ == "dash" else ""}/>')
        s.append(f'<text x="{x+22}" y="{T-13}" fill="{INK}" font-size="13">{lab}</text>'); x += 90
    s.append(f'<text x="{L}" y="{T-13}" fill="{MUTE}" font-size="13">加權指數</text></svg>')
    open(f"app_{kind}.html", "w").write('<html><body style="margin:0;background:#14171A">' + "".join(s) + "</body></html>")
chart("g"); chart("p")
for t in ("09:31", "10:30", "13:24"):
    i = [j for j in I if B[j][1] == t][0]; print(t, round(CL[i]), round(KA[i]), round(KB[i]), round(GL[i], 2), round(GT[i], 2))
