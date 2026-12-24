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
MX += [f'{n}{k}' for n in ('加權', '台指', '寬度') for k in LN] + ['加權近30創新高', '加權近30創新低', '台指近30創新高', '台指近30創新低', '寬度擺幅30'] + [f'{n}連線斜率變化5' for n in ('加權', '台指', '寬度')]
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
days = sys.argv[1:] or sorted(d for d in os.listdir(B3) if os.path.exists(f'{B3}/{d}/stocks.csv.gz') and not os.path.exists(f'{B4}/{d}/stocks.csv.gz'))
for day in days:
    os.makedirs(f'{B4}/{day}', exist_ok=True)
    with gzip.open(f'{B3}/{day}/stocks.csv.gz', 'rt', encoding='utf-8') as fh:
        rd = csv.DictReader(fh); hdr = rd.fieldnames; rows = list(rd)
    G = {}
    for r in rows: G.setdefault(r['code'], []).append(r)
    with gzip.open(f'{B4}/{day}/stocks.csv.gz', 'wt', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh); w.writerow(hdr + SX)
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
                w.writerow([r0[k] for k in hdr] + [r4(x) for x in ext])
    with gzip.open(f'{B3}/{day}/market.csv.gz', 'rt', encoding='utf-8') as fh:
        rd = csv.DictReader(fh); mh = rd.fieldnames; M0 = sorted(rd, key=lambda r: r['t'])
    M = [{k: num(v) for k, v in r.items() if k != 't'} for r in M0]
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
            w.writerow([r0[k] for k in mh] + [r4(x) for x in ext])
    print(day, '個股', len(rows), '大盤', len(M0), flush=True)
