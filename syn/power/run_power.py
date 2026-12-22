"""run_power.py -- vector-based gate-level power estimation on SKY130 netlists.

Flow per design point:
  1. Gate-level simulation (Verilator) of the synthesized netlist with
     functional cell models generated from the liberty file; each cell counts
     its settled output toggles once per cycle (zero-delay activity, no glitches).
  2. Functional check: final data memory vs. the golden ISS.
  3. Energy from liberty data:
       switching   0.5 * C_net * V^2 per net toggle (C_net = sum of load pin caps)
       internal    output-pin table (slew, C_net), averaged rise/fall, per toggle
                   + input-pin tables per input toggle
       clock       2 CLK-pin transitions per flop per cycle + 0.5*C*V^2 on CLK pins
       leakage     sum of cell_leakage_power
Usage: python3 syn/power/run_power.py [n_random] [slew_ns]
"""
import os, sys, json, subprocess, statistics as st
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'sw')); sys.path.insert(0, os.path.dirname(__file__))
import liberty as L
from iss import ISS
from armasm import write_hex
from run import bench_programs
from gen_random import gen_program

LIB = os.path.join(ROOT, 'syn', 'sky130_hd_tt_filtered.lib')
PW = os.path.join(ROOT, 'results', 'power')
VDD = 1.8
T_SEQ = 0.40
KERNELS = ['test11_Sort_nonop', 'test12_Fibonacci_nonop', 'test21_ArraySum', 'test20_LoopCount']
TAGS = ['V1_rf_combfwd__a2p1f1', 'V2_rf_interlock__a1p0f1', 'V3_ex__a1p1f1', 'V4_ex_btb8__a2p0f1',
        'V5_ex_regredir__a2p1f1', 'V6_ex_regredir_btb8__a2p0f1',
        'V1_rf_combfwd__a0p0f0', 'V5_ex_regredir__a0p0f0']

cells = L.load(LIB)


def gen_models():
    used = set()
    for t in TAGS:
        m = json.load(open(os.path.join(PW, t + '.json')))['modules']['arm_core']
        used |= {c['type'] for c in m['cells'].values()}
    with open(os.path.join(PW, 'cells.v'), 'w') as fh:
        fh.write('`timescale 1ns/10ps\n')
        for c in sorted(used):
            fh.write(L.verilog_model(cells[c]))
    return used


def build(tag):
    out = os.path.join(ROOT, 'build', 'gls_' + tag)
    exe = os.path.join(out, 'Vtb_gls')
    if os.path.exists(exe): return exe
    cmd = ['verilator', '--binary', '-j', '2', '-O1', '-DTOGGLE_COUNT', '--x-initial', '0', '--x-assign', '0',
           '-Wno-fatal', '-Wno-lint', '-Wno-style', '--top-module', 'tb_gls', '-Mdir', out,
           os.path.join(PW, 'cells.v'), os.path.join(PW, tag + '.v'), os.path.join(ROOT, 'tb', 'tb_gls.sv')]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: raise SystemExit(r.stdout[-2000:] + r.stderr[-2000:])
    return exe


def netinfo(tag, slew):
    """Per cell instance: (cell type, output pin, C_net, E_out_per_toggle, E_in_loads_per_toggle)."""
    m = json.load(open(os.path.join(PW, tag + '.json')))['modules']['arm_core']
    loads = {}
    for name, c in m['cells'].items():
        lc = cells[c['type']]
        for pin, bits in c['connections'].items():
            if lc.pins[pin]['dir'] == 'input':
                for b in bits:
                    loads.setdefault(b, []).append((c['type'], pin))
    info, n_ff, c_clk, e_clk_int, leak = {}, 0, 0.0, 0.0, 0.0
    for name, c in m['cells'].items():
        lc = cells[c['type']]
        leak += lc.leak_nw
        if lc.ff:
            n_ff += 1
            c_clk += lc.pins['CLK']['cap']
            e_clk_int += lc.in_internal('CLK', slew)
        outs = [p for p, d in lc.pins.items() if d['dir'] == 'output']
        o = outs[0]
        b = c['connections'][o][0]
        ld = [x for x in loads.get(b, []) if not cells[x[0]].pins[x[1]]['clock']]
        cnet = sum(cells[t].pins[p]['cap'] for t, p in ld)
        e_out = 0.5 * cnet * VDD ** 2 + lc.out_internal(o, slew, cnet)
        e_in = sum(cells[t].in_internal(p, slew) for t, p in ld)
        info[name] = (c['type'], e_out, e_in, 0.5 * cnet * VDD ** 2)
    return info, dict(n_ff=n_ff, c_clk=c_clk, e_clk_int=e_clk_int, leak_nw=leak)


