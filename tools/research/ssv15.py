# 時時監控版 完整回測 v1(研究):原始訊號 → 進場組合(軌跡檔已含)→ 範圍 → 85% 進場篩選 → 逐根出場 / 加碼 → 主導$ 張數 / 名額 / 額度 / 費稅
import json, glob, collections, sys
U = 'u/時時監控版/'
RK = json.load(open('時時監控版/逐根排名.json', encoding='utf-8'))
MG = {}
for typ in ('原多', '原空', '新多', '新空', '速多', '速空'):
    for r in json.load(open(U + f'合併_{typ}.json', encoding='utf-8')): MG[(r['d'], r['code'], r['t'], typ)] = r
def P(r, k, d=None): v = r['P'].get(k); return d if v is None else v
def R(r, k, d=None): v = r['R'].get(k); return d if v is None else v
FILT = {
 '原多': [lambda r: R(r, '前走勢加權回檔', -9) > 0.58 and R(r, '前走勢寬度加速', -9) > -0.81,
          lambda r: R(r, '前走勢寬度反彈', -9) > 25.0 and R(r, '相對前30', 9) < 0.88,
          lambda r: R(r, '相對變15OBV減Oc', -9) > 0.27 and R(r, '相對變15區間位置', 9) < 0.14],
 '新多': [lambda r: P(r, '比加權15', -9) > 0.40 and P(r, '盤寬度近15', -99) > 3.23,
          lambda r: P(r, 'OBV減Ob', -99) > 0.58 and R(r, '相對對昨收', -9) > 0.85,
          lambda r: R(r, '減中位Ka離Kb', 9) < 0.04 and R(r, '相對變5量倍5', -9) > -0.0],
 '新空': [lambda r: P(r, 'OBV減Oc', 99) < 0.92 and P(r, '盤寬度', 99) < 23.16,
          lambda r: R(r, '前走勢台指減加權', 9) < -0.02 and R(r, '自比Kb斜', -9) > 1.96,
          lambda r: R(r, '前走勢寬度位置', 9) < 0.29 and R(r, '自比Ka斜', -9) > 0.95],
 '速多': [lambda r: R(r, '相對變15OBV減Ob', 9) < 0.18 and P(r, '量倍5', -9) > 1.22],
 '原空': [lambda r: R(r, '自比離VWAP', -9) > 3.2 and R(r, '相對OBV減Ob', 9) < 0.96], '速空': []}
USE_F = '--nofilt' not in sys.argv; USE_X = '--noexit' not in sys.argv; USE_A = '--noadd' not in sys.argv
OLW = '--noolw' not in sys.argv; FSL = '--nofsl' not in sys.argv; NLB = '--nonlb' not in sys.argv; NSX = '--nonsx' not in sys.argv
def bar_ok(typ, x, rk, rk5, mfe=99, r0=None):
    F = x['F']; g = lambda k, d: F.get(k) if F.get(k) is not None else d
    if typ == '原多':
        if OLW and mfe <= 1.0 and r0 and 'Ka斜' in rk and 'Ka斜' in r0 and rk['Ka斜'] - r0['Ka斜'] <= -0.4 and g('盤寬度近15', 99) <= -5: return '原多進場錯誤早出'   # 2026-12-22 16:30 使用者「現在所有的進場都要時時監控」
        if g('盤寬度Ka離Kb', -99) >= 2.03 and g('離VWAP', 99) <= -0.36 and g('盤加權', -99) >= -0.74: return '大盤普漲跌破VWAP出'
        if g('對昨收', -99) >= 6.38 and rk.get('離VWAP', 0) >= 0.93 and g('Ka離Kb', 99) <= 0.57: return '強到極端鎖利'
    if typ == '新空' and NSX:   # 2026-12-22 17:21 使用者「都加」
        if g('跟動30', 9) <= -0.3 and g('比加權15', 9) <= -0.765 and r0 and 'Ka斜' in rk and 'Ka斜' in r0 and rk['Ka斜'] - r0['Ka斜'] <= -0.7: return '空單個股相對轉強出'
        if g('盤寬度', 99) <= 11.4 and g('離今高', 9) <= 0: return '大盤普漲空單先了結'
    if typ == '速多' and 'fx' in X3:
        if r0 and 'Ka斜' in rk and 'Ka斜' in r0 and rk['Ka斜'] - r0['Ka斜'] <= -0.51 and g('盤加權', -99) >= 1.82 and g('前5', -99) >= -0.24: return '速多大盤強個股落後出'
    if typ == '速空' and 'fs' in X3:
        if x['帳面'] >= 3.04 and r0 and '對昨收' in rk and '對昨收' in r0 and rk['對昨收'] - r0['對昨收'] <= 0 and isinstance(x.get('變盤台指'), (int, float)) and x['變盤台指'] >= 0.15: return '速空賺3%台指反彈出'
    if typ == '原空' and 'os' in X3:
        if rk5 and 'OBV減Ob' in rk and 'OBV減Ob' in rk5 and rk['OBV減Ob'] - rk5['OBV減Ob'] <= -0.29 and g('離Ka', -99) >= 0.28 and g('對昨收', -99) >= 2.08: return '原空OBV排名轉弱出'
    if typ == '新多':
        if rk.get('離VWAP', 0) >= 0.92 and rk.get('前10', 0) - rk5.get('前10', 0) <= -0.26 and x.get('離今高x', g('離今高', 99)) <= 1.44: return '極端排名轉弱出'
    return None
