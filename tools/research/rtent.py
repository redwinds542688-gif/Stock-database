# 時時監控版 進場檢討:每個原始訊號用「先到 +B% 還是先到 −B%」(不看時間)判 方向對 / 錯,再看進場那刻的參數怎麼分開
import json, glob, sys, itertools
B = float(sys.argv[1]) if len(sys.argv) > 1 else 1.5
P = []
for f in sorted(glob.glob('rt_2026-1*.json')):
    r = json.load(open(f, encoding='utf-8')); C = r['cols']; ih, il, ic = C.index('h'), C.index('l'), C.index('c')
    for s in r['sigs']:
        e, sd = s['e'], s['sd']; lab = 0; mae = 0.0; mfe = 0.0
        for row in s['rows'][1:]:
            up = (row[ih] / e - 1) * 100 * sd if sd > 0 else (1 - row[il] / e) * 100
            dn = (row[il] / e - 1) * 100 * sd if sd > 0 else -(row[ih] / e - 1) * 100
            mfe = max(mfe, up); mae = min(mae, dn)
            if dn <= -B: lab = -1; break
            if up >= B: lab = 1; break
        x0 = s['rows'][0]; F = dict(s['E']); F.update({'進場Ka斜': x0[C.index('Ka斜')], '進場離Kb': x0[C.index('離Kb')], '進場Ka離Kb': x0[C.index('Ka離Kb')], '進場OBV減Oc': x0[C.index('OBV減Oc')], '進場OBV減Ob': x0[C.index('OBV減Ob')], '進場量倍': x0[C.index('量倍')], '契合度': x0[C.index('契合度')]})
        # 方向統一成「對這筆有利為正」:做空時把 個股/大盤 方向類參數反號
        for k in ('對昨收', '加權', '台指', '台指減加權', '個股比加權今', '離VWAP', '前10', '前30', '開盤跳空', '加權近15', '寬度近15'):
            F[k] = F[k] * sd
        F['寬度'] = F['寬度'] if sd > 0 else 100 - F['寬度']
        F['離今高'], F['離今低'] = (F['離今高'], F['離今低']) if sd > 0 else (F['離今低'], F['離今高'])
        P.append(dict(d=r['d'][5:], c=s['code'], nm=s['nm'], t=s['t'], typ=s['typ'], lab=lab, mae=mae, F=F))
print(f'先到 ±{B}%:', len(P), '筆')
for typ in ('原多', '原空', '新多', '新空', '速多', '速空'):
    V = [p for p in P if p['typ'] == typ]; g = [p for p in V if p['lab'] == 1]; b = [p for p in V if p['lab'] == -1]
    print(f'  {typ} {len(V)} 筆:對 {len(g)} 錯 {len(b)} 平 {len(V) - len(g) - len(b)}  對的比例 {len(g) / max(1, len(g) + len(b)):.0%}')
json.dump(P, open(f'rtent_{B}.json', 'w', encoding='utf-8'), ensure_ascii=False)
