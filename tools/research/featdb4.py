# 究極檢討 資料庫 v4 = featdb3 全部欄位 + 補的欄位(12/23 使用者「把缺的補上去」);只讀 featdb3、寫 featdb4/<日>/,featdb3 不動
# 個股補:跳空、K振幅、K實體、實體比、今日振幅、帶量漲跌、VWAP斜、比加權斜5、比加權15變化5、Ka離Kb開口5、Ka斜變化5、Kb斜變化5、Ob斜變化5、均量30
# 大盤補:加權 / 台指 / 寬度 的 Ka離Kb開口5、Ka斜變化5;台指減加權斜5變化5
# 12/23 23:42 使用者「加一個 k棒的長度」:K長度倍 = 這根 K振幅 ÷ 前 20 根平均 K振幅(>1 = 比平常長;K振幅 本身就是長度 %)
# 12/24 使用者「加」(環境參數 + 時間 = 漲跌的過程):「現在的股價 對比10分鐘之前 … 30分鐘 … 1小時前 … 開盤 然後把這些連成一條線 看線的走向」
#   個股 / 加權 / 台指 / 寬度 各加:對開盤(個股用開盤價,大盤用 09:00 那根;60 / 30 / 10 前還沒到就用開盤)、對60前、對30前、對10前(個股 %;加權 / 台指 對昨收 % 的差;寬度 點)、連線斜率(開盤→60→30→10→現在 5 點回歸,每段)、
#   同向數(4 段 +1 / −1 加總,+4 全漲 / −4 全跌)、方向性(開盤到現在 淨變化 ÷ 每分變化絕對值加總,+1 單邊漲 / −1 單邊跌 / 0 來回);
#   大盤再加:加權 / 台指 近30創新高 / 近30創新低(近 30 根創今日新高 / 新低次數)、寬度擺幅30(近 30 根最高 − 最低);
#   個股再加(倒 V / 正 V):高後跌幅(今高到之後最低 %)、高後回收比((現價 − 高後低)÷(今高 − 高後低))、低後漲幅、低後回收比
# 12/24 19:38 使用者「加」:連線斜率變化5 = 現在的連線斜率 − 5 根前的連線斜率(加速 / 減速;個股、加權、台指、寬度)
# 12/24 19:48 使用者「都加」:① 大盤量(讀 bridge kline_mktvol\(證交所 MI_5MINS 完整版)、lastfight\mktvol\、bridge engine_data\kline_index\MKTVOL\ 取列數多的):大盤量近15倍(近 15 分量 ÷ 再前 15 分量)、
#   大盤量倍1(這分鐘量 ÷ 前 5 個交易日同一分鐘平均)、大盤累量比均(今天累計量 ÷ 前 5 日同時累計平均)、大盤委買賣比15(近 15 分 委買筆數 ÷ 委賣筆數;buy_q / sell_q 是委託餘量差、會負,不用)
#   ② 族群(產業別,lastfight\industry_map.json;監控區同產業其他股票,至少 2 檔):族群檔數、族群近15(其他股票近 15 分平均 %)、族群對開盤、族群方向性、
#   族群上漲比15(其他股票近 15 分上漲的比例)、比族群15(這檔近 15 分 − 族群近15)
# 12/25 08:53 使用者「不是拿來出場 是來警醒 做危險或轉折記號 的」(01:12「9:10 下殺量 2 倍、9:20 3 倍、9:50 跌勢變緩量剩 1 倍 此時就要小心」):
#   衰竭記號(0/1):近 40 分內曾經 10 分跌(漲)≥ X 且 10 分量倍 ≥ 2,現在 10 分量倍 ≤ 1.2 且 10 分跌(漲)幅不到那時一半
#   大盤:下殺衰竭 / 拉抬衰竭(加權 %,X 0.3;量 = 近 10 分大盤量 ÷ 前 5 日同時段);個股:下殺衰竭 / 拉抬衰竭(X 1.0%;量 = 近 10 根 ÷ 前 30 根平均(滾動))
#   ⚠ 只是警示記號,不單獨當出場(12/25 01:30 測過單獨出場兩版都變差),給究極檢討和其他條件組合用
# 用法:python3 featdb4.py [日 ...](不給日 = featdb3 有、featdb4 還沒有的全部做)
import gzip, csv, os, sys
B3, B4 = 'featdb3', 'featdb4'
def num(x):
    try: return float(x)
    except (TypeError, ValueError): return None
