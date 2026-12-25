# 時時監控版 資料庫 v3(加 台指期 vs 加權:誰在上 / 價差 / 價差角度;加 Ka/Kb、Oa/Ob/Oc 誰在上 / 距離 / 角度,盤勢 加權 / 台指期 / 寬度 各自的 Ka/Kb 結構):每天、每檔、每一根 K 的個股數值 + 盤勢數值,存成 featdb/<日>/stocks.csv.gz、market.csv.gz(之後回測直接讀,不用再算)
# 讀法:import featdb_load as F; S, M = F.load('2026-12-21')  → S[(代碼, 'HH:MM')] = dict、M['HH:MM'] = dict
import json, sys, os, gzip, csv, math
sys.path.insert(0, os.environ['ZK_HERE'])
import v1zk_rt as Z
mn = lambda x: int(x[:2]) * 60 + int(x[3:5]); hm = lambda v: '%02d:%02d' % divmod(v, 60)
r4 = lambda x: None if x is None else round(x, 4)
def corr_beta(a, b):
    n = len(a)
    if n < 5: return None, None
    ma, mb = sum(a) / n, sum(b) / n; sab = sum((x - ma) * (y - mb) for x, y in zip(a, b)); saa = sum((x - ma) ** 2 for x in a); sbb = sum((y - mb) ** 2 for y in b)
    c = sab / math.sqrt(saa * sbb) if saa > 0 and sbb > 0 else None; be = sab / sbb if sbb > 0 else None
    return c, be
SC = ['code', 't', 'o', 'h', 'l', 'c', 'v', '對昨收', 'Ka', 'Kb', 'Ka斜', 'Kb斜', 'Ka離Kb', '離Ka', '離Kb', 'Oa', 'Ob', 'Oc', 'OBV減Ob', 'OBV減Oc', 'Ob減Oc', 'Oa斜', 'Ob斜', 'Oc斜', 'Ka在上', 'Ob在上', 'VWAP', '離VWAP',
      '量倍5', '量倍1', '前5', '前10', '前30', '今高', '今低', '離今高', '離今低', '區間位置', '比加權今', '比加權15', '比加權30', '契合度15', '跟動15', '契合度30', '跟動30', '昨收', '開盤']
