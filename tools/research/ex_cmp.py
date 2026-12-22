import sys
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
W = [('2026-12-02','南亞科'),('2026-12-03','定穎投控'),('2026-12-21','國巨'),('2026-12-21','力積電'),('2026-12-15','台塑化')]
S = [tr for d,n in W for tr in TR if tr['d']==d and tr['nm'].startswith(n)]
K = ['帳面','最有利至今','離VWAP','Ka斜','Ka離Kb','Oa斜','Ob斜','OBV減Ob','OBV減Oc','比加權15','排名對昨收','排名比進場Ka斜','排名比進場離VWAP','盤寬度','盤寬度近15','盤加權','盤台指減加權','跟動30']
for k in K:
    print(f'{k:10s}', ' | '.join(f"{tr['nm'][:3]}:" + ' '.join(f"{tr['X'][i].get(k,float('nan')):+.2f}" for i in range(3,15,2)) for tr in S))
