# 時時監控版 回測紀錄(2026-12-22 23:59 使用者「1,2,3 改」):
#  1 訊號去向  <日>_訊號去向.csv:每個原始訊號(含沒進場的)被哪一關擋、若照做會怎樣(同一套出場:3% / 8.5% / 條件出場 / 13:24)
#  2 參數軌跡  <日>_軌跡.json:每筆進場(含加碼點)從訊號前 30 根到出場,每根 個股全部數值 + 大盤 / 台指 / 寬度 + 逐根排名 + 帳面,標 贏 / 輸
#  3 盤勢摘要  盤勢摘要.csv:每天一列(加權 / 台指 / 寬度 開高低收、振幅、各時點、台指減加權、11 點前後、盤型)
# 數值、出場和時時監控版 ssm_live 同一套。用法(電腦 Python 3.12):export ZK_HERE=$HOME/mnt/bridge; python3.12 ssm_daily_rec.py <日> [<日> …]
import sys, os, csv, json, time
sys.path.insert(0, os.path.expanduser('~/mnt/bridge'))
import ssm_live as L
Z = L.Z
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '時時監控版', '回測紀錄')
mn, hm_ = L.mn, L.hm_
r3 = lambda v: None if v is None else round(v, 3)

def cost(e, x, sd):   # 每 1 張的費稅(手續費 2.5 折 + 證交稅 0.15%),和 ssm_simfull 同
    buy, sell = (e, x) if sd > 0 else (x, e)
    return (buy + sell) * 1000 * 0.001425 * 0.25 + sell * 1000 * 0.0015

def _path(s, S, M, U, TB, PB, day, F0):
    sd = s['sd']; e = s['e']; tb = TB.get(s['code']) or []; pb = PB.get(s['code']) or []
    path = []; rr = []
    for b in tb:
        t = b[0]
        if t <= s['t'] or t > '13:24': continue
        xb = S.get((s['code'], t))
        if not xb: continue
        hi = (xb['h'] / e - 1) * 100 if sd > 0 else (1 - xb['l'] / e) * 100; lo = (xb['l'] / e - 1) * 100 if sd > 0 else -(xb['h'] / e - 1) * 100
        path.append(dict(t=t, c=xb['c'], 帳面=round((xb['c'] / e - 1) * 100 * sd, 3), 最有利=round(hi, 3), 最不利=round(lo, 3),
                         F={k: (round(v, 4) if isinstance(v, float) else v) for k, v in L.feat(xb, M.get(t) or {}, sd).items()}))
        rr.append(L.bar_rank(U, s['code'], t, sd))
    c = dict(day=day, typ=s['typ'], code=s['code'], sd=sd, t=s['t'], e=e, P=F0, path=path, rr=rr, y=pb[-1][4])
    c['exit'], c['add'] = L.walk(c)
    return c

def result(c):
    if c['exit']: xt, xp, why = c['exit']
    elif c['path']: xt, xp, why = c['path'][-1]['t'], c['path'][-1]['c'], '13:24'
    else: return None, None, None, None
    pct = (xp / c['e'] - 1) * 100 * c['sd']; net1 = round((xp - c['e']) * 1000 * c['sd'] - cost(c['e'], xp, c['sd']))
    return xt, round(xp, 2), why, (round(pct, 3), net1)

