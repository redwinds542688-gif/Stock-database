# 時時監控版 盤中(2026-12-22 19:43 使用者「對 改 明天上線的是時時監控版」、20:00「直接自動下單」)
# 和研究回測 tools/research/ssv14.py(--addall --bud=25 --app)同一套:
#   原始訊號(imp_sigs 原 / 新、imp_fast_day 速;前 30 名量)→ 每種類型每檔每天只看第一個訊號 → 進場組合 → ⑥ 範圍(原多 ≤ +5%、原空 / 新空 ≤ +6.5%)
#   → 85% 進場過濾(相對 / 前走勢 / 自比)→ 逐根條件出場 / 加碼(連 2 根;新多「大盤反彈個股不跟」連 3 根)
# 引擎每分鐘 ssm_round(day, hm) 用「hm 之前收完的 K」重算一次(全部重算,和回測同一份程式,不會跟研究版不一樣),
# 新進場寫 engine_data/ssm_log/<日>_notes.jsonl、出場 / 加碼寫 <日>_acts.jsonl;中繼 ssm_auto_tick 讀了去下單。
# 停損 3% / 最終停損 ±8.5% / 13:24 由 trader 管(引擎只算條件出場 / 加碼)。
import json, math, bisect, statistics, time
from pathlib import Path
import v1zk_live as Z

ON = True   # 總開關(中繼 SSM_AUTO 另外管下不下單)
mn = lambda x: int(x[:2]) * 60 + int(x[3:5]); hm_ = lambda v: '%02d:%02d' % divmod(v, 60)
TYPES = ('原多', '原空', '新多', '新空', '速多', '速空')

# ---------- 特徵(= research/featdb3.py)----------
def _corr_beta(a, b):
    n = len(a)
    if n < 5: return None, None
    ma, mb = sum(a) / n, sum(b) / n; sab = sum((x - ma) * (y - mb) for x, y in zip(a, b)); saa = sum((x - ma) ** 2 for x in a); sbb = sum((y - mb) ** 2 for y in b)
    c = sab / math.sqrt(saa * sbb) if saa > 0 and sbb > 0 else None; be = sab / sbb if sbb > 0 else None
    return c, be
r4 = lambda x: None if x is None else round(x, 4)
SC = ['code', 't', 'o', 'h', 'l', 'c', 'v', '對昨收', 'Ka', 'Kb', 'Ka斜', 'Kb斜', 'Ka離Kb', '離Ka', '離Kb', 'Oa', 'Ob', 'Oc', 'OBV減Ob', 'OBV減Oc', 'Ob減Oc', 'Oa斜', 'Ob斜', 'Oc斜', 'Ka在上', 'Ob在上', 'VWAP', '離VWAP',
      '量倍5', '量倍1', '前5', '前10', '前30', '今高', '今低', '離今高', '離今低', '區間位置', '比加權今', '比加權15', '比加權30', '契合度15', '跟動15', '契合度30', '跟動30', '昨收', '開盤']
MC0 = ['t', '加權', '加權近5', '加權近15', '加權近30', '加權近60', '加權離今高', '加權離今低', '台指', '台指近5', '台指近15', '台指近30', '台指減加權', '寬度', '寬度近5', '寬度近15', '寬度近30', '寬度今高', '寬度今低']
MS = [f'{n}{k}' for n in ('加權', '台指', '寬度') for k in ('Ka', 'Kb', '離Ka', '離Kb', 'Ka離Kb', 'Ka斜', 'Kb斜', 'Ka在上')]
MS2 = ['台指在上', '台指減加權斜5', '台指減加權斜15', '台指Ka減加權Ka', '台指Ka斜減加權Ka斜']
MC = MC0 + MS + MS2

def build(TB, PB, ix, tx, BR, day=None):
    """回 S[(代碼, 時間)] = dict、M[時間] = dict(數值和 featdb3 寫進 csv 再讀回來一樣:四捨五入到 4 位)"""
    allT = sorted({r[0] for v in TB.values() for r in v})
    def last(D, keys, t):
        i = bisect.bisect_right(keys, t); return D[keys[i - 1]] if i else None
    ixK = ix[0]; txK = sorted(tx[1]); brK = sorted(BR)
    IX = {t: last(ix[1], ixK, t) for t in allT}; TX = {t: (lambda v: None if v is None else (v / tx[0] - 1) * 100)(last(tx[1], txK, t)) for t in allT}
    BW = {t: (lambda v: None if v is None else v * 100)(last(BR, brK, t)) for t in allT}
    def ago(D, t, n):
        k = hm_(mn(t) - n)
        if k in D: return D[k]
        ks = sorted(D); return last(D, ks, k)
    M = {}; hi = lo = None; bh = bl = None
    SER = {id(D): [] for D in (IX, TX, BW)}
    for t in allT:
        i_, x_, b_ = IX[t], TX[t], BW[t]
        if i_ is not None: hi = i_ if hi is None else max(hi, i_); lo = i_ if lo is None else min(lo, i_)
        if b_ is not None: bh = b_ if bh is None else max(bh, b_); bl = b_ if bl is None else min(bl, b_)
        d_ = lambda D, v, n: None if v is None or ago(D, t, n) is None else v - ago(D, t, n)
        ext = []
        for D in (IX, TX, BW):
            if D[t] is not None: SER[id(D)].append(D[t])
            ser = SER[id(D)]
            if len(ser) >= 33:
                ka, kb = sum(ser[-10:]) / 10, sum(ser[-28:]) / 28; ka5, kb5 = sum(ser[-15:-5]) / 10, sum(ser[-33:-5]) / 28; cur = ser[-1]
                ext += [ka, kb, cur - ka, cur - kb, ka - kb, ka - ka5, kb - kb5, 1 if ka > kb else -1]
            else: ext += [None] * 8
        sp = lambda u: (TX[u] - IX[u]) if (u in TX and TX[u] is not None and IX.get(u) is not None) else None
        s0 = sp(t); s5 = sp(hm_(mn(t) - 5)); s15 = sp(hm_(mn(t) - 15))
        ext += [None if s0 is None else (1 if s0 > 0 else -1), None if None in (s0, s5) else s0 - s5, None if None in (s0, s15) else s0 - s15,
                None if None in (ext[8], ext[0]) else ext[8] - ext[0], None if None in (ext[13], ext[5]) else ext[13] - ext[5]]
        vals = [r4(z) for z in (i_, d_(IX, i_, 5), d_(IX, i_, 15), d_(IX, i_, 30), d_(IX, i_, 60), None if i_ is None else hi - i_, None if i_ is None else i_ - lo,
                                x_, d_(TX, x_, 5), d_(TX, x_, 15), d_(TX, x_, 30), None if x_ is None or i_ is None else x_ - i_, b_, d_(BW, b_, 5), d_(BW, b_, 15), d_(BW, b_, 30), bh, bl)] + [r4(z) for z in ext]
        M[t] = dict(zip(MC, [t] + vals))
    S = {}
    for cd, tb in TB.items():
        try: _stock_rows(S, cd, tb, PB.get(cd) or [], IX, ago, day=day)
        except (ZeroDivisionError, TypeError, ValueError, IndexError):   # 一檔資料壞掉(價格 0 / 缺 K)只跳過那一檔,不讓整輪失敗
            for k in [k for k in S if k[0] == cd]: S.pop(k, None)
    return S, M
# 2026-12-27 使用者「進場速度,做 C」:逐根快取 —— 第 q 根的特徵只看 昨天 K + 今天第 0~q 根 + 加權(第 q 根、15 / 30 分前、前幾根),
#   舊的 K 不會變就不用重算。每檔記住上一輪每根的「輸入指紋」(那根 K、加權當下 / 15 分前 / 30 分前)和算好的那列;
#   從第一根指紋不同的地方(新收的 K、斷線補 K、加權晚到)開始重算,前面的直接用 → 結果和整天重算完全一樣。SSM_CACHE = False 關掉。
SSM_CACHE = True
_RC = {}
def _stock_rows(S, cd, tb, pb, IX, ago, day=None):
        if not tb or len(pb) < 30: return
        ck = (day, cd) if (SSM_CACHE and day) else None
        C0 = _RC.get(ck) if ck else None
        psig = (len(pb), tuple(pb[0]), tuple(pb[-1]))
        if C0 is not None and C0['p'] != psig: C0 = None
        sigs = []; rows = []
        R = pb + tb; cl = [r[4] for r in R]; v = [r[5] for r in R]; n0 = len(pb); y = pb[-1][4]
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
            i15 = ago(IX, t, 15); i30 = ago(IX, t, 30)
            sg = (tuple(r), iv, i15, i30); sigs.append(sg)
            if C0 is not None and q < len(C0['s']) and C0['s'][q] == sg and all(sigs[z] == C0['s'][z] for z in range(len(sigs) - 1, len(sigs))):
                d_ = C0['r'][q]; rows.append(d_); S[(cd, t)] = d_; continue
            C0 = None   # 這根開始不同 → 之後全部重算
            c15, b15 = _corr_beta(rets[-15:], irets[-15:]); c30, b30 = _corr_beta(rets[-30:], irets[-30:])
            pc = (r[4] / y - 1) * 100
            row = [cd, t, r[1], r[2], r[3], r[4], r[5], pc, KA, KB, (KA / KA5 - 1) * 100, (KB / KB5 - 1) * 100, (KA / KB - 1) * 100, (r[4] / KA - 1) * 100, (r[4] / KB - 1) * 100,
                   OA, OB, OC, (OA - OB) / a30, (OA - OC) / a30, (OB - OC) / a30, (OA - O[j - 5]) / a30, (OB - OB5) / a30, (OC - OC5) / a30, 1 if KA > KB else -1, 1 if OB > OC else -1, vw, (r[4] / vw - 1) * 100,
                   sum(v[j - 4:j + 1]) / 5 / a30, v[j] / a30, (cl[j] / cl[j - 5] - 1) * 100, (cl[j] / cl[j - 10] - 1) * 100, (cl[j] / cl[j - 30] - 1) * 100,
                   dh, dl, (dh / r[4] - 1) * 100, (r[4] / dl - 1) * 100, (r[4] - dl) / ((dh - dl) or 1), None if iv is None else pc - iv,
                   None if (iv is None or i15 is None) else (cl[j] / cl[j - 15] - 1) * 100 - (iv - i15), None if (iv is None or i30 is None) else (cl[j] / cl[j - 30] - 1) * 100 - (iv - i30),
                   c15, b15, c30, b30, y, tb[0][1]]
            d_ = {k: (x if isinstance(x, str) else r4(x)) for k, x in zip(SC, row)}; rows.append(d_); S[(cd, t)] = d_
        if ck:
            if len(_RC) > 600: _RC.clear()   # 換日 / 太多就清
            _RC[ck] = {'p': psig, 's': sigs, 'r': rows}

# ---------- 進場組合 / 方向化(= research/rtentry_v2.py)----------
DIR = ['對昨收', 'Ka斜', 'Kb斜', 'Ka離Kb', '離Ka', '離Kb', 'OBV減Ob', 'OBV減Oc', 'Ob減Oc', 'Oa斜', 'Ob斜', 'Oc斜', '離VWAP', '前5', '前10', '前30', '比加權今', '比加權15', '比加權30']
MDIR = ['加權', '加權近5', '加權近15', '加權離Ka', '加權離Kb', '加權Ka離Kb', '加權Ka斜', '加權Kb斜', '台指', '台指近5', '台指近15', '台指離Ka', '台指Ka離Kb', '台指Ka斜', '台指減加權', '台指減加權斜5', '台指減加權斜15', '台指Ka斜減加權Ka斜']
MBR = ['寬度', '寬度近5', '寬度近15', '寬度離Ka', '寬度Ka離Kb', '寬度Ka斜']
NEU = ['量倍5', '量倍1', '契合度15', '跟動15', '契合度30', '跟動30']
def feat(x, m, sd):
    F = {k: (None if x.get(k) is None else x[k] * sd) for k in DIR}; F.update({k: x.get(k) for k in NEU})
    F['區間位置'] = x['區間位置'] if sd > 0 else (None if x['區間位置'] is None else 1 - x['區間位置'])
    F['離今高'], F['離今低'] = (x['離今高'], x['離今低']) if sd > 0 else (x['離今低'], x['離今高'])
    F['Ka在上'] = None if x.get('Ka在上') is None else x['Ka在上'] * sd; F['Ob在上'] = None if x.get('Ob在上') is None else x['Ob在上'] * sd
    for k in MDIR: F['盤' + k] = None if m.get(k) is None else m[k] * sd
    for k in MBR: F['盤' + k] = None if m.get(k) is None else (m[k] if sd > 0 else (100 - m[k] if k == '寬度' else -m[k]))
    F['盤台指在上'] = None if m.get('台指在上') is None else m['台指在上'] * sd
    return F
