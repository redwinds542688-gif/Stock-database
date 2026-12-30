# 補跌股『比族群 ≤−1 + 再跌 0.5% 才買』每筆買進那根的大盤 / 台指期參數
import sys, os, json
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(H))
import featdb_load4 as F
X = []
for i in range(4): X += json.load(open(f'{H}/lagt_{i}.json'))
K = '再跌0.5%才買'; R = [x for x in X if x['比族群'] <= -1 and K in x]
MC = {}; out = []
KEYS = ['加權', '加權近5', '加權近15', '加權近30', '加權離今高', '加權離今低', '台指', '台指近5', '台指近15', '台指近30', '台指減加權', '台指減加權斜5', '台指減加權斜15',
        '寬度', '寬度近5', '寬度近15', '加權Ka斜', '加權Kb斜', '加權離Ka', '加權離Kb', '加權Ka在上', '台指Ka斜', '台指離Ka', '台指Ka在上', '寬度Ka斜', '寬度Ka在上',
        '加權同向數', '台指同向數', '寬度同向數', '加權連線斜率', '台指連線斜率', '加權方向性', '台指方向性', '大盤量倍1']
for x in R:
    d = x['d']
    if d not in MC: MC[d] = F.load(d)[1]
    m = MC[d].get(x[K][0]) or {}
    out.append(dict(d=d, code=x['code'], t=x[K][0], ret=x[K][1], m={k: m.get(k) for k in KEYS}))
json.dump(out, open(f'{H}/lagm.json', 'w'), ensure_ascii=False); print(len(out))
