# 2026-12-23 16:51 使用者「11/27 後 都改成新結果」:台指期結算價版 v1zk_live_tx 重算改進版虛擬(主導$)→ virt_tx/virt_day_<d>.json
import os, sys, json
os.environ.setdefault('ZK_HERE', os.path.expanduser('~/mnt/bridge')); os.environ.setdefault('NEWL', '1')
here = os.path.dirname(os.path.abspath(__file__)); os.chdir(here); sys.path.insert(0, os.environ['ZK_HERE']); sys.path.insert(0, here)
import v1zk_live_tx as Z
os.makedirs('virt_tx', exist_ok=True)
for d in sys.argv[1:]:
    v = Z.imp_bt_day(d, {})
    if v is None: print(d, '沒有名單'); continue
    json.dump(v, open(f'virt_tx/virt_day_{d}.json', 'w'), ensure_ascii=False); print(d, len(v['bt']), '筆', f"{v['total']:+,}", flush=True)
