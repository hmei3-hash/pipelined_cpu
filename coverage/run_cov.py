#!/usr/bin/env python3
"""Measure functional coverage of the CPU's random test. Built in ./build.

  python3 run_cov.py             programs from sw/gen_random.py
  python3 run_cov.py --hazard    the same number of programs from hazard_gen.py
Options: --programs N, --seed N, --all lists full bins too
Every program is also compared with the golden model, so a new test can find a real bug.
"""
import argparse, collections, concurrent.futures as cf, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), HERE]
from svtools import verilator_env
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--hazard', action='store_true'); ap.add_argument('--all', action='store_true')
ap.add_argument('--programs', type=int, default=200); ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--cov', default=os.path.join(HERE, 'cpu_cov.sv')); ap.add_argument('--gen', default=os.path.join(HERE, 'hazard_gen.py'))
ap.add_argument('--repo', default=os.path.dirname(HERE), help=argparse.SUPPRESS)
A = ap.parse_args()
sys.path.insert(0, os.path.join(A.repo, 'sw'))
from gen_random import Gen
from armasm import write_hex
from iss import ISS
OUT = os.path.join(HERE, 'build'); os.makedirs(OUT, exist_ok=True)

def build():
    env, vl = verilator_env()
    r = subprocess.run([vl, '--cc', '--exe', '--build', '--timing', '--assert', '--coverage-user', '-j', '4', '-Wno-fatal', '-Wno-lint', '-Wno-style',
        '-Wno-UNOPTFLAT', '--top-module', 'tb_top', '-Mdir', OUT + '/obj', '-CFLAGS', '-O1', '-GBR_STAGE=1', '-GREDIRECT_REG=1',
        f'{A.repo}/rtl/arm_adder.sv', f'{A.repo}/rtl/arm_core.sv', f'{A.repo}/tb/tb_top.sv', os.path.abspath(A.cov),
        os.path.join(HERE, '..', 'sva', 'sim_main.cpp')], capture_output=True, text=True, env=env)
    if r.returncode: sys.exit('\n'.join([l for l in r.stderr.splitlines() if '%Error' in l][:12]) or r.stderr[-2000:])
    return OUT + '/obj/Vtb_top'

def make(seed):
    cls = Gen
    if A.hazard:
        ns = {}; exec(compile(open(A.gen).read(), A.gen, 'exec'), ns); cls = ns['HazardGen']
    for attempt in range(50):
        w = cls(seed * 100 + attempt).program()
        if len(w) <= 256: return w
    sys.exit('programs are too long (limit 256 instructions): use your sequence less often')

def one(seed):
    d = os.path.join(OUT, 'run', f'{"hazard" if A.hazard else "base"}{seed}'); os.makedirs(d, exist_ok=True)
    w = make(seed); write_hex(w, d + '/p.hex'); iss = ISS(w)
    try: ok = iss.run()
    except AssertionError as e: return seed, f'illegal program: {e}', {}
    if not ok: return seed, 'the program does not end', {}
    for f in ('t', 's', 'cov.dat'):
        if os.path.exists(f'{d}/{f}'): os.remove(f'{d}/{f}')
    r = subprocess.run([EXE, '+prog=p.hex', '+trace=t', '+state=s', '+perf=p'], cwd=d, capture_output=True, text=True, timeout=120)
    log = r.stdout + r.stderr
    if not os.path.exists(d + '/cov.dat') or not os.path.exists(d + '/s'): sys.exit('simulation did not finish:\n' + log[-1000:])
    err = None
    if 'Error' in log or 'TIMEOUT' in log: err = log.strip().splitlines()[0][:200]
    elif open(d + '/t').read().split('\n')[:-1] != iss.trace_lines(): err = 'trace differs from the golden model'
    elif open(d + '/s').read().split('\n')[:-1] != iss.state_lines(): err = 'final state differs from the golden model'
    c = collections.Counter()
    for l in open(d + '/cov.dat', errors='replace'):
        if l.startswith("C '") and 'covergroup' in l:
            f = dict(x.split('\x02', 1) for x in l[3:l.rindex("'")].split('\x01') if '\x02' in x)
            if f.get('Bt') in ('ignore', 'illegal'): continue
            c[f['h'].split('.', 1)[-1]] += int(l.rsplit(' ', 1)[1])
    return seed, err, c

EXE = build(); total, bad = collections.Counter(), []
with cf.ThreadPoolExecutor(max(1, min(4, os.cpu_count() or 1))) as ex:
    for seed, err, c in ex.map(one, range(A.seed, A.seed + A.programs)):
        total.update({k: 0 for k in c}); total.update(c)
        for k in c: total.setdefault(k, 0)
        if err: bad.append((seed, err))
groups = collections.defaultdict(list)
for k, n in total.items():
    groups['.'.join(k.split('.')[:2])].append((k.split('.', 2)[2], n))
print(f"{A.programs} programs ({'hazard_gen.py' if A.hazard else 'gen_random.py'}), seeds {A.seed}..{A.seed + A.programs - 1}")
hit = tot = 0
for g, bins in sorted(groups.items()):
    h = sum(n > 0 for _, n in bins); hit += h; tot += len(bins)
    print(f'  {g:34s} {h:3d}/{len(bins):<3d}' + ('' if h == len(bins) else '  empty: ' + ', '.join(b for b, n in bins if not n)))
    if A.all: print(''.join(f'      {b:30s} {n}\n' for b, n in bins), end='')
print(f'COVERAGE: {hit}/{tot} bins = {100 * hit / max(tot, 1):.1f} %')
for s, e in bad[:5]: print(f'FAILED seed {s}: {e}')
if bad: sys.exit(f'{len(bad)} programs failed')
print('all programs match the golden model')
