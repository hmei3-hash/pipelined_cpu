#!/usr/bin/env python3
"""Run the arm_core assertions on correct and on faulty CPUs. Everything is built in ./build.

  python3 run_sva.py check           fast: the correct CPU (V5), must be silent
  python3 run_sva.py score           7 correct CPUs + 14 injected bugs
  python3 run_sva.py bug NAME        one bug, with the first failures printed
Options: --programs N, --sva FILE
"""
import argparse, collections, concurrent.futures as cf, hashlib, os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('cmd', choices=['check', 'score', 'bug']); ap.add_argument('name', nargs='?')
ap.add_argument('--repo', default=os.path.dirname(HERE), help=argparse.SUPPRESS)
ap.add_argument('--programs', type=int, default=60)
ap.add_argument('--sva', default=os.path.join(HERE, 'arm_core_sva.sv'))
A = ap.parse_args()
sys.dont_write_bytecode = True
if not os.path.exists(os.path.join(A.repo, 'rtl', 'arm_core.sv')):
    sys.exit(f'CPU repo not found at {A.repo}. Use --repo PATH.')
if not shutil.which('verilator'): sys.exit('verilator is not installed: sudo apt install verilator')
sys.path.insert(0, os.path.join(A.repo, 'sw'))
from mutate import MUTANTS
from run import VARIANTS, bench_programs
from gen_random import gen_program
from armasm import write_hex
BUILD = os.path.join(HERE, 'build')

# where each bug is live: (variant, (ADDER, PRECOMP_TGT, FWD_PRESEL))
V = {k.split('_')[0]: k for k in VARIANTS}
WHERE = dict(no_load_use_interlock=('V5', (0, 0, 0)), no_mem_fwd_A=('V5', (0, 0, 0)),
    fwd_priority_swapped=('V5', (0, 0, 0)), no_rf_wb_bypass=('V5', (0, 0, 0)),
    no_rf_flag_fwd=('V1', (0, 0, 0)), no_rf_interlock_ex=('V2', (0, 0, 0)),
    no_nonslot_btb_check=('V4', (0, 0, 0)), sub_carry_in_missing=('V5', (0, 0, 0)),
    overflow_flag_wrong=('V5', (0, 0, 0)), bl_link_pc8=('V5', (0, 0, 0)),
    btb_ctr_no_saturate=('V4', (0, 0, 0)), regd_redirect_no_kill=('V5', (0, 0, 0)),
    presel_wrong_operand=('V5', (2, 1, 1)), prefix_adder_wrong_span=('V5', (2, 1, 1)))
assert set(WHERE) == set(MUTANTS), 'sw/mutate.py changed: update WHERE'

def programs():
    d = os.path.join(BUILD, 'hex'); os.makedirs(d, exist_ok=True)
    p = bench_programs(); p.update({f'rand{s}': gen_program(s) for s in range(5000, 5000 + A.programs)})
    for n, w in p.items(): write_hex(w, os.path.join(d, n + '.hex'))
    return [os.path.join(d, n + '.hex') for n in p]

def build(tag, variant, impl, bug=None):
    src = {f: open(os.path.join(A.repo, 'rtl', f)).read() for f in ('arm_adder.sv', 'arm_core.sv')}
    if bug:
        a, b = MUTANTS[bug]
        f = [f for f in src if src[f].count(a) == 1]; assert len(f) == 1, bug
        src[f[0]] = src[f[0]].replace(a, b)
    # The repo's own checks are switched off: only the bound assertions count here.
    head, inv = src['arm_core.sv'].split('  // Invariants\n'); assert inv.rstrip().endswith('endmodule')
    src['arm_core.sv'] = head + '`endif\nendmodule\n'
    out = os.path.join(BUILD, tag); os.makedirs(out, exist_ok=True)
    br, cfw, rr, btb = VARIANTS[V[variant]]
    files = []
    for f, s in src.items():
        files.append(os.path.join(out, f)); open(files[-1], 'w').write(s)
    files += [os.path.join(A.repo, 'tb', 'tb_top.sv'), os.path.abspath(A.sva)]
    cmd = ['verilator', '--cc', '--exe', '--build', '--timing', '-j', '1', '--assert', '--coverage-user', '-Wno-fatal', '-Wno-WIDTH', '-Wno-UNOPTFLAT',
           '--top-module', 'tb_top', '-Mdir', out + '/obj', f'-GBR_STAGE={br}', f'-GRF_COMB_FWD={cfw}',
           f'-GREDIRECT_REG={rr}', f'-GBTB_ENTRIES={btb}', f'-GADDER={impl[0]}', f'-GPRECOMP_TGT={impl[1]}',
           f'-GFWD_PRESEL={impl[2]}', '-CFLAGS', '-O1', os.path.join(HERE, 'sim_main.cpp')] + files
    key = hashlib.sha256((repr(cmd) + ''.join(open(f).read() for f in files + [os.path.join(HERE, 'sim_main.cpp')])).encode()).hexdigest()
    stamp, exe = os.path.join(out, 'key'), os.path.join(out, 'obj', 'Vtb_top')
    if not (os.path.exists(exe) and os.path.exists(stamp) and open(stamp).read() == key):
        shutil.rmtree(out + '/obj', ignore_errors=True)
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            err = [l for l in r.stderr.splitlines() if l.startswith('%Error')] or r.stderr.splitlines()[-15:]
            raise SystemExit('Verilator rejected the build:\n' + '\n'.join(err[:12]))
        open(stamp, 'w').write(key)
    return exe

