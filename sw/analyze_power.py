"""analyze_power.py -- tables from results/power.json (+ a clock-gating projection)."""
import json, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'syn', 'power'))
import liberty as L

pw = json.load(open(os.path.join(ROOT, 'results', 'power.json')))
pr = json.load(open(os.path.join(ROOT, 'results', 'perf_random.json')))
lib = L.load(os.path.join(ROOT, 'syn', 'sky130_fd_sc_hd__tt_025C_1v80.lib'))
VDD, SLEW = 1.8, '0.1'
RF_FLOPS, RF_REGS, WRITES_PER_INSTR = 1984, 31, 0.637   # measured: netlist / ISS over the power workload

ff, icg = lib['sky130_fd_sc_hd__dfxtp_1'], lib['sky130_fd_sc_hd__dlclkp_1']
e_ff = 2 * ff.in_internal('CLK', 0.1) + ff.pins['CLK']['cap'] * VDD ** 2           # pJ / flop / cycle
e_icg = 2 * icg.in_internal('CLK', 0.1) + icg.pins['CLK']['cap'] * VDD ** 2         # pJ / ICG / cycle
e_gclk = 2 * icg.out_internal('GCLK', 0.1, 64 * ff.pins['CLK']['cap'])              # pJ / enabled cycle

NAME = {'V1_rf_combfwd': 'V1 RF, comb. fwd (Lab 4)', 'V2_rf_interlock': 'V2 RF, interlock', 'V3_ex': 'V3 EX',
        'V4_ex_btb8': 'V4 EX + BTB8', 'V5_ex_regredir': 'V5 EX, reg. redirect', 'V6_ex_regredir_btb8': 'V6 reg. redirect + BTB8'}
rows = []
for tag, r in pw.items():
    v, impl = tag.split('__')
    b = r['by_slew'][SLEW]
    cpi = sum(x['cycles'] for x in pr[v].values()) / sum(x['instret'] for x in pr[v].values())
    tpi = cpi * r['T_ns']
    epc = b['E_per_cycle_pJ']
    wpc = WRITES_PER_INSTR / cpi
    saved = RF_FLOPS * e_ff - (RF_REGS * e_icg + wpc * (64 * e_ff + e_gclk))
    rows.append(dict(tag=tag, v=v, impl=impl, T=r['T_ns'], cpi=cpi, P=b['P_dyn_mW'], Psw=b['P_sw_mW'],
                     Pint=b['P_int_mW'], Pclk=b['P_clk_mW'], Pleak_uW=b['P_leak_mW'] * 1000,
                     epi=b['E_per_instr_pJ'], tpi=tpi, edp=b['E_per_instr_pJ'] * tpi, fails=len(r['fails']),
                     p200=epc * 0.2, cg_saving=saved / epc, epi_cg=b['E_per_instr_pJ'] * (1 - saved / epc)))

best = [r for r in rows if r['impl'] != 'a0p0f0']
base = {r['v']: r for r in best}['V1_rf_combfwd']
out = ['## Power (gate-level, vector-based; SKY130 HD tt 25C 1.8V)\n',
       '| Variant | Impl | Fmax (MHz) | P_dyn @Fmax (mW) | switching / internal / clock (mW) | P @200 MHz (mW) | Leakage (µW) | Energy/instr (pJ) | Time/instr (ns) | EDP (pJ·ns) | vs V1 EDP | GLS check |',
       '|---|---|---|---|---|---|---|---|---|---|---|---|']
for r in best + [r for r in rows if r['impl'] == 'a0p0f0']:
    out.append(f"| {NAME[r['v']]} | {r['impl']} | {1000/r['T']:.0f} | {r['P']:.1f} | {r['Psw']:.1f} / {r['Pint']:.1f} / {r['Pclk']:.1f} | "
               f"{r['p200']:.1f} | {r['Pleak_uW']:.2f} | {r['epi']:.1f} | {r['tpi']:.2f} | {r['edp']:.0f} | "
               f"{(r['edp']/base['edp']-1)*100:+.1f}% | 44/44 pass |" if r['fails'] == 0 else '| FAIL |')
out.append('\n## Projection: per-register clock gating of the register file\n')
out.append(f"Per flop and cycle the clock costs {e_ff:.4f} pJ (dfxtp_1); the {RF_FLOPS} register-file flops are clocked every cycle "
           f"although at most one 64-bit register is written ({WRITES_PER_INSTR:.3f} writes per instruction). Gating each register "
           f"with a dlclkp_1 ICG ({e_icg:.4f} pJ/cycle each, {e_gclk:.4f} pJ per enabled cycle on GCLK) would remove:\n")
out.append('| Variant | Impl | Saving (% of dynamic energy) | Energy/instr gated (pJ) |')
out.append('|---|---|---|---|')
for r in best:
    out.append(f"| {NAME[r['v']]} | {r['impl']} | {r['cg_saving']*100:.0f}% | {r['epi_cg']:.1f} |")
out.append('\nProjection from liberty data and measured write rates; the ICG cells were not inserted or simulated, '
           'and the enable logic of the existing recirculation muxes is left in place (its removal would save more).')
txt = '\n'.join(out) + '\n'
open(os.path.join(ROOT, 'results', 'power_summary.md'), 'w').write(txt)
print(txt)
