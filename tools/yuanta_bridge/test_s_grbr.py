# 2026-12-30 IMP_S_GRBR / VIRT_S_GRBR:族群近 15 分幾乎全漲 + 大盤寬度同向數 ≥ 4 → 不開空、這檔今天不再開空
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import v1zk_live as Z
import industry_map
assert Z.IMP_S_GRBR == (0.9, 4)
IND = industry_map.IND
g = IND.get('1303'); peers = [c for c, v in IND.items() if v == g and c != '1303'][:2]
assert len(peers) == 2, peers
def bars(p0, p1):
    return [("09:%02d" % i, p0, p0, p0, p0 + (p1 - p0) * i / 16, 1000) for i in range(17)]
TB = {'1303': bars(188, 186.5), peers[0]: bars(100, 101.5), peers[1]: bars(50, 50.7)}
up = {"09:%02d" % i: 0.25 + 0.01 * i for i in range(17)}     # 寬度一路往上 → 同向數 4
dn = {"09:%02d" % i: 0.45 - 0.01 * i for i in range(17)}     # 寬度一路往下
assert Z.imp_s_grbr('2026-12-30', '1303', TB, '09:16', up) is True
assert Z.imp_s_grbr('2026-12-30', '1303', TB, '09:16', dn) is False
TB2 = dict(TB); TB2[peers[1]] = bars(50, 49.5)                # 族群一檔在跌 → 上漲比 0.5
assert Z.imp_s_grbr('2026-12-30', '1303', TB2, '09:16', up) is False
Z.IMP_S_GRBR = None
assert Z.imp_s_grbr('2026-12-30', '1303', TB, '09:16', up) is False
Z.IMP_S_GRBR = (0.9, 4)
src = (H / 'yuanta_bridge.py').read_text(encoding='utf-8'); assert 'imp_s_grbr' in src and '_sgrb' in src
ss = (H / 'ssm_live.py').read_text(encoding='utf-8'); assert 'VIRT_S_GRBR = True' in ss and 'imp_s_grbr' in ss
lv = (H / 'v1zk_live.py').read_text(encoding='utf-8'); assert 'if IMP_S_GRBR:' in lv
print('test_s_grbr OK')
