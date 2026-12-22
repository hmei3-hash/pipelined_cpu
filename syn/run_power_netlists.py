"""Synthesize selected design points and write gate-level netlists (Verilog + JSON)."""
import os, sys, subprocess
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'sw')); sys.path.insert(0, os.path.join(ROOT, 'syn'))
from run import VARIANTS
from run_ppa import SCRIPT, LIB, D_TARGET

POINTS = [('V1_rf_combfwd', 2, 1, 1), ('V2_rf_interlock', 1, 0, 1), ('V3_ex', 1, 1, 1),
          ('V4_ex_btb8', 2, 0, 1), ('V5_ex_regredir', 2, 1, 1), ('V6_ex_regredir_btb8', 2, 0, 1),
          ('V1_rf_combfwd', 0, 0, 0), ('V5_ex_regredir', 0, 0, 0)]

def one(p):
    v, ad, pre, fp = p
    br, cf, rr, btb = VARIANTS[v]
    tag = f'{v}__a{ad}p{pre}f{fp}'
    ys = os.path.join('results', 'power', tag + '.ys')
    s = SCRIPT.format(br=br, cf=cf, rr=rr, btb=btb, ad=ad, pre=pre, fp=fp, lib=LIB, D=D_TARGET)
    s += f'rename -enumerate\nwrite_verilog -noattr results/power/{tag}.v\nwrite_json results/power/{tag}.json\n'
    open(os.path.join(ROOT, ys), 'w').write(s)
    r = subprocess.run(['yosys', '-q', '-l', f'results/power/{tag}.log', ys], cwd=ROOT, capture_output=True, text=True)
    return tag, r.returncode

if __name__ == '__main__':
    with ThreadPoolExecutor(2) as ex:
        for tag, rc in ex.map(one, POINTS):
            print(tag, 'rc', rc, flush=True)
