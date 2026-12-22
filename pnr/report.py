#!/usr/bin/env python3
"""One line of numbers per run, taken from the flow's own metrics."""
import glob, json, sys
print(f"{'run':14}{'stage':8}{'period':>7}{'setup WNS':>10}{'TNS':>9}{'hold WNS':>9}{'fmax MHz':>9}{'cells um2':>11}{'util %':>7}{'mW':>7}{'DRC':>5}")
for run in sys.argv[1:]:
    name = run.rstrip('/').split('/')[-1]; per = '?'
    for f in glob.glob(f'{run}/results/*/*/base/6_final.sdc') or glob.glob(f'{run}/results/*/*/base/1_synth.sdc'):
        for l in open(f):
            if l.startswith('create_clock') and '-period' in l: per = float(l.split('-period')[1].split()[0]); break
    for stage, file, key in (('CTS', '4_1_cts', 'cts'), ('GRT', '5_1_grt', 'globalroute'), ('final', '6_report', 'finish')):
        for f in glob.glob(f'{run}/logs/*/*/base/{file}.json'):
            d = json.load(open(f)); g = lambda k, s=1, n=2: f"{d[k]*s:.{n}f}" if isinstance(d.get(k), (int, float)) else '-'
            drc = '-'
            if stage == 'final':
                for r in glob.glob(f'{run}/logs/*/*/base/5_2_route.json'): drc = json.load(open(r)).get('detailedroute__route__drc_errors', '-')
            print(f"{name:14}{stage:8}{per:>7}{g(key+'__timing__setup__ws',1,3):>10}{g(key+'__timing__setup__tns',1,1):>9}{g(key+'__timing__hold__ws',1,3):>9}"
                  f"{g(key+'__timing__fmax',1e-6,0):>9}{g(key+'__design__instance__area__stdcell',1,0):>11}{g(key+'__design__instance__utilization__stdcell',100,1):>7}{g(key+'__power__total',1e3,1):>7}{drc:>5}")
