"""analyze.py -- join synthesis (results/ppa.json) with simulated CPI
(results/perf_*.json) into the design-space tables and charts in results/."""
import json, os, statistics as st
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
R = lambda f: json.load(open(os.path.join(ROOT, 'results', f)))
ppa, pb, pr = R('ppa.json'), R('perf_bench.json'), R('perf_random.json')
T_SEQ = 400   # ps: sky130 dfxtp_1 clk->Q (~0.30 ns) + setup (~0.10 ns), tt corner
WORK = ['test11_Sort_nonop', 'test12_Fibonacci_nonop', 'test21_ArraySum', 'test20_LoopCount']
LABEL = {'V1_rf_combfwd': 'V1 RF-branch, comb fwd (Lab 4)', 'V2_rf_interlock': 'V2 RF-branch, interlock',
         'V3_ex': 'V3 EX-branch', 'V4_ex_btb8': 'V4 EX-branch + BTB8',
         'V5_ex_regredir': 'V5 EX-branch, reg. redirect', 'V6_ex_regredir_btb8': 'V6 reg. redirect + BTB8'}
IMPL_NAME = lambda a, p, f: f"{['+', 'Sklansky', 'Kogge-Stone'][a]}{', precomp' if p else ''}{', presel' if f else ''}"

rows = []
for v in pb:
    pts = [(ppa[k]['delay_ps'], k) for k in ppa if ppa[k]['variant'] == v]
    D, k = min(pts)
    x = ppa[k]
    base = ppa[f'{v}__a0p0f0']
    T = D + T_SEQ
    cpi_w = {w: pb[v][w]['cycles'] / pb[v][w]['instret'] for w in WORK}
    cpi_r = sum(pr[v][p]['cycles'] for p in pr[v]) / sum(pr[v][p]['instret'] for p in pr[v])
    t_bench = st.geometric_mean([pb[v][w]['cycles'] * T / 1000 for w in WORK])
    t_rand = st.mean(pr[v][p]['cycles'] * T / 1000 for p in pr[v])
    tot = {c: sum(pr[v][p][c] for p in pr[v]) for c in pr[v]['rand1']}
    rows.append(dict(v=v, impl=IMPL_NAME(x['adder'], x['precomp'], x['presel']), D=D, T=T,
                     fmax=1e6 / T, area=x['area_um2'], flops=x['flops'], base_D=base['delay_ps'],
                     base_area=base['area_um2'], cpi_w=cpi_w, cpi_r=cpi_r, t_bench=t_bench, t_rand=t_rand,
                     lu=tot['stall_loaduse'] / tot['instret'], brs=tot['stall_branch'] / tot['instret'],
                     sq=tot['squashed'] / tot['instret'], fwd1=tot['fwd_from_mem'] / tot['instret']))

ref = {r['v']: r for r in rows}['V1_rf_combfwd']
out = []
out.append('## Design-space results (best implementation per micro-architecture)\n')
out.append('| Variant | Best impl | T_logic (ns) | Fmax (MHz) | Area (µm²) | Flops | CPI bench (Sort/Fib/Sum/Loop) | CPI random | Time bench geo-mean (ns) | Time random avg (ns) | vs V1 (random) |')
out.append('|---|---|---|---|---|---|---|---|---|---|---|')
for r in rows:
    out.append(f"| {LABEL[r['v']]} | {r['impl']} | {r['D']/1000:.2f} | {r['fmax']:.0f} | {r['area']:,.0f} | {r['flops']} | "
               + '/'.join(f"{r['cpi_w'][w]:.2f}" for w in WORK) + f" | {r['cpi_r']:.3f} | {r['t_bench']:.0f} | {r['t_rand']:.0f} | "
               f"{(r['t_rand']/ref['t_rand']-1)*100:+.1f}% |")
out.append('\n## Where the cycles go (random suite, per committed instruction)\n')
out.append('| Variant | load-use stalls | RF-branch interlocks | squashed (wrong path) | dist-1 EX forwards |')
out.append('|---|---|---|---|---|')
for r in rows:
    out.append(f"| {LABEL[r['v']]} | {r['lu']:.3f} | {r['brs']:.3f} | {r['sq']:.3f} | {r['fwd1']:.3f} |")

# implementation ablation for V3 and V5
out.append('\n## Implementation ablation (logic delay ns / area µm²)\n')
out.append('| Config | ' + ' | '.join(LABEL[v] for v in pb) + ' |')
out.append('|---|' + '---|' * len(pb))
for a in (0, 1, 2):
    for p in (0, 1):
        for f in (0, 1):
            cells = [f"{ppa[f'{v}__a{a}p{p}f{f}']['delay_ps']/1000:.2f} / {ppa[f'{v}__a{a}p{p}f{f}']['area_um2']/1000:.1f}k" for v in pb]
            out.append(f'| {IMPL_NAME(a, p, f)} | ' + ' | '.join(cells) + ' |')

