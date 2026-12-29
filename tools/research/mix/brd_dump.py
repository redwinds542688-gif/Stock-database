# 2026-12-29 虛擬C 互補版要用的「每分鐘寬度」:在電腦上跑(export ZK_HERE=$HOME/mnt/bridge),
#   python3.12 brd_dump.py <v1zk_live.py 所在資料夾> <輸出資料夾> <日期…> → <輸出資料夾>/<日期>.json = {HH:MM: 寬度 0~1}
#   (= v1zk_live.imp_tri_ctx(day, read_bars(day, upto='13:31'))[4],和虛擬A / 虛擬B 判斷寬度用的同一個)
#   產生的檔放進 Stock-database tools/research/mix/brd/,mix_c.py 讀它
import sys, os, json
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.environ['ZK_HERE'])
import v1zk_live as Z
out = sys.argv[2]; os.makedirs(out, exist_ok=True)
for d in sys.argv[3:]:
    TB = Z.read_bars(d, {}, upto='13:31')
    br = Z.imp_tri_ctx(d, TB)[4] or {}
    json.dump({k: round(float(v), 4) for k, v in sorted(br.items()) if v is not None}, open(os.path.join(out, f'{d}.json'), 'w'))
    print(d, len(br))
