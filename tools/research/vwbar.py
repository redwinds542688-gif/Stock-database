# 每筆做多(原多 / 新多 / 速多)進場後每一根的 VWAP 斜率(比 5 根前 / 15 根前 %)→ 時時監控版/VWAP斜率逐根.json
import json, glob, featdb_load3 as FL
mn = lambda s: int(s[:2]) * 60 + int(s[3:5]); hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'
OUT = {}
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')):
    T = [t for t in json.load(open(f, encoding='utf-8')) if t['sd'] > 0]
    if not T: continue
    d = T[0]['d']; S, M = FL.load(d)
    for t in T:
        rows = []
        for tm in [t['t']] + [b['t'] for b in t['軌跡']]:
            x = S.get((t['code'], tm)); r = {}
            if x and x.get('VWAP'):
                for k in (5, 15):
                    y = S.get((t['code'], hm(mn(tm) - k)))
                    if y and y.get('VWAP'): r[f'VWAP斜{k}'] = round((x['VWAP'] / y['VWAP'] - 1) * 100, 4)
            rows.append([tm, r])
        OUT[f"{t['d']}|{t['code']}|{t['t']}|{t['typ']}"] = rows
json.dump(OUT, open('時時監控版/VWAP斜率逐根.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(len(OUT))
