# 究極檢討 資料庫 v4 = featdb3 全部欄位 + 補的欄位(12/23 使用者「把缺的補上去」);只讀 featdb3、寫 featdb4/<日>/,featdb3 不動
# 個股補:跳空、K振幅、K實體、實體比、今日振幅、帶量漲跌、VWAP斜、比加權斜5、比加權15變化5、Ka離Kb開口5、Ka斜變化5、Kb斜變化5、Ob斜變化5、均量30
# 大盤補:加權 / 台指 / 寬度 的 Ka離Kb開口5、Ka斜變化5;台指減加權斜5變化5
# 12/23 23:42 使用者「加一個 k棒的長度」:K長度倍 = 這根 K振幅 ÷ 前 20 根平均 K振幅(>1 = 比平常長;K振幅 本身就是長度 %)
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
            w.writerow([r0[k] for k in mh] + [r4(x) for x in ext])
    print(day, '個股', len(rows), '大盤', len(M0), flush=True)
