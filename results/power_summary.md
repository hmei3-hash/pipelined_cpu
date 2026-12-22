## Power (gate-level, vector-based; SKY130 HD tt 25C 1.8V)

| Variant | Impl | Fmax (MHz) | P_dyn @Fmax (mW) | switching / internal / clock (mW) | P @200 MHz (mW) | Leakage (µW) | Energy/instr (pJ) | Time/instr (ns) | EDP (pJ·ns) | vs V1 EDP | GLS check |
|---|---|---|---|---|---|---|---|---|---|---|---|
| V5 EX, reg. redirect | a2p1f1 | 377 | 61.1 | 8.0 / 4.1 / 48.9 | 32.4 | 0.07 | 217.7 | 3.30 | 718 | -5.6% | 44/44 pass |
| V1 RF, comb. fwd (Lab 4) | a2p1f1 | 260 | 40.9 | 6.3 / 3.2 / 31.4 | 31.5 | 0.07 | 181.6 | 4.19 | 760 | +0.0% | 44/44 pass |
| V2 RF, interlock | a1p0f1 | 274 | 42.0 | 6.0 / 2.9 / 33.1 | 30.6 | 0.06 | 187.9 | 4.17 | 783 | +2.9% | 44/44 pass |
| V3 EX | a1p1f1 | 315 | 49.7 | 6.6 / 3.2 / 39.9 | 31.6 | 0.07 | 197.1 | 3.70 | 730 | -4.0% | 44/44 pass |
| V4 EX + BTB8 | a2p0f1 | 278 | 45.4 | 6.7 / 3.1 / 35.5 | 32.6 | 0.07 | 200.1 | 4.19 | 839 | +10.3% | 44/44 pass |
| V6 reg. redirect + BTB8 | a2p0f1 | 366 | 60.6 | 8.6 / 4.2 / 47.8 | 33.1 | 0.07 | 214.5 | 3.38 | 725 | -4.6% | 44/44 pass |
| V1 RF, comb. fwd (Lab 4) | a0p0f0 | 209 | 32.2 | 4.7 / 2.2 / 25.3 | 30.8 | 0.06 | 177.6 | 5.21 | 925 | +21.7% | 44/44 pass |
| V5 EX, reg. redirect | a0p0f0 | 278 | 42.8 | 5.5 / 2.6 / 34.7 | 30.8 | 0.07 | 207.3 | 4.48 | 928 | +22.0% | 44/44 pass |

## Projection: per-register clock gating of the register file

Per flop and cycle the clock costs 0.0456 pJ (dfxtp_1); the 1984 register-file flops are clocked every cycle although at most one 64-bit register is written (0.637 writes per instruction). Gating each register with a dlclkp_1 ICG (0.0391 pJ/cycle each, 0.0182 pJ per enabled cycle on GCLK) would remove:

| Variant | Impl | Saving (% of dynamic energy) | Energy/instr gated (pJ) |
|---|---|---|---|
| V5 EX, reg. redirect | a2p1f1 | 54% | 99.5 |
| V1 RF, comb. fwd (Lab 4) | a2p1f1 | 56% | 80.5 |
| V2 RF, interlock | a1p0f1 | 57% | 80.2 |
| V3 EX | a1p1f1 | 56% | 87.5 |
| V4 EX + BTB8 | a2p0f1 | 54% | 92.4 |
| V6 reg. redirect + BTB8 | a2p0f1 | 53% | 100.7 |

Projection from liberty data and measured write rates; the ICG cells were not inserted or simulated, and the enable logic of the existing recirculation muxes is left in place (its removal would save more).
