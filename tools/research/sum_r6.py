import sys, io, contextlib
src0 = open('/home/claude/stock-database/tools/research/ssm_simfull.py', encoding='utf-8').read()
D = sys.argv[1].split(',')
for dirn in ('ssm_full2', 'ssm_full_r6_3_99'):
    s = src0.replace("SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_full_'", f"SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/{dirn}/ssm_full_'").replace("STOPNEW, CLOSEALL = (-35000, -50000)", "STOPNEW, CLOSEALL = (-28000, -40000)")
    sys.argv = ['x', '--addall'] + D; o = io.StringIO()
    with contextlib.redirect_stdout(o): exec(compile(s, 'sf', 'exec'), {})
    print('==', dirn); print(o.getvalue()[-1400:])
