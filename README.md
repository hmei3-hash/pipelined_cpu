# pipelined_cpu: design-space exploration of a 5-stage pipelined LEGv8 core

Short paper: [*Lower CPI, Slower Core: Redirect-Loop Depth in a Five-Stage Pipeline on SKY130*](paper/main.pdf) (Hongyi Mei).

A synthesizable, parameterized rewrite of my EE469 (UW Computer Architecture) Lab 4
pipelined CPU, used to answer one question with data:

> **Where should branches resolve, how deep should the redirect loop be, and which
> timing optimizations are worth their area?** — measured as *execution time*
> (cycles × clock period), not CPI alone.

One RTL source produces 6 micro-architectures × 12 implementation choices. Every
configuration is verified against a golden ISA model (benchmarks + constrained-random
programs + mutation testing) and synthesized to SkyWater **sky130 HD** standard cells.

## Headline results

| | Lab-4-style baseline (V1) | Best (V5) |
|---|---|---|
| Critical path (logic) | 4.39 ns → 3.45 ns after optimizations | **2.25 ns** |
| Fmax (tt, +0.4 ns flop overhead) | 260 MHz | **377 MHz** |
| CPI (1000 random programs) | 1.089 | 1.244 |
| Avg execution time, random suite | 649 ns | **511 ns (−21%)** |
| Area | 150.4k µm² | 154.3k µm² (+2.6%) |

* **Lower CPI lost.** The Lab-4 micro-architecture (branch resolved in RF, EX/MEM
  results forwarded combinationally into the branch comparator) has the best CPI
  and the worst clock. Resolving in EX and *registering* the redirect raises CPI 14%
  but cuts the cycle 31% → 21% faster overall.
* **Pipeline depth:** all variants are 5 stages on the datapath; V5/V6 add one stage
  only on the branch-redirect loop. A deeper datapath (2-cycle ALU) is projected
  from measured counters, not built (see last bullet).
* **Timing closure, V5:** 3.20 → 2.25 ns (−30%) from three changes: Kogge-Stone
  adders, branch target/PC+4/PC+8 precomputed in RF, and pre-decoded bypass selects
  (forwarding comparators moved to RF so EX sees a flop-driven mux).
* **BTB is workload dependent.** An 8-entry BTB makes V6 the fastest on loop-heavy
  benchmarks (−12.5% geo-mean vs V5) but costs +4% area and ~0.1 ns of fetch path, and is
  slightly slower on branchy random code. It also exposed a real bug (see Verification).
* **Going deeper does not pay.** A 2-cycle ALU would add +0.096 CPI (measured
  distance-1 dependencies); it needs >7.7% shorter cycle to break even, but the RF
  stage already measures 2.33 ns → the pipeline is balanced at V5/V6.

* **Power (gate-level, vector-based).** V5 draws 61 mW at 377 MHz and needs 20% more
  energy per instruction than V1 (218 vs 182 pJ), but has the lowest energy-delay product
  (−5.6% vs V1). The clock is 77–80% of dynamic power in every design; per-register clock
  gating of the register file would save an estimated 53–57%. Every netlist also passed
  gate-level simulation against the golden model (44/44 programs).

![area vs performance](results/pareto.png)
![V5 timing steps](results/v5_timing_steps.png)

Full tables: [`results/summary.md`](results/summary.md).

## Micro-architecture

```
 IF ──R1──> RF ──R2──> EX ──R3──> MEM ──R4──> WB
 PC, BTB    decode,    ALU, flags, dmem        regfile write
            regfile,   bypass mux,             (write-before-read bypass to RF)
            hazard     branch resolve (V3–V6)
            detect,
            branch resolve (V1/V2)
```

ISA: the EE469 LEGv8 subset — `ADDI ADDS SUBS LDUR STUR B BL BR CBZ B.LT` — with the
course semantics kept intact so the original benchmark binaries run unmodified:
**one architectural branch delay slot**, `BL` links to PC+4 (the slot), X31 = XZR.

