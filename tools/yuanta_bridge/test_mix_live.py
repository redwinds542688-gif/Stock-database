# 2026-12-30 虛擬C 盤中即時(mix_live.py):收盤後結果要和 tools/research/mix/mix_c.py 完全一樣;盤中還沒出場的單要佔檔數 / 額度、只出進場卡
import json, pathlib, sys
H = pathlib.Path(__file__).resolve().parent; R = H.parents[1]
sys.path.insert(0, str(H)); sys.path.insert(0, str(R / 'tools' / 'research' / 'mix'))
import mix_live as ML, mix_c as MC
A, B = MC.SRC['A'], MC.SRC['B']
days = [d for d in sorted(set(A[0]) & set(B[0])) if d >= '2026-11-27']
assert days, '沒有 A/B 共同天數'
assert ML.MIX_OS_LATE == 4.5e6   # 2027-01-01 19:00 額度快滿不接原空;下面和研究版 mix_c 比對時先關掉
_os = ML.MIX_OS_LATE; ML.MIX_OS_LATE = None
for d in days:
    f = R / 'tools' / 'research' / 'mix' / 'brd' / f'{d}.json'; br = json.loads(f.read_text()) if f.exists() else {}
    assert ML.mix_day({'log': A[1].get(d, []), 'bt': A[0].get(d, [])}, {'log': B[1].get(d, []), 'bt': B[0].get(d, [])}, br) == MC.day(d), d
ML.MIX_OS_LATE = _os
# 盤中:一筆還沒出場的空單(只有進場卡)
ent = {'t': '09:20', 'title': '測試 9999 做空進場 50', 'body': '09:20 空 · 2張 · 新空 · 改進版', 'kind': 'short', 'bt': 1}
lg, bt = ML.mix_day({'log': [ent], 'bt': []}, {'log': [], 'bt': []}, {})
assert lg == [ent] and bt == [], (lg, bt)
# 同一檔 B 晚一分鐘也進 → 被 A 拿走,B 不進
entB = dict(ent, t='09:21', body='09:21 空 · 2張 · 新空 · 時時監控版')
lg, bt = ML.mix_day({'log': [ent], 'bt': []}, {'log': [entB], 'bt': []}, {})
assert lg == [ent], lg
print('test_mix_live OK', len(days), '天')
