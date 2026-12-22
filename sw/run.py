"""run.py -- build variants with Verilator, run programs, compare against the ISS.

    python3 sw/run.py bench          # course benchmarks (+ NOP-stripped) on all variants
    python3 sw/run.py random N SEED  # N constrained-random programs on all variants
"""
import os, subprocess, sys, json, shutil
sys.path.insert(0, os.path.dirname(__file__))
from armasm import load_arm, write_hex, strip_loaduse_nops, assemble
from iss import ISS

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BUILD = os.path.join(ROOT, 'build')
WORK = os.path.join(ROOT, 'results', 'work')

# name: (BR_STAGE, RF_COMB_FWD, REDIRECT_REG, BTB_ENTRIES)
VARIANTS = {
    'V1_rf_combfwd':  (0, 1, 0, 0),   # Lab-4 micro-arch + interlocks
    'V2_rf_interlock': (0, 0, 0, 0),
    'V3_ex':          (1, 1, 0, 0),
    'V4_ex_btb8':     (1, 1, 0, 8),
    'V5_ex_regredir': (1, 1, 1, 0),
    'V6_ex_regredir_btb8': (1, 1, 1, 8),
}


# implementation options swept for functional coverage: (ADDER, PRECOMP_TGT[, FWD_PRESEL])
IMPLS = [(0, 0), (1, 1), (2, 1), (2, 1, 1), (0, 0, 1)]


def itag(impl):
    return f'a{impl[0]}p{impl[1]}' + (f'f{impl[2]}' if len(impl) > 2 and impl[2] else '')


def build(name, impl=(0, 0)):
    br, cf, rr, btb = VARIANTS[name]
    out = os.path.join(BUILD, f'{name}__{itag(impl)}')
    exe = os.path.join(out, 'Vtb_top')
    if os.path.exists(exe):
        return exe
    os.makedirs(out, exist_ok=True)
    cmd = ['verilator', '--binary', '-j', '2', '--assert', '-Wno-fatal', '-Wno-WIDTH', '-Wno-UNOPTFLAT',
           '--top-module', 'tb_top', '-Mdir', out,
           f'-GBR_STAGE={br}', f'-GRF_COMB_FWD={cf}', f'-GREDIRECT_REG={rr}', f'-GBTB_ENTRIES={btb}',
           f'-GADDER={impl[0]}', f'-GPRECOMP_TGT={impl[1]}', f'-GFWD_PRESEL={impl[2] if len(impl) > 2 else 0}',
           os.path.join(ROOT, 'rtl', 'arm_adder.sv'), os.path.join(ROOT, 'rtl', 'arm_core.sv'), os.path.join(ROOT, 'tb', 'tb_top.sv')]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-3000:], r.stderr[-3000:]); raise SystemExit('build failed')
    return exe


def run_one(variant, words, tag, impl=(0, 0)):
    exe = build(variant, impl)
    d = os.path.join(WORK, f'{variant}__{itag(impl)}'); os.makedirs(d, exist_ok=True)
    hexf = os.path.join(d, f'{tag}.hex'); write_hex(words, hexf)
    tr, stf, pf = (os.path.join(d, f'{tag}.{e}') for e in ('trace', 'state', 'perf'))
    r = subprocess.run([exe, f'+prog={hexf}', f'+trace={tr}', f'+state={stf}', f'+perf={pf}'],
                       capture_output=True, text=True, timeout=120)
    log = r.stdout + r.stderr
    iss = ISS(words); ok_iss = iss.run()
    rtl_tr = open(tr).read().split('\n')[:-1]
    exp_tr = iss.trace_lines()
    errors = []
    if not ok_iss: errors.append('ISS did not halt')
    if 'Error' in log or 'TIMEOUT' in log or 'Assertion' in log:
        errors.append('sim: ' + ' | '.join(l for l in log.splitlines() if 'rror' in l or 'TIMEOUT' in l or 'ssert' in l)[:400])
    for i, (a, b) in enumerate(zip(rtl_tr, exp_tr)):
        if a != b:
            errors.append(f'trace mismatch at commit {i}:\n  rtl {a}\n  iss {b}'); break
    if len(rtl_tr) != len(exp_tr) and not errors:
        errors.append(f'commit count rtl={len(rtl_tr)} iss={len(exp_tr)}')
    if not errors and open(stf).read().split('\n')[:-1] != iss.state_lines():
        errors.append('final state mismatch')
    perf = dict(l.split() for l in open(pf).read().split('\n') if l)
    perf = {k: int(v) for k, v in perf.items()}
    perf['instret'] = len(exp_tr)
    # performance assertions: predictor bugs are functionally invisible
    lim = PERF_CHECKS.get((tag, variant))
    if lim and perf[lim[0]] > lim[1]:
        errors.append(f'perf check: {lim[0]}={perf[lim[0]]} > {lim[1]}')
    return errors, perf


# (program, variant) -> (counter, max). 64-iteration loop: a 2-bit BTB should
# only miss on the first iteration and on loop exit.
PERF_CHECKS = {
    ('test20_LoopCount', 'V4_ex_btb8'): ('squashed', 3),          # 1st iter + exit + HALT
    ('test20_LoopCount', 'V6_ex_regredir_btb8'): ('squashed', 6),
}


BENCH_FIXUPS = {  # ADDI instructions that build absolute code addresses (for BR)
    'test06_BlBr': (5, 10),
    'test12_Fibonacci': (7,),
}


def bench_programs():
    progs = {}
    bdir = os.path.join(ROOT, 'bench')
    for f in sorted(os.listdir(bdir)):
        if f.endswith('.arm'):
            n = f[:-4]; w = load_arm(os.path.join(bdir, f))
            progs[n] = w
            s = strip_loaduse_nops(w, BENCH_FIXUPS.get(n, ()))
            if s != w: progs[n + '_nonop'] = s
        elif f.endswith('.s'):
            progs[f[:-2]] = assemble(open(os.path.join(bdir, f)).read())
    return progs


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'bench'
    variants = list(VARIANTS)
    results, fails = {}, 0
    if mode == 'bench':
        progs = bench_programs()
    else:
        from gen_random import gen_program
        n, seed = int(sys.argv[2]), int(sys.argv[3])
        progs = {f'rand{seed+i}': gen_program(seed + i) for i in range(n)}
    impls = IMPLS if '--all-impl' in sys.argv else [(0, 0)]
    for impl in impls:
        for v in variants:
            for name, words in progs.items():
                errs, perf = run_one(v, words, name, impl)
                if impl == (0, 0): results.setdefault(v, {})[name] = perf
                if errs:
                    fails += 1; print(f'FAIL {v} {itag(impl)} {name}: ' + '\n'.join(errs))
    print(f'{mode}: {len(progs)} programs x {len(variants)} variants x {len(impls)} impls, {fails} failures')
    with open(os.path.join(ROOT, 'results', f'perf_{mode}.json'), 'w') as fh:
        json.dump(results, fh, indent=1)
