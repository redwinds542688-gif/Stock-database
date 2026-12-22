# 規則開 / 關 比較:python3 tog.py 日 '常數=值;常數=值'(關掉時設的值)→ 主導 / 不限額 total 差 + 少了 / 多了的單(含加碼份)
import sys, json
import v1zk_now as Z
d = sys.argv[1]; offs = [x.split('=', 1) for x in sys.argv[2].split(';')]; out = {}
for mode in ('dom', 'free'):
    if mode == 'free': Z.IMP_BT_AMT = 0; Z.IMP_BT_SLOTS = 999; Z.IMP_FAST_CAP = 999
    r1 = Z.imp_bt_day(d, {}); sv = {k: getattr(Z, k) for k, _ in offs}
    for k, v in offs: setattr(Z, k, eval(v))
    r0 = Z.imp_bt_day(d, {})
    for k, v in sv.items(): setattr(Z, k, v)
    key = lambda o: (o['code'], o['t'], o['sd'], bool(o.get('add')))
    f = lambda o: (o['code'], o['t'], 'add' if o.get('add') else '', round((o['xp'] / o['e'] - 1) * 100 * o['sd'], 2) if o.get('xp') else None, o.get('xt'), o.get('why'))
    s1 = {key(o): o for o in r1['sel']}; s0 = {key(o): o for o in r0['sel']}
    chg = [(f(s0[k]), f(s1[k])) for k in s1 if k in s0 and (s0[k].get('xt'), s0[k].get('xp')) != (s1[k].get('xt'), s1[k].get('xp'))]
    out[mode] = dict(有=r1['total'], 沒有=r0['total'], 差=r1['total'] - r0['total'], 少了=[f(o) for k, o in s0.items() if k not in s1], 多了=[f(o) for k, o in s1.items() if k not in s0], 出場變了=chg)
print(d, json.dumps(out, ensure_ascii=False))