ENTRY = {'原多': [('比加權15', '>=', 0.60), ('契合度30', '>=', 0.41), ('OBV減Oc', '>=', 2.27)],
         '原空': [('Ka斜', '>=', 0.14), ('離Kb', '<=', 0.84), ('比加權15', '>=', 0.25)],
         '新多': [('前5', '<=', 0.27), ('量倍5', '<=', 0.55), ('契合度15', '>=', 0.29)],
         '新空': [('前30', '<=', -0.13), ('量倍5', '>=', 0.44)],   # 2026-12-23 01:32 使用者「改」:拿掉 ('Kb斜', '<=', -0.05)(= Kb 往上才空,邏輯不通;主導 18 天 +10,994、0 誤砍)
         '速多': [('前5', '>=', 0.47), ('開盤跳空', '>=', -1.92), ('比加權今', '>=', -1.66)],
         '速空': [('開盤跳空', '<=', -0.16), ('Kb斜', '>=', 0.16), ('前30', '>=', 0.58)]}
_ok = lambda F, cs: all(F.get(k) is not None and (F[k] >= v if op == '>=' else F[k] <= v) for k, op, v in cs)
RANGE = {'原多': 5.0, '原空': 6.5, '新空': 6.5}   # ⑥ 範圍:進場時對昨收(原始方向)不超過(原多 = IMP_LHI、空 = IMP_SHORT_MAX)
# 2026-12-23 00:35 使用者「改」:原多 ⑥ 超過 +5% 時,最近 15 分鐘比加權多漲 ≤ 3%(不是急拉上來的)就放行;18 天主導 +11,581(規則本身 +26,739、連鎖 −15,158),0 誤砍,門檻 2~5 結果一樣
#   None = 關(回到舊的 +5% 一律擋)
SSM_OL_R6_B15 = 3.0
def range_ok_x(typ, F0):
    b = F0.get('比加權15')
    return typ == '原多' and SSM_OL_R6_B15 is not None and isinstance(b, (int, float)) and b <= SSM_OL_R6_B15
# 2026-12-23 18:36 使用者「改」:大跌日新多 —— 加權今跌超過 3% 而且台指期沒有比加權強(台指減加權 ≤ 0,沒人等反彈)→ 這筆新多不做
#   19 天主導 +4,597(規則本身,連鎖 0):擋 12/11 友達 +152 ⚠、力積電 −778、12/23 兆赫 −2,138、台玻 −1,832;12/07 三筆贏單台指減加權 +0.85~+1.07 放行
#   門檻:加權 −2.6~−3.2、台指減加權 −0.08~+0.84 結果一樣。None = 關
SSM_NL_CRASH = (-3.0, 0.0)
def nl_crash(typ, F0):
    if typ != '新多' or not SSM_NL_CRASH: return False
    a, b = F0.get('盤加權'), F0.get('盤台指減加權')
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and a < SSM_NL_CRASH[0] and b <= SSM_NL_CRASH[1]

# 2026-12-24 09:43 使用者「改」(盟立 2464 速多 Oc 向下傾斜還做多)、10:08「寬度暴衝 ≥ 30、而且沒量就不做速多 … 下午做」:速多兩條不做
#   ① OBV減Oc < 0 且 量倍5 < 0.8(OBV 在長均線下、沒量 = 沒有買盤撐):12/07 台塑 −533、12/24 盟立;19 天 21 贏 0 誤砍,量倍5 0.76~0.96 一樣
#   ② 寬度近15 ≥ 30 且 量倍5 < 0.8(全市場 15 分暴衝、個股自己沒量 = 被大盤帶上去追高):12/24 華通、全球傳動;19 天寬度近15 ≥ 30 的速多只有 12/08 三筆(量倍5 ≥ 0.97)放行
#   寬度門檻 15~35、量倍5 0.42~0.97 結果一樣。None = 關
SSM_FAST_OBV = (0.0, 0.8)
SSM_FAST_WIDTH = (30.0, 0.8)
def fast_block(typ, F0):
    if typ != '速多': return None
    o, v, w = F0.get('OBV減Oc'), F0.get('量倍5'), F0.get('盤寬度近15')
    if SSM_FAST_OBV and isinstance(o, (int, float)) and isinstance(v, (int, float)) and o < SSM_FAST_OBV[0] and v < SSM_FAST_OBV[1]: return '速多OBV在長均下又沒量'
    if SSM_FAST_WIDTH and isinstance(w, (int, float)) and isinstance(v, (int, float)) and w >= SSM_FAST_WIDTH[0] and v < SSM_FAST_WIDTH[1]: return '速多寬度暴衝又沒量'
    return None

