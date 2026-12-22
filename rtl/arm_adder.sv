// arm_adder.sv -- W-bit adder with selectable architecture
//   KIND 0 : behavioral '+'  (left to the synthesis tool; Yosys -> ripple-like)
//   KIND 1 : Sklansky parallel prefix  (log2 W levels, min cells, high fanout)
//   KIND 2 : Kogge-Stone parallel prefix (log2 W levels, fanout 2, most wires)
`timescale 1ns/10ps
module arm_adder #(
  parameter int W    = 64,
  parameter int KIND = 0
)(
  input  logic [W-1:0] a, b,
  input  logic         cin,
  output logic [W-1:0] sum,
  output logic         cout
);
  localparam int L = $clog2(W);
  generate
    if (KIND == 0) begin : g_beh
      assign {cout, sum} = {1'b0, a} + {1'b0, b} + {{W{1'b0}}, cin};
    end else begin : g_prefix
      logic [W-1:0] p0, g0, gg, pp, ng, np;
      always_comb begin
        p0 = a ^ b;
        g0 = a & b;
        gg = g0;
        gg[0] = g0[0] | (p0[0] & cin);      // fold carry-in into bit 0
        pp = p0;
        for (int k = 0; k < L; k++) begin
          ng = gg; np = pp;
          for (int i = 0; i < W; i++) begin
            if (KIND == 2) begin                      // Kogge-Stone
              if (i >= (1 << k)) begin
                ng[i] = gg[i] | (pp[i] & gg[i - (1 << k)]);
                np[i] = pp[i] & pp[i - (1 << k)];
              end
            end else begin                            // Sklansky
              if (((i >> k) & 1) == 1) begin
                ng[i] = gg[i] | (pp[i] & gg[((i >> k) << k) - 1]);
                np[i] = pp[i] & pp[((i >> k) << k) - 1];
              end
            end
          end
          gg = ng; pp = np;
        end
        sum  = p0 ^ {gg[W-2:0], cin};
        cout = gg[W-1];
      end
    end
  endgenerate
endmodule