ADDALL = '--addall' in sys.argv
def add_ok(typ, x, i=0, P_=None, rk=None, r0=None, rk5=None):
    F = x['F']; g = lambda k, d: F.get(k) if F.get(k) is not None else d
    if typ == '原空': return g('Ka斜', -9) >= 0.06 and g('OBV減Ob', -99) >= 1.95
    if not ADDALL: return False
    p3 = P_[max(0, i - 3)]['F']; dv = lambda k: (F.get(k) - p3.get(k)) if isinstance(F.get(k), (int, float)) and isinstance(p3.get(k), (int, float)) else None
    rk = rk or {}; r0 = r0 or {}; rk5 = rk5 or {}
    if typ == '新空': return rk.get('對昨收', 9) - r0.get('對昨收', 0) <= 0.06 and g('盤加權近15', -9) >= 0.35 and g('離VWAP', 99) <= 2.92
    if typ == '速多': return (dv('盤加權') if dv('盤加權') is not None else 9) <= 0.02 and g('OBV減Oc', -99) >= 1.31 and rk.get('Ka斜', 0) - r0.get('Ka斜', 0) >= -0.51
    if typ == '速空': return rk.get('比加權15', 9) - rk5.get('比加權15', 0) <= 0.19 and g('盤加權近5', 9) <= -0.14 and (dv('量倍5') if dv('量倍5') is not None else 9) <= 0.33
    if typ == '原多': return g('前30', -9) >= 0.44 and rk.get('比加權15', 0) - r0.get('比加權15', 0) >= -0.56 and g('區間位置', 9) <= 0.81
    if typ == '新多': return x['帳面'] <= 0 and rk.get('離VWAP', 9) - rk5.get('離VWAP', 0) <= 0 and (dv('Ka離Kb') if dv('Ka離Kb') is not None else 9) <= -0.10
    return False
def trade(t):
    """回傳 (出場時間, 出場價, 原因, 加碼時間, 加碼價)"""
    e = t['e']; sd = t['sd']; P_ = t['軌跡']; key = f"{t['d']}|{t['code']}|{t['t']}|{t['typ']}"; rr = RK.get(key, [])
    run = 0; arun = 0; add = None; mfe = -99; nrun = 0
    for i, b in enumerate(P_):
        mfe = max(mfe, b['最有利'])
        if FSL:   # 2026-12-22 18:58 使用者「最終停損+-8.5%有嗎」:同改進版 IMP_FINAL_SL,碰到昨收 ∓8.5% 一律出
            prev = e / (1 + t['進場參數']['對昨收'] * sd / 100); fpx = prev * (1 - 0.085 * sd); flim = (fpx / e - 1) * 100 * sd
            if flim > -3 and b['最不利'] <= flim: return b['t'], fpx, '最終停損8.5%', add
        if b['最不利'] <= -3: return b['t'], e * (1 - 0.03 * sd), '停損3%', add
        rk = rr[i][1] if i < len(rr) else {}; rk5 = rr[max(0, i - 5)][1] if rr else {}
        if USE_X and NLB and t['typ'] == '新多':   # 2026-12-22 18:01 使用者「好」:新多 大盤反彈個股不跟 連 3 根出
            F = b['F']; F0 = P_[0]['F']
            ok_ = all(isinstance(z, (int, float)) for z in (F.get('盤台指減加權'), F.get('比加權今'), F0.get('比加權今'), F.get('盤台指近15'), F0.get('盤台指近15'))) \
                and F['盤台指減加權'] <= -0.2 and F['比加權今'] - F0['比加權今'] <= -0.77 and F['盤台指近15'] - F0['盤台指近15'] >= 0.78
            nrun = (nrun + 1) if ok_ else 0
            if nrun >= 3: return b['t'], b['c'], '大盤反彈個股不跟出', add
        if USE_X:
            _p3 = P_[max(0, i - 3)]['F']
            if isinstance(b['F'].get('盤台指'), (int, float)) and isinstance(_p3.get('盤台指'), (int, float)): b['變盤台指'] = b['F']['盤台指'] - _p3['盤台指']
            why = bar_ok(t['typ'], b, rk, rk5, mfe, rr[0][1] if rr else None); run = run + 1 if why else 0
            if run >= 2: return b['t'], b['c'], why, add
        if USE_A and add is None:
            arun = arun + 1 if add_ok(t['typ'], b, i, P_, rk, rr[0][1] if rr else {}, rk5) else 0
            if arun >= 2 and b['t'] < '13:10': add = (b['t'], b['c'])
    b = P_[-1]; return b['t'], b['c'], '13:24', add
