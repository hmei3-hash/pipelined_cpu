// tb_gls.sv -- gate-level simulation harness for power: runs the synthesized
// netlist for a fixed number of cycles, dumps data memory for checking, and
// each cell model reports its output toggle count at $finish.
// plusargs: +prog=<hex> +cycles=N +mem=<file>
`timescale 1ns/10ps
module tb_gls;
  logic clk = 1'b0, rst = 1'b1;
  always #5 clk = ~clk;
  logic [63:0] imem_addr, dmem_addr, dmem_wdata, dmem_rdata;
  logic [31:0] imem_rdata;
  logic        dmem_we, dmem_re;
  logic        cm_valid, cm_rf_we, cm_st;
  logic [63:0] cm_pc, cm_wdata, cm_st_addr, cm_st_data;
  logic [31:0] cm_instr;
  logic [4:0]  cm_rd;
  arm_core dut (.*);

  logic [31:0] imem [0:255];
  assign imem_rdata = (imem_addr < 64'd1024) ? imem[imem_addr[9:2]] : 32'h910003FF;
  logic [63:0] dmem [0:127];
  assign dmem_rdata = dmem_re ? dmem[dmem_addr[9:3]] : 64'd0;
  always_ff @(posedge clk) if (!rst && dmem_we) dmem[dmem_addr[9:3]] <= dmem_wdata;

  string prog, mfile; int cycles, mf;
  initial begin
    for (int i = 0; i < 256; i++) imem[i] = 32'h910003FF;
    for (int i = 0; i < 128; i++) dmem[i] = 64'd0;
    if (!$value$plusargs("prog=%s", prog)) $fatal(1, "need +prog");
    if (!$value$plusargs("cycles=%d", cycles)) cycles = 1000;
    if (!$value$plusargs("mem=%s", mfile)) mfile = "gls.mem";
    $readmemh(prog, imem);
    repeat (3) @(posedge clk);
    rst = 1'b0;
    repeat (cycles) @(posedge clk);
    mf = $fopen(mfile, "w");
    for (int m = 0; m < 128; m++) $fwrite(mf, "M%0d %016h\n", m*8, dmem[m]);
    $fclose(mf);
    $finish;
  end
endmodule
