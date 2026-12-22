import sys, json, functools
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
for spec in json.loads(sys.argv[3]):
    ms = [functools.reduce(lambda a, b: a & b, z) for z in zip(*[mk(*c) for c in spec])]
    r = ev_exit(ms); print('##', ' + '.join(f'{k}{o}{t}' for k, o, t in spec), f'→ {r[1]}筆 總差{r[0]:+.2f} 誤{r[2]} 天{r[3]}/{r[4]}')
    for tr, m in zip(TR, ms):
        i = first(m)
        if i is None or i > tr['cut'] or (i == tr['cut'] and tr['stop']): continue
        print(f"   {tr['d'][5:]} {tr['nm']:6s} 第{i:2d}根 出{tr['X'][i]['帳面']:+.2f} 原{tr['raw']:+.2f} 差{tr['X'][i]['帳面']-tr['raw']:+.2f}")