def r4(x): return '' if x is None else round(x, 4)
def d5(L, i, k, n=5):
    a = L[i].get(k); b = L[i - n].get(k) if i >= n else None
    return None if a is None or b is None else a - b
SX = ['跳空', 'K振幅', 'K實體', '實體比', '今日振幅', '帶量漲跌', 'VWAP斜', '比加權斜5', '比加權15變化5', 'Ka離Kb開口5', 'Ka斜變化5', 'Kb斜變化5', 'Ob斜變化5', '均量30', 'K長度倍']
MX = [f'{n}{k}' for n in ('加權', '台指', '寬度') for k in ('Ka離Kb開口5', 'Ka斜變化5')] + ['台指減加權斜5變化5']
LN = ['對開盤', '對60前', '對30前', '對10前', '連線斜率', '同向數', '方向性']
SX += LN + ['高後跌幅', '高後回收比', '低後漲幅', '低後回收比', '連線斜率變化5']
GX = ['族群檔數', '族群近15', '族群對開盤', '族群方向性', '族群上漲比15', '比族群15']
SX += GX + ['下殺衰竭', '拉抬衰竭']
MX += [f'{n}{k}' for n in ('加權', '台指', '寬度') for k in LN] + ['加權近30創新高', '加權近30創新低', '台指近30創新高', '台指近30創新低', '寬度擺幅30'] + [f'{n}連線斜率變化5' for n in ('加權', '台指', '寬度')] + ['大盤量近15倍', '大盤量倍1', '大盤累量比均', '大盤委買賣比15', '大盤下殺衰竭', '大盤拉抬衰竭']
def _mm(t): return int(t[:2]) * 60 + int(t[3:5])
def lines(T, V, i, pct, op=None):
    """第 i 根:對開盤 / 60 / 30 / 10 分前、5 點連線斜率、同向數、方向性(pct=True 用 % 變化,False 用差)"""
    if V[i] is None: return [None] * 7
    vs = [(T[j], V[j]) for j in range(i + 1) if V[j] is not None]
    if op: vs = [(T[0], op)] + vs
    if len(vs) < 2: return [None] * 7
    o = vs[0][1]; now = V[i]; m = _mm(T[i])
    def ago(n):
        c = [v for t, v in vs if _mm(t) <= m - n]; return c[-1] if c else o
    pts = [o, ago(60), ago(30), ago(10), now]
    ch = (lambda a, b: (b / a - 1) * 100 if a else None) if pct else (lambda a, b: b - a)
    d = [ch(p, now) for p in pts[:4]]
    ys = [ch(o, p) for p in pts]
    if None in ys or None in d: return [None] * 7
    my = sum(ys) / 5; sl = sum((x - 2) * (y - my) for x, y in zip(range(5), ys)) / 10
    same = sum(1 if x > 0 else -1 if x < 0 else 0 for x in d)
    path = sum(abs(vs[k][1] - vs[k - 1][1]) for k in range(1, len(vs))); net = now - o
    return d + [sl, same, (net / path if path else 0.0)]
