# 2026-12-27 20:28 使用者「我們再創一個新版本 只看 oa ob oc」→ 進場「三線排列剛成立 + 三條線斜率同向」同時成立;出場「Ob 反穿 Oc」;另 13:24 收盤平(停損 3% 兩種都算)
# Oa = OBV、Ob = OBV 10 均、Oc = OBV 28 均(和 v1zk_live 同算法,含前一天 K);進場 09:15~12:45、訊號那根收盤進;主導$ 20 萬分級 3/2/1 張(一張 > 20 萬不做)、同時 12 檔、當天買賣合計 500 萬
# 用法:python3.12 obv3.py <日…> → obv3_<日>.json
import sys, os, json
sys.path.insert(0, 'rwmods'); sys.path.insert(1, os.environ['ZK_HERE'])
import v1zk_live as Z
SL = float(os.environ.get('OBVSL', '3'))
def lots_of(e):
    a = e * 1000
    return 3 if a <= 66000 else 2 if a <= 100000 else 1 if a <= 200000 else 0
for d in sys.argv[1:]:
    TB = Z.read_bars(d, {}); cands = []
    TOPN = int(os.environ.get('OBVTOP', '0'))   # 2026-12-27 23:52 使用者「再來只做前30名」:到進場那分鐘累計成交金額前 N 名才做
    _RK = {}
    def rank_ok(code_, t_):
        if not TOPN: return True
        if t_ not in _RK:
            cv = {c_: sum(q[4] * q[5] for q in r_ if q[0] <= t_) for c_, r_ in TB.items()}
            _RK[t_] = set(sorted(cv, key=lambda c_: -cv[c_])[:TOPN])
        return code_ in _RK[t_]
    FX = os.environ.get('OBVF', '')   # 研究:進場濾網(Python 運算式,變數 大盤 / 離今低 / 前15 / 離VWAP)
    if FX:
        op_ = {c_: r_[0][1] for c_, r_ in TB.items() if r_}; P = {}; last_ = {}; idx_ = {c_: 0 for c_ in TB}
        for t_ in sorted({q[0] for r_ in TB.values() for q in r_}):
            for c_, r_ in TB.items():
                k_ = idx_[c_]
                while k_ < len(r_) and r_[k_][0] <= t_: last_[c_] = r_[k_][4]; k_ += 1
                idx_[c_] = k_
            vv_ = [(last_[c_] / op_[c_] - 1) * 100 for c_ in last_ if op_.get(c_)]; P[t_] = sum(vv_) / len(vv_)
        try: IXP = Z.imp_ix(d)[1]; TXP, TXM = Z.imp_txf(d)
        except Exception: IXP, TXP, TXM = {}, 0, {}
        try: _pba = Z.prev_bars(Z.prev_day(d, {}), list(TB)); BRW = Z.imp_brd(TB, {c_: (_pba.get(c_) or [[0] * 5])[-1][4] for c_ in TB})
        except Exception: BRW = {}
        def _at(m_, t_):
            ks_ = [k_ for k_ in m_ if k_ < t_]
            return m_[max(ks_)] if ks_ else None
    for code, tb in TB.items():
        pb = Z._pbar(d, code)
        if not pb or len(tb) < 5: continue
        R = pb + tb; c = [r[4] for r in R]; v = [r[5] for r in R]; d0 = len(pb)
        O = [0.0]
        for i in range(1, len(c)): O.append(O[-1] + (v[i] if c[i] > c[i - 1] else -v[i] if c[i] < c[i - 1] else 0))
        Ob, Oc = Z._ma(O, 10), Z._ma(O, 28); y = c[d0 - 1]
        def al(i, sd):
            if None in (Ob[i], Oc[i], Ob[i - 1], Oc[i - 1]): return False
            order = O[i] > Ob[i] > Oc[i] if sd > 0 else O[i] < Ob[i] < Oc[i]
            slope = (O[i] > O[i - 1] and Ob[i] > Ob[i - 1] and Oc[i] > Oc[i - 1]) if sd > 0 else (O[i] < O[i - 1] and Ob[i] < Ob[i - 1] and Oc[i] < Oc[i - 1])
            return order and slope
        for sd in ((-1,) if os.environ.get('OBVSIDE') == 'short' else (1, -1)):
            for i in range(d0 + 1, len(R)):
                t = R[i][0]
                if not ("09:15" <= t <= os.environ.get("OBVEND", "12:45")): continue   # 2026-12-27 23:50 使用者「那就只做9.15到9.20」→ OBVEND=09:20
                if not (-7 <= (c[i] / y - 1) * 100 <= 7): continue
                if al(i, sd) and not al(i - 1, sd) and rank_ok(code, t):
                    av = sum(v[max(0, i - 20):i]) / max(1, len(v[max(0, i - 20):i])) or 1
                    if FX:
                        hh = [r[2] for r in R[d0:i + 1]]; ll = [r[3] for r in R[d0:i + 1]]; tp_ = [(r[2] + r[3] + r[4]) / 3 for r in R[d0:i + 1]]; vv2 = v[d0:i + 1]
                        pk_ = [t2 for t2 in sorted(P) if t2 <= t]; _a = _at(IXP, t); _x = _at(TXM, t); _b = _at(BRW, t); _ixs = [v_ for k_, v_ in IXP.items() if k_ < t]; _n = 0
                        while i - _n - 1 > d0 and Ob[i - _n] is not None and O[i - _n] < Ob[i - _n]: _n += 1
                        _m = 0
                        while i - _m - 1 > d0 and Oc[i - _m] is not None and O[i - _m] < Oc[i - _m]: _m += 1
                        env = dict(OBV在Ob下根數=_n, OBV在Oc下根數=_m, 加權離今高=((max(_ixs) - _ixs[-1]) if _ixs else 0), 寬度=(_b if _b is not None else 0.5), 加權今=(_a if _a is not None else 0), 台指減加權=((_x / TXP - 1) * 100 - _a) if (_a is not None and _x and TXP) else 0, 大盤近15=(P[pk_[-1]] - P[pk_[-16]]) if len(pk_) > 16 else 0, 大盤=P.get(t, 0), 離今高=(c[i] / max(hh) - 1) * 100, 離今低=(c[i] / min(ll) - 1) * 100, 前15=(c[i] / c[i - 15] - 1) * 100, 離VWAP=(c[i] / (sum(a_ * b_ for a_, b_ in zip(tp_, vv2)) / max(1, sum(vv2))) - 1) * 100)
                        if not eval(FX, {}, env): continue
                    if (abs(O[i] - Oc[i]) / av) < float(os.environ.get('OBVSP', '0')): continue   # 研究:三線拉開(Oa 離 Oc,以近 20 根平均量為單位)
                    e = c[i]; xt = xp = why = None
                    for j in range(i + 1, len(R)):
                        tj = R[j][0]
                        if tj >= "13:24": xt, xp, why = tj, c[j], "13:24"; break
                        adv = (R[j][2] / e - 1) * 100 if sd < 0 else (1 - R[j][3] / e) * 100
                        if SL and adv >= SL: xt, xp, why = tj, round(e * (1 + SL / 100 * (-1 if sd > 0 else 1)), 2), f"停損{SL:g}%"; break
                        K8 = os.environ.get('OBVK8')   # 研究:進場後第 8 根還在賠 ≥ X% 就出
                        if K8 and j - i == 8 and (c[j] / e - 1) * 100 * (-1 if sd < 0 else 1) <= -float(K8): xt, xp, why = tj, c[j], f"第8根還賠{K8}%"; break
                        TPx = float(os.environ.get('OBVTP', '0'))
                        fav = (1 - R[j][3] / e) * 100 if sd < 0 else (R[j][2] / e - 1) * 100
                        if TPx and fav >= TPx: xt, xp, why = tj, round(e * (1 - TPx / 100 * (1 if sd < 0 else -1)), 2), f"停利{TPx:g}%"; break
                        if os.environ.get('OBVX', 'rev') == 'none': continue
                        if os.environ.get('OBVX', 'rev') == 'rev':
                            if al(j, -sd): xt, xp, why = tj, c[j], "反向訊號"; break   # 2026-12-27 20:38 使用者「改出場是進場的反向」
                        elif Ob[j] is not None and Oc[j] is not None and ((Ob[j] < Oc[j]) if sd > 0 else (Ob[j] > Oc[j])): xt, xp, why = tj, c[j], "Ob反穿Oc"; break
                    if xt is None: xt, xp, why = R[-1][0], c[-1], "收盤"
                    cands.append(dict(code=code, sd=sd, t=t, e=e, xt=xt, xp=xp, why=why))
                    AK = os.environ.get('OBVADD')   # 研究:第 K 根 已賺 ≥ 0、OBV 仍在 Ob 下 0.5 倍均量、收在 Ka 下 0.1% → 加碼同張數(出場同原單)
                    if AK:
                        ka_ = Z._ma(c, 10); j = i + int(AK); avj = sum(v[max(0, i - 20):i]) / 20 or 1
                        if j < len(R) and R[j][0] < xt and Ob[j] is not None and ka_[j]:
                            gain = (1 - c[j] / e) * 100 * (1 if sd < 0 else -1)
                            if gain >= float(os.environ.get('OBVADDG', '0')) and (O[j] - Ob[j]) / avj * (1 if sd < 0 else -1) <= -0.5 and (c[j] / ka_[j] - 1) * 100 * (1 if sd < 0 else -1) <= -0.1:
                                cands.append(dict(code=code, sd=sd, t=R[j][0], e=c[j], xt=xt, xp=xp, why=why, add_of=t))
                    break   # 一檔一個方向一天只做第一次
    cands.sort(key=lambda z: (z['t'], z['code'])); sel = []; turn = 0.0
    for z in cands:
        if z.get('add_of'):
            par = next((q for q in sel if q['code'] == z['code'] and q['t'] == z['add_of'] and not q.get('add_of')), None)
            if not par: continue
            n = par['lots']
            if turn + (z['e'] + z['xp']) * n * 1000 > 5_000_000: continue
            turn += (z['e'] + z['xp']) * n * 1000; z['lots'] = n; z['vnet'] = int(round(Z.vnet(1, z['e'], z['xp'], n) if z['sd'] > 0 else Z.vnet_short(z['e'], z['xp'], n))); sel.append(z); continue
        n = lots_of(z['e'])
        if not n: continue
        held = [q for q in sel if q['t'] <= z['t'] < q['xt'] and not q.get('add_of')]
        if len(held) >= 12 or any(q['code'] == z['code'] for q in held): continue
        if turn + (z['e'] + z['xp']) * n * 1000 > 5_000_000: continue
        turn += (z['e'] + z['xp']) * n * 1000
        z['lots'] = n; z['vnet'] = int(round(Z.vnet(1, z['e'], z['xp'], n) if z['sd'] > 0 else Z.vnet_short(z['e'], z['xp'], n)))
        sel.append(z)
    json.dump(dict(d=d, cands=len(cands), trades=sel, total=sum(z['vnet'] for z in sel)), open(f'obv3/{os.environ.get("OBVTAG","rev")}{"_nosl" if not SL else ""}_{d}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print(d, '候選', len(cands), '成交', len(sel), f"{sum(z['vnet'] for z in sel):+,}", flush=True)