def run(day):
    t0 = time.time()
    inp = L._load_inputs(day, '13:31', {})
    if not inp: print(day, '缺加權 / 台指,跳過'); return
    TB, PB, ix, tx, BR, codes = inp
    S, M = L.build(TB, PB, ix, tx, BR); U = L.Univ(S)
    names = {}
    try: names = Z._names(day) or {}
    except Exception: pass
    # ---- 原始訊號(含前 30 名以外)----
    CV = {}
    for cd in codes:
        s_ = 0.0
        for r in TB.get(cd) or []: s_ += r[5]; CV[(cd, r[0])] = s_
    rk = lambda c, t: 0 if CV.get((c, t)) is None else 1 + sum(1 for c2 in codes if c2 != c and CV.get((c2, t), 0) > CV[(c, t)])
    sigs = []
    for cd in codes:
        try: _sg = Z.imp_sigs(PB.get(cd) or [], TB.get(cd) or [])
        except Exception: continue
        for sd, t, e, st in _sg:
            sigs.append(dict(code=cd, sd=sd, t=t, e=e, typ=('新' if str(st).startswith('N') else '原') + ('多' if sd > 0 else '空'), rk=rk(cd, t)))
    sv = (Z.IMP_FAST_BR15, Z.IMP_FAST_SKS, Z.IMP_FAST_SVR)
    try:
        Z.IMP_FAST_BR15 = None; Z.IMP_FAST_SKS = False; Z.IMP_FAST_SVR = None
        try: _fs = Z.imp_fast_day(day, {}, upto='13:31', codes=codes)
        except Exception: _fs = []
        for f in _fs: sigs.append(dict(code=f['code'], sd=f['sd'], t=f['t'], e=f['e'], typ='速' + ('多' if f['sd'] > 0 else '空'), rk=rk(f['code'], f['t'])))
    finally: Z.IMP_FAST_BR15, Z.IMP_FAST_SKS, Z.IMP_FAST_SVR = sv
    # ---- 1 訊號去向 ----
    rows = []; seen = set(); entered = []
    for s in sorted(sigs, key=lambda s: (s['t'], s['code'], s['typ'])):
        fate, why = '進場', ''
        top = s['typ'].startswith('速') or 1 <= s['rk'] <= 30
        k3 = (s['typ'], s['code'], s['sd'])
        if not top: fate, why = '擋', f"不在前 30 名(第 {s['rk']} 名)"
        elif k3 in seen: fate, why = '不算', '同類型同股當天已有訊號(只看第一個)'
        if top and k3 not in seen: seen.add(k3)
        c = None; F0 = None
        x = S.get((s['code'], s['t'])); tb = TB.get(s['code']) or []; pb = PB.get(s['code']) or []
        if fate != '不算':
            if not x or not tb or not pb:
                if fate == '進場': fate, why = '擋', '缺資料'
            else:
                try:
                    F0 = L.feat(x, M.get(s['t']) or {}, s['sd']); F0['開盤跳空'] = (tb[0][1] / pb[-1][4] - 1) * 100 * s['sd']
                    if fate == '進場':
                        if not L._ok(F0, L.ENTRY[s['typ']]): fate, why = '擋', '進場組合不符'
                        elif s['typ'] in L.RANGE and F0['對昨收'] is not None and F0['對昨收'] * s['sd'] > L.RANGE[s['typ']] and not (getattr(L, 'range_ok_x', None) and L.range_ok_x(s['typ'], F0)): fate, why = '擋', f"⑥ 範圍(對昨收 {F0['對昨收'] * s['sd']:+.2f}% > {L.RANGE[s['typ']]}%)"
                        else:
                            R = {**L.pre_feats(S, M, s['code'], s['t'], s['sd']), **L.rel_feats(S, U, s['code'], s['t'], s['sd'])}
                            hit = [i + 1 for i, f in enumerate(L.FILT[s['typ']]) if f(dict(P=F0, R=R))]
                            if hit: fate, why = '擋', '85% 篩選 第 ' + '、'.join(map(str, hit)) + ' 條'
                    c = _path(s, S, M, U, TB, PB, day, F0)
                    if fate == '進場' and getattr(L, 'rev_far', None) and L.rev_far(c, entered, TB, M): fate, why = '擋', f'反手離平倉價超過 {L.SSM_REV_GAP}%'
                except Exception as ex:
                    if fate == '進場': fate, why = '擋', '算不出來 ' + type(ex).__name__
        xt = xp = xw = None; res = (None, None)
        if c:
            xt, xp, xw, res_ = result(c); res = res_ or (None, None)
        rows.append(dict(日期=day, 訊號時間=s['t'], 代碼=s['code'], 名稱=names.get(s['code'], ''), 類型=s['typ'], 方向='多' if s['sd'] > 0 else '空', 價=s['e'],
                         量名次=s['rk'], 去向=fate, 原因=why, 若做出場時間=xt, 若做出場價=xp, 若做出場原因=xw, 若做報酬pct=res[0], 若做每張淨=res[1],
                         若做加碼=(c['add'][0] if c and c['add'] else ''), 判定=('' if res[0] is None else ('擋對' if (fate == '擋' and res[1] <= 0) else '誤擋⚠' if fate == '擋' else '贏' if res[1] > 0 else '輸'))))
        if fate == '進場' and c: entered.append(c)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f'{day}_訊號去向.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ['日期']); w.writeheader(); [w.writerow(r) for r in rows]
    # ---- 2 參數軌跡 ----
    MK = L.MC
    tr = []
    for c in entered:
        xt, xp, xw, res = result(c)
        end = xt or '13:24'; m0 = mn(c['t'])
        bars = []
        for b in TB.get(c['code']) or []:
            t = b[0]
            if mn(t) < m0 - 30 or t > end: continue
            x = S.get((c['code'], t))
            if not x: continue
            row = {'t': t, '相對訊號根': mn(t) - m0, '帳面': r3((x['c'] / c['e'] - 1) * 100 * c['sd']) if t > c['t'] else None,
                   '個股': {k: v for k, v in x.items() if k not in ('code', 't')}, '盤': {k: (M.get(t) or {}).get(k) for k in MK if k != 't'},
                   '排名': L.bar_rank(U, c['code'], t, c['sd']), '加碼': bool(c['add'] and c['add'][0] == t), '出場': t == xt}
            bars.append(row)
        tr.append(dict(日期=day, 代碼=c['code'], 名稱=names.get(c['code'], ''), 類型=c['typ'], 方向=c['sd'], 訊號時間=c['t'], 進場價=c['e'], 昨收=c['y'],
                       出場時間=xt, 出場價=xp, 出場原因=xw, 報酬pct=res[0] if res else None, 每張淨=res[1] if res else None,
                       結果=('贏' if res and res[1] > 0 else '輸'), 加碼=c['add'], 進場參數=c['P'], 根=bars))
    json.dump(tr, open(os.path.join(OUT, f'{day}_軌跡.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    # ---- 3 盤勢摘要 ----
    ts = sorted(M); g = lambda t, k: (M.get(t) or {}).get(k)
    def at(hm, k):
        cand = [t for t in ts if t <= hm and g(t, k) is not None]; return g(cand[-1], k) if cand else None
    ser = lambda k: [g(t, k) for t in ts if g(t, k) is not None]
    sm = {'日期': day}
    for k in ('加權', '台指', '寬度'):
        v = ser(k)
        if not v: continue
        sm.update({f'{k}開': r3(v[0]), f'{k}高': r3(max(v)), f'{k}低': r3(min(v)), f'{k}收': r3(v[-1]), f'{k}振幅': r3(max(v) - min(v)),
                   f'{k}高點時間': next(t for t in ts if g(t, k) == max(v)), f'{k}低點時間': next(t for t in ts if g(t, k) == min(v))})
        for h in ('09:05', '09:30', '10:00', '11:00', '12:00', '13:24'): sm[f'{k}{h}'] = r3(at(h, k))
    sp = ser('台指減加權')
    if sp: sm.update({'台指減加權開': r3(sp[0]), '台指減加權收': r3(sp[-1]), '台指減加權最高': r3(max(sp)), '台指減加權最低': r3(min(sp)),
                      '台指在上分鐘比例': r3(sum(1 for z in sp if z > 0) / len(sp))})
    for k in ('加權', '台指'):
        a, b_, c_ = at('09:00', k), at('11:00', k), at('13:24', k)
        if None not in (a, b_, c_): sm[f'{k}11點前'] = r3(b_ - a); sm[f'{k}11點後'] = r3(c_ - b_)
    v = ser('加權')
    if v:
        o, h, l, cl = v[0], max(v), min(v), v[-1]; pos = (cl - l) / ((h - l) or 1); rng = h - l
        sm['加權收在區間位置'] = r3(pos)
        sm['盤型'] = ('窄盤' if rng < 0.6 else '趨勢漲' if cl - o >= 0.5 and pos >= 0.7 else '趨勢跌' if cl - o <= -0.5 and pos <= 0.3
                    else 'V 轉(先跌後漲)' if pos >= 0.6 and sm.get('加權低點時間', '99') < sm.get('加權高點時間', '00') else '倒 V(先漲後跌)' if pos <= 0.4 and sm.get('加權高點時間', '99') < sm.get('加權低點時間', '00') else '震盪')
    w_ = ser('寬度')
    if w_: sm['寬度平均'] = r3(sum(w_) / len(w_)); sm['寬度50以上分鐘比例'] = r3(sum(1 for z in w_ if z >= 50) / len(w_))
    sm['原始訊號'] = len(rows); sm['進場'] = len(entered); sm['進場贏'] = sum(1 for z in tr if z['結果'] == '贏')
    sm['誤擋'] = sum(1 for r in rows if r['判定'] == '誤擋⚠'); sm['擋對'] = sum(1 for r in rows if r['判定'] == '擋對')
    json.dump(sm, open(os.path.join(OUT, f'{day}_盤勢.json'), 'w', encoding='utf-8'), ensure_ascii=False); merge()
    print(day, f"訊號 {len(rows)}、進場 {len(entered)}(贏 {sm['進場贏']})、擋對 {sm['擋對']}、誤擋 {sm['誤擋']}、盤型 {sm.get('盤型')}", f'{time.time() - t0:.0f}s', flush=True)

def merge():   # 盤勢摘要.csv = 每天 <日>_盤勢.json 合併(並行跑多天也不會互相蓋掉)
    import glob
    allr = []
    for p in sorted(glob.glob(os.path.join(OUT, '*_盤勢.json'))):
        try: allr.append(json.load(open(p, encoding='utf-8')))
        except Exception: pass
    keys = []
    for r in allr:
        for k in r:
            if k not in keys: keys.append(k)
    fn = os.path.join(OUT, '盤勢摘要.csv'); tmp = fn + f'.{os.getpid()}.tmp'
    with open(tmp, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); [w.writerow(r) for r in allr]
    os.replace(tmp, fn)

if __name__ == '__main__':
    for d in sys.argv[1:]:
        if d == '--merge': merge()
        else: run(d)
