# 改進版 不限額每筆(sel_free_<日>.json)+ 進場那刻數值(featdb3)→ 同一種進場方式 贏 / 輸 對比
import json, glob, sys, collections
import featdb_load3 as FL
import v1zk_sel1222 as Z
def lab(o):
    if o.get('fast'): return '速多' if o['sd'] > 0 else '速空'
    if o['sd'] > 0:
        if o.get('nw'): return '新多 突破開盤路' if o.get('ob') else '新多 寬度路'
        return '原多'
    if o.get('nw'): return '新空 等破低' if o.get('dly') else '新空 馬上空'
    return '原空'
mn = lambda s: int(s[:2]) * 60 + int(s[3:5]); hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'
K = ['對昨收', '比加權今', '比加權15', '離VWAP', 'Ka離Kb', 'Ka斜', 'OBV減Oc', 'OBV減Ob', '前30', '前10', '量倍5', '離今高', '離今低']
out = []
for f in sorted(glob.glob('sel_free_2026-*.json')):
    r = json.load(open(f, encoding='utf-8')); d = r['d']; S, M = FL.load(d); nm = Z._names(d)
    for o in r['sel']:
        if o.get('xp') is None: continue
        x = S.get((o['code'], o['t'])) or {}; m = M.get(o['t']) or {}
        x30 = S.get((o['code'], hm(mn(o['t']) - 30)))
        row = dict(d=d, t=o['t'], code=o['code'], nm=nm.get(o['code'], o['code']), lab=('加碼 ' if o.get('add') else '') + lab(o), sd=o['sd'], e=o['e'], xp=o['xp'], why=o.get('why'),
                   pnl=round((o['xp'] / o['e'] - 1) * 100 * o['sd'], 2))
        for k in K: row[k] = x.get(k)
        row['今30根'] = round((x['c'] / x30['c'] - 1) * 100, 2) if x30 and x.get('c') else None
        for k in ('加權', '台指', '寬度', '台指減加權', '加權近15', '寬度近15'): row['盤' + k] = m.get(k)
        out.append(row)
json.dump(out, open('selfeat.json', 'w', encoding='utf-8'), ensure_ascii=False)
c = collections.Counter((r['lab'], r['pnl'] > 0) for r in out)
for k in sorted({r['lab'] for r in out}): print(k, '贏', c[(k, True)], '輸', c[(k, False)])