import json as _json
_HERE = os.path.dirname(os.path.abspath(__file__))
try: IND = _json.load(open(os.path.join(_HERE, 'industry_map.json'), encoding='utf-8'))
except Exception: IND = {}
_ZK = os.environ.get('ZK_HERE', os.path.expanduser('~/mnt/bridge'))
_MV = [os.path.join(_ZK, 'kline_mktvol'), os.path.join(_HERE, 'mktvol'), os.path.join(_ZK, 'engine_data', 'kline_index', 'MKTVOL')]   # bridge kline_mktvol = 證交所 MI_5MINS 完整版(每天自動),取列數多的
def mv_load(day):
    best = {}
    for dd in _MV:
        f = os.path.join(dd, f'{day}.csv')
        if not os.path.exists(f): continue
        R = {}
        for r in csv.DictReader(open(f, encoding='utf-8')):
            R[r['time'][:5]] = {k: num(v) for k, v in r.items() if k != 'time'}
        if len(R) > len(best): best = R
    return best
def mv_days(day):
    ds = set()
    for dd in _MV:
        if os.path.isdir(dd): ds |= {f[:10] for f in os.listdir(dd) if f.endswith('.csv') and f[:10] < day}
    return sorted(ds)[-5:]
def exh_marks(ser, X, P=2.0, Q=1.2, LOOK=40):
    """ser = [(時間, 10 分漲跌, 10 分量倍)] → {時間: (下殺衰竭, 拉抬衰竭)}"""
    out = {}
    for i, (t, ch, vr) in enumerate(ser):
        res = []
        for sd in (-1, 1):
            if ch is None or vr is None: res.append(0); continue
            pk = None
            for t2, c2, v2 in ser[max(0, i - LOOK):i]:
                if c2 is None or v2 is None or _mm(t) - _mm(t2) > LOOK: continue
                if c2 * sd >= X and v2 >= P and (pk is None or c2 * sd > pk): pk = c2 * sd
            res.append(1 if pk and vr <= Q and ch * sd < pk * 0.5 else 0)
        out[t] = tuple(res)
    return out
