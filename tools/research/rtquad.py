# 進場那刻 四個基本狀態(個股 / 加權 / 台指期 / 寬度)分組 → 各組方向對的比例(先到 ±B%)
import json, sys
B = sys.argv[1]; P = json.load(open(f'rtent_{B}.json', encoding='utf-8'))
def rate(V):
    g = sum(p['lab'] == 1 for p in V); b = sum(p['lab'] == -1 for p in V)
    return f"{g}/{g + b} = {g / max(1, g + b):.0%}" if g + b else '-'
for typ in ('原多', '原空', '新多', '新空', '速多', '速空'):
    V = [p for p in P if p['typ'] == typ]
    print(f'== {typ}(全部 {rate(V)})  方向都換成「對這筆有利為正」')
    # 個股今天 vs 大盤今天(都用有利方向):同向有利 / 同向不利 / 個股有利大盤不利 / 個股不利大盤有利
    Q = {'個股順 大盤順': [], '個股逆 大盤逆': [], '個股順 大盤逆': [], '個股逆 大盤順': []}
    for p in V:
        s, m = p['F']['對昨收'] > 0, p['F']['加權'] > 0
        Q[('個股順' if s else '個股逆') + ' ' + ('大盤順' if m else '大盤逆')].append(p)
    for k, v in Q.items(): print(f'   {k}: {rate(v)}')
    for lo, hi in ((-99, -3), (-3, -1.5), (-1.5, 0), (0, 1.5), (1.5, 3), (3, 99)):
        v = [p for p in V if lo <= p['F']['個股比加權今'] < hi]; print(f'   個股比加權今 {lo}~{hi}: {rate(v)}')
    for nm, f in (('台指減加權>0', lambda p: p['F']['台指減加權'] > 0), ('台指減加權<0', lambda p: p['F']['台指減加權'] <= 0),
                  ('寬度(有利)>60', lambda p: p['F']['寬度'] > 60), ('寬度(有利)40~60', lambda p: 40 <= p['F']['寬度'] <= 60), ('寬度(有利)<40', lambda p: p['F']['寬度'] < 40),
                  ('離VWAP>0(在有利側)', lambda p: p['F']['離VWAP'] > 0), ('離VWAP<0', lambda p: p['F']['離VWAP'] <= 0)):
        print(f'   {nm}: {rate([p for p in V if f(p)])}')