BUD = None
X3 = {'fx', 'fs', 'os'}   # 2026-12-22 19:22 使用者「都加」:速多 大盤強個股落後出、速空 賺3%台指反彈出、原空 OBV排名轉弱出(--x3= 空字串關)
for a in sys.argv:
    if a.startswith('--x3='): X3 = set(x for x in a[5:].split(',') if x)
for a in sys.argv:
    if a.startswith('--bud='): BUD = float(a[6:]) * 10000
def lots_of(px):
    v = px * 1000
    if BUD:   # 每筆投資金額(使用者 18:29「增加投資金額 測 25/30/35/40+」):張數 = 金額 ÷ 一張價,至少 1 張;一張 > 40 萬不做
        if v > 400000: return 0
        return max(1, int(BUD // v))
    return 3 if v <= 66000 else 2 if v <= 100000 else 1 if v <= 200000 else (1 if v <= 400000 else 0)
def cost(px_in, px_out, lots, sd):
    buy, sell = (px_in, px_out) if sd > 0 else (px_out, px_in)
    return (buy + sell) * 1000 * lots * 0.001425 * 0.25 + sell * 1000 * lots * 0.0015
days = sorted({f.split('_')[-1][:-5] for f in glob.glob('時時監控版/軌跡_2026-*.json')})
STOPNEW, CLOSEALL = (-35000, -50000) if '--app' in sys.argv else (-28000, -40000)   # 2026-12-22 19:27 使用者 App 截圖:主導$ 多空上限 25 萬、禁止入場 3.5 萬、全部平倉 5 萬
mn = lambda s: int(s[:2]) * 60 + int(s[3:5]); hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'
LOWS = []; GT = 0; rows = []; why_c = collections.Counter(); by_typ = collections.defaultdict(lambda: [0, 0, 0]); lowest = {}
for d in days:
    T = json.load(open(f'時時監控版/軌跡_{d}.json', encoding='utf-8'))
    cands = []
    for t in T:
        r = MG.get((t['d'], t['code'], t['t'], t['typ']))
        if r is None: continue
        if USE_F and any(f(r) for f in FILT[t['typ']]): continue
        xt, xp, why, add = trade(t)
        cands.append(dict(t=t, xt=xt, xp=xp, why=why, add=add, mk={b['t']: b['c'] for b in t['軌跡']}))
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
    LOWS.append(low); 0 and print(d, f'{dayp:+,.0f}', f'帳面最低 {low:+,.0f}', ('全平 ' + closed_all) if closed_all else '')
import json as _j; _j.dump(rows, open("ssv15_rows.json","w",encoding="utf-8"), ensure_ascii=False)
print('最低帳面', f'{min(LOWS):+,.0f}', '停進次數', why_c.get('停進觸發', 0), '全平', why_c.get('全平4萬', 0)); print('合計', f'{GT:+,.0f}', '(17 天不含 12/22:', f'{GT - sum(r[5] for r in rows if r[0] == "2026-12-22"):+,.0f})')
for k, (n, w, p) in by_typ.items(): print(f'  {k} {n} 筆 贏 {w}({w/n:.0%}) {p:+,.0f}')
print(' 出場原因', dict(why_c))
json.dump(rows, open('ssv4_rows.json', 'w', encoding='utf-8'), ensure_ascii=False)
