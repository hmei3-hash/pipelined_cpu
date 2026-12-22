# Author report (bestpaper-writing skill, v1.2)

Paper: *Lower CPI, Slower Core: Redirect-Loop Depth in a Five-Stage Pipeline on SKY130*
Source project: `armpipe` (all numbers below come from `results/summary.md`, `results/ppa.json`, `results/perf_*.json`).

## Step 1: claim, tension, insight, handle, closest work, stance, headline numbers

| Item | Content |
|---|---|
| Claim | We show that resolving branches in EX and registering the redirect makes a five-stage LEGv8 core 21% faster than the textbook early-resolution design on SKY130, because once the forwarding paths are synthesized the redirect loop, not the ALU, sets the clock. |
| Tension type | belief-overturned (secondary: tradeoff between CPI and cycle time) |
| Insight | The branch redirect is a feedback loop that crosses stages: a cycle added to it is paid only by mispredicted fetches, while the cycle time it removes is paid by every instruction. |
| Handle | redirect-loop depth (cycles from the branch decision to the fetch it steers) |
| Closest work | Hartstein & Puzak, Sprangle & Carmean, Hrishikesh et al. (ISCA 2002): optimum overall depth for high-performance superscalar machines from analytical models, IPC degradation factors and FO4 estimates. Checkable difference: we measure which loop of a small in-order core to deepen with synthesized gate-level critical paths, and verify every design point. |
| Stance | Branch placement in small in-order cores should be chosen by execution time with synthesized timing; early resolution is not free. |
| Headline numbers | execution time −21% (649 → 511 ns, random suite); CPI +14% (1.089 → 1.244); cycle −31% (3.85 → 2.65 ns); area +2.6% |

## Step 2: route

```
Route: L4 re-examination (secondary L3 empirical sweep)
Reason: the paper tests a common teaching/design practice (resolve early, judge by CPI) and overturns it with a controlled comparison.
Abstract: Setting -> Test -> Results -> Stance
Introduction: belief credited -> question -> our test -> findings -> stance + contributions
Figure 1: contrast-schematic of the three redirect loops
```

## Step 3: claim map

| # | Claim (as written) | Evidence | Strongest supported wording | Scope words |
|---|---|---|---|---|
| 1 | Early resolution has the lowest CPI | Tab. 1: V1 CPI 1.089 (random), lowest of six | "has the lowest CPI of the six designs" | none |
| 2 | ...and the slowest clock | Tab. 1: V1 T_logic 3.45 ns, Fmax 260 MHz, slowest | "the slowest clock" | "of the six designs" |
| 3 | EX + registered redirect is 21% faster | Tab. 1: 649 → 511 ns avg over 1000 random programs | "finishes random programs 21% sooner" | "random programs" (bench geo-mean: 1495 → 1329, −11%) |
| 4 | at 2.6% more area | Tab. 1: 150,406 → 154,275 µm² | "at 2.6% more area" | none |
| 5 | The redirect loop sets the clock of early-resolution designs | ABC critical paths (V1/V3 start in bypass compare/r2 operand → redirect → next PC) | "we find that ... sets the clock" | early-resolution and EX direct designs |
| 6 | Pre-decoded bypass selects cut V5 logic delay 2.72 → 2.25 ns | Tab. 2 / Fig. 3 | "removes 17% of the critical path" | V5 |
| 7 | Three implementation steps take V5 from 3.20 to 2.25 ns | Fig. 3 | measured | V5; the precompute step alone is +0.08 ns (noise level) |
| 8 | 8-entry BTB helps loop-heavy code, not random branchy code | Tab. 1: V6 bench geo-mean 1163 vs V5 1329 (−12.5%); random 524 vs 511 (+2.5%) | "pays on loop-heavy programs only" | |
| 9 | A 2-cycle ALU would not pay | measured +0.096 dist-1 forwards/instr; RF stage 2.33 ns in V6 | "we project", "would" | projection, not built |
| 10 | Verification catches injected bugs | 14/14 mutants killed; 0 failures over 154,935 commits × configs | "kills all 14 injected bugs" | |
| 11 | Synthesis script can silently undo prefix adders | 64-bit KS standalone 5.7 → 1.14 ns after flow fix | "re-rippled" | our Yosys/ABC flow |

Number roles: headline = 21%, 14%, 31%, 2.6%; supporting (intro) = 260 → 377 MHz, 12.5%, 14/14; table-only = everything else.

## Step 4: skeleton

Abstract (Setting → Test → Results → Stance):
1. Setting: textbook pipelines resolve branches early and forward EX/MEM results into the comparator; lowest CPI.
2. Question: is it also the fastest core once synthesized?
3. Test: one parameterized core, six micro-architectures differing in branch placement and redirect-loop depth (defined).
4. Method of evaluation: golden-model verification + SKY130 synthesis, execution time.
5. Result 1: early resolution has the best CPI and the slowest clock.
6. Result 2: EX + registered redirect: CPI +14%, cycle −31%, 21% sooner, +2.6% area.
7. Stance: choosing by CPI picks the slower core.

