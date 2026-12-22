# 使用者 14:07「強者恆強 弱者恆弱 如有反差 必有前兆」→ 進場後每一根:這檔在全名單的排名(對方向有利為大)
# 排名欄:對昨收、比加權15、離VWAP、Ka斜、OBV減Ob、前10;另存 帳面 / 最有利 / 最不利 / c
import json, glob, bisect, collections
import featdb_load3 as FL
K = ['對昨收', '比加權15', '離VWAP', 'Ka斜', 'OBV減Ob', '前10']
OUT = {}
for f in sorted(glob.glob('時時監控版/全軌跡_2026-*.json')):
    T = json.load(open(f, encoding='utf-8'))
    if not T: continue
    day = T[0]['d']; S, M = FL.load(day)
    bt = collections.defaultdict(dict)
    for (c, tm), x in S.items():
        for k in K:
            if isinstance(x.get(k), float): bt[(tm, k)][c] = x[k]
    srt = {key: sorted(d.values()) for key, d in bt.items()}
    for t in T:
        sd = t['sd']; rows = []
        for b in t['軌跡']:
            tm = b['t']; rk = {}
            for k in K:
                vs = srt.get((tm, k)); v = bt.get((tm, k), {}).get(t['code'])
                if vs and v is not None and len(vs) >= 20:
                    p = bisect.bisect_left(vs, v) / len(vs); rk[k] = round(p if sd > 0 else 1 - p, 3)
            rows.append([tm, rk])
        OUT[f"{t['d']}|{t['code']}|{t['t']}|{t['typ']}"] = rows
json.dump(OUT, open('時時監控版/全逐根排名.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(len(OUT))
