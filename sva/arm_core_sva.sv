// Assertions for arm_core, attached with bind. Every a_<name> has a cover c_<name> of its left side.
// Written for Verilator 5.020: no ##N delays, no default disable iff.
module arm_core_sva #(
  parameter int BR_STAGE = 1, parameter bit RF_COMB_FWD = 1, parameter bit REDIRECT_REG = 0,
  parameter int BTB_ENTRIES = 0
)(
  input logic clk, rst,
  // fetch / hazard control
  input logic        stall, load_use, br_hazard, redirect, ex_redirect, nonslot_mp, kill_r1,
  input logic        rf_taken, btb_pred,
  input logic [63:0] pc_q, pc_n, rf_target, redirect_pc,
  // R1 = instruction in RF, R2 = in EX, R3 = in MEM, R4 = in WB
  input logic        r1_v, r1_pred, r2_v, r3_v, r4_v,
  input logic [63:0] r1_pc, r2_pc, r3_pc, r4_pc,
  input arm_pkg::dec_t d1, r2_d,
  input logic        r3_we, r3_ld, r3_st, r4_we, wb_we,
  input logic [4:0]  r3_wr, r4_wr,
  input logic [63:0] rf_a, rf_b, r3_res, wb_data,
  // execute
  input logic [63:0] ex_a, ex_b, alu_b, alu_res, ex_res,
  input logic [3:0]  alu_flags, flags_q,     // {N,Z,C,V}
  input logic        ex_is_br, ex_taken
);
  default clocking cb @(posedge clk); endclocking

  a_stall_holds_pc: assert property (disable iff (rst) stall && !redirect |=> $stable(pc_q));
  c_stall_holds_pc: cover  property (disable iff (rst) stall && !redirect);

  a_x31_never_written: assert property (disable iff (rst) wb_we |-> r4_wr != 5'd31);
  c_x31_never_written: cover  property (disable iff (rst) wb_we);

  a_bl_link: assert property (disable iff (rst) r2_v && r2_d.is_bl |-> ex_res == r2_pc + 64'd4);
  c_bl_link: cover  property (disable iff (rst) r2_v && r2_d.is_bl);

  a_fwd_mem_a: assert property (disable iff (rst)
    r2_v && r2_d.use_a && r3_v && r3_we && !r3_ld && r3_wr == r2_d.ra |-> ex_a == r3_res);
  b_fwd_mem_a: assert property (disable iff (rst)
    r2_v && r2_d.use_b && r3_v && r3_we && !r3_ld && r3_wr == r2_d.rb |-> ex_b == r3_res);
  c_fwd_mem_a: cover  property (disable iff (rst)
    r2_v && r2_d.use_a && r3_v && r3_we && !r3_ld && r3_wr == r2_d.ra);

  a_redirect_squash: assert property (disable iff (rst) ex_redirect |=> !r1_v);
  c_redirect_squash: cover  property (disable iff (rst) ex_redirect);

  a_redirect_pc: assert property (disable iff (rst) redirect |=> pc_q == $past(redirect_pc));
  c_redirect_pc: cover  property (disable iff (rst) redirect);
  a_sub_result: assert property (disable iff (rst)
    r2_v && r2_d.is_subs |-> alu_res == ex_a - alu_b);
  c_sub_result: cover  property (disable iff (rst) r2_v && r2_d.is_subs);

  // while a load is in MEM, EX must not need its result
  a_load_use: assert property (disable iff (rst)
    r2_v && r3_v && r3_ld && r3_we |->
    !((r2_d.use_a && r3_wr == r2_d.ra) || (r2_d.use_b && r3_wr == r2_d.rb)));
  c_load_use: cover  property (disable iff (rst) r2_v && r3_v && r3_ld && r3_we);

endmodule

bind arm_core arm_core_sva #(.BR_STAGE(BR_STAGE), .RF_COMB_FWD(RF_COMB_FWD),
                             .REDIRECT_REG(REDIRECT_REG), .BTB_ENTRIES(BTB_ENTRIES)) u_sva (.*);
