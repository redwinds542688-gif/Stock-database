"""2026-12-01 判七2 大盤量比盤中來源:中繼 ix_live/<日>.json 的元大加權 DealVol(yv = 每分鐘最後一筆、yvs = 每分鐘合計)
vs 證交所盤後 kline_index/MKTVOL(vol = 每分鐘成交張數、cum_vol 累計)。只讀檔、印比對,不改任何東西。
用法:python3 yixvol_cmp.py <ix_live 資料夾> <MKTVOL 資料夾>"""
import json, csv, glob, os, sys
IX, MV = sys.argv[1], sys.argv[2]
for f in sorted(glob.glob(os.path.join(IX, '2026-1*.json')))[-6:]:
    d = os.path.basename(f)[:10]; j = json.load(open(f, encoding='utf-8'))
    print(f'== {d} ix_live 欄位:', sorted(j.keys()))
    yv = j.get('yv') or {}; ys = j.get('yvs') or {}
    mf = os.path.join(MV, f'{d}.csv')
    if not os.path.exists(mf): print('  沒有 MKTVOL'); continue
    M = {r['time'][:5]: r for r in csv.DictReader(open(mf, encoding='utf-8'))}
    if not (yv or ys): print('  ix_live 沒有 yv / yvs'); continue
    for k in sorted(set(yv) | set(ys))[:4] + sorted(set(yv) | set(ys))[30:34] + sorted(set(yv) | set(ys))[-3:]:
        m = M.get(k) or {}; m1 = M.get(f'{int(k[:2]) * 60 + int(k[3:]) + 1:04d}') or {}
        nk = f'{(int(k[:2]) * 60 + int(k[3:]) + 1) // 60:02d}:{(int(k[:2]) * 60 + int(k[3:]) + 1) % 60:02d}'
        print(f'  {k} 元大 yv(最後一筆)={yv.get(k)} yvs(合計)={ys.get(k)} | 證交所 {k} vol={m.get("vol")} cum={m.get("cum_vol")} amt={m.get("amt")} cum_amt={m.get("cum_amt")} | {nk} vol={(M.get(nk) or {}).get("vol")} cum={(M.get(nk) or {}).get("cum_vol")}')
    ks = [k for k in sorted(ys) if k in M and float(M[k]['vol'] or 0) > 0]
    if len(ks) > 20:
        import statistics as S
        a = [float(ys[k]) for k in ks]; b = [float(M[k]['vol']) for k in ks]
        ma, mb = S.mean(a), S.mean(b); cov = sum((x - ma) * (y - mb) for x, y in zip(a, b)); va = sum((x - ma) ** 2 for x in a) ** .5; vb = sum((y - mb) ** 2 for y in b) ** .5
        print(f'  yvs vs 證交所 vol:{len(ks)} 分鐘 相關 {cov / (va * vb):.3f} 比例中位 {S.median([x / y for x, y in zip(a, b)]):.4f}')
        ks2 = [k for k in ks if k in yv]
        a2 = [float(yv[k]) for k in ks2]; b2 = [float(M[k]['cum_vol']) for k in ks2]; b3 = [float(M[k]['cum_amt']) for k in ks2]
        print(f'  yv(最後一筆)÷證交所累計張數 中位 {S.median([x / y for x, y in zip(a2, b2) if y]):.4f}  ÷累計金額 中位 {S.median([x / y for x, y in zip(a2, b3) if y]):.4f}')
