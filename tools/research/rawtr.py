# 時時監控版:最原始訊號(原多空 / 新多空 imp_sigs;速多空 imp_fast_day 去掉後加的過濾)+ 每筆從進場起逐根軌跡 → rt_<日>.json
import json, sys, os, math
sys.path.insert(0, os.environ['ZK_HERE'])
import v1zk_rt as Z
Z.IMP_FAST_BR15 = None; Z.IMP_FAST_SKS = False; Z.IMP_FAST_SVR = None
mn = lambda x: int(x[:2]) * 60 + int(x[3:5])
def corr(a, b):
    n = len(a)
    if n < 5: return None
    ma, mb = sum(a) / n, sum(b) / n; sa = math.sqrt(sum((x - ma) ** 2 for x in a)); sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    return None if sa == 0 or sb == 0 else sum((x - ma) * (y - mb) for x, y in zip(a, b)) / sa / sb
for day in sys.argv[1:]:
    fo = f'rt_{day}.json'
    if os.path.exists(fo): continue
    codes = json.load(open(Z.HERE / 'engine_data' / f'codes_{day}.json', encoding='utf-8'))['codes']
    TB = Z.read_bars(day, {}); pd = Z.prev_day(day, {}); PB = Z.prev_bars(pd, list(TB)); ix = Z.imp_ix(day); tx = Z.imp_txf(day)
    BR = Z.imp_brd(TB, {k: (PB.get(k) or [[0] * 5])[-1][4] for k in TB}); names = Z._names(day)
    if not ix or not tx: print(day, '缺加權 / 台指'); continue
    CV = {}
    for cd in codes:
        s_ = 0.0
        for r in TB.get(cd) or []: s_ += r[5]; CV[(cd, r[0])] = s_
    rk = lambda c, t: 0 if CV.get((c, t)) is None else 1 + sum(1 for c2 in codes if c2 != c and CV.get((c2, t), 0) > CV[(c, t)])
    ixT = ix[0]; ixv = lambda t: (lambda k: ix[1][k[-1]] if k else None)([x for x in ixT if x <= t])
    txK = sorted(tx[1]); txv = lambda t: (lambda k: (tx[1][k[-1]] / tx[0] - 1) * 100 if k else None)([x for x in txK if x <= t])
    brK = sorted(BR); brv = lambda t: (lambda k: BR[k[-1]] * 100 if k else None)([x for x in brK if x <= t])
    sigs = []
    for cd in codes:
        tb = TB.get(cd) or []; pb = PB.get(cd) or []
        for sd, t, e, st in Z.imp_sigs(pb, tb):
            if 1 <= rk(cd, t) <= 30: sigs.append(dict(code=cd, sd=sd, t=t, e=e, typ=('新' if str(st).startswith('N') else '原') + ('多' if sd > 0 else '空')))
    for f in Z.imp_fast_day(day, {}, codes=codes):
        sigs.append(dict(code=f['code'], sd=f['sd'], t=f['t'], e=f['e'], typ='速' + ('多' if f['sd'] > 0 else '空')))
    out = []
    for s in sigs:
        cd, sd, t0, e = s['code'], s['sd'], s['t'], s['e']; tb = TB.get(cd) or []; pb = PB.get(cd) or []; T = [r[0] for r in tb]
        if t0 not in T or len(pb) < 30: continue
        R = pb + tb; cl = [r[4] for r in R]; v = [r[5] for r in R]; n0 = len(pb); i = T.index(t0); j0 = n0 + i; y = pb[-1][4]
        O = [0.0]
        for k in range(1, len(R)): O.append(O[-1] + (v[k] if cl[k] > cl[k - 1] else -v[k] if cl[k] < cl[k - 1] else 0))
        a30 = sum(v[j0 - 30:j0]) / 30 or 1
        i0, x0, b0 = ixv(t0), txv(t0), brv(t0)
        if None in (i0, x0, b0): continue
        dh = max(r[2] for r in tb[:i + 1]); dl = min(r[3] for r in tb[:i + 1])
        vw0 = sum(r[4] * r[5] for r in tb[:i + 1]) / max(1, sum(r[5] for r in tb[:i + 1]))
        E = dict(對昨收=(e / y - 1) * 100, 加權=i0, 台指=x0, 台指減加權=x0 - i0, 寬度=b0, 個股比加權今=(e / y - 1) * 100 - i0, 離VWAP=(e / vw0 - 1) * 100,
                 前10=(cl[j0] / cl[j0 - 10] - 1) * 100, 前30=(cl[j0] / cl[j0 - 30] - 1) * 100, 開盤跳空=(tb[0][1] / y - 1) * 100, 離今高=(dh / e - 1) * 100, 離今低=(e / dl - 1) * 100,
                 加權近15=(i0 - (ixv('%02d:%02d' % divmod(mn(t0) - 15, 60)) or i0)), 寬度近15=(b0 - (brv('%02d:%02d' % divmod(mn(t0) - 15, 60)) or b0)))
        rows = []; sv = 0.0; svv = 0.0
        for q in range(len(tb)):
            if q > i or True: pass
        cum_pv = sum(r[4] * r[5] for r in tb[:i + 1]); cum_v = sum(r[5] for r in tb[:i + 1])
        for q in range(i, len(tb)):
            t = T[q]
            if t > '13:24': break
            if q > i: cum_pv += tb[q][4] * tb[q][5]; cum_v += tb[q][5]
            j = n0 + q; KA = sum(cl[j - 9:j + 1]) / 10; KA5 = sum(cl[j - 14:j - 4]) / 10; KB = sum(cl[j - 27:j + 1]) / 28; OB = sum(O[j - 9:j + 1]) / 10; OC = sum(O[j - 27:j + 1]) / 28
            iv, xv, bv = ixv(t), txv(t), brv(t)
            rs_s = [(cl[k] / cl[k - 1] - 1) * 100 for k in range(j - 14, j + 1)]
            ts_ = T[max(0, q - 15):q + 1]; ri = [(ixv(ts_[k]) or 0) - (ixv(ts_[k - 1]) or 0) for k in range(1, len(ts_))]
            cr = corr(rs_s[-len(ri):], ri) if len(ri) >= 5 else None
            f = lambda x: round(x * sd, 3)   # 對這筆有利為正
            rows.append([t, tb[q][2], tb[q][3], tb[q][4], f((tb[q][4] / e - 1) * 100), f((KA / KA5 - 1) * 100), f((tb[q][4] / KB - 1) * 100), f((KA / KB - 1) * 100),
                         f((O[j] - OC) / a30), f((O[j] - OB) / a30), f((tb[q][4] / (cum_pv / max(1, cum_v)) - 1) * 100), f((tb[q][4] / e - 1) * 100 - (iv - i0)), f(iv - i0), f(xv - x0), f(bv - b0),
                         round(sum(v[j - 4:j + 1]) / 5 / a30, 2), round(cr, 2) if cr is not None else None, round(bv, 1)])
        out.append(dict(s, nm=names.get(cd, cd), y=y, E={k: round(v_, 3) for k, v_ in E.items()}, rows=rows))
    json.dump(dict(d=day, cols=['t', 'h', 'l', 'c', '帳面', 'Ka斜', '離Kb', 'Ka離Kb', 'OBV減Oc', 'OBV減Ob', '離VWAP', '比大盤', '加權', '台指', '寬度變', '量倍', '契合度', '寬度'], sigs=out),
              open(fo, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(day, len(out), flush=True)
