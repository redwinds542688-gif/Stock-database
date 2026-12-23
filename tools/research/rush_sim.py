# 急殺 / 急拉 重掛模擬(逐筆):時時監控版每筆候選 → 照實盤送單(訊號那根下一分 :02 秒、現價讓 2 檔、最多追 0.5%),60 秒內有沒有成交;
# 主動賣(空)/ 主動買(多)湧出 + 委買跌破限價 → 重掛在委買(最多離訊號價 RUSH%)
import sys, os, json, glob, math, bisect
D = os.path.dirname(os.path.abspath(__file__)); TK = os.path.expanduser('~/mnt/bridge/ticks_yuanta/')
RUSH = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0; K1 = float(sys.argv[2]) if len(sys.argv) > 2 else 5; K2 = float(sys.argv[3]) if len(sys.argv) > 3 else 3
def tick(p): return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5
def sec(s): h, m, x = s.split(':'); return int(h) * 3600 + int(m) * 60 + float(x)
def cost(e, x, sd):
    buy, sell = (e, x) if sd > 0 else (x, e); return (buy + sell) * 1000 * 0.001425 * 0.25 + sell * 1000 * 0.0015
out = []
for f in sorted(glob.glob(os.path.join(D, 'ssm_full2', 'ssm_full_*.json'))):
    day = f[-15:-5]; C = json.load(open(f, encoding='utf-8'))
    if not os.path.exists(TK + day + '.csv') or not C: continue
    codes = {c['code'] for c in C}; T = {}
    for ln in open(TK + day + '.csv', encoding='utf-8', errors='ignore'):
        p = ln.split(',')
        if p[0] in codes:
            try: T.setdefault(p[0], []).append((sec(p[1]), float(p[3]), float(p[4]), float(p[6]), float(p[7])))
            except Exception: pass
    for c in C:
        tk = T.get(c['code']) or []; sd = c['sd']; e = c['e']; tt = [x[0] for x in tk]
        if not tk or not c['last']: continue
        h, m = map(int, c['t'].split(':')); ts = (h * 3600 + (m + 1) * 60) + 2.0
        pre = [x for x in tk if x[0] < ts]
        if not pre: continue
        last = pre[-1][1]; tkz = tick(last)
        L = round(last - 2 * tkz * (-sd), 2) if sd < 0 else round(last + 2 * tkz, 2)   # 空 = 現價 −2 檔;多 = 現價 +2 檔
        cap = e * (1 - 0.005 * -sd) if sd < 0 else e * (1 + 0.005)
        if sd < 0: L = max(L, math.ceil(cap / tkz - 1e-9) * tkz)
        else: L = min(L, math.floor(cap / tkz + 1e-9) * tkz)
        base = [x for x in tk if ts - 362 <= x[0] < ts - 62]
        bs = sum(x[2] for x in base if (x[1] <= x[3] if sd < 0 else x[1] >= x[4])) / 30 or 1   # 前 5 分每 10 秒平均(順方向主動量)
        win = [x for x in tk if ts + 0.5 <= x[0] <= ts + 60]
        fill = next((x for x in win if (x[1] >= L if sd < 0 else x[1] <= L)), None)
        rush = None
        for i, x in enumerate(win):
            if fill and x[0] >= fill[0]: break
            j0 = bisect.bisect_left(tt, x[0] - 10); j1 = bisect.bisect_right(tt, x[0]); w10 = tk[j0:j1]
            a = sum(y[2] for y in w10 if (y[1] <= y[3] if sd < 0 else y[1] >= y[4])); b = sum(y[2] for y in w10 if (y[1] >= y[4] if sd < 0 else y[1] <= y[3]))
            q = x[3] if sd < 0 else x[4]
            if a >= K1 * (b + 1) and a >= K2 * bs and (q < L if sd < 0 else q > L):
                lim = e * (1 - RUSH / 100) if sd < 0 else e * (1 + RUSH / 100)
                R = math.ceil(lim / tkz - 1e-9) * tkz if sd < 0 else math.floor(lim / tkz + 1e-9) * tkz   # 直接掛到 RUSH% 上限(取消 + 重送要 1~2 秒,掛委買會追不到)
                k0 = bisect.bisect_right(tt, x[0] + 1.5); k1 = bisect.bisect_right(tt, x[0] + 60)
                f2 = next((y for y in tk[k0:k1] if (y[1] >= R if sd < 0 else y[1] <= R)), None)
                rush = (x[0], R, f2[1] if f2 else None); break
        ex = c['exit'] or [c['last'][0], c['last'][1], '13:24']; xp = ex[1]
        out.append(dict(d=day, nm=c['nm'], typ=c['typ'], e=e, L=L, fill=fill[1] if fill else None, rush=rush, xp=xp, sd=sd))
n = len(out); nf = sum(1 for o in out if o['fill']); nr = [o for o in out if not o['fill'] and o['rush'] and o['rush'][2]]
miss = [o for o in out if not o['fill'] and not (o['rush'] and o['rush'][2])]
print(f'RUSH {RUSH}% K1 {K1} K2 {K2}:候選 {n} 筆,照現在送單 60 秒內成交 {nf}、沒成交 {n - nf}(其中急殺重掛成交 {len(nr)})')
early = [o for o in out if o['fill'] and o['rush']]
print('  急殺判定比原本成交還早(會改成較差價)', len(early))
for o in early: print('    ', o['d'], o['nm'], o['typ'], '訊號', o['e'], '原限價', o['L'], '原本成交', o['fill'], '重掛', o['rush'][1], '每張少', round(abs(o['rush'][1] - o['L']) * 1000))
for o in nr: print('  重掛成交', o['d'], o['nm'], o['typ'], '訊號', o['e'], '原限價', o['L'], '重掛', o['rush'][1], '收', o['xp'], '每張', round((o['xp'] - o['rush'][1]) * 1000 * o['sd'] - cost(o['rush'][1], o['xp'], o['sd'])))
for o in miss: print('  仍沒成交', o['d'], o['nm'], o['typ'], '訊號', o['e'], '原限價', o['L'], '急殺判定' if o['rush'] else '沒判定', '若訊號價成交每張', round((o['xp'] - o['e']) * 1000 * o['sd'] - cost(o['e'], o['xp'], o['sd'])))
