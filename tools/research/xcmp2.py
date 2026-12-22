# 交叉比對(不含時間 / 根數):進場那刻 + 持倉中每個參數的最低 / 最高(到原始出場前)
# 贏比贏 = 贏單共同點(分布集中);輸比輸 = 輸單共同點(全在贏單中位數同一側、彼此接近);贏比輸 = 贏單裡一樣極端的筆數
import sys, json
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
BASE = ['帳面', '盤加權', '盤加權近5', '盤加權近15', '盤台指', '盤台指近5', '盤台指近15', '盤台指減加權', '盤寬度', '盤寬度近5', '盤寬度近15', '量倍5', '量倍1', '離Kb', 'Ka斜', 'OBV減Oc', '比加權15', '比加權今', '離今高', '離今低']
W = [t for t in TR if t['raw'] >= 0]; L = [t for t in TR if t['raw'] < 0]
def feats(t):
    X = t['X'][:t['cut'] + 1]; x0 = X[0]; F = {}
    for k in BASE:
        vs = [x[k] for x in X if isinstance(x.get(k), (int, float))]
        if not vs or not isinstance(x0.get(k), (int, float)): continue
        F['進場' + k] = x0[k]; F['持倉最低' + k] = min(vs); F['持倉最高' + k] = max(vs)
        F['持倉最低變' + k] = min(vs) - x0[k]; F['持倉最高變' + k] = max(vs) - x0[k]
    F.pop('進場帳面', None); return F
FW = [feats(t) for t in W]; FL = [feats(t) for t in L]
def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]
print(f'== {TYP} 贏(含平) {len(W)} 輸 {len(L)}:', ' '.join(f"{t['d'][5:]}{t['nm']}{t['raw']:+.2f}" for t in L))
if not L: sys.exit()
rows = []
for k in FW[0]:
    if k.startswith('持倉') and '帳面' in k: continue   # 帳面是結果,不是原因
    wv = [f[k] for f in FW if k in f]; lv = [f[k] for f in FL if k in f]
    if len(lv) < len(L) or len(wv) < 10: continue
    w25, w50, w75 = q(wv, .25), q(wv, .5), q(wv, .75); iqr = (w75 - w25) or 1e-9
    side = '低' if all(v < w50 for v in lv) else '高' if all(v > w50 for v in lv) else ''
    if not side: continue
    nw = sum(v <= max(lv) for v in wv) if side == '低' else sum(v >= min(lv) for v in wv)
    rows.append((nw, (max(lv) - min(lv)) / iqr, k, side, lv, w25, w50, w75))
rows.sort()
print('  [贏比輸 + 輸比輸] 輸單全偏同一側、贏單裡一樣極端最少的:')
for nw, sp, k, side, lv, a, b, c in rows[:10]:
    print(f"   {k:16s} 輸單全{side}:{' '.join(f'{v:+.2f}' for v in lv)} | 贏單 25%~75% {a:+.2f}~{c:+.2f}(中 {b:+.2f})| 贏單一樣極端 {nw}/{len(W)} | 輸單彼此差 {sp:.1f}×贏單IQR")
tight = sorted(((q([f[k] for f in FW if k in f], .9) - q([f[k] for f in FW if k in f], .1)) / ((abs(q([f[k] for f in FW if k in f], .5)) + 1e-9)), k) for k in FW[0] if k.startswith('進場'))
print('  [贏比贏] 贏單進場最一致的(10%~90% 範圍 / 中位數 越小越集中):', ' '.join(f'{k}' for _, k in tight[:6]))
