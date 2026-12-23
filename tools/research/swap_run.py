# 用 ssm_test 的 ssm_live_tx(台指期結算價版)代替中繼的 ssm_live 跑 lastfight 的程式:swap_run.py <程式.py> <參數…>
import os, sys
here = os.path.dirname(os.path.abspath(__file__)); lf = os.path.dirname(here)
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); sys.path.insert(0, here)
import ssm_live_tx as M; sys.modules['ssm_live'] = M
prog = os.path.join(lf, sys.argv[1]); sys.argv = [prog] + sys.argv[2:]; os.chdir(lf)
g = {'__file__': prog, '__name__': '__main__'}; exec(compile(open(prog, encoding='utf-8').read(), prog, 'exec'), g)