def simulate(tag, exe, progs):
    fired, first, cov = collections.Counter(), {}, collections.Counter()
    d = os.path.join(BUILD, tag)
    for p in progs:
        for f in ('p', 'cov.dat'):
            if os.path.exists(f'{d}/{f}'): os.remove(f'{d}/{f}')
        r = subprocess.run([exe, f'+prog={p}', '+maxcycles=5000', '+verilator+error+limit+1000000',
            f'+trace=t', f'+state=s', f'+perf=p'], cwd=d, capture_output=True, text=True, timeout=120)
        log = r.stdout + r.stderr
        # A run that did not reach its end would look like "no assertion fired".
        if not os.path.exists(f'{d}/p') or not os.path.exists(f'{d}/cov.dat'):
            raise SystemExit(f'{tag}: the simulation of {p} did not finish:\n' + log[-800:])
        for l in log.splitlines():
            m = re.search(r'\[(\d+)\].*u_sva\.(\w+)', l)
            if m:
                fired[m[2]] += 1; first.setdefault(m[2], f'{os.path.basename(p)[:-4]} at t={m[1]}')
        for l in open(f'{d}/cov.dat', errors='replace'):
            m = re.search(r"(c_\w+).*' (\d+)$", l)
            if m: cov[m[1]] += int(m[2])
    return fired, first, cov

def job(a):
    tag, variant, impl, bug = a
    return a, simulate(tag, build(tag, variant, impl, bug), PROGS)

def names():
    t = re.sub(r'//.*', '', open(A.sva).read())
    return re.findall(r'\b(a_\w+)\s*:\s*assert', t), re.findall(r'\b(c_\w+)\s*:\s*cover', t)

PROGS = programs(); asserts, covers = names()
clean = [(f'ok_{v}', v, (0, 0, 0), None) for v in (['V5'] if A.cmd == 'check' else list(V))]
if A.cmd == 'score': clean.append(('ok_V5_fast', 'V5', (2, 1, 1), None))
bugs = [(f'bug_{b}', *WHERE[b], b) for b in MUTANTS]
if A.cmd == 'bug':
    if A.name not in MUTANTS: sys.exit('bugs: ' + ' '.join(MUTANTS))
    clean, bugs = [], [b for b in bugs if b[3] == A.name]
jobs = clean + (bugs if A.cmd != 'check' else [])
print(f'{len(asserts)} assertions, {len(covers)} covers, {len(PROGS)} programs, {len(jobs)} builds', flush=True)
false, killed, cov, useful = {}, 0, collections.Counter(), collections.defaultdict(list)
with cf.ThreadPoolExecutor(max(1, min(4, os.cpu_count() or 1))) as ex:
    res = list(ex.map(job, jobs))
for (tag, v, impl, bug), (fired, first, c) in res:
    if bug is None:
        cov.update(c)
        for n in fired: false.setdefault(n, f'{v}, {first[n]}')
for n, w in false.items(): print(f'FALSE ALARM  {n}: fires on the correct CPU ({w}). The assertion is wrong.')
if clean and not false: print(f'correct CPU: silent on {len(clean)} configurations')
for (tag, v, impl, bug), (fired, first, c) in res:
    if bug is None: continue
    good = [n for n in fired if n not in false]
    killed += bool(good)
    for n in good: useful[n].append(bug)
    print(f"{'CAUGHT' if good else 'missed'}  {bug:24s} {v}  " + ', '.join(f'{n} ({first[n]})' for n in good))
if clean:
    for n in covers:
        if not cov[n]: print(f'VACUOUS?  {n} was never hit')
    for n in asserts:
        if 'c_' + n[2:] not in covers: print(f'no cover for {n}')
if A.cmd == 'score':
    for n in asserts:
        if n not in useful and n not in false: print(f'note: {n} caught none of these bugs')
    print(f'\nSCORE: {len(asserts)} assertions, {killed} of {len(bugs)} bugs caught, {len(false)} false alarms')
sys.exit(bool(false))