Introduction:
- P1 (credit): early branch resolution and why it lowers CPI; textbooks, delay slot. Concrete: our Lab-4 baseline.
- P2 (question + why evidence does not settle it): cost is a combinational path; depth studies target superscalar machines and FO4 models; teaching cores compared by CPI. Concrete path example. **pivot**: "The cost hides in a path that simulation never times."
- P3 (our test): one RTL, knobs, handle defined, verification, synthesis, metric.
- P4 (findings): redirect loop sets the clock; V5 result with Fmax; **pivot** insight sentence; BTB and deeper-pipeline secondary findings.
- P5 (stance + contributions list, 3 bullets pointing to sections).

Claim index: gap → P2 only; insight → P4 only; headline result → P4 (abstract repeats it once); BTB → P4; deeper → P4; contributions list points to sections without repeating numbers.

Update after Step 7: in V5 the critical path ends at `r2_tgt` (RF decoder → branch-target adder → R2), i.e. **off** the redirect loop; V1 ends at `pc_q`, V3 at `r1_pc` (both on the redirect loop). Endpoints were identified by mapping ABC's end-point nets back to flip-flops in a pre-ABC JSON netlist. Claim 9 (deeper pipeline) was rewritten accordingly: the critical path of V5 is in RF, so splitting EX alone cannot help.

## Figure plan

| Fig | Place | Claim it carries | Type | Material | Status | Caption takeaway |
|---|---|---|---|---|---|---|
| 1 | Sec. II, column | the three redirect loops differ in what one cycle must hold | contrast-schematic (TikZ) | mechanisms from the RTL | drawn | "Three redirect loops." |
| 2 | Sec. IV-A, column | V5 dominates V1 on area/time | plot (scatter) | `results/ppa.json`, `perf_random.json` | drawn from measured data | "Deeper redirect loops dominate on area and time." |
| 3 | Sec. IV-B, column | the timing options pay in combination | plot (bars) | `results/ppa.json` V5 points | drawn from measured data | "Timing closure of V5." |
| Tab. I | Sec. IV, full width | lowest CPI ≠ fastest | table | summary.md | done | |
| Tab. II | Sec. IV-B | options cannot remove V1's comparator | table | ppa.json | done | |

`check_figures.py main.tex`: 0 errors, 0 warnings, 0 notes (two-column, 3 figures, 2 tables).

## Checker summary (Step 7)

* `check_draft.py` on abstract and introduction: **0 errors, 0 warnings, 0 notes.** Abstract 162 words / 7 sentences, 4 numbers; introduction 590 words / 24 sentences, 11 numbers, mean sentence length 24.6 words, no dashes, no participial tails.
* Other sections: 0 errors. One WARN in `sec/4_results.tex` ("long sentence, 168 words") is a false positive: the checker reads the rows of Table I as one sentence. One NOTE: a `[TODO]` remains (repository URL).
* Fixed during checking: table cells written as `--` (dash rule), a 75-word figure-caption sentence, a missing Fig. 1 reference in the introduction, two claims scoped down (deeper-pipeline claim in the introduction; the 40% flow-artifact number now names the configuration it applies to).

## [TODO] list

1. ~~Author block~~ done (Hongyi Mei, University of Washington).
2. ~~Repository URL~~ done: https://github.com/hmei3-hash/pipelined_cpu
3. Target venue not fixed: the paper uses the IEEE conference class, 5 pages including references. Check the page limit and format of the workshop you choose; if it is double-blind, anonymise the author block and the repository link.

## Questions for the author

* Do you want the course ISA quirks (delay slot, `BL` → PC+4) presented as course conventions, as now, or would you rather show a variant with MIPS-style links (PC+8) to remove the BTB return mispredictions? That would take a new RTL option and a new run.
* Should the paper name EE469 / UW explicitly as the source of the baseline? It is described as "the course pipeline" now.

## Notes for the Limitations section (kept out of abstract and introduction)

All of these are already in Sec. VI:
* ABC static timing only: no wire parasitics, no clock skew, no I/O constraints, one corner (tt, 25 °C, 1.8 V); flop overhead fixed at 0.40 ns.
* Ideal combinational memories: no SRAM access time in IF/MEM; V1's load → branch forwarding path is optimistic.
* No power numbers.
* Workloads: 1000 short synthetic random programs (155 dynamic instructions on average) and four small kernels; V5 vs V6 order flips between them.
* Course ISA conventions cause systematic BTB mispredictions on returns.
* The 2-cycle-ALU result is a projection, not a built design.
* Not stated in the paper but worth knowing: OpenSTA sign-off was not run (the build was blocked in this environment), so cycle times are ABC estimates.

## References (all checked against publisher or indexing records before use)

Hartstein & Puzak ISCA'02 pp. 7–13; Sprangle & Carmean ISCA'02 pp. 25–34; Hrishikesh et al. ISCA'02 pp. 14–24; Kogge & Stone, IEEE TC C-22(8):786–793, 1973; Sklansky, IRE TEC EC-9(2):226–231, 1960; J. E. Smith ISCA'81 pp. 135–148; Lee & A. J. Smith, IEEE Computer 17(1):6–22, 1984; DeMillo, Lipton & Sayward, IEEE Computer 11(4):34–41, 1978; Brayton & Mishchenko, CAV'10 LNCS 6174:24–40. Textbooks: Hennessy & Patterson CA:AQA 6th ed. (2017); Patterson & Hennessy COD ARM ed. (2016). Tools cited by URL: Yosys, Verilator, SKY130 PDK, riscv-dv.
