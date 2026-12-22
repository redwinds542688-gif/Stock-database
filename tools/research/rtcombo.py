import json, sys
from collections import defaultdict
B = sys.argv[1]; P = json.load(open(f'rtent_{B}.json', encoding='utf-8'))
def st(V):
    g = sum(p['lab'] == 1 for p in V); b = sum(p['lab'] == -1 for p in V); return g, b, (g / max(1, g + b))
CL = {'多': [('台指強過加權', lambda F: F['台指減加權'] > 0), ('在VWAP上', lambda F: F['離VWAP'] > 0), ('寬度>60', lambda F: F['寬度'] > 60), ('不是個股逆大盤順', lambda F: not (F['對昨收'] <= 0 and F['加權'] > 0))],
      '空': [('在VWAP下', lambda F: F['離VWAP'] > 0), ('跌家≥40%', lambda F: F['寬度'] >= 40), ('台指弱過加權', lambda F: F['台指減加權'] > 0), ('不是個股大盤都漲', lambda F: not (F['對昨收'] <= 0 and F['加權'] <= 0))]}
for typs, side in ((('原多', '新多'), '多'), (('原空', '新空'), '空'), (('速多',), '多'), (('速空',), '空')):
    V = [p for p in P if p['typ'] in typs]; g0, b0, r0 = st(V)
    print(f'== {"+".join(typs)} 原始 {g0}/{g0 + b0} = {r0:.0%}')
    acc = V
    for nm, f in CL[side]:
        acc = [p for p in acc if f(p['F'])]; g, b, r = st(acc)
        print(f'   + {nm}: 剩 {g + b} 筆 對 {r:.0%}(擋掉 對 {g0 - g} / 錯 {b0 - b})')
    D = defaultdict(lambda: [0, 0, 0, 0])
    for p in V:
        if p['lab'] == 0: continue
        k = D[p['d']]; k[0] += p['lab'] == 1; k[1] += 1
        if p in acc: k[2] += p['lab'] == 1; k[3] += 1
    better = sum(1 for d, k in D.items() if k[3] and k[2] / k[3] > k[0] / k[1]); worse = sum(1 for d, k in D.items() if k[3] and k[2] / k[3] < k[0] / k[1])
    print(f'   逐日:變好 {better} 天、變差 {worse} 天、全擋 {sum(1 for k in D.values() if not k[3])} 天')