MC0 = ['t', '加權', '加權近5', '加權近15', '加權近30', '加權近60', '加權離今高', '加權離今低', '台指', '台指近5', '台指近15', '台指近30', '台指減加權', '寬度', '寬度近5', '寬度近15', '寬度近30', '寬度今高', '寬度今低']
MS = [f'{n}{k}' for n in ('加權', '台指', '寬度') for k in ('Ka', 'Kb', '離Ka', '離Kb', 'Ka離Kb', 'Ka斜', 'Kb斜', 'Ka在上')]
MS2 = ['台指在上', '台指減加權斜5', '台指減加權斜15', '台指Ka減加權Ka', '台指Ka斜減加權Ka斜']
MC = MC0 + MS + MS2
for day in sys.argv[1:]:
    od = f'featdb3/{day}'
    if os.path.exists(f'{od}/stocks.csv.gz'): continue
    os.makedirs(od, exist_ok=True)
    TB = Z.read_bars(day, {}); TB = {k_: [r_ for r_ in v_ if min(r_[1:5]) > 0] for k_, v_ in TB.items()}; TB = {k_: v_ for k_, v_ in TB.items() if v_}; pd = Z.prev_day(day, {}); PB = Z.prev_bars(pd, list(TB)); ix = Z.imp_ix(day); tx = Z.imp_txf(day)
    BR = Z.imp_brd(TB, {k: (PB.get(k) or [[0] * 5])[-1][4] for k in TB})
    if not ix or not tx: print(day, '缺加權 / 台指'); continue
    allT = sorted({r[0] for v in TB.values() for r in v})
    def last(D, keys, t):
        k = [x for x in keys if x <= t]; return D[k[-1]] if k else None
    ixK = ix[0]; txK = sorted(tx[1]); brK = sorted(BR)
    IX = {t: last(ix[1], ixK, t) for t in allT}; TX = {t: (lambda v: None if v is None else (v / tx[0] - 1) * 100)(last(tx[1], txK, t)) for t in allT}; BW = {t: (lambda v: None if v is None else v * 100)(last(BR, brK, t)) for t in allT}
    ago = lambda D, t, n: D.get(hm(mn(t) - n)) if hm(mn(t) - n) in D else last(D, sorted(D), hm(mn(t) - n))
    with gzip.open(f'{od}/market.csv.gz', 'wt', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh); w.writerow(MC); hi = lo = None; bh = bl = None
        for t in allT:
            i_, x_, b_ = IX[t], TX[t], BW[t]
            if i_ is not None: hi = i_ if hi is None else max(hi, i_); lo = i_ if lo is None else min(lo, i_)
            if b_ is not None: bh = b_ if bh is None else max(bh, b_); bl = b_ if bl is None else min(bl, b_)
            d_ = lambda D, v, n: None if v is None or ago(D, t, n) is None else v - ago(D, t, n)
            ext = []
            for D in (IX, TX, BW):
                ser = [D[u] for u in allT if u <= t and D[u] is not None]
                if len(ser) >= 33:
                    ka, kb = sum(ser[-10:]) / 10, sum(ser[-28:]) / 28; ka5, kb5 = sum(ser[-15:-5]) / 10, sum(ser[-33:-5]) / 28; cur = ser[-1]
                    ext += [ka, kb, cur - ka, cur - kb, ka - kb, ka - ka5, kb - kb5, 1 if ka > kb else -1]   # 加權 / 台指 用 %(對昨收)點差,寬度用百分點
                else: ext += [None] * 8
            sp = lambda u: (TX[u] - IX[u]) if (u in TX and TX[u] is not None and IX.get(u) is not None) else None
            s0 = sp(t); s5 = sp(hm(mn(t) - 5)); s15 = sp(hm(mn(t) - 15))
            ext += [None if s0 is None else (1 if s0 > 0 else -1), None if None in (s0, s5) else s0 - s5, None if None in (s0, s15) else s0 - s15,
                    None if None in (ext[8], ext[0]) else ext[8] - ext[0], None if None in (ext[13], ext[5]) else ext[13] - ext[5]]   # 台指 Ka − 加權 Ka、兩者 Ka 斜率差
            w.writerow([t] + [r4(z) for z in (i_, d_(IX, i_, 5), d_(IX, i_, 15), d_(IX, i_, 30), d_(IX, i_, 60), None if i_ is None else hi - i_, None if i_ is None else i_ - lo,
                                               x_, d_(TX, x_, 5), d_(TX, x_, 15), d_(TX, x_, 30), None if x_ is None or i_ is None else x_ - i_, b_, d_(BW, b_, 5), d_(BW, b_, 15), d_(BW, b_, 30), bh, bl)] + [r4(z) for z in ext])
    with gzip.open(f'{od}/stocks.csv.gz', 'wt', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh); w.writerow(SC); n = 0
        for cd, tb in TB.items():
            pb = [r_ for r_ in (PB.get(cd) or []) if min(r_[1:5]) > 0]
            if not tb or len(pb) < 30: continue
            R = pb + tb; o_ = [r[1] for r in R]; cl = [r[4] for r in R]; v = [r[5] for r in R]; n0 = len(pb); y = pb[-1][4]
            O = [0.0]
            for k in range(1, len(R)): O.append(O[-1] + (v[k] if cl[k] > cl[k - 1] else -v[k] if cl[k] < cl[k - 1] else 0))
            ma = lambda a, j, m: sum(a[j - m + 1:j + 1]) / m
            pv = vv = 0.0; dh = dl = None; rets = []; irets = []
            for q, r in enumerate(tb):
                j = n0 + q; t = r[0]; pv += r[4] * r[5]; vv += r[5]; dh = r[2] if dh is None else max(dh, r[2]); dl = r[3] if dl is None else min(dl, r[3])
                KA, KB, KA5, KB5 = ma(cl, j, 10), ma(cl, j, 28), ma(cl, j - 5, 10), ma(cl, j - 5, 28); OA = O[j]; OB, OC, OB5, OC5 = ma(O, j, 10), ma(O, j, 28), ma(O, j - 5, 10), ma(O, j - 5, 28)
                a30 = sum(v[j - 30:j]) / 30 or 1; vw = pv / vv if vv else r[4]
                rets.append((cl[j] / cl[j - 1] - 1) * 100); iv = IX.get(t); ivp = IX.get(tb[q - 1][0]) if q else None
                irets.append((iv - ivp) if (iv is not None and ivp is not None) else 0.0)
                c15, b15 = corr_beta(rets[-15:], irets[-15:]); c30, b30 = corr_beta(rets[-30:], irets[-30:])
                pc = (r[4] / y - 1) * 100
                i15 = ago(IX, t, 15); i30 = ago(IX, t, 30)
                try:
                  _chk = (KA / KA5, KB / KB5, KA / KB, r[4] / KA, r[4] / KB, r[4] / vw, cl[j] / cl[j - 5], cl[j] / cl[j - 10], cl[j] / cl[j - 30], r[4] / y, dh / r[4], r[4] / dl)
                except ZeroDivisionError:
                  print('跳過', cd, t, KA, KB, KA5, KB5, vw, y, flush=True); continue
                row = [cd, t, r[1], r[2], r[3], r[4], r[5], pc, KA, KB, (KA / KA5 - 1) * 100, (KB / KB5 - 1) * 100, (KA / KB - 1) * 100, (r[4] / KA - 1) * 100, (r[4] / KB - 1) * 100,
                       OA, OB, OC, (OA - OB) / a30, (OA - OC) / a30, (OB - OC) / a30, (OA - O[j - 5]) / a30, (OB - OB5) / a30, (OC - OC5) / a30, 1 if KA > KB else -1, 1 if OB > OC else -1, vw, (r[4] / vw - 1) * 100,
                       sum(v[j - 4:j + 1]) / 5 / a30, v[j] / a30, (cl[j] / cl[j - 5] - 1) * 100, (cl[j] / cl[j - 10] - 1) * 100, (cl[j] / cl[j - 30] - 1) * 100,
                       dh, dl, (dh / r[4] - 1) * 100, (r[4] / dl - 1) * 100, (r[4] - dl) / ((dh - dl) or 1), None if iv is None else pc - iv,
                       None if (iv is None or i15 is None) else (cl[j] / cl[j - 15] - 1) * 100 - (iv - i15), None if (iv is None or i30 is None) else (cl[j] / cl[j - 30] - 1) * 100 - (iv - i30),
                       c15, b15, c30, b30, y, tb[0][1]]
                w.writerow([x if isinstance(x, str) else r4(x) for x in row]); n += 1
    print(day, '檔數', len(TB), '列數', n, flush=True)