# deeper-pipeline projection for V5: split EX (2-cycle ALU)
v5 = {r['v']: r for r in rows}['V5_ex_regredir']; v6 = {r['v']: r for r in rows}['V6_ex_regredir_btb8']
cpi_split = v5['cpi_r'] + v5['fwd1']
need = cpi_split / v5['cpi_r'] - 1
out.append('\n## Projection: one more stage (2-cycle ALU) on V5\n')
out.append(f"Every distance-1 ALU dependency becomes a 1-cycle stall: CPI {v5['cpi_r']:.3f} -> {cpi_split:.3f} "
           f"(+{v5['fwd1']:.3f} per instruction, measured by the dist-1 forward counter). To break even the cycle "
           f"must shrink by >{need*100:.1f}% (logic < {((v5['T'])/(1+need)-T_SEQ)/1000:.2f} ns). The RF stage "
           f"(decode -> hazard/regfile) already measures {v6['D']/1000:.2f} ns logic in V6, so after splitting EX "
           f"the RF stage would set the clock: no gain unless RF is split too (and every extra RF stage adds a "
           f"branch-penalty cycle). Stop at V5/V6.")
open(os.path.join(ROOT, 'results', 'summary.md'), 'w').write('\n'.join(out) + '\n')
print('\n'.join(out))

# ---------------- charts (static PNG, light surface, single series) ----------------
BLUE, TXT, TXT2, GRID = '#257de0', '#191919', '#666666', '#e6e6e6'
plt.rcParams.update({'font.size': 10, 'axes.edgecolor': TXT2, 'axes.labelcolor': TXT2,
                     'xtick.color': TXT2, 'ytick.color': TXT2, 'axes.spines.top': False,
                     'axes.spines.right': False})

# 1: area vs execution time (random suite)
fig, ax = plt.subplots(figsize=(7, 4.2), dpi=150)
ax.grid(True, color=GRID, linewidth=0.8); ax.set_axisbelow(True)
ax.scatter([r['area'] / 1000 for r in rows], [r['t_rand'] for r in rows], s=60, color=BLUE,
           edgecolor='white', linewidth=2, zorder=3)
for r in rows:
    ax.annotate(LABEL[r['v']], (r['area'] / 1000, r['t_rand']), xytext=(6, 4), textcoords='offset points',
                color=TXT, fontsize=8.5)
ax.set_xlabel('Core area, sky130 HD (thousand µm²)')
ax.set_ylabel('Avg execution time, 1000 random programs (ns)')
ax.set_title('Area vs. performance (best implementation of each micro-architecture)', color=TXT, fontsize=10.5, loc='left')
ax.set_xlim(min(r['area'] for r in rows) / 1000 - 2, max(r['area'] for r in rows) / 1000 + 9)
fig.tight_layout(); fig.savefig(os.path.join(ROOT, 'results', 'pareto.png')); plt.close(fig)

# 2: V5 timing-closure steps
steps = [('Baseline: + , no precomp, no presel', 'a0p0f0'), ('+ Kogge-Stone adders', 'a2p0f0'),
         ('+ target/PC+4/PC+8 in RF', 'a2p1f0'), ('+ pre-decoded bypass selects', 'a2p1f1')]
vals = [ppa[f'V5_ex_regredir__{t}']['delay_ps'] / 1000 for _, t in steps]
fig, ax = plt.subplots(figsize=(7, 2.8), dpi=150)
y = list(range(len(steps)))[::-1]
ax.barh(y, vals, height=0.55, color=BLUE, edgecolor='white', linewidth=2)
for yi, v in zip(y, vals):
    ax.text(v + 0.04, yi, f'{v:.2f} ns', va='center', color=TXT, fontsize=9)
ax.set_yticks(y); ax.set_yticklabels([s for s, _ in steps], color=TXT)
ax.set_xlabel('Critical-path logic delay (ns)'); ax.set_xlim(0, max(vals) * 1.18)
ax.set_title('V5 timing closure, step by step (sky130 HD, tt)', color=TXT, fontsize=10.5, loc='left')
ax.grid(True, axis='x', color=GRID); ax.set_axisbelow(True)
fig.tight_layout(); fig.savefig(os.path.join(ROOT, 'results', 'v5_timing_steps.png')); plt.close(fig)
