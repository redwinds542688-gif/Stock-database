# 讀時時監控版資料庫:S, M = load('2026-12-21');S[(代碼, 'HH:MM')] → dict(欄位 → 數值),M['HH:MM'] → dict;bars(S, 代碼) → 依時間排好的 list
import gzip, csv, os
_D = os.path.dirname(os.path.abspath(__file__)); BASE = os.path.join(_D, 'featdb3') if os.path.isdir(os.path.join(_D, 'featdb3')) else os.path.join(_D, 'featdb')
def _num(x):
    if x in ('', None): return None
    try: return float(x)
    except ValueError: return x
def load(day):
    S = {}; M = {}
    with gzip.open(os.path.join(BASE, day, 'stocks.csv.gz'), 'rt', encoding='utf-8') as fh:
        for r in csv.DictReader(fh): S[(r['code'], r['t'])] = {k: (v if k in ('code', 't') else _num(v)) for k, v in r.items()}
    with gzip.open(os.path.join(BASE, day, 'market.csv.gz'), 'rt', encoding='utf-8') as fh:
        for r in csv.DictReader(fh): M[r['t']] = {k: (v if k == 't' else _num(v)) for k, v in r.items()}
    return S, M
def bars(S, code): return [S[k] for k in sorted(k for k in S if k[0] == code)]
def days(): return sorted(d for d in os.listdir(BASE) if os.path.exists(os.path.join(BASE, d, 'stocks.csv.gz')))
