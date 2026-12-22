# 曾賺到 ≥X% 後回到成本 → 成本出(保本);跟原始比
import sys
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
for X in (1.5, 2.0, 2.5, 3.0):
    tot = 0; n = 0; bad = 0; ex = []
    for tr in TR:
        for i in range(tr['cut'] + 1):
            x = tr['X'][i]
            if x['最有利至今'] >= X and x['帳面'] <= 0:
                d = 0 - tr['raw']; tot += d; n += 1; ex.append(f"{tr['d'][5:]}{tr['nm']}({d:+.2f})")
                if d < -0.3: bad += 1
                break
    print(f'{sys.argv[1]} 曾賺≥{X}% 回成本出 → {n}筆 總差{tot:+.2f}% 誤{bad}', ' '.join(ex[:8]))
