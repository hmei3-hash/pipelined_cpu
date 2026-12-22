"""run_ppa.py -- Yosys + ABC synthesis sweep on SkyWater sky130_fd_sc_hd (tt_025C_1v80).

For every (micro-arch variant, ADDER, PRECOMP_TGT) point:
  * synth -flatten, dfflibmap, ABC delay-oriented mapping + buffering + sizing
  * area (um^2), flop count, cell count from `stat -liberty`
  * critical combinational delay from ABC `stime -p` (+ start-point name)
Run from the project root:  python3 syn/run_ppa.py [jobs]
"""
import os, re, sys, json, subprocess, itertools
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'sw'))
from run import VARIANTS

LIB = 'syn/sky130_hd_tt_filtered.lib'   # see filter_lib.py
OUT = os.path.join(ROOT, 'results', 'syn')
YOSYS = os.environ.get('YOSYS', 'yosys')
D_TARGET = 1000   # ps; unmet targets make ABC map for minimum delay

SCRIPT = """read_verilog -sv -DSYNTHESIS rtl/arm_adder.sv rtl/arm_core.sv
chparam -set BR_STAGE {br} -set RF_COMB_FWD {cf} -set REDIRECT_REG {rr} -set BTB_ENTRIES {btb} -set ADDER {ad} -set PRECOMP_TGT {pre} -set FWD_PRESEL {fp} -set TRACE 0 arm_core
synth -top arm_core -flatten -noabc
dfflibmap -liberty {lib}
abc -D {D} -script syn/abc.script -liberty {lib}
opt_clean
stat -liberty {lib}
"""


def synth(variant, ad, pre, fp=0):
    br, cf, rr, btb = VARIANTS[variant]
    tag = f'{variant}__a{ad}p{pre}f{fp}'
    ys = os.path.join('results', 'syn', tag + '.ys')
    log = os.path.join('results', 'syn', tag + '.log')
    with open(os.path.join(ROOT, ys), 'w') as fh:
        fh.write(SCRIPT.format(br=br, cf=cf, rr=rr, btb=btb, ad=ad, pre=pre, fp=fp, lib=LIB, D=D_TARGET))
    r = subprocess.run([YOSYS, '-q', '-l', log, ys], cwd=ROOT, capture_output=True, text=True)
    txt = open(os.path.join(ROOT, log)).read()
    if r.returncode != 0:
        return tag, {'error': r.stderr[-500:] + txt[-500:]}
    area = float(re.findall(r'Chip area for module .*?: ([\d.]+)', txt)[-1])
    # per-cell table from the final stat:  "<count> <area> <cell>"
    stat = txt[txt.rfind('Printing statistics'):]
    flops = ncell = 0
    for m in re.finditer(r'^\s+(\d+)\s+[\d.Ee+-]+\s+(sky130_fd_sc_hd__\w+)\s*$', stat, re.M):
        n, c = int(m.group(1)), m.group(2)
        ncell += n
        if re.search(r'__(e|s)?df', c): flops += n
    if ncell == 0:   # yosys <= 0.3x format: "<cell>  <count>"
        for m in re.finditer(r'^\s+(sky130_fd_sc_hd__\w+)\s+(\d+)\s*$', stat, re.M):
            c, n = m.group(1), int(m.group(2)); ncell += n
            if re.search(r'__(e|s)?df', c): flops += n
    delays = re.findall(r'ABC: .*Delay =\s*([\d.]+) ps', txt)
    paths = re.findall(r'ABC: Start-point = \S+ \((.*?)\)\.\s+End-point = \S+ \((.*?)\)', txt)
    return tag, dict(variant=variant, adder=ad, precomp=pre, presel=fp, area_um2=area, flops=flops,
                     cells=ncell, delay_ps=float(delays[-1]) if delays else None,
                     start=paths[-1][0] if paths else None, end=paths[-1][1] if paths else None)


if __name__ == '__main__':
    jobs = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    only = sys.argv[2].split(',') if len(sys.argv) > 2 else list(VARIANTS)
    os.makedirs(OUT, exist_ok=True)
    pts = [(v, a, p, f) for v in only for a in (0, 1, 2) for p in (0, 1) for f in (0, 1)]
    resf = os.path.join(ROOT, 'results', 'ppa.json')
    res = json.load(open(resf)) if os.path.exists(resf) else {}
    with ThreadPoolExecutor(jobs) as ex:
        for tag, d in ex.map(lambda t: synth(*t), pts):
            res[tag] = d
            print(tag, {k: d.get(k) for k in ('area_um2', 'flops', 'delay_ps', 'start')}, d.get('error', ''), flush=True)
            json.dump(res, open(resf, 'w'), indent=1)