| Knob | Values | Effect |
|---|---|---|
| `BR_STAGE` | 0 = RF, 1 = EX | RF: 0 taken penalty (slot covers it), long operand path. EX: 1-cycle mispredict penalty |
| `RF_COMB_FWD` | 1 / 0 | RF mode: forward EX/MEM combinationally (Lab 4) vs interlock. With 0 the path is *structurally absent*, so STA never sees it |
| `REDIRECT_REG` | 0 / 1 | Register the EX redirect decision; next cycle kill R1+IF (penalty 2) |
| `BTB_ENTRIES` | 0 / N | Direct-mapped BTB indexed by delay-slot address, 2-bit counters, full tags within imem space |
| `ADDER` | `+` / Sklansky / Kogge-Stone | Every 64-bit add (`rtl/arm_adder.sv`) |
| `PRECOMP_TGT` | 0 / 1 | Branch target, PC+4, PC+8 computed in RF, registered into R2 |
| `FWD_PRESEL` | 0 / 1 | Bypass comparisons done in RF against next-cycle MEM/WB occupants; EX uses registered one-hot selects |

| Variant | BR_STAGE | RF_COMB_FWD | REDIRECT_REG | BTB |
|---|---|---|---|---|
| V1 (Lab 4) | RF | 1 | – | – |
| V2 | RF | 0 | – | – |
| V3 | EX | – | 0 | – |
| V4 | EX | – | 0 | 8 |
| V5 | EX | – | 1 | – |
| V6 | EX | – | 1 | 8 |

### Hazards handled in hardware (Lab 4 relied on compiler NOPs)

| Hazard | Mechanism |
|---|---|
| ALU → dependent (dist 1/2) | EX←MEM, EX←WB bypass |
| Producer in WB, consumer in RF | regfile write-before-read bypass (replaces Lab 4's negedge regfile write) |
| Load → dependent | 1-cycle load-use interlock |
| RF branch operand / flags (V2) | interlock while producer is in EX, or a load is in MEM |
| Mispredicted branch (V3–V6) | compare fetched PC with the correct successor of the delay slot; squash 1 (or 2) |
| BTB hit on a non-slot instruction | RF check: `pred && no branch in EX` ⇒ redirect to PC+4 |

The `_nonop` benchmarks are the course programs with compiler load-use NOPs removed
(branch offsets and absolute code addresses re-linked by `sw/armasm.py`).

## Verification

* **Golden model:** `sw/iss.py`, an ISA-level simulator. The RTL testbench dumps a
  commit trace at WB (PC, instruction, register write, store); the two are compared
  instruction-by-instruction, then final register and memory state.
* **Stimulus:** 9 course benchmarks + 3 NOP-stripped versions + 2 microbenchmarks,
  plus a constrained-random generator (`sw/gen_random.py`) biased toward hazards:
  dependency distance 1–3, load-use pairs, random instructions in delay slots,
  `SUBS`→`B.LT`, leaf calls with `LDUR X30` right before `BR X30`, bounded loops.
* **Regression:** every micro-architecture × 5 implementation points; 1000 random
  programs (~155k committed instructions) per configuration: 0 failures.
* **Assertions** (simulation-only): load-use interlock never bypassed, PC frozen on
  stall, XZR never written, no branch in a delay slot, slot sits behind an EX branch.
* **Unit test:** all adder architectures vs `+`, 200k random + carry-chain corners.
* **Performance assertions:** a 64-iteration loop must see ≤3 squashes with the BTB.
  Predictor bugs are invisible to functional checks.
* **Mutation testing** (`sw/mutate.py`): 14 injected bugs (missing interlock, swapped
  bypass priority, wrong overflow flag, broken prefix span, BTB counter wrap, …),
  **14/14 killed.** Two survivors from earlier rounds were analysed and turned out to
  be *equivalent mutants*, i.e. redundant hardware, which was then removed.

* **Bindable SVA** (`sva/`): 8 assertions with covers, silent on 7 correct configurations,
  8 of the 14 injected bugs caught.
* **Functional coverage** (`coverage/`): forwarding into ALU and address operands. 61.5% with
  the random generator, 69.2% with `coverage/hazard_gen.py`.

Bugs the flow found in my own design:
1. **BTB + course ISA quirk.** `BL` links to its delay slot, so `BR X30` re-executes
   the slot as an ordinary instruction; its BTB entry then redirected fetch with no
   branch to verify it, and wrong-path instructions committed. Fixed with a per-fetch
   prediction bit checked in RF.
2. **Lab 4 regfile:** the reset net was never driven (registers came up X).

## PPA methodology (and its limits)

* Yosys 0.33 `synth -flatten -noabc` → `dfflibmap` → ABC `map -D` + buffering and
  gate sizing → `stime -p` on `sky130_fd_sc_hd__tt_025C_1v80` (multi-output cells removed,
  `syn/filter_lib.py`). Cycle time = logic delay + 0.40 ns (dfxtp clk→Q + setup from
  the liberty file).
* **Lesson learned:** the first sweep reported Kogge-Stone 40% faster. Tracing the
  critical path showed a 14-deep `maj3` chain: `synth`'s internal `abc -fast` plus
  `dc2/&dch` restructuring had re-rippled the prefix adders. A standalone 64-bit KS
  adder went from 5.7 ns to 1.14 ns once the script was fixed, and every number was
  regenerated.
* Limits: ABC's static timing (no wire parasitics, no clock skew, no input/output
  delays). Memories are ideal combinational models outside the core, so SRAM access
  time is not in the IF/MEM stages, and V1's load→branch path is optimistic. Power is a
  zero-delay, pin-capacitance estimate (see Power methodology). Next steps: OpenRAM macros
  and real ICG insertion.

