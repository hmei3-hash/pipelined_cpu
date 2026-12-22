// tb_adder.sv -- unit test: every adder architecture vs. reference '+'
`timescale 1ns/10ps
module tb_adder;
  logic [63:0] a, b; logic cin;
  logic [63:0] s0, s1, s2; logic c0, c1, c2;
  arm_adder #(.W(64), .KIND(0)) u0 (.a, .b, .cin, .sum(s0), .cout(c0));
  arm_adder #(.W(64), .KIND(1)) u1 (.a, .b, .cin, .sum(s1), .cout(c1));
  arm_adder #(.W(64), .KIND(2)) u2 (.a, .b, .cin, .sum(s2), .cout(c2));
  logic [64:0] ref_s;
  int errs = 0;
  task automatic check();
    #1;
    ref_s = {1'b0, a} + {1'b0, b} + {64'd0, cin};
    if ({c0, s0} !== ref_s || {c1, s1} !== ref_s || {c2, s2} !== ref_s) begin
      errs++; $display("MISMATCH a=%h b=%h cin=%b", a, b, cin);
    end
  endtask
  initial begin
    // directed corners: full carry propagation, alternating patterns
    a = '1; b = 64'd0; cin = 1; check();
    a = '1; b = 64'd1; cin = 0; check();
    a = '1; b = '1;    cin = 1; check();
    a = 64'h5555_5555_5555_5555; b = 64'hAAAA_AAAA_AAAA_AAAA; cin = 1; check();
    a = 64'h8000_0000_0000_0000; b = 64'h8000_0000_0000_0000; cin = 0; check();
    for (int k = 0; k < 64; k++) begin a = (64'd1 << k) - 1; b = 64'd1; cin = 0; check(); end
    repeat (200000) begin
      a = {$urandom, $urandom}; b = {$urandom, $urandom}; cin = $urandom;
      if ($urandom % 4 == 0) b = ~a;          // long propagate chains
      check();
    end
    $display("adder unit test: %0d errors", errs);
    $finish;
  end
endmodule
