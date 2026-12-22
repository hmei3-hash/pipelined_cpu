"""mutate.py -- mutation testing: inject known bugs into the RTL and check that
the regression (benchmarks + random programs) catches every one of them."""
import os, sys, shutil, subprocess
sys.path.insert(0, os.path.dirname(__file__))
import run
from gen_random import gen_program

SRC = os.path.join(run.ROOT, 'rtl', 'arm_core.sv')
ADD = os.path.join(run.ROOT, 'rtl', 'arm_adder.sv')

MUTANTS = {
  'no_load_use_interlock': ("  assign load_use = r2_v && r2_d.is_ldur && r2_d.we &&",
                            "  assign load_use = 1'b0 && r2_d.is_ldur && r2_d.we &&"),
  'no_mem_fwd_A':          ("    if (r3_v && r3_we && r3_wr == r2_d.ra)      ex_a = r3_res;",
                            "    if (1'b0)                                   ex_a = r3_res;"),
  'fwd_priority_swapped':  ("if (r3_v && r3_we && r3_wr == r2_d.rb)      ex_b = r3_res;\n        else if (r4_v && r4_we && r4_wr == r2_d.rb) ex_b = wb_data;",
                            "if (r4_v && r4_we && r4_wr == r2_d.rb)      ex_b = wb_data;\n        else if (r3_v && r3_we && r3_wr == r2_d.rb) ex_b = r3_res;"),
  'no_rf_wb_bypass':       ("    else if (wb_we && r4_wr == d1.ra) rf_a = wb_data;   // bypass",
                            "    else if (1'b0) rf_a = wb_data;"),
  'no_rf_flag_fwd':        ("          fl = (r2_v && r2_d.set_flags) ? alu_flags : flags_q;",
                            "          fl = flags_q;"),
  'no_rf_interlock_ex':    ("          br_hazard = (needs_reg && (hz_ex || (hz_mem && r3_ld))) ||",
                            "          br_hazard = (needs_reg && (1'b0  || (hz_mem && r3_ld))) ||"),
  'no_nonslot_btb_check':  ("                       r1_v && r1_pred && !(r2_v && r2_d.is_brn) && !kill_r1;",
                            "                       1'b0;"),
  'sub_carry_in_missing':  (".cin(ex_sub), .sum(sum[63:0])", ".cin(1'b0), .sum(sum[63:0])"),
  'overflow_flag_wrong':   ("    alu_flags[0] = (ex_a[63] == (alu_b[63] ^ ex_sub)) &&",
                            "    alu_flags[0] = (ex_a[63] == alu_b[63]) &&"),
  'bl_link_pc8':           ("ex_res   = r2_d.is_bl ? ex_pc4 : alu_res;",
                            "ex_res   = r2_d.is_bl ? ex_pc8 : alu_res;"),
  'btb_ctr_no_saturate':   ("((ctr[ui] == 2'b11) ? 2'b11 : ctr[ui] + 2'b01)", "(ctr[ui] + 2'b01)"),
  'regd_redirect_no_kill': ("        assign kill_r1        = ex_redirect;", "        assign kill_r1        = 1'b0;"),
  'presel_wrong_operand':  ("  assign pb_mem = r2_v && r2_d.we && (r2_d.wr == d1.rb);",
                            "  assign pb_mem = r2_v && r2_d.we && (r2_d.wr == d1.ra);"),
  'prefix_adder_wrong_span': ("                ng[i] = gg[i] | (pp[i] & gg[i - (1 << k)]);",
                              "                ng[i] = gg[i] | (pp[i] & gg[i - (1 << k) + (k == 3 ? 1 : 0)]);"),
}
# each mutant is tried on these implementation points; killed if any catches it
MUT_IMPLS = [(0, 0), (2, 1, 1)]

if __name__ == '__main__':
    orig = open(SRC).read(); orig_add = open(ADD).read()
    progs = run.bench_programs()
    progs.update({f'rand{s}': gen_program(s) for s in range(5000, 5150)})
    killed = 0
    try:
        for name, (a, b) in MUTANTS.items():
            tgt, base = (ADD, orig_add) if orig_add.count(a) == 1 else (SRC, orig)
            assert base.count(a) == 1, name
            open(tgt, 'w').write(base.replace(a, b))
            shutil.rmtree(run.BUILD, ignore_errors=True)
            caught_by = None
            for impl in MUT_IMPLS:
                for v in run.VARIANTS:
                    for pn, w in progs.items():
                        try:
                            errs, _ = run.run_one(v, w, pn, impl)
                        except subprocess.TimeoutExpired:
                            errs = ['timeout']
                        if errs:
                            caught_by = (v, run.itag(impl), pn); break
                    if caught_by: break
                if caught_by: break
            killed += caught_by is not None
            print(f"{'KILLED ' if caught_by else 'SURVIVED'} {name:24s} {caught_by or ''}", flush=True)
            open(SRC, 'w').write(orig); open(ADD, 'w').write(orig_add)
    finally:
        open(SRC, 'w').write(orig); open(ADD, 'w').write(orig_add)
        shutil.rmtree(run.BUILD, ignore_errors=True)
    print(f'mutants killed: {killed}/{len(MUTANTS)}')
