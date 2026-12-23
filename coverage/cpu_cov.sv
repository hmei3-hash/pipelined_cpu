// Functional coverage of the forwarding hazards, attached with bind.
//
// Seen from the instruction in EX (r2_*):
//   distance 1 = the instruction just ahead of it, now in MEM (r3_*)
//   distance 2 = the one before that, now in WB (r4_*)
// The helper signals below say who produces the value that EX consumes, and what EX uses it for.
module cpu_cov (
  input logic clk, rst, stall, redirect, ex_taken, ex_is_br,
  input logic r1_v, r2_v, r3_v, r3_we, r3_ld, r4_v, r4_we, r4_ld,
  input arm_pkg::dec_t d1, r2_d,
  input logic [31:0] r2_ir, r3_ir, r4_ir,
  input logic [4:0]  r3_wr, r4_wr
);
  typedef enum logic [2:0] {NONE, ADDI, ADDS, SUBS, LDUR, BL} op_e;
  typedef enum logic [2:0] {NO_USE, ALU_A, ALU_B, ADDRESS, STORE_DATA, BRANCH_REG} use_e;

  arm_pkg::dec_t d3, d4;
  arm_decode dec3 (.i(r3_ir), .d(d3));
  arm_decode dec4 (.i(r4_ir), .d(d4));
  function automatic op_e op_of(arm_pkg::dec_t d);
    return d.is_addi ? ADDI : d.is_adds ? ADDS : d.is_subs ? SUBS : d.is_ldur ? LDUR : d.is_bl ? BL : NONE;
  endfunction
  wire d1_hits_a = r2_v && r2_d.use_a && r3_v && r3_we && r3_wr == r2_d.ra;
  wire d1_hits_b = r2_v && r2_d.use_b && r3_v && r3_we && r3_wr == r2_d.rb;
  wire d2_hits_a = r2_v && r2_d.use_a && r4_v && r4_we && r4_wr == r2_d.ra && !d1_hits_a;
  wire d2_hits_b = r2_v && r2_d.use_b && r4_v && r4_we && r4_wr == r2_d.rb && !d1_hits_b;

  op_e  prod_a, prod_b;      // which instruction produced operand A / B
  logic [1:0] dist_a, dist_b;   // 1 or 2, 0 = no forwarding
  use_e use_a, use_b;        // what EX does with it
  always_comb begin
    dist_a = d1_hits_a ? 1 : d2_hits_a ? 2 : 0;
    dist_b = d1_hits_b ? 1 : d2_hits_b ? 2 : 0;
    prod_a = d1_hits_a ? op_of(d3) : d2_hits_a ? op_of(d4) : NONE;
    prod_b = d1_hits_b ? op_of(d3) : d2_hits_b ? op_of(d4) : NONE;
    use_a  = !r2_v || !r2_d.use_a ? NO_USE : (r2_d.is_ldur | r2_d.is_stur) ? ADDRESS : ALU_A;
    use_b  = !r2_v || !r2_d.use_b ? NO_USE : r2_d.is_stur ? STORE_DATA : (r2_d.is_cbz | r2_d.is_br) ? BRANCH_REG : ALU_B;
  end

  // which producer feeds an ALU operand A, at which distance
  covergroup cg_alu_a @(posedge clk iff (!rst && use_a == ALU_A));
    prod: coverpoint prod_a { bins addi = {ADDI}; bins adds = {ADDS}; bins subs = {SUBS}; bins ldur = {LDUR}; }
    distance: coverpoint dist_a { bins d1 = {1}; bins d2 = {2}; }
    // LDUR at distance 1 cannot happen: the interlock inserts a bubble. An impossible bin
    // would keep coverage below 100 % for ever, so it is excluded, with this reason.
    prod_x_dist: cross prod, distance { ignore_bins load_d1 = binsof(prod.ldur) && binsof(distance.d1); }
  endgroup
  cg_alu_a cov_alu_a = new;

  // the same for the address of a load or store
  covergroup cg_addr @(posedge clk iff (!rst && use_a == ADDRESS));
    prod: coverpoint prod_a { bins addi = {ADDI}; bins adds = {ADDS}; bins subs = {SUBS}; bins ldur = {LDUR}; }
    distance: coverpoint dist_a { bins d1 = {1}; bins d2 = {2}; }
    // LDUR at distance 1 cannot happen: the interlock inserts a bubble. An impossible bin
    // would keep coverage below 100 % for ever, so it is excluded, with this reason.
    prod_x_dist: cross prod, distance { ignore_bins load_d1 = binsof(prod.ldur) && binsof(distance.d1); }
  endgroup
  cg_addr cov_addr = new;

endmodule
bind arm_core cpu_cov u_cov (.*);
