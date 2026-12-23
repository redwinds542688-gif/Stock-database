# 時時監控版 主導$ 回測(只用每日快取 ssm_full2/ssm_full_<日>.json;20 萬分級 張數、同時 12 檔 / 超額 1 檔、速單 ≤5、500 萬額度、加碼、2.8 萬停進 / 4 萬全平、費稅)
# 用法:python ssm_lead_sim.py <快取資料夾> <日期…> [--out rows.json]   (= ssm_simfull.py 的資金模擬段,2026-12-23 抽出,給每日究極檢討用)
import json, sys, collections
BUD = None
args = [a for a in sys.argv[1:]]
SRC = args[0].rstrip('/\\') + '/ssm_full_'
days = [x for x in args[1:] if x.startswith('2026-') or x.startswith('2027-')]
OUT = args[args.index('--out') + 1] if '--out' in args else None
STOPNEW, CLOSEALL = (-28000, -40000)
def lots_of(px):
    v = px * 1000
    if BUD:   # 每筆投資金額(使用者 18:29「增加投資金額 測 25/30/35/40+」):張數 = 金額 ÷ 一張價,至少 1 張;一張 > 40 萬不做
        if v > 400000: return 0
        return max(1, int(BUD // v))
    return 3 if v * 3 <= 200000 else 2 if v * 2 <= 200000 else 1 if v <= 200000 else (1 if v <= 400000 else 0)   # 2026-12-23 = v1zk_live.NEW / trader.tier321 20 萬分級(原 66,000 → 66,667)
def cost(px_in, px_out, lots, sd):
    buy, sell = (px_in, px_out) if sd > 0 else (px_out, px_in)
    return (buy + sell) * 1000 * lots * 0.001425 * 0.25 + sell * 1000 * lots * 0.0015
mn = lambda s: int(s[:2]) * 60 + int(s[3:5]); hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'
LOWS = []; GT = 0; rows = []; why_c = collections.Counter(); by_typ = collections.defaultdict(lambda: [0, 0, 0]); lowest = {}
for d in days:
    cands = []
    for c in json.load(open(SRC + d + '.json', encoding='utf-8')):
        if not c['last']: continue
        t = dict(d=d, t=c['t'], typ=c['typ'], code=c['code'], nm=c['nm'], e=c['e'], sd=c['sd'], 進場參數={'對昨收': (c['e'] / c['y'] - 1) * 100 * c['sd']})
        ex = c['exit'] or [c['last'][0], c['last'][1], '13:24']
        cands.append(dict(t=t, xt=ex[0], xp=ex[1], why=ex[2], add=c['add'], mk=c['mk']))
    cands.sort(key=lambda z: z['t']['t'])
    openp = []; used = 0.0; real = 0.0; stopnew = False; closed_all = None; low = 0.0; ci = 0
    for m in range(mn('09:00'), mn('13:25')):
        tm = hm(m)
        # 1) 出場 / 加碼(這一分鐘收完)
        for o in list(openp):
            c = o['c']; t = c['t']
            if o['addn'] == 0 and c['add'] and c['add'][0] == tm:
                prev_up = o['up']
                if used + sum((p['lots'] + p['addn']) * p['up'] * 1000 for p in openp) + (c['add'][1] + prev_up) * 1000 * o['lots'] <= 5_000_000:
                    o['addn'] = o['lots']; o['addp'] = c['add'][1]; why_c[t['typ'] + '加碼'] += 1; used += c['add'][1] * 1000 * o['lots']
            if c['xt'] == tm:
                pnl = (c['xp'] - t['e']) * t['sd'] * 1000 * o['lots'] - cost(t['e'], c['xp'], o['lots'], t['sd'])
                if o['addn']: pnl += (c['xp'] - o['addp']) * t['sd'] * 1000 * o['addn'] - cost(o['addp'], c['xp'], o['addn'], t['sd'])
                used += c['xp'] * 1000 * (o['lots'] + o['addn'])
                real += pnl; openp.remove(o); why_c[c['why']] += 1
                bt = by_typ[t['typ']]; bt[0] += 1; bt[1] += pnl > 0; bt[2] += pnl
                rows.append((d, t['t'], t['typ'], t['nm'], o['lots'], round(pnl), c['why'], tm))
        # 2) 盤中帳面(已實現 + 持倉浮動)
        unr = 0.0
        for o in openp:
            t = o['c']['t']; px = o['c']['mk'].get(tm, o['last']); o['last'] = px
            unr += (px - t['e']) * t['sd'] * 1000 * o['lots'] + ((px - o['addp']) * t['sd'] * 1000 * o['addn'] if o['addn'] else 0)
        eq = real + unr; low = min(low, eq)
        if eq <= CLOSEALL and openp:   # 全平
            for o in list(openp):
                t = o['c']['t']; px = o['last']
                pnl = (px - t['e']) * t['sd'] * 1000 * o['lots'] - cost(t['e'], px, o['lots'], t['sd'])
                if o['addn']: pnl += (px - o['addp']) * t['sd'] * 1000 * o['addn'] - cost(o['addp'], px, o['addn'], t['sd'])
                used += px * 1000 * (o['lots'] + o['addn']); real += pnl; openp.remove(o); why_c['全平4萬'] += 1
                bt = by_typ[t['typ']]; bt[0] += 1; bt[1] += pnl > 0; bt[2] += pnl
                rows.append((d, t['t'], t['typ'], t['nm'], o['lots'], round(pnl), '全平4萬', tm))
            closed_all = tm; stopnew = True
        if eq <= STOPNEW and not stopnew: stopnew = True; why_c['停進觸發'] += 1
        # 3) 進場(這一分鐘的訊號)
        while ci < len(cands) and cands[ci]['t']['t'] <= tm:
            c = cands[ci]; ci += 1; t = c['t']
            if t['t'] != tm or stopnew: continue
            fast = t['typ'] in ('速多', '速空')
            if any(o['c']['t']['code'] == t['code'] for o in openp): continue
            over = t['e'] * 1000 > (BUD or 200000)
            cap = 11 if any(o['over'] for o in openp) else 12
            if len(openp) >= cap: continue
            if fast and sum(1 for o in openp if o['fast']) >= 5: continue
            if over and (any(o['over'] for o in openp) or len(openp) >= 4): continue
            n = lots_of(t['e'])
            if n == 0: continue
            prev = t['e'] / (1 + t['進場參數']['對昨收'] * t['sd'] / 100); up = prev * 1.1
            res = sum((o['lots'] + o['addn']) * o['up'] * 1000 for o in openp)
            while n > 0 and used + res + (t['e'] + up) * 1000 * n > 5_000_000: n -= 1
            if n == 0: continue
            used += t['e'] * 1000 * n
            openp.append(dict(c=c, lots=n, up=up, over=over, fast=fast, addn=0, addp=0, last=t['e']))
    dayp = real; GT += dayp; lowest[d] = low
    LOWS.append(low); print(d, f'{dayp:+,.0f}', f'帳面最低 {low:+,.0f}', ('全平 ' + closed_all) if closed_all else '')
print('最低帳面', f'{min(LOWS):+,.0f}', '停進次數', why_c.get('停進觸發', 0), '全平', why_c.get('全平4萬', 0)); print('合計', f'{GT:+,.0f}')
for k, (n, w, p) in by_typ.items(): print(f'  {k} {n} 筆 贏 {w}({w/n:.0%}) {p:+,.0f}')
print(' 出場原因', dict(why_c))
if OUT: json.dump(rows, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False)