days = sys.argv[1:] or sorted(d for d in os.listdir(B3) if os.path.exists(f'{B3}/{d}/stocks.csv.gz') and not os.path.exists(f'{B4}/{d}/stocks.csv.gz'))
for day in days:
    os.makedirs(f'{B4}/{day}', exist_ok=True)
    with gzip.open(f'{B3}/{day}/stocks.csv.gz', 'rt', encoding='utf-8') as fh:
        rd = csv.DictReader(fh); hdr = rd.fieldnames; rows = list(rd)
    G = {}
    for r in rows: G.setdefault(r['code'], []).append(r)
    with gzip.open(f'{B4}/{day}/stocks.csv.gz', 'wt', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh); w.writerow(hdr + SX); OUT = []
        for code, L0 in G.items():
            L0.sort(key=lambda r: r['t']); L = [{k: num(v) for k, v in r.items() if k not in ('code', 't')} for r in L0]
            for i, (r0, r) in enumerate(zip(L0, L)):
                o, h, l, c, v = r.get('o'), r.get('h'), r.get('l'), r.get('c'), r.get('v')
                y, op = r.get('昨收'), r.get('開盤'); th, tl = r.get('今高'), r.get('今低')
                pc = L[i - 1].get('c') if i else y
                gap = (op / y - 1) * 100 if op and y else None
                amp = (h - l) / pc * 100 if h is not None and l is not None and pc else None
                body = (c / o - 1) * 100 if c and o else None
                br = abs(c - o) / (h - l) if None not in (c, o, h, l) and h > l else (0.0 if h == l and h is not None else None)
                damp = (th - tl) / y * 100 if th and tl and y else None
                vr = r.get('量倍1'); vol = None if vr is None or c is None or pc is None else (vr if c > pc else -vr if c < pc else 0.0)
                a30 = v / vr if v is not None and vr else None
                vw5 = L[i - 5].get('VWAP') if i >= 5 else None
                vws = (r['VWAP'] / vw5 - 1) * 100 if r.get('VWAP') and vw5 else None
                ka5 = L[i - 5].get('Ka斜') if i >= 5 else None
                r['_amp'] = amp; pa = [L[j].get('_amp') for j in range(max(0, i - 20), i)]; pa = [x for x in pa if x is not None]
                klr = amp / (sum(pa) / len(pa)) if amp is not None and len(pa) >= 5 and sum(pa) > 0 else None
                ext = [gap, amp, body, br, damp, vol, vws, d5(L, i, '比加權今'), d5(L, i, '比加權15'), d5(L, i, 'Ka離Kb'), d5(L, i, 'Ka斜'), d5(L, i, 'Kb斜'), d5(L, i, 'Ob斜'), a30, klr]
                hs = [L[j].get('h') for j in range(i + 1)]; ls_ = [L[j].get('l') for j in range(i + 1)]
                if c and None not in hs and None not in ls_:
                    ih = max(range(i + 1), key=lambda j: hs[j]); lo_a = min(ls_[ih:]); il = min(range(i + 1), key=lambda j: ls_[j]); hi_a = max(hs[il:])
                    vx = [(hs[ih] / lo_a - 1) * 100 if lo_a else None, (c - lo_a) / (hs[ih] - lo_a) if hs[ih] > lo_a else None,
                          (hi_a / ls_[il] - 1) * 100 if ls_[il] else None, (hi_a - c) / (hi_a - ls_[il]) if hi_a > ls_[il] else None]
                else: vx = [None] * 4
                ln = lines([x['t'] for x in L0], [x.get('c') for x in L], i, True, op); r['_sl'] = ln[4]
                s5 = L[i - 5].get('_sl') if i >= 5 else None
                ext += ln + vx + [None if ln[4] is None or s5 is None else ln[4] - s5]
                c15 = L[i - 15].get('c') if i >= 15 else None
                r['_c15'] = (c / c15 - 1) * 100 if c and c15 else None; r['_op'] = ln[0]; r['_dir'] = ln[6]
                r['_ser'] = None
                if i >= 20:
                    cs = [x.get('c') for x in L[:i + 1]]; vs = [x.get('v') or 0 for x in L[:i + 1]]
                    _pr = vs[max(0, i - 39):i - 9]; base = sum(_pr) / len(_pr) * 10  # 12/25 改:前 30 根滾動平均(今天累計平均會被開盤大量墊高,幾乎不會到 2 倍)
                    r['_ser'] = (r0['t'], (cs[i] / cs[i - 10] - 1) * 100 if cs[i] and cs[i - 10] else None, sum(vs[i - 9:i + 1]) / base if base else None)
                OUT.append((code, r0['t'], r0, ext, r))
        SM = {}
        byc = {}
        for code, t, r0, ext, r in OUT: byc.setdefault(code, []).append(r.get('_ser') or (t, None, None))
        for code, ser in byc.items():
            for t, mk in exh_marks(ser, 1.0).items(): SM[(code, t)] = mk
        GT = {}
        for code, t, r0, ext, r in OUT:
            g = IND.get(code)
            if g: GT.setdefault((g, t), []).append((code, r))
        for code, t, r0, ext, r in OUT:
            g = IND.get(code); oth = [x for cc, x in GT.get((g, t), []) if cc != code] if g else []
            def av(k):
                v = [x[k] for x in oth if x.get(k) is not None]; return sum(v) / len(v) if len(v) >= 2 else None
            g15 = av('_c15'); ups = [x['_c15'] for x in oth if x.get('_c15') is not None]
            gx = [len(oth) + 1 if g else None, g15, av('_op'), av('_dir'), (sum(1 for v in ups if v > 0) / len(ups)) if len(ups) >= 2 else None,
                  (r['_c15'] - g15) if g15 is not None and r.get('_c15') is not None else None]
            mk = SM.get((code, t), (0, 0))
            w.writerow([r0[k] for k in hdr] + [r4(x) for x in ext + gx + list(mk)])
    with gzip.open(f'{B3}/{day}/market.csv.gz', 'rt', encoding='utf-8') as fh:
        rd = csv.DictReader(fh); mh = rd.fieldnames; M0 = sorted(rd, key=lambda r: r['t'])
    M = [{k: num(v) for k, v in r.items() if k != 't'} for r in M0]
    MV = mv_load(day); PV = [mv_load(d0) for d0 in mv_days(day)]; PV = [x for x in PV if len(x) > 200]
    MVT = sorted(MV)
    _ms = []
    _T = [x['t'] for x in M0]
    for _i, _t in enumerate(_T):
        if _i < 10: _ms.append((_t, None, None)); continue
        _t10 = _T[_i - 10]; _a, _b = M[_i - 10].get('加權'), M[_i].get('加權')
        _ks = [k for k in MVT if _t10 < k <= _t]; _v = sum(MV[k].get('vol') or 0 for k in _ks)
        _pv = [sum((x.get(k) or {}).get('vol') or 0 for k in _ks) for x in PV]; _pv = [z for z in _pv if z > 0]
        _ms.append((_t, None if None in (_a, _b) else _b - _a, _v / (sum(_pv) / len(_pv)) if _pv and _v else None))
    MKS = exh_marks(_ms, 0.3)
    with gzip.open(f'{B4}/{day}/market.csv.gz', 'wt', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh); w.writerow(mh + MX)
        for i, r0 in enumerate(M0):
            ext = []
            for n in ('加權', '台指', '寬度'): ext += [d5(M, i, f'{n}Ka離Kb'), d5(M, i, f'{n}Ka斜')]
            ext.append(d5(M, i, '台指減加權斜5'))
            TT = [x['t'] for x in M0]; acc = []
            for n in ('加權', '台指', '寬度'):
                ln = lines(TT, [x.get(n) for x in M], i, False); ext += ln; M[i]['_sl' + n] = ln[4]
                s5 = M[i - 5].get('_sl' + n) if i >= 5 else None
                acc.append(None if ln[4] is None or s5 is None else ln[4] - s5)
            for n in ('加權', '台指'):
                v = [x.get(n) for x in M[:i + 1]]; nh = nl = 0; hi = lo = None
                for j, x in enumerate(v):
                    if x is None: continue
                    if hi is None or x > hi: hi = x; nh += j >= i - 29 and j > 0
                    if lo is None or x < lo: lo = x; nl += j >= i - 29 and j > 0
                ext += [nh, nl]
            wv = [x.get('寬度') for x in M[max(0, i - 29):i + 1] if x.get('寬度') is not None]
            ext.append(max(wv) - min(wv) if wv else None)
            ext += acc
            t = r0['t']; mi = [k for k in MVT if k <= t]
            def vs(ks): return sum((MV[k].get('vol') or 0) for k in ks)
            a, b = vs(mi[-15:]), vs(mi[-30:-15]) if len(mi) >= 30 else None
            v1 = MV[mi[-1]].get('vol') if mi and mi[-1] == t else None
            p1 = [x[t]['vol'] for x in PV if t in x and x[t].get('vol')]
            cu = MV[mi[-1]].get('cum_vol') if mi else None
            pc = [x[max(k for k in x if k <= t)].get('cum_vol') for x in PV if any(k <= t for k in x)]; pc = [z for z in pc if z]
            bq = sum((MV[k].get('buy_n') or 0) for k in mi[-15:]); sq = sum((MV[k].get('sell_n') or 0) for k in mi[-15:])
            ext += [a / b if b else None, v1 / (sum(p1) / len(p1)) if v1 and p1 else None, cu / (sum(pc) / len(pc)) if cu and pc else None, bq / sq if sq else None]
            ext += list(MKS.get(t, (0, 0)))
            w.writerow([r0[k] for k in mh] + [r4(x) for x in ext])
    print(day, '個股', len(rows), '大盤', len(M0), flush=True)
