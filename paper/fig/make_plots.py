"""Plots for the paper from measured data only (armpipe/results)."""
import json, statistics as st, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plot_style as ps
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'results') + '/'
ppa = json.load(open(R + 'ppa.json')); pr = json.load(open(R + 'perf_random.json'))
T_SEQ = 400
ps.use()
names = {'V1_rf_combfwd': 'V1', 'V2_rf_interlock': 'V2', 'V3_ex': 'V3', 'V4_ex_btb8': 'V4',
         'V5_ex_regredir': 'V5', 'V6_ex_regredir_btb8': 'V6'}
fig, ax = ps.figure('column', aspect=0.6)
for v, n in names.items():
    D, k = min((ppa[k]['delay_ps'], k) for k in ppa if ppa[k]['variant'] == v)
    t = st.mean(pr[v][p]['cycles'] * (D + T_SEQ) / 1000 for p in pr[v])
    a = ppa[k]['area_um2'] / 1000
    col = ps.OURS if n == 'V5' else (ps.BASELINES[0] if n == 'V1' else '#7F7F7F')
    ax.scatter(a, t, s=22, color=col, zorder=3, edgecolor='white', linewidth=0.8)
    ax.annotate(n, (a, t), xytext=(4, 2), textcoords='offset points', fontsize=6.5, color=col)
ax.set_xlabel('Core area (thousand µm²)')
ax.set_ylabel('Avg. execution time,\nrandom programs (ns)')
ax.set_xlim(140, 165)
fig.savefig('pareto.pdf')

steps = [('behavioral +', 'a0p0f0'), ('Kogge–Stone', 'a2p0f0'), ('+ precomputed targets', 'a2p1f0'), ('+ pre-decoded bypass selects', 'a2p1f1')]
vals = [ppa[f'V5_ex_regredir__{t}']['delay_ps'] / 1000 for _, t in steps]
fig, ax = ps.figure('column', aspect=0.42)
y = list(range(len(steps)))[::-1]
ax.barh(y, vals, height=0.55, color=[ '#7F7F7F', '#7F7F7F', '#7F7F7F', ps.OURS])
for yi, v in zip(y, vals):
    ax.text(v + 0.04, yi, f'{v:.2f} ns', va='center', fontsize=6)
ax.set_yticks(y); ax.set_yticklabels([s for s, _ in steps])
ax.set_xlabel('V5 critical-path logic delay (ns)'); ax.set_xlim(0, 3.8)
ax.grid(axis='y', visible=False)
fig.savefig('v5_steps.pdf')
print('ok', vals)
