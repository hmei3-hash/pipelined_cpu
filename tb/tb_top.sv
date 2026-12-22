// tb_top.sv -- self-checking harness: memories, commit-trace dump, perf counters
// plusargs: +prog=<hex> +trace=<file> +state=<file> +perf=<file> [+maxcycles=N]
`timescale 1ns/10ps
module tb_top #(
  parameter int BR_STAGE     = 1,
  parameter bit RF_COMB_FWD  = 1'b1,
  parameter bit REDIRECT_REG = 1'b0,
  parameter int BTB_ENTRIES  = 0,
  parameter int ADDER        = 0,
  parameter bit PRECOMP_TGT  = 1'b0,
  parameter bit FWD_PRESEL   = 1'b0
)();
  logic clk = 1'b0, rst = 1'b1;
  always #5 clk = ~clk;

  logic [63:0] imem_addr, dmem_addr, dmem_wdata, dmem_rdata;
  logic [31:0] imem_rdata;
  logic        dmem_we, dmem_re;
  logic        cm_valid, cm_rf_we, cm_st;
  logic [63:0] cm_pc, cm_wdata, cm_st_addr, cm_st_data;
  logic [31:0] cm_instr;
  logic [4:0]  cm_rd;

  arm_core #(.BR_STAGE(BR_STAGE), .RF_COMB_FWD(RF_COMB_FWD),
             .REDIRECT_REG(REDIRECT_REG), .BTB_ENTRIES(BTB_ENTRIES),
             .ADDER(ADDER), .PRECOMP_TGT(PRECOMP_TGT), .FWD_PRESEL(FWD_PRESEL)) dut (.*);

  // ---- instruction memory: 1 KB, combinational ----
  logic [31:0] imem [0:255];
  assign imem_rdata = (imem_addr < 64'd1024) ? imem[imem_addr[9:2]] : 32'h910003FF; // NOP past end

  // ---- data memory: 1 KB, 8-byte accesses, comb read, posedge write ----
  logic [63:0] dmem [0:127];
  assign dmem_rdata = dmem_re ? dmem[dmem_addr[9:3]] : 64'd0;
  always_ff @(posedge clk) begin
    if (!rst && (dmem_we || dmem_re)) begin
      if (dmem_addr[2:0] != 3'b000 || dmem_addr >= 64'd1024)
        $error("bad dmem access addr=%h", dmem_addr);
    end
    if (!rst && dmem_we) dmem[dmem_addr[9:3]] <= dmem_wdata;
  end

  string prog, tfile, sfile, pfile;
  int    tf, sf, pf, maxcycles;
  longint unsigned cyc, halt_cyc;
  bit    halted;

  initial begin
    for (int i = 0; i < 256; i++) imem[i] = 32'h910003FF;
    for (int i = 0; i < 128; i++) dmem[i] = 64'd0;
    if (!$value$plusargs("prog=%s", prog))  $fatal(1, "need +prog");
    if (!$value$plusargs("trace=%s", tfile)) tfile = "rtl.trace";
    if (!$value$plusargs("state=%s", sfile)) sfile = "rtl.state";
    if (!$value$plusargs("perf=%s", pfile))  pfile = "rtl.perf";
    if (!$value$plusargs("maxcycles=%d", maxcycles)) maxcycles = 200000;
    $readmemh(prog, imem);
    tf = $fopen(tfile, "w");
    repeat (3) @(posedge clk);
    rst = 1'b0;
  end

  always @(posedge clk) begin
    if (rst) begin cyc <= 0; halted <= 0; end
    else begin
      cyc <= cyc + 1;
      if (cm_valid && !halted) begin
        $fwrite(tf, "%016h %08h %0d %02d %016h %0d %016h %016h\n",
                cm_pc, cm_instr, cm_rf_we, cm_rf_we ? cm_rd : 5'd0,
                cm_rf_we ? cm_wdata : 64'd0, cm_st,
                cm_st ? cm_st_addr : 64'd0, cm_st ? cm_st_data : 64'd0);
        if (cm_instr == 32'h14000000) begin   // "B #0" = HALT
          halted   <= 1'b1;
          halt_cyc <= cyc;
        end
      end
      if (halted) finish_sim();
      if (cyc > maxcycles) begin
        $display("TIMEOUT after %0d cycles", cyc);
        finish_sim();
      end
    end
  end

  task automatic finish_sim();
    $fclose(tf);
    sf = $fopen(sfile, "w");
    for (int r = 0; r < 31; r++) $fwrite(sf, "X%0d %016h\n", r, dut.rf[r]);
    for (int m = 0; m < 128; m++) $fwrite(sf, "M%0d %016h\n", m*8, dmem[m]);
    $fclose(sf);
    pf = $fopen(pfile, "w");
    // cycles measured from reset release to HALT commit (inclusive)
    $fwrite(pf, "cycles %0d\ninstret %0d\nstall_loaduse %0d\nstall_branch %0d\nsquashed %0d\nbtb_pred_taken %0d\nbranches %0d\nfwd_from_mem %0d\nfwd_from_wb %0d\n",
            halted ? halt_cyc + 1 : cyc, dut.pc_instret, dut.pc_stall_lu, dut.pc_stall_br,
            dut.pc_squash, dut.pc_btb_pred, dut.pc_br, dut.pc_fwd_mem, dut.pc_fwd_wb);
    $fclose(pf);
    $finish;
  endtask
endmodule