def programs(n_random):
    bp = bench_programs()
    progs = {k: bp[k] for k in KERNELS if k in bp}   # course kernels are optional
    progs.update({f'rand{s}': gen_program(s) for s in range(1, n_random + 1)})
    return progs


def sim(tag, name, words, cycles):
    exe = build(tag)
    d = os.path.join(PW, 'work', tag); os.makedirs(d, exist_ok=True)
    hx = os.path.join(d, name + '.hex'); write_hex(words, hx)
    mf = os.path.join(d, name + '.mem')
    r = subprocess.run([exe, f'+prog={hx}', f'+cycles={cycles}', f'+mem={mf}'], capture_output=True, text=True, timeout=300)
    tog = {}
    for line in r.stdout.splitlines():
        if line.startswith('TOG '):
            _, path, n = line.split()
            tog[path.split('.')[-1]] = int(n)
    iss = ISS(words); iss.run()
    exp = [l for l in iss.state_lines() if l.startswith('M')]
    ok = open(mf).read().split('\n')[:-1] == exp
    return tog, ok


if __name__ == '__main__':
    n_random = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    slews = [float(x) for x in sys.argv[2].split(',')] if len(sys.argv) > 2 else [0.05, 0.10, 0.20]
    gen_models()
    perf_b = json.load(open(os.path.join(ROOT, 'results', 'perf_bench.json')))
    perf_r = json.load(open(os.path.join(ROOT, 'results', 'perf_random.json')))
    ppa = json.load(open(os.path.join(ROOT, 'results', 'ppa.json')))
    progs = programs(n_random)
    rf = os.path.join(ROOT, 'results', 'power.json')
    results = json.load(open(rf)) if os.path.exists(rf) else {}
    only = os.environ.get('ONLY')
    for tag in TAGS:
        if only and tag not in only.split(','): continue
        var = tag.split('__')[0]
        T = ppa[tag]['delay_ps'] / 1000 + T_SEQ
        jobs = []
        for name, w in progs.items():
            pf = (perf_b if name in perf_b[var] else perf_r)[var][name]
            jobs.append((name, w, pf['cycles'] + 10, pf['instret']))
        with ThreadPoolExecutor(2) as ex:
            outs = list(ex.map(lambda j: sim(tag, j[0], j[1], j[2]), jobs))
        fails = [j[0] for j, (_, ok) in zip(jobs, outs) if not ok]
        res = dict(T_ns=T, fails=fails, by_slew={})
        for slew in slews:
            info, g = netinfo(tag, slew)
            tot = dict(sw=0.0, internal=0.0, clock=0.0, cycles=0, instret=0)
            per_prog = {}
            for (name, w, cyc, inst), (tog, ok) in zip(jobs, outs):
                ncyc = cyc + 3
                e_sw = e_int = 0.0
                for inst_name, n in tog.items():
                    ty, e_out, e_in, e_switch = info[inst_name]
                    e_sw += n * e_switch
                    e_int += n * (e_out - e_switch + e_in)
                e_clk = ncyc * (2 * g['e_clk_int'] + g['c_clk'] * VDD ** 2)
                per_prog[name] = dict(E_pJ=e_sw + e_int + e_clk, cycles=ncyc, instret=inst)
                tot['sw'] += e_sw; tot['internal'] += e_int; tot['clock'] += e_clk
                tot['cycles'] += ncyc; tot['instret'] += inst
            E = tot['sw'] + tot['internal'] + tot['clock']
            t_ns = tot['cycles'] * T
            res['by_slew'][str(slew)] = dict(
                P_dyn_mW=E / t_ns, P_sw_mW=tot['sw'] / t_ns, P_int_mW=tot['internal'] / t_ns,
                P_clk_mW=tot['clock'] / t_ns, P_leak_mW=g['leak_nw'] * 1e-6,
                E_per_instr_pJ=E / tot['instret'], E_per_cycle_pJ=E / tot['cycles'],
                n_ff=g['n_ff'], kernels_E_pJ={k: per_prog[k]['E_pJ'] for k in KERNELS if k in per_prog},
                rand_E_pJ_mean=st.mean(per_prog[k]['E_pJ'] for k in per_prog if k.startswith('rand')))
        results[tag] = res
        r = res['by_slew'][str(slews[len(slews) // 2])]
        print(f"{tag:30s} fails={len(fails)} Pdyn={r['P_dyn_mW']:.2f}mW (sw {r['P_sw_mW']:.2f} int {r['P_int_mW']:.2f} "
              f"clk {r['P_clk_mW']:.2f}) leak={r['P_leak_mW']*1000:.1f}uW EPI={r['E_per_instr_pJ']:.1f}pJ", flush=True)
        json.dump(results, open(os.path.join(ROOT, 'results', 'power.json'), 'w'), indent=1)
