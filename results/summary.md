## Design-space results (best implementation per micro-architecture)

| Variant | Best impl | T_logic (ns) | Fmax (MHz) | Area (µm²) | Flops | CPI bench (Sort/Fib/Sum/Loop) | CPI random | Time bench geo-mean (ns) | Time random avg (ns) | vs V1 (random) |
|---|---|---|---|---|---|---|---|---|---|---|
| V1 RF-branch, comb fwd (Lab 4) | Kogge-Stone, precomp, presel | 3.45 | 260 | 150,406 | 2646 | 1.08/1.02/1.09/1.01 | 1.089 | 1495 | 649 | +0.0% |
| V2 RF-branch, interlock | Sklansky, presel | 3.25 | 274 | 142,578 | 2646 | 1.24/1.12/1.25/1.21 | 1.142 | 1625 | 645 | -0.5% |
| V3 EX-branch | Sklansky, precomp, presel | 2.78 | 315 | 149,151 | 2775 | 1.17/1.18/1.25/1.21 | 1.166 | 1414 | 574 | -11.6% |
| V4 EX-branch + BTB8 | Kogge-Stone, presel | 3.19 | 278 | 161,310 | 2797 | 1.13/1.18/1.10/1.02 | 1.166 | 1470 | 650 | +0.1% |
| V5 EX-branch, reg. redirect | Kogge-Stone, precomp, presel | 2.25 | 377 | 154,275 | 2840 | 1.27/1.34/1.41/1.40 | 1.244 | 1329 | 511 | -21.2% |
| V6 reg. redirect + BTB8 | Kogge-Stone, presel | 2.33 | 366 | 160,634 | 2862 | 1.17/1.30/1.12/1.02 | 1.237 | 1163 | 524 | -19.3% |

## Where the cycles go (random suite, per committed instruction)

| Variant | load-use stalls | RF-branch interlocks | squashed (wrong path) | dist-1 EX forwards |
|---|---|---|---|---|
| V1 RF-branch, comb fwd (Lab 4) | 0.063 | 0.000 | 0.000 | 0.098 |
| V2 RF-branch, interlock | 0.063 | 0.054 | 0.000 | 0.088 |
| V3 EX-branch | 0.062 | 0.000 | 0.085 | 0.096 |
| V4 EX-branch + BTB8 | 0.059 | 0.000 | 0.088 | 0.095 |
| V5 EX-branch, reg. redirect | 0.062 | 0.000 | 0.170 | 0.096 |
| V6 reg. redirect + BTB8 | 0.059 | 0.000 | 0.164 | 0.095 |

## Implementation ablation (logic delay ns / area µm²)

| Config | V1 RF-branch, comb fwd (Lab 4) | V2 RF-branch, interlock | V3 EX-branch | V4 EX-branch + BTB8 | V5 EX-branch, reg. redirect | V6 reg. redirect + BTB8 |
|---|---|---|---|---|---|---|
| + | 4.39 / 142.3k | 3.55 / 140.4k | 3.80 / 145.4k | 3.91 / 153.5k | 3.20 / 145.8k | 3.15 / 154.1k |
| +, presel | 3.93 / 142.1k | 3.47 / 140.4k | 3.56 / 145.7k | 3.66 / 153.6k | 2.68 / 146.1k | 2.69 / 154.1k |
| +, precomp | 4.30 / 142.5k | 3.52 / 140.3k | 3.79 / 146.0k | 3.84 / 153.2k | 3.25 / 147.4k | 3.26 / 154.6k |
| +, precomp, presel | 3.92 / 142.0k | 3.49 / 140.2k | 3.20 / 146.2k | 3.33 / 153.5k | 2.68 / 147.8k | 2.68 / 154.9k |
| Sklansky | 4.09 / 144.6k | 3.29 / 143.6k | 3.38 / 148.3k | 3.74 / 155.5k | 2.89 / 147.9k | 2.94 / 156.1k |
| Sklansky, presel | 3.60 / 144.9k | 3.25 / 142.6k | 3.45 / 148.2k | 3.61 / 156.0k | 2.39 / 148.6k | 2.42 / 156.6k |
| Sklansky, precomp | 4.08 / 144.6k | 3.28 / 143.5k | 3.40 / 149.3k | 3.72 / 155.7k | 2.93 / 149.8k | 2.90 / 157.0k |
| Sklansky, precomp, presel | 3.79 / 144.4k | 3.25 / 142.5k | 2.78 / 149.2k | 3.23 / 155.0k | 2.42 / 150.5k | 2.44 / 157.6k |
| Kogge-Stone | 3.93 / 151.2k | 3.30 / 147.6k | 3.44 / 152.0k | 3.76 / 159.6k | 2.64 / 152.9k | 2.77 / 161.2k |
| Kogge-Stone, presel | 3.45 / 150.3k | 3.26 / 146.1k | 3.21 / 152.3k | 3.19 / 161.3k | 2.35 / 151.7k | 2.33 / 160.6k |
| Kogge-Stone, precomp | 3.86 / 151.3k | 3.30 / 147.5k | 3.38 / 152.9k | 3.72 / 159.5k | 2.72 / 154.5k | 2.72 / 161.5k |
| Kogge-Stone, precomp, presel | 3.45 / 150.4k | 3.27 / 146.1k | 2.85 / 152.6k | 3.22 / 158.6k | 2.25 / 154.3k | 2.40 / 160.8k |

## Projection: one more stage (2-cycle ALU) on V5

Every distance-1 ALU dependency becomes a 1-cycle stall: CPI 1.244 -> 1.340 (+0.096 per instruction, measured by the dist-1 forward counter). To break even the cycle must shrink by >7.7% (logic < 2.06 ns). The RF stage (decode -> hazard/regfile) already measures 2.33 ns logic in V6, so after splitting EX the RF stage would set the clock: no gain unless RF is split too (and every extra RF stage adds a branch-penalty cycle). Stop at V5/V6.