# ---------- 進場前走勢 / 相對(= research/rtpre_v2.py、rtrel_v3.py)----------
def _shape(ys):
    n = len(ys)
    if n < 15: return {}
    xs = range(n); mx = (n - 1) / 2; my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs); sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx; ss = sum((y - my) ** 2 for y in ys); res = sum((y - (my + b * (x - mx))) ** 2 for x, y in zip(xs, ys))
    hi, lo = max(ys), min(ys)
    dd = 0; pk = ys[0]
    for y in ys: pk = max(pk, y); dd = max(dd, pk - y)
    ru = 0; tr = ys[0]
    for y in ys: tr = min(tr, y); ru = max(ru, y - tr)
    k = min(10, n // 3)
    return dict(漲跌=ys[-1] - ys[0], 斜率=b * 10, 平順=(1 - res / ss) if ss > 0 else 0, 加速=(ys[-1] - ys[-1 - k]) - (ys[-1 - k] - ys[0]) * k / (n - 1 - k),
                位置=(ys[-1] - lo) / (hi - lo) if hi > lo else 0.5, 回檔=dd, 反彈=ru, 上漲比=sum(1 for a, c in zip(ys, ys[1:]) if c > a) / (n - 1))
def pre_feats(S, M, code, t0, sd):
    m0 = mn(t0); R = {}
    tms = [hm_(m0 - i) for i in range(30, -1, -1)]
    st = [S[(code, tm)]['c'] for tm in tms if (code, tm) in S]
    if len(st) >= 15:
        ys = [(c / st[0] - 1) * 100 * sd for c in st]
        for k, v in _shape(ys).items(): R['前走勢個股' + k] = round(v, 3)
    for nm, key in (('加權', '加權'), ('台指', '台指'), ('寬度', '寬度')):
        ys = [M[tm][key] for tm in tms if tm in M and isinstance(M[tm].get(key), float)]
        if len(ys) >= 15:
            ys = [y * sd for y in ys]
            for k, v in _shape(ys).items(): R[f'前走勢{nm}' + k] = round(v, 3)
    if '前走勢個股漲跌' in R and '前走勢加權漲跌' in R: R['前走勢個股減加權'] = round(R['前走勢個股漲跌'] - R['前走勢加權漲跌'], 3)
    if '前走勢台指漲跌' in R and '前走勢加權漲跌' in R: R['前走勢台指減加權'] = round(R['前走勢台指漲跌'] - R['前走勢加權漲跌'], 3)
    return R
RK_K = ['對昨收', '離VWAP', '離Ka', '離Kb', 'Ka斜', 'Kb斜', 'Ka離Kb', 'OBV減Ob', 'OBV減Oc', 'Oa斜', 'Ob斜', '量倍5', '量倍1', '前5', '前10', '前30', '比加權今', '比加權15', '比加權30', '區間位置', '契合度15', '跟動15']
class Univ:
    """同一分鐘全名單的排序表(相對 / 逐根排名共用)"""
    def __init__(self, S):
        self.bt = {}
        for (c, tm), x in S.items(): self.bt.setdefault(tm, []).append(x)
        self.pc = {}
    def vals(self, tm, k):
        vs = self.pc.get((tm, k))
        if vs is None: vs = sorted(y[k] for y in self.bt.get(tm, []) if isinstance(y.get(k), float)); self.pc[(tm, k)] = vs
        return vs
    def pct(self, tm, k, v, sd):
        vs = self.vals(tm, k)
        if v is None or len(vs) < 20: return None, None
        p = bisect.bisect_left(vs, v) / len(vs)
        return (p if sd > 0 else 1 - p), (v - vs[len(vs) // 2]) * sd
def rel_feats(S, U, code, t0, sd):
    m0 = mn(t0); R = {}; x0 = S.get((code, t0))
    if not x0: return R
    own = [S.get((code, hm_(m0 - i))) for i in range(1, 31)]
    for k in RK_K:
        v = x0.get(k)
        if not isinstance(v, float): continue
        p0, d0 = U.pct(t0, k, v, sd)
        if p0 is None: continue
        R['相對' + k] = round(p0, 3); R['減中位' + k] = round(d0, 3)
        for back in (5, 15):
            xb = S.get((code, hm_(m0 - back)))
            if xb and isinstance(xb.get(k), float):
                pb, _ = U.pct(hm_(m0 - back), k, xb[k], sd)
                if pb is not None: R[f'相對變{back}' + k] = round(p0 - pb, 3)
        hist = [y[k] for y in own if y and isinstance(y.get(k), float)]
        if len(hist) >= 15:
            s = statistics.pstdev(hist)
            if s > 0: R['自比' + k] = round((v - statistics.mean(hist)) / s * sd, 3)
    return R
BAR_K = ['對昨收', '比加權15', '離VWAP', 'Ka斜', 'OBV減Ob', '前10']   # 逐根排名(= research/rtrelbar_v1.py)
def bar_rank(U, code, tm, sd):
    rk = {}
    for k in BAR_K:
        vs = U.vals(tm, k); x = next((y for y in U.bt.get(tm, []) if y['code'] == code), None)
        v = x.get(k) if x else None
        if vs and isinstance(v, float) and len(vs) >= 20:
            p = bisect.bisect_left(vs, v) / len(vs); rk[k] = round(p if sd > 0 else 1 - p, 3)
    return rk

# ---------- 85% 進場過濾 / 條件出場 / 加碼(= research/ssv14.py)----------
def _P(r, k, d=None): v = r['P'].get(k); return d if v is None else v
def _R(r, k, d=None): v = r['R'].get(k); return d if v is None else v
FILT = {
 '原多': [lambda r: _R(r, '前走勢加權回檔', -9) > 0.58 and _R(r, '前走勢寬度加速', -9) > -0.81,
          lambda r: _R(r, '前走勢寬度反彈', -9) > 25.0 and _R(r, '相對前30', 9) < 0.88,
          lambda r: _R(r, '相對變15OBV減Oc', -9) > 0.27 and _R(r, '相對變15區間位置', 9) < 0.14],
 '新多': [lambda r: _P(r, '比加權15', -9) > 0.40 and _P(r, '盤寬度近15', -99) > 3.23,
          lambda r: _P(r, 'OBV減Ob', -99) > 0.58 and _R(r, '相對對昨收', -9) > 0.85,
          lambda r: _R(r, '減中位Ka離Kb', 9) < 0.04 and _R(r, '相對變5量倍5', -9) > -0.0],
 '新空': [lambda r: _P(r, 'OBV減Oc', 99) < 0.92 and _P(r, '盤寬度', 99) < 23.16,
          lambda r: _R(r, '前走勢台指減加權', 9) < -0.02 and _R(r, '自比Kb斜', -9) > 1.96,
          lambda r: _R(r, '前走勢寬度位置', 9) < 0.29 and _R(r, '自比Ka斜', -9) > 0.95],
 '速多': [lambda r: _R(r, '相對變15OBV減Ob', 9) < 0.18 and _P(r, '量倍5', -9) > 1.22],
 '原空': [lambda r: _R(r, '自比離VWAP', -9) > 3.2 and _R(r, '相對OBV減Ob', 9) < 0.96], '速空': []}
# 2026-12-26 22:07 使用者「好」(用改進版今天的方法:同一種進場跨天比「贏的天 vs 輸的天」+ 大環境,30 天(11/13~12/24)全部 0 誤砍):
#   ① 速多:跟動15 ≤ 0.5369 且 盤台指減加權斜5 ≤ −0.2108(個股不跟大盤 + 期貨比現貨轉弱)→ 不做
#   ② 新空:相對變15Ka斜 ≤ 0.345 且 盤台指減加權斜5 ≤ −0.1428(做空鏡像:期貨 5 分內比現貨強 ≥ 0.14 = 期貨領漲)→ 不做
#   ③ 原空:相對變15區間位置 ≤ 0.062 且 盤加權 ≤ −1.886(做空鏡像:加權今天漲 ≥ 1.886% = 大盤大漲不空)→ 不做
#   三條合併實跑:11/27~12/24 主導$ +1,171,029 → +1,186,244(+15,215)、不限額 +23,193;
#   11/13~11/26(規則沒看過的 10 天)主導$ +16,031 → +63,595(+47,564),擋掉的 18 筆全是輸單
SSM_X1226 = True   # False = 三條都關
if SSM_X1226:
    FILT['速多'].append(lambda r: _P(r, '跟動15', 9) <= 0.5369 and _P(r, '盤台指減加權斜5', 9) <= -0.2108)
    FILT['新空'].append(lambda r: _R(r, '相對變15Ka斜', 9) <= 0.345 and _P(r, '盤台指減加權斜5', 9) <= -0.1428)
    FILT['原空'].append(lambda r: _R(r, '相對變15區間位置', 9) <= 0.062 and _P(r, '盤加權', 9) <= -1.886)
# 2026-12-26 22:41 使用者「都加」(另一種方法:同一天同一種進場有輸有贏 + 大環境,30 天 0 誤砍;t1 / t2 只在 11/13~11/26 觸發,當保險):
#   ④ 新空:對昨收 ≤ −1.013(做空鏡像:個股今天漲 ≥ 1.013%)且 前走勢加權反彈 ≥ 1.678(加權之前已強力反彈)→ 不做
#   ⑤ 新空:減中位Ka斜 ≥ 0.587(個股 Ka 斜比監控區中位強)且 盤台指減加權 ≤ −0.2577(做空鏡像:台指期比現貨高 ≥ 0.26 = 期貨溢價)→ 不做
#   ⑥ 新多:Ob減Oc ≥ 0.707 且 盤台指 ≤ −0.5902(台指期今天跌 ≥ 0.59%)→ 不做
#   三條合併實跑(在 SSM_X1226 之上):11/27~12/24 主導$ +904(擋 11/27 旺宏 −275、12/02 聯茂 ±0);11/13~11/26 主導$ +63,595 → +96,487(+32,892),
#   擋 11/19 世紀 −1,761、11/20 華經 −10,857、11/23 聯電 −8,858 / 世紀 −4,306 / 華邦電 −5,839、11/24 陽明 −1,271
SSM_X1226B = True   # False = 這三條都關
if SSM_X1226B:
    # 2026-12-27 00:14 使用者「先改」:④⑤ 兩條新空關掉 —— 只在 11/19~11/26 觸發,那幾天加權只有 150~174 / 271 分鐘(缺約 4 成),大環境數字不可信;要開回:把下面兩行的 if False 拿掉
    if False: FILT['新空'].append(lambda r: _P(r, '對昨收', 9) <= -1.013 and _R(r, '前走勢加權反彈', -9) >= 1.678)
    if False: FILT['新空'].append(lambda r: _R(r, '減中位Ka斜', -9) >= 0.587 and _P(r, '盤台指減加權', 9) <= -0.2577)
    FILT['新多'].append(lambda r: _P(r, 'Ob減Oc', -9) >= 0.707 and _P(r, '盤台指', 9) <= -0.5902)
def bar_ok(typ, x, rk, rk5, mfe=99, r0=None):
    F = x['F']; g = lambda k, d: F.get(k) if F.get(k) is not None else d
    if typ == '原多':
        if mfe <= 1.0 and r0 and 'Ka斜' in rk and 'Ka斜' in r0 and rk['Ka斜'] - r0['Ka斜'] <= -0.4 and g('盤寬度近15', 99) <= -5: return '原多進場錯誤早出'
        if g('盤寬度Ka離Kb', -99) >= 2.03 and g('離VWAP', 99) <= -0.36 and g('盤加權', -99) >= -0.74: return '大盤普漲跌破VWAP出'
        if g('對昨收', -99) >= 6.38 and rk.get('離VWAP', 0) >= 0.93 and g('Ka離Kb', 99) <= 0.57: return '強到極端鎖利'
    if typ == '新空':
        if g('跟動30', 9) <= -0.3 and g('比加權15', 9) <= -0.765 and r0 and 'Ka斜' in rk and 'Ka斜' in r0 and rk['Ka斜'] - r0['Ka斜'] <= -0.7: return '空單個股相對轉強出'
        if g('盤寬度', 99) <= 11.4 and g('離今高', 9) <= 0: return '大盤普漲空單先了結'
    if typ == '速多':
        if r0 and 'Ka斜' in rk and 'Ka斜' in r0 and rk['Ka斜'] - r0['Ka斜'] <= -0.51 and g('盤加權', -99) >= 1.82 and g('前5', -99) >= -0.24: return '速多大盤強個股落後出'
    if typ == '速空':
        if x['帳面'] >= 3.04 and r0 and '對昨收' in rk and '對昨收' in r0 and rk['對昨收'] - r0['對昨收'] <= 0 and isinstance(x.get('變盤台指'), (int, float)) and x['變盤台指'] >= 0.15: return '速空賺3%台指反彈出'
    if typ == '原空':
        if rk5 and 'OBV減Ob' in rk and 'OBV減Ob' in rk5 and rk['OBV減Ob'] - rk5['OBV減Ob'] <= -0.29 and g('離Ka', -99) >= 0.28 and g('對昨收', -99) >= 2.08: return '原空OBV排名轉弱出'
    if typ == '新多':
        if rk.get('離VWAP', 0) >= 0.92 and rk.get('前10', 0) - rk5.get('前10', 0) <= -0.26 and x.get('離今高x', g('離今高', 99)) <= 1.44: return '極端排名轉弱出'
    return None
def add_ok(typ, x, i=0, P_=None, rk=None, r0=None, rk5=None):
    F = x['F']; g = lambda k, d: F.get(k) if F.get(k) is not None else d
    if typ == '原空': return g('Ka斜', -9) >= 0.06 and g('OBV減Ob', -99) >= 1.95
    p3 = P_[max(0, i - 3)]['F']; dv = lambda k: (F.get(k) - p3.get(k)) if isinstance(F.get(k), (int, float)) and isinstance(p3.get(k), (int, float)) else None
    rk = rk or {}; r0 = r0 or {}; rk5 = rk5 or {}
    if typ == '新空': return rk.get('對昨收', 9) - r0.get('對昨收', 0) <= 0.06 and g('盤加權近15', -9) >= 0.35 and g('離VWAP', 99) <= 2.92
    if typ == '速多': return (dv('盤加權') if dv('盤加權') is not None else 9) <= 0.02 and g('OBV減Oc', -99) >= 1.31 and rk.get('Ka斜', 0) - r0.get('Ka斜', 0) >= -0.51
    if typ == '速空': return rk.get('比加權15', 9) - rk5.get('比加權15', 0) <= 0.19 and g('盤加權近5', 9) <= -0.14 and (dv('量倍5') if dv('量倍5') is not None else 9) <= 0.33
    if typ == '原多': return g('前30', -9) >= 0.44 and rk.get('比加權15', 0) - r0.get('比加權15', 0) >= -0.56 and g('區間位置', 9) <= 0.81
    if typ == '新多': return x['帳面'] <= 0 and rk.get('離VWAP', 9) - rk5.get('離VWAP', 0) <= 0 and (dv('Ka離Kb') if dv('Ka離Kb') is not None else 9) <= -0.10
    return False
# ---------- 2026-12-24 21:19 使用者「改」:新空「逆族群放量出」----------
# 抱著新空,連 SSM_NS_GV[2] 根同時:① 個股近 15 根漲跌 − 同產業其他股票(監控區、至少 2 檔)平均 ≥ [0]%(比族群強)
# ② 大盤近 15 分成交量 ÷ 再前 15 分 ≥ [1] 倍(大盤放量)→ 那根收盤出。= research featdb4 的 比族群15 / 大盤量近15倍。
# 20 天(ssm_test gv4 vs ssm_fb1):12/15 合勤控 +1.95→+4.00%、12/18 京元電子 +1.16→+3.19%、12/23 資通 +1.45→+1.93%、12/24 定穎 −3.00→+0.32%,
# 0 誤砍、主導$ +18,526;0.8 / 1.64~1.7 / 2 一樣,0.7 / 1.55 誤砍 12/14 南亞(大盤量 1.62 倍)。None = 關
SSM_NS_GV = (0.8, 1.7, 2)
_GVC = {}
def _mv_rows(day):
    """大盤每分鐘量:中繼 kline_mktvol(證交所 MI_5MINS)和 engine_data/kline_index/MKTVOL(即時累計張數)取列數多的 → {HH:MM: 量}"""
    best = {}
    for f in (Z.HERE / 'kline_mktvol' / f'{day}.csv', Z.HERE / 'engine_data' / 'kline_index' / 'MKTVOL' / f'{day}.csv'):
        try:
            R = {}
            with open(f, encoding='utf-8') as fh:
                for ln in fh.read().splitlines()[1:]:
                    p = ln.split(',')
                    if len(p) > 1 and p[0][:2].isdigit():
                        try: R[p[0][:5]] = float(p[1])
                        except ValueError: pass
            if len(R) > len(best): best = R
        except OSError: pass
    return best
def gv_prepare(day, TB, M=None):
    """算 {(代碼, 時間): 比族群15}、{時間: 大盤量近15倍},存 _GVC[day](compute 每輪重算)"""
    if not SSM_NS_GV and not SSM_NS_ADD_CRASH: _GVC.pop(day, None); return
    try:
        from industry_map import IND
    except Exception: IND = {}
    C15 = {}; G = {}
    for cd, tb in TB.items():
        g = IND.get(cd)
        for i, r in enumerate(tb):
            v = (r[4] / tb[i - 15][4] - 1) * 100 if i >= 15 and tb[i - 15][4] else None
            C15[(cd, r[0])] = v
            if g: G.setdefault((g, r[0]), []).append((cd, v))
    BZ = {}
    for (cd, t), v in C15.items():
        g = IND.get(cd)
        if not g or v is None: continue
        oth = [x for c2, x in G.get((g, t), []) if c2 != cd and x is not None]
        if len(oth) >= 2: BZ[(cd, t)] = v - sum(oth) / len(oth)
    MV = _mv_rows(day); ks = sorted(MV); MV15 = {}
    for j, t in enumerate(ks):
        if j >= 29:
            a = sum(MV[k] for k in ks[j - 14:j + 1]); b = sum(MV[k] for k in ks[j - 29:j - 14])
            if b > 0: MV15[t] = a / b
    WD = {t: m.get('寬度') for t, m in (M or {}).items() if isinstance(m.get('寬度'), (int, float))}
    _GVC.clear(); _GVC[day] = (BZ, MV15, WD)
def gv_hit(day, code, t):
    """新空 逆族群放量:這根成立?"""
    W = SSM_NS_GV; z = _GVC.get(day)
    if not W or not z: return False
    a = z[0].get((code, t)); kk = [k for k in z[1] if k <= t]; v = z[1][max(kk)] if kk else None
    return a is not None and v is not None and a >= W[0] and v >= W[1]
# 2026-12-24 23:04 使用者「改」(保險型):新空加碼 那根 寬度 10 分鐘內崩 ≥ [0] 點(現在 − 10 分前)但 大盤近 15 分量 ÷ 再前 15 分 < [1](沒量的急跌)→ 這筆不加碼
# 12/24 10:07 國巨 / 中磊 / 友達 / 敬鵬 同一分鐘加碼(寬度 −31.1、大盤量 0.62 倍)後 10:34 大盤反彈,加碼份 約 −13,000;20 天只有這一次(0 誤砍),
# ⚠ 開盤 30 分內算不出大盤量 → 不擋(12/02 09:19~09:34 寬度也崩 29 點但大盤單邊往下,加碼大贏);None = 關
SSM_NS_ADD_CRASH = (-25.0, 0.7)
# 2026-12-25 01:09 使用者「改」(保險型,12/24 中磊 10:05 新空 −3,367):新空開新倉那根 也套 SSM_NS_ADD_CRASH(寬度 10 分崩 ≥ 25 點 且 大盤量近15倍 < 0.7 = 沒量的急跌)→ 不做;
# 20 天新空只有中磊碰到(速空 12/02 台化 同條件贏 → 速空不套);開盤 30 分內沒大盤量不判;False = 關
SSM_NS_NEW_CRASH = True
def add_crash(day, t):
    W = SSM_NS_ADD_CRASH; z = _GVC.get(day)
    if not W or not z or len(z) < 3 or not z[2]: return False
    WD = z[2]; ks = sorted(k for k in WD if k <= t)
    if not ks: return False
    t10 = hm_(mn(t) - 10); k0 = [k for k in ks if k <= t10]; w0 = WD[k0[-1]] if k0 else WD[ks[0]]
    mk = [k for k in z[1] if k <= t]; v = z[1][max(mk)] if mk else None
    return WD[ks[-1]] - w0 <= W[0] and v is not None and v < W[1]
def walk(c):
    """一筆候選從進場後到現在逐根走(和 ssv14.trade 同一套);回 (出場 (時間, 價, 原因) 或 None, 加碼 (時間, 價) 或 None)"""
    e = c['e']; sd = c['sd']; P_ = c['path']; rr = c['rr']
    run = 0; arun = 0; add = None; mfe = -99; nrun = 0; gvrun = 0
    prev = e / (1 + c['P']['對昨收'] * sd / 100); fpx = prev * (1 - 0.085 * sd); flim = (fpx / e - 1) * 100 * sd
    for i, b in enumerate(P_):
        mfe = max(mfe, b['最有利'])
        if flim > -3 and b['最不利'] <= flim: return (b['t'], fpx, '最終停損8.5%'), (add or None)
        if b['最不利'] <= -3: return (b['t'], e * (1 - 0.03 * sd), '停損3%'), (add or None)
        rk = rr[i] if i < len(rr) else {}; rk5 = rr[max(0, i - 5)] if rr else {}
        if c['typ'] == '新多':
            F = b['F']; F0 = P_[0]['F']
            ok_ = all(isinstance(z, (int, float)) for z in (F.get('盤台指減加權'), F.get('比加權今'), F0.get('比加權今'), F.get('盤台指近15'), F0.get('盤台指近15'))) \
                and F['盤台指減加權'] <= -0.2 and F['比加權今'] - F0['比加權今'] <= -0.77 and F['盤台指近15'] - F0['盤台指近15'] >= 0.78
            nrun = (nrun + 1) if ok_ else 0
            if nrun >= 3: return (b['t'], b['c'], '大盤反彈個股不跟出'), (add or None)
        _p3 = P_[max(0, i - 3)]['F']
        if isinstance(b['F'].get('盤台指'), (int, float)) and isinstance(_p3.get('盤台指'), (int, float)): b['變盤台指'] = b['F']['盤台指'] - _p3['盤台指']
        if SSM_NS_GV and c['typ'] == '新空':   # 2026-12-24 21:19 逆族群放量出
            gvrun = gvrun + 1 if gv_hit(c.get('day'), c['code'], b['t']) else 0
            if gvrun >= int(SSM_NS_GV[2]): return (b['t'], b['c'], '新空逆族群放量出'), (add or None)
        why = bar_ok(c['typ'], b, rk, rk5, mfe, rr[0] if rr else None); run = run + 1 if why else 0
        if run >= 2: return (b['t'], b['c'], why), (add or None)
        if add is None:
            arun = arun + 1 if add_ok(c['typ'], b, i, P_, rk, rr[0] if rr else {}, rk5) else 0
            if arun >= 2 and b['t'] < '13:10':
                if SSM_NS_ADD_CRASH and c['typ'] == '新空' and add_crash(c.get('day'), b['t']): add = False   # 2026-12-24 23:04 沒量急崩不加碼(這筆之後也不加)
                else: add = (b['t'], b['c'])
    return None, (add or None)

# ---------- 每分鐘 ----------
def _load_inputs(day, hm, cfg, codes=None):
    TB = Z.read_bars(day, cfg, upto=hm)
    pd = Z.prev_day(day, cfg); PB = Z.prev_bars(pd, list(TB))
    ix = Z.imp_ix(day); tx = Z.imp_txf(day)
    if not ix or not tx: return None
    ix = ([k for k in ix[0] if k < hm], {k: v for k, v in ix[1].items() if k < hm}); tx = (tx[0], {k: v for k, v in tx[1].items() if k < hm})
    BR = Z.imp_brd(TB, {k: (PB.get(k) or [[0] * 5])[-1][4] for k in TB}); BR = {k: v for k, v in BR.items() if k < hm}
    if codes is None:
        try: codes = json.load(open(Z.HERE / 'engine_data' / f'codes_{day}.json', encoding='utf-8'))['codes']
        except Exception: codes = sorted(TB)
    return TB, PB, ix, tx, BR, codes

def raw_sigs(day, hm, cfg, TB, PB, codes):
    """= research/rawtr.py(速單去掉後加的 3 個過濾)"""
    CV = {}
    for cd in codes:
        s_ = 0.0
        for r in TB.get(cd) or []: s_ += r[5]; CV[(cd, r[0])] = s_
    rk = lambda c, t: 0 if CV.get((c, t)) is None else 1 + sum(1 for c2 in codes if c2 != c and CV.get((c2, t), 0) > CV[(c, t)])
    sigs = []
    for cd in codes:
        tb = TB.get(cd) or []; pb = PB.get(cd) or []
        try: _sg = Z.imp_sigs(pb, tb)
        except Exception: continue   # 一檔壞資料不擋其他檔
        for sd, t, e, st in _sg:
            if 1 <= rk(cd, t) <= 30: sigs.append(dict(code=cd, sd=sd, t=t, e=e, typ=('新' if str(st).startswith('N') else '原') + ('多' if sd > 0 else '空')))
    sv = (Z.IMP_FAST_BR15, Z.IMP_FAST_SKS, Z.IMP_FAST_SVR)
    try:
        Z.IMP_FAST_BR15 = None; Z.IMP_FAST_SKS = False; Z.IMP_FAST_SVR = None
        try: _fs = Z.imp_fast_day(day, cfg, upto=hm, codes=codes, TB=TB)   # 2027-01-01 20:51 加速:K 不重讀
        except Exception: _fs = []   # 速單算不出來不擋原 / 新
        for f in _fs:
            sigs.append(dict(code=f['code'], sd=f['sd'], t=f['t'], e=f['e'], typ='速' + ('多' if f['sd'] > 0 else '空')))
    finally:
        Z.IMP_FAST_BR15, Z.IMP_FAST_SKS, Z.IMP_FAST_SVR = sv
    return sigs

# 2026-12-23 12:41 使用者「改」(國巨 2327 12/23:10:11 原空 → 10:24 平在 317,10:53 又原多 326 做多 = 離平倉價 +2.8%;「平倉的點位之後要做多 要以平倉的點位計算」「2.8% 是不是太高」):
#   同一檔當天反方向的部位已經出場,要反手開新倉時,進場價離那筆出場價(往新方向)超過 SSM_REV_GAP % → 這筆不做;
#   13:04 使用者「反手平倉價超過 1.5 南亞科是特別例子 所以我才要加上大盤台指期有沒有破新低這個條件」:超過 1.5% 時,如果出場後到訊號那根,
#   個股、加權、台指期三個都破過當天新低(反手做空)/ 新高(反手做多)→ 新方向確立,照做(南亞科 12/02 10:11 三個一起破新低,10:50 新空離出場 3.27% 仍 +13,688;國巨 12/23 三個都沒破新高 → 擋)。
#   18 天只 1 次反手真的進場(友達 12/07 +1.0%)、0 誤砍。None = 關
SSM_REV_GAP = 1.5
def _broke(seq, t0, t1, sd):
    """seq = [(t, 高, 低)];t0 前(含)的當天極值,t0 之後到 t1(含)有沒有往 sd 方向突破"""
    pre = [x for x in seq if x[0] <= t0]; post = [x for x in seq if t0 < x[0] <= t1]
    if not pre or not post: return False
    return max(x[1] for x in post) > max(x[1] for x in pre) if sd > 0 else min(x[2] for x in post) < min(x[2] for x in pre)
def rev_far(c, prev, TB=None, M=None):
    if SSM_REV_GAP is None: return False
    for o in prev:
        x = o.get('exit')
        if o['code'] == c['code'] and o['sd'] == -c['sd'] and x and x[0] <= c['t'] and x[1] and (c['e'] / x[1] - 1) * 100 * c['sd'] > SSM_REV_GAP:
            try:
                tb = [(b[0], b[2], b[3]) for b in (TB or {}).get(c['code']) or []]
                ms = lambda k: [(t, v, v) for t, v in sorted(((t, (m or {}).get(k)) for t, m in (M or {}).items())) if v is not None]
                if tb and M and _broke(tb, x[0], c['t'], c['sd']) and _broke(ms('加權'), x[0], c['t'], c['sd']) and _broke(ms('台指'), x[0], c['t'], c['sd']): continue
            except Exception: pass
            return True
    return False

def compute(day, hm, cfg=None, codes=None):
    """hm 之前收完的 K 全部重算:回 候選 list(每筆含 typ / code / sd / t / e / P / R / path / rr / 出場 / 加碼)"""
    cfg = cfg or {}
    inp = _load_inputs(day, hm, cfg, codes)
    if not inp: return []
    TB, PB, ix, tx, BR, codes = inp
    S, M = build(TB, PB, ix, tx, BR, day=day); U = Univ(S)
    try: gv_prepare(day, TB, M)
    except Exception: _GVC.clear()
    sigs = raw_sigs(day, hm, cfg, TB, PB, codes)
    seen = set(); out = []
    for s in sorted(sigs, key=lambda s: s['t']):
        k3 = (s['typ'], s['code'], s['sd'])
        if k3 in seen: continue
        seen.add(k3)
        try: c = _one(s, S, M, U, TB, PB, day)
        except Exception: c = None   # 一筆算不出來只跳過那一筆
        if c and rev_far(c, out, TB, M): c = None
        if c: out.append(c)
    return out

def _one(s, S, M, U, TB, PB, day):
        sd = s['sd']; x = S.get((s['code'], s['t']))
        if not x: return None
        tb = TB.get(s['code']) or []; pb = PB.get(s['code']) or []
        if not tb or not pb: return None
        F0 = feat(x, M.get(s['t']) or {}, sd); F0['開盤跳空'] = (tb[0][1] / pb[-1][4] - 1) * 100 * sd
        if not _ok(F0, ENTRY[s['typ']]): return None
        if nl_crash(s['typ'], F0): return None
        if fast_block(s['typ'], F0): return None
        if SSM_NS_NEW_CRASH and s['typ'] == '新空' and add_crash(day, s['t']): return None   # 2026-12-25 01:09 使用者「改」:沒量急崩不開新空
        if s['typ'] in RANGE and F0['對昨收'] is not None and F0['對昨收'] * sd > RANGE[s['typ']] and not range_ok_x(s['typ'], F0): return None
        r = dict(P=F0, R={**pre_feats(S, M, s['code'], s['t'], sd), **rel_feats(S, U, s['code'], s['t'], sd)})
        if any(f(r) for f in FILT[s['typ']]): return None
        _lastbar = tb[-1][0] if tb else ''
        def _mk(t_, e):
            _pk = (day, s['code'], s['typ'], sd, t_, e); _pc = _PATHC.get(_pk) if SSM_PATH_CACHE else None   # 2027-01-01 20:51 加速:盤中每分鐘重算,已經算過的 K 直接沿用
            path = list(_pc[0]) if _pc else []; rr = list(_pc[1]) if _pc else []; _done = path[-1]['t'] if path else ''
            for b in tb:
                t = b[0]
                if t <= t_ or t > '13:24' or t <= _done: continue
                xb = S.get((s['code'], t))
                if not xb: continue
                hi = (xb['h'] / e - 1) * 100 if sd > 0 else (1 - xb['l'] / e) * 100; lo = (xb['l'] / e - 1) * 100 if sd > 0 else -(xb['h'] / e - 1) * 100
                path.append(dict(t=t, c=xb['c'], 帳面=round((xb['c'] / e - 1) * 100 * sd, 3), 最有利=round(hi, 3), 最不利=round(lo, 3),
                                 F={k: (round(v, 4) if isinstance(v, float) else v) for k, v in feat(xb, M.get(t) or {}, sd).items()}))
                rr.append(bar_rank(U, s['code'], t, sd))
            if SSM_PATH_CACHE:
                if _PATHC.get('_d') != day: _PATHC.clear(); _PATHC['_d'] = day
                _keep = [i for i, q in enumerate(path) if q['t'] < _lastbar]   # 最後一根(可能還沒收完)不存
                _PATHC[_pk] = (path[:len(_keep)], rr[:len(_keep)])
            c = dict(day=day, typ=s['typ'], code=s['code'], sd=sd, t=t_, e=e, P=F0, R=r['R'], path=path, rr=rr, y=pb[-1][4])
            c['exit'], c['add'] = walk(c)
            return c
        c = _mk(s['t'], s['e'])
        if SSM_FL_WAIT and s['typ'] == '速多' and isinstance(x.get('離VWAP'), (int, float)) and x['離VWAP'] >= SSM_FL_WAIT[0]:   # 2027-01-01 18:26 只虛擬B:速多追在均價上方太遠 → 一直等到拉回到離VWAP ≤[1] 那根才進,沒拉回就不做(不看時間;c['alt'];實盤 / ssm_round 用原本的 c)
            nt = None
            for b in tb:
                if b[0] <= s['t'] or b[0] > '13:24': continue
                xb = S.get((s['code'], b[0]))
                if xb and isinstance(xb.get('離VWAP'), (int, float)) and xb['離VWAP'] <= SSM_FL_WAIT[1]: nt = (b[0], xb['c']); break
            c['alt'] = 'wait' if nt is None else _mk(nt[0], nt[1])
        return c

# ---------- 2026-12-23 18:57 使用者「改」:虛擬A = 時時監控版虛擬(20 萬分級、不下單)----------
#   和主導$ 中繼 ssm_auto_tick 同一套選單:20 萬分級(超額 ≤ 40 萬 1 張、持股 < 4 檔、同時 1 檔)、名額 12(有超額扣 1)、速單同時 ≤ 5、
#   500 萬(持倉成本)、同檔同時只一筆、加碼同張數(13:10 前)、2.8 萬停進 / 4 萬全平;出場 = 條件出場 / 停損 3% / 最終 8.5% / 13:24
#   回 {d, log, bt, stop_new, close_all, total},卡片格式同改進版虛擬(app/log_backfill.json / bt_fill.json)
VIRT_MAXPOS, VIRT_FAST, VIRT_BUD = 12, 5, 5000000
# 2026-12-29 14:30 使用者「改」:虛擬B 套改進版兩條(其他改進版規則套到 B 都變差,見 判別式任務.md 12/29 14:40):
#   VIRT_OVBR 做多且寬度 ≥ 80% 時超額可到總持有 ≤ 4 檔(= Z.imp_ov_lim);VIRT_TS_S 做空曾賺 2.5% → 停損縮到成本 +1.5%(= Z._imp_ts)
#   20 天 +1,184,195 → +1,186,235;12/28 −6,436 → −3,986。False = 關
VIRT_OVBR, VIRT_TS_S = True, True
# 2026-12-29 17:22 使用者「都改」:新空進場前 10 分鐘已經急殺 ≥ 3%(這根收盤 ÷ 10 分鐘前收盤 − 1 ≤ −3%)= 追空太晚,不做(加碼跟著沒有)
#   究極檢討 12/28 所羅門 2359(對10前 −3.5%,A+B 335 筆空單只有這筆);22 天只動 12/28 −3,986 → +4,994、0 誤砍;門檻 2.6~3.5% 結果一樣(2.4% 誤砍 12/15)。None = 關
VIRT_NS_FALL10 = 3.0
# 2026-12-29 17:40 使用者「改」:超額空單(一張 > 20 萬)曾賺 1.0% → 停損縮到成本 +0.5%(一般空單照 IMP_BT_TS_S 2.5% → +1.5%)
#   究極檢討 12/24 國巨 2327(320.5 空,曾賺 1.7% 後抱到收盤 −5,711);20 天 +3,001、0 誤砍、12/24 −2,639 → +362;
#   曾賺 0.8~1.5% 結果一樣,縮到 +0.7% / +1.0% 效果變小,縮到 +0.3% 誤砍 12/04 −21,030。單一樣本,觀察。None = 關
VIRT_OV_TS = (1.0, 0.5)
# 2026-12-29 18:03 使用者「改 b改了 互補版也要改」:新空進場那根是長黑(K 實體 = 收 ÷ 開 − 1 ≤ −0.8%)但沒量(這根量 ÷ 前 30 根均量 ≤ 0.4,不足 30 根接前一天)= 假跌,不追空
#   究極檢討 12/28 中磊 5388(K 實體 −0.92%、量倍 0.29;最像的贏單 12/15 盟立 / 合勤控 量倍 0.59~0.87);22 天只動 12/28 +3,958、0 誤砍;
#   量倍 ≤ 0.3~0.5 × 長黑 ≤ −0.7~−0.9% 六組結果一樣(長黑放到 −0.5% 誤砍 12/04)。單一樣本,觀察。None = 關
VIRT_NS_NOVOL = (0.4, 0.8)
# 2026-12-29 18:12 使用者「改」:加權 15 分鐘內跌 ≥ 1%(大盤正在急殺)時不做多(原多 / 新多 / 速多都不開新倉,加碼跟著沒有)= 不接刀,等止跌
#   究極檢討 12/28 瑞祺電通 6416(進場時加權近15 −1.52%,B 原多贏單最低 −0.57%);22 天只動 12/28 +6,751、0 誤砍;
#   門檻 0.6~1.5%、只套原多或全部多單,8 組結果一樣(12/16 抄底都在大盤止跌後才進,不受影響)。None = 關
VIRT_L_IXFALL15 = 1.0
# 2026-12-29 18:29 使用者「改」:原多進場時 比大盤弱(個股對昨收 − 加權對昨收)≤ −2% 而且沒量(近 5 根均量 ÷ 再前 30 根均量 ≤ 0.45)= 弱又沒人要,不做(加碼跟著沒有)
#   究極檢討 12/28 敬鵬 2355(比大盤 −3.48%、量倍5 0.31;比大盤弱的原多贏單量倍5 都 ≥ 0.57);22 天只動 12/28 +15,348、0 誤砍;
#   比大盤 −1.0~−2.5% × 量倍5 0.4~0.5 八組一樣;套到新多 / 速多會誤砍,只套原多。None = 關
VIRT_OL_WEAKVOL = (2.0, 0.45)
# 2026-12-29 18:39 使用者「改」:新空進場時 個股比大盤強(對昨收 − 加權對昨收)≥ 3% 而且 加權 ≥ +1% = 強勢盤裡空強勢股,不空(加碼跟著沒有)
#   究極檢討 12/21 廣積 8050(比大盤 +4.0%、加權 +1.54% 還在漲 → 停損 −4,137);空強勢股的贏單當時大盤都在跌;22 天只動 12/21 +4,137、0 誤砍;
#   比大盤 2.5~4% × 加權 0.5~1.5% 十二組一樣(= 改進版 IMP_NS_STRONG 強勢股不空 + 看大盤)。None = 關
VIRT_NS_STRONG_MKT = (3.0, 1.0)
# 2026-12-29 18:52 使用者「改」:新空進場時 台指期從 09:00 起漲得比加權多 ≥ 0.4 個百分點(期貨領漲 = 有人在拉)而且 個股已比今天開盤跌 ≥ 2% = 空跌深的股票會被軋,不空(加碼跟著沒有)
#   究極檢討 12/24 國巨 / 新唐 / 敬鵬 / 友達(期現差 0.51~0.73、個股對開盤 −2.29~−4.10% 全輸;同日 富喬 −1.64%、定穎 −0.65% 贏);22 天只動 12/24 +8,701、0 誤砍;
#   期現差 0.3~0.5 × 對開盤 1.8~2.2% 九組一樣。期貨領漲 ≥ 0.5 的日子 22 天只有 12/24,樣本只有一天,觀察。None = 關
VIRT_NS_TXLEAD = (0.4, 2.0)
VIRT_NS_DECOUP = (0.0, -4)   # 2026-12-30 19:13 使用者「改」(究極檢討 虛擬B 零壹 3029 新空 09:20 + 09:27 加碼 −9,749,對 B 新空 56 筆贏單;只套虛擬B):
#   新空開新倉時 個股和加權近 30 根 1 分報酬的相關係數(契合度30)≤ [0] 且 加權同向數 ≤ [1](加權比開盤 / 60 / 30 / 10 分前都低 = 大盤各時段都在跌)
#   → 大盤一路跌、這檔卻不跟著跌 = 自己有撐,這筆不做。B 23 天完整連鎖 1,205,621 → 1,212,160(零壹 +9,749、空出名額 南亞科 −1,122 連鎖)、0 誤砍;0.1 / −3 一樣。保險(單一樣本)。None = 關
VIRT_OS_NARROW = (0.0, 0.45)   # 2026-12-30 21:17 使用者「先改」(究極檢討 虛擬B 原空 今天 3 筆 富喬 −7,361 / 合晶 −2,311 / 旺宏 −1,603 共同癥結,對 B 原空 17 筆贏單;只套虛擬B 原空):
#   原空開新倉時 加權過程往上(開盤 / 60 / 30 / 10 分前 / 現在 5 點連線斜率 ≥ [0])且 今天到現在寬度最高只有 ≤ [1](權值撐指數、全市場一直沒轉強)→ 不做。
#   B 23 天完整連鎖 1,212,160 → 1,216,318(+4,158;擋富喬 / 合晶 / 旺宏,空出名額 臻鼎 新空 −6,583 連鎖)、0 誤砍;−0.02 / 0.45 一樣。保險(只今天一天)。None = 關
#   2026-12-30 21:29 使用者「改」擴到 新空(速空不套):B 23 天 1,216,318 → 1,221,326(+5,008;擋臻鼎 新空 −6,583,誤砍同日 和碩 新空 +1,575 一筆,−0.02 / 0.45 一樣;使用者新標準「0 誤砍 或只砍一筆 穩定就好」)
VIRT_OS_NARROW_UP = 0.0   # 2026-12-30 21:44 使用者「改」:VIRT_OS_NARROW 的新空例外 — 個股今天對昨收 ≥ 此值(漲的股票從高點回落才空)→ 照做;只追殺已經弱的才擋。救回 和碩 新空 +1,575(臻鼎 −2.96% 照擋),B 23 天 1,221,326 → 1,222,901、0 誤砍,0 / 1.5 一樣;原空不受影響
VIRT_OL_VTOP = (5, 0.07)   # 2026-12-30 22:09 使用者「改」(究極檢討 B 南亞 1303 原多 09:48 −3,333,看今天 3 筆原多輸單 旺宏 / 南亞 / 南亞科 共同癥結;只套虛擬B 原多):
#   原多開新倉時 加權近 30 分創今天新低 ≥ [0] 次 且 加權離今天高點 ≤ [1](% 點)= 先破底又 V 轉急拉到頂 → 不追。
#   B 23 天 1,222,901 → 1,230,981(+8,080,擋 5 筆)、0 誤砍;4 / 0.1、5 / 0.15 一樣。保險(只今天一段行情)。None = 關
VIRT_NL_TXWEAK = (-0.3, -0.1)   # 2026-12-30 23:02 使用者「改」(究極檢討 B 友訊 2332 新多 10:10 −3,016;交易金額版 使用者否決「邏輯合理但不適合當規則」;只套虛擬B 新多):
#   新多開新倉時 台指期比加權弱(台指對昨收 − 加權對昨收 ≤ [0])且 近 5 分又更弱(變化 ≤ [1])= 期貨帶頭往下 → 不做。
#   B 23 天 1,230,981 → 1,233,997(+3,016)、0 誤砍;−0.39 / −0.12 一樣,−0.45 / −0.15 擋不到。保險(單一樣本)。None = 關
# 2026-12-31 11:52 使用者「改」VIRT_OS_NARROW 0.42 → 0.45:12/31 補進新股票 K 線後 12/30 寬度最高 41.985% → 42.857%,0.42 太緊不再擋(B 12/30 +3,391 → −24,130);0.45 兩邊放寬都測過一樣
VIRT_OL_BR15 = 0.30   # 2026-12-31 11:52 使用者「改」(究極檢討 瑞祺電通 6416 原多 09:15 / 09:25 −13,856;只套虛擬B 原多):
#   原多開新倉時 大盤寬度近 15 分上升 ≥ 此值(0~1)= 開盤急殺後全市場急拉反彈、追在尾巴 → 不做。瑞祺 +0.333、32 筆原多贏單最多 +0.227;
#   B 24 天(含 12/31)+13,856、0 誤砍,0.25 一樣。保險(單一樣本)。None = 關
VIRT_OL_IXLOW = (5, 0.25)   # 2026-12-31 12:26 使用者「改」(究極檢討 眾達-KY 4977 原多 12/30 09:15 / 09:17 −7,793;只套虛擬B 原多):
#   原多開新倉時 加權近 30 分創今天新低 ≥ [0] 次 且 離今天低點 ≤ [1](% 點)= 大盤一直破底、還在低點附近 → 不做。
#   B 24 天 1,225,346 → 1,234,824(+9,478)、0 誤砍;放寬 4 / 0.3 會砍 11/27 環科(寬側不穩)。保險(單一樣本)。None = 關
VIRT_BAO_B1 = (1.0, 0.3, 8, 1.2, 0.7, 8, 0.5)   # 2026-12-31 15:08 使用者「改好的先上 虛擬ABC」保利(只虛擬B,實盤出場不動;究極檢討 瑞祺電通 12/31 三次衝不破 235):
#   多單 浮盈曾 ≥ [0]%、價在進場後最高 [1]% 內、GL 連 [2] 根下降且共縮 ≥ [3]、這根量 ≤ 最高那根 [4] 倍、加權 < 0 且 寬度近 15 分 ≥ [5] 點(反彈盤)、
#   個股比族群15 ≤ [6](不再比族群強)→ 掛「前高下一檔」賣出(之後碰到就成交)。B 24 天 +20,860(只瑞祺 2 筆)、A 0 誤砍。None = 關
VIRT_BAO_B2 = (0.8, 0.3, 0.5, 0.25, -7, 70)   # 2026-12-31 15:08 同上(究極檢討 啟碁 12/29 速多 先賺後輸):多單 浮盈曾 ≥ [0]%、價在最高 [1]% 內、GL 比進場後最高縮 ≥ [2]、
#   族群上漲比15 ≤ [3](族群散了)、寬度近 15 分 ≤ [4] 點(大盤退潮)→ 那根收盤出。B 24 天 +12,570(救啟碁 +16,670;砍 11/27 華邦電 −3,500、環科 −1,200、12/21 群創 −1,200)。None = 關
VIRT_BAO_B3 = (1.0, 30, 5, 0.12, 1.0, 0.5)   # 2026-12-31 16:37 使用者「改」保利(只虛擬B 空單;究極檢討 驊宏資 6148 新空 12/31 賺 +1.35% 後變輸,使用者看圖「寬度一跌破馬上有上穿 這就是訊號」):
#   空單 浮盈曾 ≥ [0]%,緩漲盤(寬度方向性 = 開盤到現在淨變化 ÷ 每分變化絕對值加總 ≥ [3]、加權比開盤 ≥ +[4]%)時,
#   寬度在最近 [2] 分內跌破前 [1] 分最低、現在又回到那個最低之上 → 收盤出。B 24 天 +2,600(只 12/31 6 筆,救驊宏資)、A 不套。None = 關
# 2026-12-31 18:50 使用者「改」:B2 加 [5] 寬度 ≥70% 才啟動(環科 11/27、群創 12/21 誤砍時 31.7 / 66.7%);B3 加 [5] 當下浮盈 ≥0.5% 才啟動(華邦電 12/08 誤砍時 0 / −0.45%)→ 0 誤砍
VIRT_BAO_B4 = (1.0, 30, 5, 0.5, 20)
SSM_PATH_CACHE = True   # 2027-01-01 20:51 使用者「做」(加速):候選進場後每根 K 的 path / 排名,已經算過的(最後一根除外)下一分鐘直接沿用;False = 每次全重算
_PATHC = {}
SSM_BAO_LIVE = True   # 2027-01-01 19:28 使用者「實盤也要保利」:ssm_round 送給實盤的條件出場也套虛擬B 保利(bao_b);False = 實盤不套
SSM_FL_WAIT = (1.3, 0.8)   # 2027-01-01 18:26 使用者「改」不用時間(虛擬B;19:04 使用者「1」實盤 ssm_round 也照拉回那根送進場;A 的加碼訊號照舊用原本):速多 訊號那根 離VWAP ≥[0]% → 一直等到拉回到 ≤[1]% 才進,沒拉回就不做。研究 B 10 筆 12.50% → 14.68%。原 17:07 版 (1.3, 0.8, 20) 最多等 20 分。None = 關
VIRT_BAO_B12 = (0.5, 45, 1.5, 0.5)   # 2027-01-01 12:08 使用者「改」保利(只虛擬B 速空;敬鵬 11/27,同 A15 但 B 敬鵬最多只賺 1.7%):浮盈曾 ≥[2]%、加權從進場起反向漲 ≥[0]%、
#   連 [1] 根沒再創新低、當下 ≥[3]% → 收盤出。研究 B 速空 36 筆只中敬鵬 11/27 兩筆 +2,700 0 誤砍(樣本 1 天,觀察);反向 0.3 砍零壹 12/09。None = 關
VIRT_BAO_B11 = (1.0, 50, 1.5, 1.0)   # 2027-01-01 11:48 使用者「先改」保利(只虛擬B 空單;敬鵬 11/27、華邦電 12/08):浮盈曾 ≥[2]%、當下 ≥[3]% 時第一次 GL 翻上穿 GT,
#   那根 加權離今低 ≥[0] 個百分點(大盤已從低點彈上來)且 寬度今天最低 ≤[1]%(今天跌過)→ 收盤出。研究 B 4 筆 +4,800 0 誤砍 3 天;離今低 0.8~1.29 都 0 誤砍。None = 關
VIRT_BAO_B10 = (0.5, 15, 1.5, 1.0, 3)   # 2027-01-01 00:54 使用者「改」保利(只虛擬B 空單;12/28 中磊 09:32 起 加權續創新低 但 個股連 3 根 比族群 +1.4~+1.7):
#   浮盈曾 ≥ [2]%、加權近 30 分創新低 ≥ [1] 次、比族群15 連 [4] 根 ≥ [0](個股不跟跌)、當下 ≥ [3]% → 收盤出。無帳面平倉下 A 6 筆 +26,100、B 1 筆 +1,800,0 誤砍。None = 關
VIRT_BAO_B8 = (4, 0.7, 8, 1.5, 1.0, 13, -0.45)   # 2026-12-31 22:17 使用者「先改 再找」保利(只虛擬B 空單;眾達-KY 12/30 10:16 量 7.3 倍打 137 收最高):
#   浮盈曾 ≥ [3]% 後 出現 爆量 ≥ [0] 倍、收在 K 棒上方 [1](長下影)、創新低的 K,[2] 根內 收過它的高點 且 當下 ≥ [4]%,
#   且大盤平穩(寬度近 30 分擺幅 ≤ [5] 點、加權近 30 分 ≥ [6]%)→ 收盤出。B 4 筆 +2,750、A 3 筆 +2,200,0 誤砍。None = 關
VIRT_BAO_B9 = None   # 2026-12-31 22:40 PC 實跑 24 天 −7 萬(引擎的族群算法和研究資料不同,12/18 南亞 / 敬鵬、12/14 南亞 / 盟立、12/02 被砍)先關,原 (0.4, 0.15, 5, 1.5, 0.5, -0.54, -0.14);2026-12-31 22:17 同上(只虛擬B 空單;跌深族群轉強):
#   浮盈曾 ≥ [3]%、[2] 根內 族群上漲比 由 ≤ [1] 跳到 ≥ [0]、個股 GL ≤ [5](跌深)、比族群15 ≥ [6](不再比族群弱)、寬度近 5 分 ≥0、當下 ≥ [4]% → 收盤出。
#   B 5 筆 +4,500(華邦電 12/08 ×2)、A 8 筆 +4,500(華邦電 / 旺宏 12/15),0 誤砍。None = 關
VIRT_BAO_B7 = (2, 0.3, 0.3, 3, 1.5, 0.5)   # 2026-12-31 21:44 使用者「改」保利(只虛擬B 多單;一根一根查 環科 11/27 09:27 量 5.1 倍衝 54 收 53.3、比族群 +5.5%、族群沒人漲):
#   量 ≥ 前 30 根均量 × [0]、上影 ≥ K 棒 [1]、族群上漲比15 ≤ [2]、比族群15 ≥ [3]%(孤軍)、浮盈曾 ≥ [4]%、當下 ≥ [5]% → 收盤出。
#   24 天 5 筆 +7,700 0 誤砍(B 環科 11/27 ×2、敬鵬 12/23 ×2 各 +1,800;A 定穎投控 12/09 +500);比族群 ≥3 時其他門檻怎麼調都 0 誤砍,≥1 變負。None = 關
VIRT_BAO_B6 = (15, 3, 1.5, 0.5)   # 2026-12-31 21:32 使用者「改」保利(只虛擬B 多空;一根一根查 定穎投控 12/24 新空 10:34 量 16 倍長黑後 10:37 收過它的高點):
#   順向爆量 K(量 ≥ 前 30 根均量 × [0] 倍、收紅做多 / 收黑做空)後 [1] 根內 沒再創新高 / 新低 且 收盤破那根另一端(多:收破低點;空:收過高點),
#   浮盈曾 ≥ [2]%、當下 ≥ [3]% → 收盤出。B 24 天 3 筆 +12,200(定穎投控 12/24 空 +3,000、華經 12/16 多 ×2 +9,200),0 誤砍;空單 14 倍以下多砍 群創 12/04、4 根多砍 大眾控 11/30。None = 關
VIRT_BAO_B5 = (1.0, 0.0, 1.0, 45)   # 2026-12-31 19:35 使用者「改」保利(只虛擬B 多單;先賺後吐 12/28 富喬 / 南亞 最高點都在加權反彈回平盤那根):
#   進場時加權 ≤ −[0]%、之後加權回到 ≥ [1]%(平盤 = 壓力)且 浮盈 ≥ [2]% 且 寬度 ≤ [3]%(多數股票沒跟上)→ 收盤出。
#   B 24 天 9 筆 +18,000(全 12/28;誤砍 立端 −1,500),寬度 39~48 一樣;不加寬度會砍 12/16 V 型大漲(48.8%)。None = 關   # 2026-12-31 18:27 使用者「改」保利(只虛擬B 多單;先賺後吐 依盤況找:12/07 友達 / 聯電):
#   多單 浮盈曾 ≥ [0]%、大跌盤期貨領先(台指減加權 ≥ [3]、寬度 ≤ [4]%)時,寬度在最近 [2] 分內突破前 [1] 分最高、現在又回到那個最高之下 → 收盤出。
#   B 24 天 7 筆 +10,500(全 12/07),門檻 0.5~0.83 / 5~20% 一樣,A 不觸發。None = 關
VIRT_S_GRBR = True   # 2026-12-30 16:20 使用者「驗證後 再改」:空單開新倉 族群全漲 + 大盤寬度各時段都轉強 → 不做,這檔今天不再開空(同改進版 IMP_S_GRBR,門檻共用)
VIRT_S_MKTLOW = True   # 2026-12-30 09:59 使用者「改」:空單開新倉 加權在今低 + 大盤 PT 很深且回升 → 不做(同改進版 IMP_S_MKTLOW,門檻共用);B 22 天 158 筆空單沒有一筆符合
VIRT_NL_BRUP15 = 17.5   # 2026-12-30 04:20 (使用者 02:07 交代合邏輯沒問題直接改;究極檢討 B 12/24 群創 3481 新多 09:51 −351 / 加碼 −51,對 22 筆 B 新多贏單):
#   新多開新倉時 寬度 15 分內已暴衝 ≥ 17.5 個百分點 → 追在全市場急拉末段,這筆不做(同改進版 IMP_OL_BRUP 的想法)。群創 +20.8、贏單差 0.96 個四分位距;
#   B 22 天只動 12/24 +9,063 → +9,465;15 / 20 一樣(12 誤砍 12/08,25 抓不到)。寬度 = imp_tri_ctx 寬度序列。None = 關
_VTX = {"d": None, "v": None}
_VIX = {"d": None, "m": {}}
_VPB = {"d": None, "pb": {}}
def _vol_body(day, cfg, TB, code, t):
    """(這根量 ÷ 前 30 根均量, K 實體 %);前面不夠 30 根接前一天 1 分 K;算不出來回 None"""
    tb = TB.get(code) or []; j = [q for q, b in enumerate(tb) if b[0] == t]
    if not j: return None
    if _VPB["d"] != day: _VPB.update(d=day, pb=Z.prev_bars(Z.prev_day(day, cfg), list(TB)) or {})
    R = list(_VPB["pb"].get(code) or []) + tb[:j[0] + 1]
    if len(R) < 31 or not R[-1][1]: return None
    a30 = sum(r[5] for r in R[-31:-1]) / 30 or 1
    return R[-1][5] / a30, (R[-1][4] / R[-1][1] - 1) * 100
def _virt_ts(tb, t, e, r_, gk):
    """= v1zk_live._imp_ts,但 (曾賺 %, 縮到成本 + %) 用參數傳(不改 Z 的全域常數):做空曾賺 g% → 停損縮到成本 +k%(往上取到升降單位),在原出場之前碰到就用那個價出"""
    g, k = gk; v = e * (1 + k / 100); tk = Z.tick(v); st_ = round(math.ceil(v / tk - 1e-6) * tk, 2); on = False
    for r in tb:
        if r[0] <= t: continue
        if r[0] >= r_[0]: break
        if on and r[2] >= st_ and st_ < (r_[1] if str(r_[2]).startswith("停損") else 1e18): return (r[0], st_, "停損縮小")
        if r[3] <= e * (1 - g / 100): on = True
    return r_
def bao_b(day, TB, c, e, ex):
    """2027-01-01 19:28 虛擬B 全部保利一次套(ssm_virt 和實盤 ssm_round 共用);c = 候選(code / sd / t / typ),回 (xt, xp, why) 或原本 ex"""
    if (VIRT_BAO_B1 or VIRT_BAO_B2 or VIRT_BAO_B4 or VIRT_BAO_B5) and c['sd'] > 0:   # 2026-12-31 15:08 保利(只虛擬B)
        ex = Z.imp_bao(day, TB, c['code'], 1, c['t'], e, ex, ('B1', 'B2', 'B4', 'B5'))
    if VIRT_BAO_B3 and c['sd'] < 0:   # 2026-12-31 16:37 緩漲盤 空單 寬度假跌破保利(只虛擬B)
        ex = Z.imp_bao(day, TB, c['code'], -1, c['t'], e, ex, ('B3',))
    if VIRT_BAO_B6:   # 2026-12-31 21:32 爆量 K 被收破 保利(只虛擬B 多空)
        ex = Z.imp_bao(day, TB, c['code'], 1 if c['sd'] > 0 else -1, c['t'], e, ex, ('B6',))
    if VIRT_BAO_B7 and c['sd'] > 0:   # 2026-12-31 21:44 孤軍爆量長上影 保利(只虛擬B 多單)
        ex = Z.imp_bao(day, TB, c['code'], 1, c['t'], e, ex, ('B7',))
    if (VIRT_BAO_B8 or VIRT_BAO_B9) and c['sd'] < 0:   # 2026-12-31 22:17 空單 下影承接 / 跌深族群轉強 保利(只虛擬B)
        ex = Z.imp_bao(day, TB, c['code'], -1, c['t'], e, ex, tuple(k for k, v_ in (('B8', VIRT_BAO_B8), ('B9', VIRT_BAO_B9)) if v_))
    if VIRT_BAO_B10 and c['sd'] < 0:   # 2027-01-01 00:54 空單 大盤續創低 個股相對轉強 保利(只虛擬B)
        ex = Z.imp_bao(day, TB, c['code'], -1, c['t'], e, ex, ('B10',))
    if VIRT_BAO_B11 and c['sd'] < 0:   # 2027-01-01 11:48 空單 大盤從低點反彈 GL 翻上 保利(只虛擬B)
        ex = Z.imp_bao(day, TB, c['code'], -1, c['t'], e, ex, ('B11',))
    if VIRT_BAO_B12 and c['sd'] < 0 and c['typ'] == '速空':   # 2027-01-01 12:08 速空 大盤反向停滯 保利(只虛擬B,同 A15)
        ex = Z.imp_bao(day, TB, c['code'], -1, c['t'], e, ex, ('B12',))
    return ex


def ssm_virt(day, hm, cfg=None, names=None, C=None):
    cfg = cfg or {}
    if C is None: C = compute(day, hm, cfg)
    if SSM_FL_WAIT: C = [c['alt'] if isinstance(c.get('alt'), dict) else c for c in C if c.get('alt') != 'wait']   # 2027-01-01 17:07 速多 等拉回再進(只虛擬B)
    TB = Z.read_bars(day, cfg, upto=hm) if C else {}
    names = names if names is not None else (Z._names(day) if hasattr(Z, '_names') else {})
    end = min(hm_(mn(hm) - 1), '13:24') if hm <= '13:25' else '13:24'
    def px(c, m):
        r = [b for b in (TB.get(c) or []) if b[0] <= m]
        return r[-1][4] if r else 0
    # 2026-12-23 22:58 使用者「改」:額度照實盤鐵律 ⑤(= trader.force_lots、tools/research/ssm_lead_sim.py):今天已成交金額(進場、加碼、出場都算)
    #   + 持倉每張漲停價預留 + 新單 (價 + 漲停) × 張數 ≤ 500 萬,不夠就減張數;原本只算持倉進場金額 → 單多的日子多做(19 天多算 +218,361)
    sel = []; openp = []; used = 0.0; stop_new = close_all = None
    mins = sorted({b[0] for rows in TB.values() for b in rows if '09:00' <= b[0] <= end} | {c['t'] for c in C})
    cand = sorted(C, key=lambda c: c['t']); ci = 0
    res_ = lambda: sum(q['lots'] * (2 if q.get('add') else 1) * q['up'] * 1000 for q in openp)
    _brd = {}
    _gbk = set()   # 2026-12-30 VIRT_S_GRBR 當天不再開空的股票
    if (VIRT_OVBR or VIRT_NL_BRUP15 or VIRT_S_GRBR) and TB:
        try: _brd = Z.imp_tri_ctx(day, TB)[4] or {}
        except Exception: _brd = {}
    for m in mins:
        if m > end: break
        for o in list(openp):   # 1) 這分鐘收完的加碼 / 出場
            ad = o['_ad']
            if ad and not o.get('add') and ad[0] == m and ad[0] < '13:10':
                if used + res_() + (ad[1] + o['up']) * 1000 * o['lots'] <= VIRT_BUD: o['add'] = (ad[0], ad[1]); used += ad[1] * 1000 * o['lots']
            if o['xt'] and o['xt'] == m:
                used += o['xp'] * 1000 * o['lots'] * (2 if o.get('add') else 1); openp.remove(o)
        net = 0   # 2) 帳面(已實現 + 持倉)
        for o in sel:
            if o['t'] > m: continue
            x = o['xp'] if (o['xt'] and o['xt'] <= m) else px(o['code'], m)
            if not x: continue
            net += Z.vnet(o['sd'], o['e'], x, o['lots'])
            if o.get('add') and o['add'][0] <= m: net += Z.vnet(o['sd'], o['add'][1], x, o['lots'])
        if net <= -Z.IMP_VIRT_ALL and openp:
            close_all = m; stop_new = stop_new or m
            for o in list(openp):
                o.update(xt=m, xp=px(o['code'], m) or o['e'], why='4萬全平'); used += o['xp'] * 1000 * o['lots'] * (2 if o.get('add') else 1); openp.remove(o)
        elif net <= -Z.IMP_VIRT_STOP and not stop_new: stop_new = m
        while ci < len(cand) and cand[ci]['t'] <= m:   # 3) 這分鐘的進場
            c = cand[ci]; ci += 1
            if c['t'] != m or stop_new or close_all: continue
            if any(o['code'] == c['code'] for o in openp): continue
            e = c['e']; fast = c['typ'].startswith('速'); over = e * 1000 > 200000
            if VIRT_NS_DECOUP and c['sd'] < 0 and c['typ'] == '新空':   # 2026-12-30 19:13 新空 大盤各時段都在跌、個股不跟(契合度30 ≤ 0)→ 不做
                try:
                    _rows = [r for r in (TB.get(c['code']) or []) if r[0] <= c['t']]
                    if _VIX["d"] != day or not _VIX["m"] or max(_VIX["m"]) < c['t']: _VIX.update(d=day, m=(Z.imp_ix(day) or ((), {}))[1])
                    _m = _VIX["m"]; _ik = sorted(k for k in _m if k <= c['t'])
                    _ia = lambda tt: (lambda k: _m[k[-1]] if k else None)([u for u in _ik if u <= tt])
                    _r, _i = [], []
                    for q in range(1, len(_rows)):
                        a_, b_ = _ia(_rows[q][0]), _ia(_rows[q - 1][0])
                        if _rows[q - 1][4]: _r.append((_rows[q][4] / _rows[q - 1][4] - 1) * 100); _i.append((a_ - b_) if a_ is not None and b_ is not None else 0.0)
                    _r, _i = _r[-30:], _i[-30:]; _n = len(_r)
                    _c30 = None
                    if _n >= 5:
                        _ma, _mb = sum(_r) / _n, sum(_i) / _n; _sab = sum((x - _ma) * (y - _mb) for x, y in zip(_r, _i)); _saa = sum((x - _ma) ** 2 for x in _r); _sbb = sum((y - _mb) ** 2 for y in _i)
                        _c30 = _sab / (_saa * _sbb) ** 0.5 if _saa > 0 and _sbb > 0 else None
                    _now = _ia(c['t']); _o = _m[_ik[0]] if _ik else None
                    _ag = lambda n: (lambda v: v if v is not None else _o)(_ia(hm_(mn(c['t']) - n)) if mn(c['t']) - n >= mn(_ik[0]) else None) if _ik else None
                    _same = sum((1 if _now - p > 0 else -1 if _now - p < 0 else 0) for p in (_o, _ag(60), _ag(30), _ag(10)) if p is not None and _now is not None)
                    if _c30 is not None and _c30 <= VIRT_NS_DECOUP[0] and _same <= VIRT_NS_DECOUP[1]: continue
                except Exception: pass
            if VIRT_OL_BR15 and c['sd'] > 0 and c['typ'] == '原多':   # 2026-12-31 11:52 開盤急拉反彈(寬度 15 分急升)原多不追
                try:
                    _bz = _brd or (Z.imp_tri_ctx(day, TB)[4] or {})
                    _bk = sorted(u for u in _bz if u <= c['t'] and _bz[u] is not None)
                    _b15 = [u for u in _bk if mn(u) <= mn(c['t']) - 15]
                    if _bk and _b15 and _bz[_bk[-1]] - _bz[_b15[-1]] >= VIRT_OL_BR15: continue
                except Exception: pass
            if VIRT_OL_IXLOW and c['sd'] > 0 and c['typ'] == '原多':   # 2026-12-31 12:26 大盤一直破底、還在低點附近 原多不做
                try:
                    if _VIX["d"] != day or not _VIX["m"] or max(_VIX["m"]) < c['t']: _VIX.update(d=day, m=(Z.imp_ix(day) or ((), {}))[1])
                    _m = _VIX["m"]; _ik = sorted(k for k in _m if "09:00" <= k <= c['t'])
                    if len(_ik) >= 2:
                        _lo = _m[_ik[0]]; _nl = 0
                        for u in _ik[1:]:
                            if _m[u] < _lo:
                                _lo = _m[u]
                                if mn(c['t']) - mn(u) < 30: _nl += 1
                        if _nl >= VIRT_OL_IXLOW[0] and _m[_ik[-1]] - min(_m[u] for u in _ik) <= VIRT_OL_IXLOW[1]: continue
                except Exception: pass
            if VIRT_OS_NARROW and c['sd'] < 0 and c['typ'] in ('原空', '新空') and _brd:   # 2026-12-30 21:17 原空、21:29 擴到新空 指數往上但寬度一直低 不做
                try:
                    _bk = [v for k, v in _brd.items() if k <= c['t'] and v is not None]
                    if _VIX["d"] != day or not _VIX["m"] or max(_VIX["m"]) < c['t']: _VIX.update(d=day, m=(Z.imp_ix(day) or ((), {}))[1])
                    _m = _VIX["m"]; _ik = sorted(k for k in _m if k <= c['t'])
                    if _bk and len(_ik) >= 2:
                        _ia = lambda tt: (lambda k: _m[k[-1]] if k else _m[_ik[0]])([u for u in _ik if u <= tt])
                        _o = _m[_ik[0]]; _now = _m[_ik[-1]]; _mm = mn(c['t'])
                        _pts = [_o, _ia(hm_(_mm - 60)) if _mm - 60 >= mn(_ik[0]) else _o, _ia(hm_(_mm - 30)) if _mm - 30 >= mn(_ik[0]) else _o, _ia(hm_(_mm - 10)) if _mm - 10 >= mn(_ik[0]) else _o, _now]
                        _ys = [p - _o for p in _pts]; _my = sum(_ys) / 5; _sl = sum((x - 2) * (y - _my) for x, y in zip(range(5), _ys)) / 10
                        if _sl >= VIRT_OS_NARROW[0] and max(_bk) <= VIRT_OS_NARROW[1] and not (c['typ'] == '新空' and c.get('y') and (c['e'] / c['y'] - 1) * 100 >= VIRT_OS_NARROW_UP): continue   # 21:44 新空 個股今天漲的(高檔回落)照做
                except Exception: pass
            if VIRT_OL_VTOP and c['sd'] > 0 and c['typ'] == '原多':   # 2026-12-30 22:09 加權先破底又 V 轉急拉到今天高點附近 原多不追
                try:
                    if _VIX["d"] != day or not _VIX["m"] or max(_VIX["m"]) < c['t']: _VIX.update(d=day, m=(Z.imp_ix(day) or ((), {}))[1])
                    _m = _VIX["m"]; _ik = sorted(k for k in _m if k <= c['t'])
                    if len(_ik) >= 2:
                        _lo = None; _nl = 0; _t0 = mn(c['t']) - 30
                        for u in _ik:
                            if _lo is None or _m[u] < _lo:
                                if _lo is not None and mn(u) > _t0: _nl += 1
                                _lo = _m[u]
                        if _nl >= VIRT_OL_VTOP[0] and max(_m[u] for u in _ik) - _m[_ik[-1]] <= VIRT_OL_VTOP[1]: continue
                except Exception: pass
            if VIRT_NL_TXWEAK and c['sd'] > 0 and c['typ'] == '新多':   # 2026-12-30 23:02 期貨比加權弱 且 越拉越弱 新多不做
                try:
                    if _VIX["d"] != day or not _VIX["m"] or max(_VIX["m"]) < c['t']: _VIX.update(d=day, m=(Z.imp_ix(day) or ((), {}))[1])
                    _m = _VIX["m"]; _tx = Z.imp_txf(day)
                    if _tx and _tx[0]:
                        _ia = lambda tt: (lambda k: _m[max(k)] if k else None)([u for u in _m if u <= tt])
                        _ta = lambda tt: (lambda k: (_tx[1][max(k)] / _tx[0] - 1) * 100 if k else None)([u for u in _tx[1] if u <= tt])
                        _sp = lambda tt: (lambda a, b: a - b if a is not None and b is not None else None)(_ta(tt), _ia(tt))
                        _s0, _s5 = _sp(c['t']), _sp(hm_(mn(c['t']) - 5))
                        if _s0 is not None and _s5 is not None and _s0 <= VIRT_NL_TXWEAK[0] and _s0 - _s5 <= VIRT_NL_TXWEAK[1]: continue
                except Exception: pass
            if VIRT_S_GRBR and c['sd'] < 0:   # 2026-12-30 16:20 族群全漲 + 寬度各時段都轉強 不做空(這檔今天不再開空)
                if c['code'] in _gbk: continue
                try:
                    if Z.imp_s_grbr(day, c['code'], TB, c['t'], _brd): _gbk.add(c['code']); continue
                except Exception: pass
            if VIRT_S_MKTLOW and c['sd'] < 0:   # 2026-12-30 09:59 大盤在今低、承接進來 不做空
                try:
                    if Z.imp_s_mktlow(day, c['t']): continue
                except Exception: pass
            if VIRT_NL_BRUP15 and c['sd'] > 0 and c['typ'] == '新多' and _brd:   # 2026-12-30 04:20 新多 寬度 15 分暴衝 ≥ 17.5 點不追
                _k1 = [k for k in _brd if k <= c['t']]; _k0 = [k for k in _brd if k <= hm_(mn(c['t']) - 15)]
                if _k1 and _k0 and (_brd[max(_k1)] - _brd[max(_k0)]) * 100 >= VIRT_NL_BRUP15: continue
            if VIRT_NS_FALL10 and c['sd'] < 0 and c['typ'] == '新空':
                _p0 = px(c['code'], hm_(mn(c['t']) - 10)); _p1 = px(c['code'], c['t'])
                if _p0 and _p1 and (_p1 / _p0 - 1) * 100 <= -VIRT_NS_FALL10: continue
            if VIRT_L_IXFALL15 and c['sd'] > 0:
                if _VIX["d"] != day or not _VIX["m"] or max(_VIX["m"]) < c['t']: _VIX.update(d=day, m=(Z.imp_ix(day) or ((), {}))[1])   # 盤中加權檔一直長,不夠新就重讀
                _m = _VIX["m"]; _k0 = [k for k in _m if k <= c['t']]; _k1 = [k for k in _m if k <= hm_(mn(c['t']) - 15)]
                if _k0 and _k1 and _m[max(_k0)] - _m[max(_k1)] <= -VIRT_L_IXFALL15: continue
            if VIRT_OL_WEAKVOL and c['sd'] > 0 and c['typ'] == '原多':
                try:
                    _tb = TB.get(c['code']) or []; _j = [q for q, b in enumerate(_tb) if b[0] == c['t']]
                    if _j:
                        if _VPB["d"] != day: _VPB.update(d=day, pb=Z.prev_bars(Z.prev_day(day, cfg), list(TB)) or {})
                        _pb = _VPB["pb"].get(c['code']) or []; _R = list(_pb) + _tb[:_j[0] + 1]
                        if _pb and len(_R) >= 35:
                            _a30 = sum(r[5] for r in _R[-35:-5]) / 30 or 1; _v5 = sum(r[5] for r in _R[-5:]) / 5 / _a30
                            if _VIX["d"] != day or not _VIX["m"] or max(_VIX["m"]) < c['t']: _VIX.update(d=day, m=(Z.imp_ix(day) or ((), {}))[1])
                            _k0 = [k for k in _VIX["m"] if k <= c['t']]
                            if _k0 and (_R[-1][4] / _pb[-1][4] - 1) * 100 - _VIX["m"][max(_k0)] <= -VIRT_OL_WEAKVOL[0] and _v5 <= VIRT_OL_WEAKVOL[1]: continue
                except Exception: pass
            if VIRT_NS_STRONG_MKT and c['sd'] < 0 and c['typ'] == '新空':
                try:
                    if _VPB["d"] != day: _VPB.update(d=day, pb=Z.prev_bars(Z.prev_day(day, cfg), list(TB)) or {})
                    _pb = _VPB["pb"].get(c['code']) or []
                    if _VIX["d"] != day or not _VIX["m"] or max(_VIX["m"]) < c['t']: _VIX.update(d=day, m=(Z.imp_ix(day) or ((), {}))[1])
                    _k0 = [k for k in _VIX["m"] if k <= c['t']]; _p1 = px(c['code'], c['t'])
                    if _pb and _k0 and _p1:
                        _iv = _VIX["m"][max(_k0)]
                        if (_p1 / _pb[-1][4] - 1) * 100 - _iv >= VIRT_NS_STRONG_MKT[0] and _iv >= VIRT_NS_STRONG_MKT[1]: continue
                except Exception: pass
            if VIRT_NS_TXLEAD and c['sd'] < 0 and c['typ'] == '新空':
                try:
                    if _VTX["d"] != day or not _VTX["v"] or not _VTX["v"][1] or max(_VTX["v"][1]) < c['t']: _VTX.update(d=day, v=Z.imp_txf(day) or (0, {}))   # 盤中台指檔一直長
                    if _VIX["d"] != day or not _VIX["m"] or max(_VIX["m"]) < c['t']: _VIX.update(d=day, m=(Z.imp_ix(day) or ((), {}))[1])
                    _at = lambda D, t: (lambda k: D[max(k)] if k else None)([q for q in D if q <= t])
                    _tx = _VTX["v"]; _i0, _i1 = _at(_VIX["m"], '09:00'), _at(_VIX["m"], c['t']); _t0, _t1 = _at(_tx[1], '09:00'), _at(_tx[1], c['t'])
                    _tb = TB.get(c['code']) or []; _p1 = px(c['code'], c['t'])
                    if None not in (_i0, _i1, _t0, _t1) and _tb and _p1 and _tx[0] and _tb[0][1]:
                        if ((_t1 - _t0) / _tx[0] * 100) - (_i1 - _i0) >= VIRT_NS_TXLEAD[0] and (_p1 / _tb[0][1] - 1) * 100 <= -VIRT_NS_TXLEAD[1]: continue
                except Exception: pass
            if VIRT_NS_NOVOL and c['sd'] < 0 and c['typ'] == '新空':
                try: _vb = _vol_body(day, cfg, TB, c['code'], c['t'])
                except Exception: _vb = None
                if _vb and _vb[0] <= VIRT_NS_NOVOL[0] and _vb[1] <= -VIRT_NS_NOVOL[1]: continue
            ov_open = any(o['ov'] for o in openp)
            if len(openp) >= VIRT_MAXPOS - (1 if ov_open else 0): continue
            if fast and sum(1 for o in openp if o['fast']) >= VIRT_FAST: continue
            _ovn = 4
            if VIRT_OVBR and _brd:
                _bk = [k for k in _brd if mn(k) <= mn(c['t'])]
                if _bk: _ovn = Z.imp_ov_lim(c['sd'], _brd[max(_bk, key=mn)])
            if over and (ov_open or len(openp) >= _ovn): continue
            lots = Z.NEW(e) or (1 if e * 1000 <= 400000 else 0)
            if not lots: continue
            up = (c.get('y') or e) * 1.1
            while lots > 0 and used + res_() + (e + up) * 1000 * lots > VIRT_BUD: lots -= 1
            if not lots: continue
            used += e * 1000 * lots
            ex = bao_b(day, TB, c, e, c.get('exit'))   # 2027-01-01 保利(虛擬B;19:28 起實盤 ssm_round 也用)
            xt, xp, why = (ex[0], ex[1], ex[2]) if ex else (None, None, None)
            if xt and xt > end: xt = xp = why = None
            if not xt and hm > '13:24': xt, xp, why = '13:24', px(c['code'], '13:24') or e, '13:24'
            _gk = (VIRT_OV_TS if (VIRT_OV_TS and over) else Z.IMP_BT_TS_S) if VIRT_TS_S else None
            if _gk and c['sd'] < 0:
                try:
                    _r = _virt_ts(TB.get(c['code']) or [], c['t'], e, (xt, xp, why) if xt else (end, px(c['code'], end) or e, end), _gk)
                    if _r: xt, xp, why = _r
                except Exception: pass
            o = dict(code=c['code'], sd=c['sd'], t=c['t'], e=e, lots=lots, ov=over, fast=fast, typ=c['typ'], xt=xt, xp=xp, why=why, up=up, _ad=c.get('add'))
            sel.append(o); openp.append(o)
        if close_all: break
    ent, exs = [], []
    for o in sel:
        nm = str(names.get(o['code'], o['code'])).rstrip('*'); side = '做多' if o['sd'] > 0 else '做空'
        legs = [(o['t'], o['e'], False)] + ([(o['add'][0], o['add'][1], True)] if o.get('add') else [])
        for t0, e0, isadd in legs:
            tag = f"{'超額單 · ' if o['ov'] else ''}{'加碼 · ' if isadd else ''}{o['typ']} · 時時監控版"
            ent.append({"t": t0, "title": f"{nm} {o['code']} {side}進場 {e0:g}", "body": f"{t0} {'多' if o['sd'] > 0 else '空'} · {o['lots']}張 · {tag}", "kind": "long" if o['sd'] > 0 else "short", "bt": 1})
            if not o['xt']: continue
            net = Z.vnet(o['sd'], e0, o['xp'], o['lots']); pct = (o['xp'] / e0 - 1) * 100 * o['sd']; why = str(o['why'])
            w = '停利' if why.startswith('停利') else '停損' if why.startswith('停損') or why.startswith('最終停損') else '出場'
            exs.append({"t": o['xt'], "title": f"{'✅' if net >= 0 else '⚠⚠'} {nm} {o['code']} {w} {pct:+.1f}%" + ("" if net >= 0 else " 立即平倉"),
                        "body": f"{o['xt']} {side} {t0} 進 {e0:g} → 現價 {o['xp']:g} · {o['lots']}張 · 時時監控版", "kind": "profit" if net >= 0 else "loss", "bt": 1, "vnet": round(net), "why": why, "typ": o['typ']})
    return {"d": day, "log": sorted(ent + exs, key=lambda r: (r["t"], r["kind"] in ("profit", "loss")), reverse=True),
            "bt": sorted(exs, key=lambda r: r["t"], reverse=True), "stop_new": stop_new, "close_all": close_all, "total": sum(r["vnet"] for r in exs)}

_VSSM = {"d": None, "sig": None}
def ssm_virt_push(day, hm, cfg, log=print, C=None, push=None):
    """每分鐘算一次今天的虛擬A,內容有變才推雲端(?vssm=push);本機也存 engine_data/ssm_log/<日>_virt.json"""
    try:
        v, lk = Z.live_lock(day, "B", ssm_virt(day, hm, cfg, C=C))   # 2027-01-02 即時成績鎖(收盤後第一份,之後不蓋)
        if lk: return v
        sig = json.dumps(v, ensure_ascii=False, sort_keys=True)
        if _VSSM["d"] == day and _VSSM["sig"] == sig: return v   # 2026-12-30 回傳 v 給虛擬C 合成(mix_live)
        try: (Z.HERE / 'engine_data' / 'ssm_log' / f'{day}_virt.json').write_text(sig, encoding='utf-8')
        except Exception: pass
        push = push or getattr(Z, 'PUSH', None)
        if push:
            r = push("vssm=push", v)
            if not (r or {}).get("ok"): log("[虛擬A] 推雲端被拒", r); return v
        _VSSM.update(d=day, sig=sig)
        return v
    except Exception as e: log("[虛擬A] 這輪出錯", repr(e))

def _jl(fn):
    try: return [json.loads(l) for l in open(fn, encoding='utf-8') if l.strip()]
    except Exception: return []
def _ap(fn, rec):
    fn.parent.mkdir(parents=True, exist_ok=True)
    with open(fn, 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')

def ssm_round(day, hm, cfg=None, log=print, names=None):
    """引擎每分鐘呼叫:新進場 → <日>_notes.jsonl;出場 / 加碼 → <日>_acts.jsonl(每筆只寫一次)"""
    if not ON or not ("09:01" <= hm <= "13:25"): return None
    t0 = time.time(); d = Z.HERE / 'engine_data' / 'ssm_log'; fn = d / f'{day}_notes.jsonl'; fa = d / f'{day}_acts.jsonl'
    C = compute(day, hm, cfg); _TBL = [None]
    done_n = {(n['code'], n['sd'], n['t'], n['typ']) for n in _jl(fn)}; done_a = {(a['kind'], a['code'], a['sd'], a['t0']) for a in _jl(fa)}
    names = names or {}; new = 0
    last = hm_(mn(hm) - 1); lo = hm_(mn(hm) - 3)   # 剛收完那根;上一輪若沒跑到(出錯 / 太慢)最多補前 2 根(中繼另外擋送出超過 2 分鐘的)
    for c0 in C:
        if SSM_FL_WAIT and c0.get('alt') == 'wait': continue   # 2027-01-01 19:04 使用者「1」:實盤也照 速多 等拉回再進(還沒拉回就先不送)
        c = c0['alt'] if SSM_FL_WAIT and isinstance(c0.get('alt'), dict) else c0   # 拉回那根的進場 / 出場 / 加碼(和虛擬B、虛擬C 一致,mix_gate 才對得上)
        if SSM_BAO_LIVE:   # 2027-01-01 19:28 使用者「實盤也要保利」:實盤出場也套虛擬B 的保利(比原本條件出場早就用保利那根)
            try:
                if _TBL[0] is None: _TBL[0] = Z.read_bars(day, cfg or {}, upto=hm)
                _xb = bao_b(day, _TBL[0], c, c['e'], c['exit'])
                if _xb and _xb != c['exit']: c = dict(c, exit=_xb)
            except Exception: pass
        k = (c['code'], c['sd'], c['t'], c['typ'])
        if k not in done_n and lo < c['t'] <= last:
            _ap(fn, dict(t=c['t'], sent=hm, code=c['code'], name=names.get(c['code'], ''), sd=c['sd'], e=c['e'], typ=c['typ'], y=c['y'])); new += 1; done_n.add(k)
        if k in done_n:
            if c['add'] and ('add', c['code'], c['sd'], c['t']) not in done_a and lo < c['add'][0] <= last:
                _ap(fa, dict(kind='add', code=c['code'], sd=c['sd'], t0=c['t'], typ=c['typ'], at=c['add'][0], px=c['add'][1], sent=hm))
            if c['exit'] and c['exit'][2] not in ('停損3%', '最終停損8.5%') and ('exit', c['code'], c['sd'], c['t']) not in done_a and lo < c['exit'][0] <= last:
                _ap(fa, dict(kind='exit', code=c['code'], sd=c['sd'], t0=c['t'], typ=c['typ'], at=c['exit'][0], px=c['exit'][1], why=c['exit'][2], sent=hm))
    sec = time.time() - t0
    if new or sec > 15: log(f"[時時監控版] {hm} 候選 {len(C)} 筆、新進場 {new} 筆、這輪 {sec:.1f} 秒")
    return C

if __name__ == '__main__':   # 回放:python ssm_live.py 2026-12-22 [到幾點]
    import sys
    day = sys.argv[1]; up = sys.argv[2] if len(sys.argv) > 2 else '13:31'
    t0 = time.time(); C = compute(day, up)
    for c in sorted(C, key=lambda c: c['t']):
        print(c['t'], c['typ'], c['code'], c['e'], '出', c['exit'], '加', c['add'])
    print(day, '候選', len(C), f'{time.time() - t0:.1f} 秒')
