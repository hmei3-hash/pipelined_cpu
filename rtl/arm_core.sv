// =============================================================================
// arm_core.sv -- parameterized 5-stage pipelined LEGv8-subset core
//
// Stages : IF -> RF -> EX -> MEM -> WB   (pipeline registers R1..R4)
// ISA    : ADDI ADDS SUBS LDUR STUR B BL BR CBZ B.LT  (EE469 course subset)
//          * 1 architectural branch delay slot (course ISA semantics)
//          * BL link value = PC+4 (course ISA semantics)
//          * X31 reads as zero, writes are discarded
//
// Micro-architecture knobs (the design-space being explored):
//   BR_STAGE     0 : branches resolved in RF  (0 taken-penalty thanks to slot)
//                1 : branches resolved in EX  (1-cycle penalty on mispredict)
//   RF_COMB_FWD  (BR_STAGE=0 only)
//                1 : forward EX ALU result / MEM load data combinationally
//                    into the RF branch comparator (Lab-4 style, long path)
//                0 : only forward from flops; interlock (stall) otherwise
//   REDIRECT_REG (BR_STAGE=1 only)
//                1 : register the redirect decision (cuts EX->PC path,
//                    adds 1 cycle to the mispredict penalty)
//   ADDER        adder architecture for every 64-bit add (see arm_adder.sv)
//   PRECOMP_TGT  1 : branch target, PC+4, PC+8 computed in RF and registered
//                    into R2 (moves two adders out of the EX critical path)
//   FWD_PRESEL   1 : forwarding comparators moved to RF; EX sees registered
//                    one-hot selects (removes ~5 gate levels from EX)
//   BTB_ENTRIES  0 : static predict-not-taken
//                N : N-entry direct-mapped BTB + 2-bit counters (BR_STAGE=1)
//
// Hazards handled in hardware (no compiler NOPs required):
//   * load-use interlock (1 bubble)
//   * EX<-MEM / EX<-WB forwarding, RF write-before-read bypass
//   * RF-branch operand/flag interlocks (BR_STAGE=0)
//   * wrong-path squash after mispredicted branches (BR_STAGE=1)
// =============================================================================
`timescale 1ns/10ps
package arm_pkg;
  typedef struct packed {
    logic is_addi, is_adds, is_subs, is_ldur, is_stur;
    logic is_b, is_bl, is_br, is_cbz, is_blt, is_brn;  // is_brn: any branch
    logic use_a, use_b, we, set_flags;
    logic [4:0] ra, rb, wr;
  } dec_t;
endpackage

// Instruction decoder (purely combinational)
module arm_decode (
  input  logic [31:0]       i,
  output arm_pkg::dec_t     d
);
  always_comb begin
    d = '0;
    d.is_addi = (i[31:22] == 10'b1001000100);
    d.is_adds = (i[31:21] == 11'b10101011000);
    d.is_subs = (i[31:21] == 11'b11101011000);
    d.is_ldur = (i[31:21] == 11'b11111000010);
    d.is_stur = (i[31:21] == 11'b11111000000);
    d.is_b    = (i[31:26] == 6'b000101);
    d.is_bl   = (i[31:26] == 6'b100101);
    d.is_br   = (i[31:21] == 11'b11010110000);
    d.is_cbz  = (i[31:24] == 8'b10110100);
    d.is_blt  = (i[31:24] == 8'b01010100) && (i[4:0] == 5'b01011);
    d.is_brn  = d.is_b | d.is_bl | d.is_br | d.is_cbz | d.is_blt;
    d.ra      = i[9:5];
    // second source: Rm for R-type, Rt (= bits 4:0) for STUR/CBZ/BR
    d.rb      = (d.is_adds | d.is_subs) ? i[20:16] : i[4:0];
    d.use_a   = d.is_addi | d.is_adds | d.is_subs | d.is_ldur | d.is_stur;
    d.use_b   = d.is_adds | d.is_subs | d.is_stur | d.is_cbz | d.is_br;
    d.wr      = d.is_bl ? 5'd30 : i[4:0];
    d.we      = (d.is_addi | d.is_adds | d.is_subs | d.is_ldur | d.is_bl) && (d.wr != 5'd31);
    d.set_flags = d.is_adds | d.is_subs;
  end
endmodule

module arm_core #(
  parameter int BR_STAGE     = 1,
  parameter bit RF_COMB_FWD  = 1'b1,
  parameter bit REDIRECT_REG = 1'b0,
  parameter int BTB_ENTRIES  = 0,
  parameter int ADDER        = 0,    // 0 '+', 1 Sklansky, 2 Kogge-Stone (arm_adder.sv)
  parameter bit PRECOMP_TGT  = 1'b0, // compute branch target / PC+4 / PC+8 in RF
  parameter bit FWD_PRESEL   = 1'b0, // pre-decode EX bypass selects in RF (flop-driven mux)
  parameter int IMEM_AW      = 10,   // byte-address bits of instruction space
  parameter bit TRACE        = 1'b1  // keep commit-trace ports (0 for synthesis)
)(
  input  logic        clk,
  input  logic        rst,
  // instruction memory (combinational read)
  output logic [63:0] imem_addr,
  input  logic [31:0] imem_rdata,
  // data memory (combinational read, write on posedge)
  output logic [63:0] dmem_addr,
  output logic        dmem_we,
  output logic        dmem_re,
  output logic [63:0] dmem_wdata,
  input  logic [63:0] dmem_rdata,
  // commit trace (WB stage)
  output logic        cm_valid,
  output logic [63:0] cm_pc,
  output logic [31:0] cm_instr,
  output logic        cm_rf_we,
  output logic [4:0]  cm_rd,
  output logic [63:0] cm_wdata,
  output logic        cm_st,
  output logic [63:0] cm_st_addr,
  output logic [63:0] cm_st_data
);

  localparam logic [4:0] XZR = 5'd31;

  // ---------------------------------------------------------------------------
  // Pipeline state
  // ---------------------------------------------------------------------------
  // IF
  logic [63:0] pc_q, pc_n;
  // R1 : IF/RF
  logic        r1_v;
  logic        r1_pred;            // BTB redirected the fetch that followed this instr
  logic [63:0] r1_pc;
  logic [31:0] r1_ir;
  // R2 : RF/EX
  logic        r2_v;
  logic [63:0] r2_pc;
  logic [31:0] r2_ir;
  arm_pkg::dec_t        r2_d;
  logic [63:0] r2_a, r2_b;          // register values read in RF
  logic [63:0] r2_tgt, r2_pc4, r2_pc8;  // precomputed in RF (PRECOMP_TGT)
  logic        r2_fa_mem, r2_fa_wb, r2_fb_mem, r2_fb_wb;  // pre-decoded bypass selects
  // R3 : EX/MEM
  logic        r3_v, r3_we, r3_ld, r3_st;
  logic [4:0]  r3_wr;
  logic [63:0] r3_res, r3_sd, r3_pc;
  logic [31:0] r3_ir;
  // R4 : MEM/WB
  logic        r4_v, r4_we, r4_ld, r4_st;
  logic [4:0]  r4_wr;
  logic [63:0] r4_res, r4_md, r4_pc, r4_sa, r4_sd;
  logic [31:0] r4_ir;
  // architectural flags NZCV, written in EX
  logic [3:0]  flags_q;

  // ---------------------------------------------------------------------------
  // Register file : 31 x 64, written in WB, write-before-read bypass in RF
  // ---------------------------------------------------------------------------
  logic [63:0] rf [0:30];
  logic [63:0] wb_data;
  logic        wb_we;
  assign wb_data = r4_ld ? r4_md : r4_res;
  assign wb_we   = r4_v & r4_we;

  always_ff @(posedge clk) begin
    if (wb_we) rf[r4_wr] <= wb_data;
  end


  // ---------------------------------------------------------------------------
  // RF stage
  // ---------------------------------------------------------------------------
  arm_pkg::dec_t        d1;
  logic [63:0] rf_a, rf_b;
  arm_decode u_dec_rf (.i(r1_ir), .d(d1));
  // read ports with write-before-read bypass from WB
  always_comb begin
    if (d1.ra == XZR)                 rf_a = 64'd0;
    else if (wb_we && r4_wr == d1.ra) rf_a = wb_data;   // bypass
    else                              rf_a = rf[d1.ra];
    if (d1.rb == XZR)                 rf_b = 64'd0;
    else if (wb_we && r4_wr == d1.rb) rf_b = wb_data;   // bypass
    else                              rf_b = rf[d1.rb];
  end

  // ---------------------------------------------------------------------------
  // EX stage : forwarding, ALU, flags
  // ---------------------------------------------------------------------------
  logic [63:0] ex_a, ex_b, alu_b, alu_res, ex_res;
  logic [64:0] sum;
  logic [3:0]  alu_flags;               // {N,Z,C,V}
  logic        ex_sub;

  // Pre-decoded selects (computed in RF against the instructions that will be
  // in MEM / WB when this one reaches EX: today's R2 and R3).
  logic pa_mem, pa_wb, pb_mem, pb_wb;
  assign pa_mem = r2_v && r2_d.we && (r2_d.wr == d1.ra);
  assign pa_wb  = !pa_mem && r3_v && r3_we && (r3_wr == d1.ra);
  assign pb_mem = r2_v && r2_d.we && (r2_d.wr == d1.rb);
  assign pb_wb  = !pb_mem && r3_v && r3_we && (r3_wr == d1.rb);

  generate
    if (FWD_PRESEL) begin : g_fwd_pre
      always_comb begin
        ex_a = r2_fa_mem ? r3_res : (r2_fa_wb ? wb_data : r2_a);
        ex_b = r2_fb_mem ? r3_res : (r2_fb_wb ? wb_data : r2_b);
      end
    end else begin : g_fwd_cmp
      always_comb begin
        // operand A
        if (r3_v && r3_we && r3_wr == r2_d.ra)      ex_a = r3_res;
        else if (r4_v && r4_we && r4_wr == r2_d.ra) ex_a = wb_data;
        else                                        ex_a = r2_a;
        // operand B (also STUR data, CBZ/BR operand)
        if (r3_v && r3_we && r3_wr == r2_d.rb)      ex_b = r3_res;
        else if (r4_v && r4_we && r4_wr == r2_d.rb) ex_b = wb_data;
        else                                        ex_b = r2_b;
      end
    end
  endgenerate

  arm_adder #(.W(64), .KIND(ADDER)) u_alu_add (
    .a(ex_a), .b(ex_sub ? ~alu_b : alu_b), .cin(ex_sub), .sum(sum[63:0]), .cout(sum[64]));

  always_comb begin
    ex_sub = r2_d.is_subs;
    if (r2_d.is_addi)                       alu_b = {52'd0, r2_ir[21:10]};
    else if (r2_d.is_ldur | r2_d.is_stur)   alu_b = {{55{r2_ir[20]}}, r2_ir[20:12]};
    else                                    alu_b = ex_b;
  end

  always_comb begin
    alu_res  = sum[63:0];
    alu_flags[3] = alu_res[63];                                   // N
    alu_flags[2] = (alu_res == 64'd0);                            // Z
    alu_flags[1] = sum[64];                                       // C
    alu_flags[0] = (ex_a[63] == (alu_b[63] ^ ex_sub)) &&
                   (alu_res[63] != ex_a[63]);                     // V
    ex_res   = r2_d.is_bl ? ex_pc4 : alu_res;
  end

  // ---------------------------------------------------------------------------
  // Branch target computation (shared helper)
  // ---------------------------------------------------------------------------
  function automatic logic [63:0] br_offset(input logic [31:0] i, input logic uncond);
    if (uncond) br_offset = {{36{i[25]}}, i[25:0], 2'b00};
    else        br_offset = {{43{i[23]}}, i[23:5], 2'b00};
  endfunction

  // ---------------------------------------------------------------------------
  // Address adders: IF incrementer, RF target/PC+4/PC+8, optional EX copies
  // ---------------------------------------------------------------------------
  logic [63:0] if_pc4, rf_tgt, rf_pc4, rf_pc8, ex_tgt, ex_pc4, ex_pc8;
  arm_adder #(.W(64), .KIND(ADDER)) u_if_inc (.a(pc_q),  .b(64'd4), .cin(1'b0), .sum(if_pc4), .cout());
  arm_adder #(.W(64), .KIND(ADDER)) u_rf_tgt (.a(r1_pc), .b(br_offset(r1_ir, d1.is_b | d1.is_bl)),
                                             .cin(1'b0), .sum(rf_tgt), .cout());
  arm_adder #(.W(64), .KIND(ADDER)) u_rf_pc4 (.a(r1_pc), .b(64'd4), .cin(1'b0), .sum(rf_pc4), .cout());
  generate
    if (PRECOMP_TGT) begin : g_pre
      arm_adder #(.W(64), .KIND(ADDER)) u_rf_pc8 (.a(r1_pc), .b(64'd8), .cin(1'b0), .sum(rf_pc8), .cout());
      assign ex_tgt = r2_tgt;
      assign ex_pc4 = r2_pc4;
      assign ex_pc8 = r2_pc8;
    end else begin : g_nopre
      assign rf_pc8 = '0;
      arm_adder #(.W(64), .KIND(ADDER)) u_ex_tgt (.a(r2_pc), .b(br_offset(r2_ir, r2_d.is_b | r2_d.is_bl)),
                                                 .cin(1'b0), .sum(ex_tgt), .cout());
      arm_adder #(.W(64), .KIND(ADDER)) u_ex_pc4 (.a(r2_pc), .b(64'd4), .cin(1'b0), .sum(ex_pc4), .cout());
      arm_adder #(.W(64), .KIND(ADDER)) u_ex_pc8 (.a(r2_pc), .b(64'd8), .cin(1'b0), .sum(ex_pc8), .cout());
    end
  endgenerate

  // ---------------------------------------------------------------------------
  // Hazard detection
  // ---------------------------------------------------------------------------
  logic load_use, br_hazard, stall;
  logic r1_reads_a, r1_reads_b;
  assign r1_reads_a = r1_v & d1.use_a;
  assign r1_reads_b = r1_v & d1.use_b;

  // classic load-use: load in EX, dependent instruction in RF
  assign load_use = r2_v && r2_d.is_ldur && r2_d.we &&
                    ((r1_reads_a && d1.ra == r2_d.wr) ||
                     (r1_reads_b && d1.rb == r2_d.wr));

  // ---------------------------------------------------------------------------
  // Branch resolution
  // ---------------------------------------------------------------------------
  logic        rf_taken;          // BR_STAGE=0: redirect fetch after slot
  logic [63:0] rf_target;
  logic        ex_redirect;       // BR_STAGE=1: squash IF (and R1 if reg'd)
  logic        kill_r1;
  logic [63:0] ex_redirect_pc;
  logic        ex_is_br, ex_taken;
  logic [63:0] ex_next;           // correct PC of the instruction after the slot

  // EX-stage branch evaluation (used for BR_STAGE=1 and for BTB training)
  always_comb begin
    ex_is_br = r2_v && r2_d.is_brn;
    ex_taken = r2_d.is_b | r2_d.is_bl | r2_d.is_br |
               (r2_d.is_cbz && ex_b == 64'd0) |
               (r2_d.is_blt && (flags_q[3] != flags_q[0]));
    if (r2_d.is_br)   ex_next = ex_b;
    else if (ex_taken) ex_next = ex_tgt;
    else               ex_next = ex_pc8;
  end

  generate
    if (BR_STAGE == 0) begin : g_rf_branch
      // ---------------- branch resolved in RF ----------------
      logic        hz_ex, hz_mem;
      logic [63:0] opnd;
      logic [3:0]  fl;
      logic        needs_reg, needs_flags;
      always_comb begin
        needs_reg   = r1_v & (d1.is_cbz | d1.is_br);
        needs_flags = r1_v & d1.is_blt;
        hz_ex  = r2_v && r2_d.we  && (r2_d.wr == d1.rb);
        hz_mem = r3_v && r3_we    && (r3_wr   == d1.rb);
        // operand for CBZ / BR and flags for B.LT.
        // The combinational EX/MEM paths only exist structurally when
        // RF_COMB_FWD=1, so STA never sees them in the interlocked variant.
        if (RF_COMB_FWD) begin
          if (hz_ex)       opnd = ex_res;
          else if (hz_mem) opnd = r3_ld ? dmem_rdata : r3_res;
          else             opnd = rf_b;
          fl = (r2_v && r2_d.set_flags) ? alu_flags : flags_q;
        end else begin
          opnd = hz_mem ? r3_res : rf_b;   // flop output only
          fl   = flags_q;
        end
        // interlocks
        // RF_COMB_FWD=1: a load in EX feeding CBZ/BR is already covered by the
        // generic load-use interlock (use_b=1), so no extra term is needed
        // (found by mutation testing: the extra term was an equivalent mutant).
        if (RF_COMB_FWD)
          br_hazard = 1'b0;
        else
          br_hazard = (needs_reg && (hz_ex || (hz_mem && r3_ld))) ||
                      (needs_flags && r2_v && r2_d.set_flags);
        rf_taken  = !br_hazard && !load_use && r1_v &&
                    (d1.is_b | d1.is_bl | d1.is_br |
                     (d1.is_cbz && opnd == 64'd0) |
                     (d1.is_blt && (fl[3] != fl[0])));
        rf_target = d1.is_br ? opnd : rf_tgt;
      end
      assign ex_redirect    = 1'b0;
      assign kill_r1        = 1'b0;
      assign ex_redirect_pc = '0;
    end else begin : g_ex_branch
      // ---------------- branch resolved in EX ----------------
      assign br_hazard = 1'b0;
      assign rf_taken  = 1'b0;
      assign rf_target = '0;
      if (!REDIRECT_REG) begin : g_direct
        // The instruction currently in IF is the successor of the slot.
        assign ex_redirect    = ex_is_br && (pc_q != ex_next);
        assign kill_r1        = 1'b0;
        assign ex_redirect_pc = ex_next;
      end else begin : g_regd
        // Decision registered; next cycle the slot's successor sits in R1.
        logic        rq_v;
        logic [63:0] rq_next;
        always_ff @(posedge clk) begin
          if (rst) begin rq_v <= 1'b0; rq_next <= '0; end
          else begin     rq_v <= ex_is_br; rq_next <= ex_next; end
        end
        assign ex_redirect    = rq_v && (!r1_v || r1_pc != rq_next);
        assign kill_r1        = ex_redirect;
        assign ex_redirect_pc = rq_next;
      end
    end
  endgenerate

  // A BTB hit on an instruction that is NOT a delay slot is always wrong
  // (e.g. the slot of a BL re-executed after BR X30 returns to PC+4).
  // Detected in RF: the slot of a branch is exactly the instruction behind a
  // branch in EX, so "pred set and no branch in EX" => mispredict.
  logic        nonslot_mp, redirect;
  logic [63:0] redirect_pc;
  assign nonslot_mp  = (BTB_ENTRIES > 0) && (BR_STAGE == 1) &&
                       r1_v && r1_pred && !(r2_v && r2_d.is_brn) && !kill_r1;
  assign redirect    = ex_redirect | nonslot_mp;
  assign redirect_pc = ex_redirect ? ex_redirect_pc : rf_pc4;

  assign stall = (load_use | br_hazard) & ~kill_r1;

  // ---------------------------------------------------------------------------
  // BTB (direct mapped, indexed by delay-slot address, 2-bit counters)
  // ---------------------------------------------------------------------------
  logic        btb_pred;
  logic [63:0] btb_target;
  generate
    if (BTB_ENTRIES > 0 && BR_STAGE == 1) begin : g_btb
      localparam int IW = $clog2(BTB_ENTRIES);
      localparam int TW = IMEM_AW - 2 - IW;       // full tag within imem space
      localparam int AW = IMEM_AW - 2;            // stored target word address
      logic          v   [BTB_ENTRIES];
      logic [TW-1:0] tag [BTB_ENTRIES];
      logic [AW-1:0] tgt [BTB_ENTRIES];
      logic [1:0]    ctr [BTB_ENTRIES];
      logic [IW-1:0] li, ui;
      logic [63:0]   slot_pc;
      logic          uhit;
      assign li         = pc_q[2 +: IW];
      assign btb_pred   = v[li] && tag[li] == pc_q[2+IW +: TW] && ctr[li][1];
      assign btb_target = {{(64-IMEM_AW){1'b0}}, tgt[li], 2'b00};
      assign slot_pc    = ex_pc4;
      assign ui         = slot_pc[2 +: IW];
      assign uhit       = v[ui] && tag[ui] == slot_pc[2+IW +: TW];
      always_ff @(posedge clk) begin
        if (rst) begin
          for (int k = 0; k < BTB_ENTRIES; k++) begin v[k] <= 1'b0; ctr[k] <= 2'b00; end
        end else if (ex_is_br) begin
          if (uhit) begin
            ctr[ui] <= ex_taken ? ((ctr[ui] == 2'b11) ? 2'b11 : ctr[ui] + 2'b01)
                                : ((ctr[ui] == 2'b00) ? 2'b00 : ctr[ui] - 2'b01);
            if (ex_taken) tgt[ui] <= ex_next[2 +: AW];
          end else if (ex_taken) begin
            v[ui]   <= 1'b1;
            tag[ui] <= slot_pc[2+IW +: TW];
            tgt[ui] <= ex_next[2 +: AW];
            ctr[ui] <= 2'b10;
          end
        end
      end
    end else begin : g_nobtb
      assign btb_pred   = 1'b0;
      assign btb_target = '0;
    end
  endgenerate

  // ---------------------------------------------------------------------------
  // Next-PC selection
  // ---------------------------------------------------------------------------
  always_comb begin
    if (redirect)      pc_n = redirect_pc;
    else if (stall)    pc_n = pc_q;
    else if (rf_taken) pc_n = rf_target;
    else if (btb_pred) pc_n = btb_target;
    else               pc_n = if_pc4;
  end
  assign imem_addr = pc_q;

  // ---------------------------------------------------------------------------
  // Pipeline registers
  // ---------------------------------------------------------------------------
  always_ff @(posedge clk) begin
    if (rst) begin
      pc_q <= '0;
      r1_v <= 1'b0; r1_pc <= '0; r1_ir <= '0; r1_pred <= 1'b0;
      r2_v <= 1'b0; r2_d  <= '0; r2_pc <= '0; r2_ir <= '0; r2_a <= '0; r2_b <= '0;
      r2_tgt <= '0; r2_pc4 <= '0; r2_pc8 <= '0;
      r2_fa_mem <= 1'b0; r2_fa_wb <= 1'b0; r2_fb_mem <= 1'b0; r2_fb_wb <= 1'b0;
      r3_v <= 1'b0; r3_we <= 1'b0; r3_ld <= 1'b0; r3_st <= 1'b0;
      r3_wr <= '0; r3_res <= '0; r3_sd <= '0; r3_pc <= '0; r3_ir <= '0;
      r4_v <= 1'b0; r4_we <= 1'b0; r4_ld <= 1'b0; r4_st <= 1'b0;
      r4_wr <= '0; r4_res <= '0; r4_md <= '0; r4_pc <= '0; r4_ir <= '0;
      r4_sa <= '0; r4_sd <= '0;
      flags_q <= 4'b0000;
    end else begin
      pc_q <= pc_n;

      // R1 (IF/RF)
      if (kill_r1)       r1_v <= 1'b0;                 // registered redirect: kill R1
      else if (stall)  begin if (nonslot_mp) r1_pred <= 1'b0; end   // hold
      else if (redirect) r1_v <= 1'b0;                 // squash the IF instruction
      else begin
        r1_v <= 1'b1; r1_pc <= pc_q; r1_ir <= imem_rdata; r1_pred <= btb_pred;
      end

      // R2 (RF/EX)
      if (stall || kill_r1 || !r1_v) begin
        r2_v <= 1'b0; r2_d <= '0;   // bypass selects need no clear: r2_v gates all effects
      end else begin
        r2_v <= 1'b1; r2_d <= d1; r2_pc <= r1_pc; r2_ir <= r1_ir;
        r2_a <= rf_a; r2_b <= rf_b;
        r2_tgt <= rf_tgt; r2_pc4 <= rf_pc4; r2_pc8 <= rf_pc8;
        r2_fa_mem <= pa_mem; r2_fa_wb <= pa_wb; r2_fb_mem <= pb_mem; r2_fb_wb <= pb_wb;
      end

      // flags written in EX
      if (r2_v && r2_d.set_flags) flags_q <= alu_flags;

      // R3 (EX/MEM)
      r3_v   <= r2_v;
      r3_we  <= r2_v & r2_d.we;
      r3_ld  <= r2_v & r2_d.is_ldur;
      r3_st  <= r2_v & r2_d.is_stur;
      r3_wr  <= r2_d.wr;
      r3_res <= ex_res;
      r3_sd  <= ex_b;
      r3_pc  <= r2_pc;
      r3_ir  <= r2_ir;

      // R4 (MEM/WB)
      r4_v   <= r3_v;
      r4_we  <= r3_we;
      r4_ld  <= r3_ld;
      r4_st  <= r3_st;
      r4_wr  <= r3_wr;
      r4_res <= r3_res;
      r4_md  <= dmem_rdata;
      r4_pc  <= r3_pc;
      r4_ir  <= r3_ir;
      r4_sa  <= r3_res;
      r4_sd  <= r3_sd;
    end
  end

  // MEM stage
  assign dmem_addr  = r3_res;
  assign dmem_we    = r3_st;
  assign dmem_re    = r3_ld;
  assign dmem_wdata = r3_sd;

  // ---------------------------------------------------------------------------
  // Commit trace
  // ---------------------------------------------------------------------------
  assign cm_valid   = TRACE & r4_v;
  assign cm_pc      = TRACE ? r4_pc : '0;
  assign cm_instr   = TRACE ? r4_ir : '0;
  assign cm_rf_we   = TRACE & wb_we;
  assign cm_rd      = TRACE ? r4_wr : '0;
  assign cm_wdata   = TRACE ? wb_data : '0;
  assign cm_st      = TRACE & r4_v & r4_st;
  assign cm_st_addr = TRACE ? r4_sa : '0;
  assign cm_st_data = TRACE ? r4_sd : '0;

`ifndef SYNTHESIS
  arm_pkg::dec_t d3, d4;
  arm_decode u_dec_r3 (.i(r3_ir), .d(d3));
  arm_decode u_dec_r4 (.i(r4_ir), .d(d4));
  // ---------------------------------------------------------------------------
  // Performance counters + assertions (simulation only)
  // ---------------------------------------------------------------------------
  longint unsigned pc_cycles, pc_instret, pc_stall_lu, pc_stall_br,
                   pc_squash, pc_btb_pred, pc_br, pc_fwd_mem, pc_fwd_wb;
  always_ff @(posedge clk) begin
    if (rst) begin
      pc_cycles <= 0; pc_instret <= 0; pc_stall_lu <= 0; pc_stall_br <= 0;
      pc_squash <= 0; pc_btb_pred <= 0; pc_br <= 0; pc_fwd_mem <= 0; pc_fwd_wb <= 0;
    end else begin
      pc_cycles <= pc_cycles + 1;
      if (r4_v)                         pc_instret  <= pc_instret + 1;
      if (load_use && !kill_r1)         pc_stall_lu <= pc_stall_lu + 1;
      if (br_hazard && !load_use)       pc_stall_br <= pc_stall_br + 1;
      if (redirect)                     pc_squash   <= pc_squash + (kill_r1 ? 2 : 1);
      if (btb_pred && !stall && !redirect) pc_btb_pred <= pc_btb_pred + 1;
      if (r4_v && d4.is_brn) pc_br <= pc_br + 1;
      if (r2_v && ((r2_d.use_a && r3_v && r3_we && r3_wr == r2_d.ra) ||
                   (r2_d.use_b && r3_v && r3_we && r3_wr == r2_d.rb)))
        pc_fwd_mem <= pc_fwd_mem + 1;
      if (r2_v && ((r2_d.use_a && !(r3_v && r3_we && r3_wr == r2_d.ra) && r4_v && r4_we && r4_wr == r2_d.ra) ||
                   (r2_d.use_b && !(r3_v && r3_we && r3_wr == r2_d.rb) && r4_v && r4_we && r4_wr == r2_d.rb)))
        pc_fwd_wb <= pc_fwd_wb + 1;
    end
  end

  // Invariants
  always_ff @(posedge clk) if (!rst) begin
    // a load in MEM must never be forwarded from r3_res into EX (load-use interlock)
    assert (!(r2_v && r3_v && r3_ld && r3_we &&
              ((r2_d.use_a && r3_wr == r2_d.ra) || (r2_d.use_b && r3_wr == r2_d.rb))))
      else $error("load-use interlock failed at pc=%h", r2_pc);
    // stalled cycle must hold the PC
    if (stall && !redirect) assert (pc_n == pc_q) else $error("PC moved during stall");
    // X31 is never written
    assert (!(wb_we && r4_wr == XZR)) else $error("write to XZR");
    // branch in delay slot is illegal in this ISA
    assert (!(r2_v && r2_d.is_brn && r3_v && d3.is_brn))
      else $error("branch in delay slot at pc=%h", r2_pc);
    if (BR_STAGE == 1 && !REDIRECT_REG && ex_is_br)
      assert (r1_v && r1_pc == r2_pc + 64'd4) else $error("slot not in RF behind EX branch");
    if (BR_STAGE == 1 && !REDIRECT_REG)
      assert (!(ex_redirect && stall)) else $error("redirect while slot stalled");
  end
`endif

endmodule
