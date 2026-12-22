import json, glob, os
exec(open('/tmp/fx_sim.py').read().split("src0 =")[0])
for tag, V in [('原多①', {'o1': 'off'}), ('新多④', {'n4': 'off'}), ('新多⑥', {'n6': 'off'})]:
    W = L_ = 0; wn = ln = 0; lst = []
    for day in days:
        for c in json.load(open(SRC + f'ssm_full_{day}.json', encoding='utf-8')):
            if blocked(c, {}) and not blocked(c, V) and c['last']:
                ex = c['exit'] or [c['last'][0], c['last'][1], '13:24']; n = (ex[1] - c['e']) * 1000 * c['sd'] - cost(c['e'], ex[1], c['sd'])
                if n > 0: W += n; wn += 1
                else: L_ += n; ln += 1
                lst.append(f"{day[5:]} {c['nm']} {n:+,.0f}")
    print(tag, f'擋 {wn+ln} 筆:贏 {wn}(+{W:,.0f}) 輸 {ln}({L_:,.0f})'); print('   ', '、'.join(lst))
