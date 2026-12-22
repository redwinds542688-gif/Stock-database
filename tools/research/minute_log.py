# 每分鐘紀錄(2026-12-22 23:42 使用者「每一天 記錄大盤 台指期 寬度 監控個股 每一分鐘的變化 … 所有的數值 包含 kakb oaoboc vwap … 傾斜角度 … 上下關係 乖離」)
# 用法(電腦,Python 3.12):export ZK_HERE=$HOME/mnt/bridge; python3.12 minute_log.py <日期> [<日期> …] [--out 資料夾]
# 數值和時時監控版(ssm_live.build)同一套:Ka = 收盤 10 根均、Kb = 28 根均;OBV = Oa、Ob = OBV 10 根均、Oc = OBV 28 根均;斜率 = 和 5 根前比;
#   個股 % 單位(價格類)、OBV 類 ÷ 前 30 根均量;大盤 / 台指 = 對昨收 %、寬度 = 上漲家數 %。
# 輸出:<out>/<日期>_大盤.csv(每分鐘一列)、<out>/<日期>_個股.csv(監控區每檔每分鐘一列),utf-8-sig(Excel 可直接開)
import sys, os, csv, json, time
sys.path.insert(0, os.path.expanduser('~/mnt/bridge'))
import ssm_live as L

EXTRA = ['VWAP斜', 'VWAP斜15', '在VWAP上', 'Oa在Ob上', 'Oa在Oc上', 'Ka在上', 'Ob在上', '監控區量名次']
def run(day, out):
    t0 = time.time()
    got = L._load_inputs(day, '13:31', {})
    if not got: print(day, '缺加權 / 台指資料,跳過'); return
    TB, PB, ix, tx, BR, codes = got
    TB = {c: TB[c] for c in codes if c in TB}
    S, M = L.build(TB, PB, ix, tx, BR)
    names = {}
    try: names = L.Z._names(day) or {}
    except Exception: pass
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f'{day}_大盤.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(L.MC)
        for t in sorted(M): w.writerow([M[t].get(k) for k in L.MC])
    # 監控區量名次(累計成交量)
    CV = {}
    for cd, tb in TB.items():
        s_ = 0.0
        for r in tb: s_ += r[5]; CV.setdefault(r[0], {})[cd] = s_
    RK = {t: {c: i + 1 for i, (c, _) in enumerate(sorted(d.items(), key=lambda z: -z[1]))} for t, d in CV.items()}
    by = {}
    for (cd, t), row in S.items(): by.setdefault(cd, {})[t] = row
    cols = ['code', '名稱'] + L.SC[1:] + [k for k in EXTRA if k not in L.SC]
    n = 0
    with open(os.path.join(out, f'{day}_個股.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(cols)
        for cd in sorted(by):
            ts = sorted(by[cd])
            for i, t in enumerate(ts):
                r = dict(by[cd][t]); vw = r.get('VWAP')
                v5 = by[cd][ts[i - 5]].get('VWAP') if i >= 5 else None; v15 = by[cd][ts[i - 15]].get('VWAP') if i >= 15 else None
                r['VWAP斜'] = None if not (vw and v5) else round((vw / v5 - 1) * 100, 4)
                r['VWAP斜15'] = None if not (vw and v15) else round((vw / v15 - 1) * 100, 4)
                r['在VWAP上'] = None if r.get('離VWAP') is None else (1 if r['離VWAP'] > 0 else -1 if r['離VWAP'] < 0 else 0)
                r['Oa在Ob上'] = None if r.get('OBV減Ob') is None else (1 if r['OBV減Ob'] > 0 else -1 if r['OBV減Ob'] < 0 else 0)
                r['Oa在Oc上'] = None if r.get('OBV減Oc') is None else (1 if r['OBV減Oc'] > 0 else -1 if r['OBV減Oc'] < 0 else 0)
                r['監控區量名次'] = RK.get(t, {}).get(cd); r['名稱'] = names.get(cd, '')
                w.writerow([r.get(k) for k in cols]); n += 1
    print(day, f'大盤 {len(M)} 分、個股 {len(by)} 檔 {n} 列', f'{time.time() - t0:.0f}s', flush=True)

if __name__ == '__main__':
    a = sys.argv[1:]; out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '時時監控版', '每分鐘紀錄')
    if '--out' in a: i = a.index('--out'); out = a[i + 1]; del a[i:i + 2]
    for d in a: run(d, out)