## Place and route

V5 through OpenROAD on SKY130 at 5 ns, tt corner (`pnr/`, constraints in `pnr/cpu.sdc`,
three-corner STA in `sta/`):

| Setup slack | Hold slack | Cell area | Power | Router DRC |
|---|---|---|---|---|
| +0.053 ns | +0.246 ns | 160,065 µm² | 51.6 mW | 0 |

The ss corner does not meet 5 ns.

## Power methodology

`syn/run_power_netlists.py` writes gate-level netlists; `syn/power/run_power.py` generates
functional Verilog models for every sky130 cell from the liberty `function`/`ff` attributes,
simulates each netlist with Verilator, and counts settled output toggles per cell per cycle.
Energy = liberty internal-power tables (rise/fall averaged, which cancels sky130's ±½CV² split)
+ ½CV² on the load-pin capacitance of each net + flip-flop clock-pin energy + cell leakage.
Results are insensitive to the assumed input slew (0.05–0.2 ns changes energy by <0.3%).
Not modelled: glitches (zero-delay activity), wire capacitance, clock tree, memories.
Tables: [`results/power_summary.md`](results/power_summary.md).

## Running it

```
python3 sw/run.py bench --all-impl     # benchmarks, every variant x impl
python3 sw/run.py random 1000 1        # constrained-random regression + CPI data
python3 sw/mutate.py                   # mutation testing
python3 syn/run_ppa.py 2               # 72-point synthesis sweep (Yosys + sky130)
python3 sw/analyze.py                  # tables + charts in results/
python3 syn/run_power_netlists.py      # gate-level netlists for power
python3 syn/power/run_power.py 40      # gate-level sim + power (4 kernels + 40 random)
python3 sw/analyze_power.py            # power tables + clock-gating projection
python3 sva/run_sva.py score           # assertions on correct and faulty CPUs
tools/get_verilator.sh                 # newer Verilator, for covergroups
python3 coverage/run_cov.py --hazard   # functional coverage
pnr/pd.sh run v5m                      # RTL to GDS (Docker)
sta/get_corners.sh && sta/sta.sh post v5m
```
Needs Verilator ≥ 5, Yosys ≥ 0.33, Python 3, matplotlib. Run `syn/get_lib.sh` once to
download the sky130 liberty file (from OpenROAD-flow-scripts) and build the filtered copy.

The EE469 course benchmark binaries (`bench/*.arm`) are not redistributed. `sw/run.py bench`
runs whatever is in `bench/`; the two `.s` kernels are included, and the random regression
needs nothing else. The numbers in `results/` were produced with the course binaries present.

```
rtl/arm_core.sv     core + decoder + package (all knobs)
rtl/arm_adder.sv    behavioral / Sklansky / Kogge-Stone adder
tb/tb_top.sv        memories, commit trace, perf counter dump
tb/tb_adder.sv      adder unit test
sw/armasm.py        assembler / disassembler / NOP stripper
sw/iss.py           golden ISA model
sw/gen_random.py    constrained-random program generator
sw/run.py           build + regression + perf assertions
sw/mutate.py        mutation testing
syn/                Yosys flow, ABC script, liberty filter
sva/                assertions for arm_core and their runner
coverage/           hazard covergroups, generator and runner
pnr/, sta/          OpenROAD config, SDC, three-corner STA
results/            ppa.json, perf_*.json, summary.md, charts
```
