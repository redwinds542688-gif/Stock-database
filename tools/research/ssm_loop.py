import sys, os, json, time
os.environ['ZK_HERE'] = '/tmp/claude-0/cz'; sys.path.insert(0, '/home/claude/stock-database/tools/yuanta_bridge')
import ssm_live as L
day = sys.argv[1]; t0 = time.time()
for m in range(L.mn('09:01'), L.mn('13:26')):
    L.ssm_round(day, L.hm_(m), {}, log=lambda *a: None)
print('done', time.time() - t0)
