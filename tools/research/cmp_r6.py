import sys, io, contextlib, collections
src0 = open('/home/claude/stock-database/tools/research/ssm_simfull.py', encoding='utf-8').read()
D = sys.argv[1].split(','); stop = sys.argv[2]
def run(dirn):
    s = src0.replace("SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_full_'", f"SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/{dirn}/ssm_full_'")
    if stop == 'app2840': s = s.replace("STOPNEW, CLOSEALL = (-35000, -50000)", "STOPNEW, CLOSEALL = (-28000, -40000)")
    g = {}; sys.argv = ['x', '--addall'] + D
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(s, 'sf', 'exec'), g)
    return g
A = run('ssm_full2'); B = run('ssm_full_r6_3_99')
print('現行', f"{A['GT']:+,.0f}", '筆', len(A['rows']), '| 放寬', f"{B['GT']:+,.0f}", '筆', len(B['rows']), '| 差', f"{B['GT']-A['GT']:+,.0f}")
ka = collections.Counter(tuple(r[:5]) for r in A['rows']); kb = collections.Counter(tuple(r[:5]) for r in B['rows'])
print('A row sample', A['rows'][0])
oa = {tuple(r[:4]): r for r in A["rows"]}; ob = {tuple(r[:4]): r for r in B["rows"]}
for k in sorted(set(oa) | set(ob)):
    if k not in oa: print('多了', ob[k])
    elif k not in ob: print('少了', oa[k])
    elif oa[k] != ob[k]: print('變了', oa[k], '→', ob[k])
