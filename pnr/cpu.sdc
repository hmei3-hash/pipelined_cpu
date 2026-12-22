# Timing constraints of arm_core. Times are in ns.

set period      5.0  ;# 200 MHz
set uncertainty 0.25 ;# 5% of the period for jitter and skew
set hold_unc    0.05 ;# same clock edge, so less margin
set imem_delay  1.0  ;# instruction arrives 1 ns after the edge
set dmem_delay  1.0  ;# load data arrives 1 ns after the edge
set out_delay   1.0  ;# time left for the memory setup
set out_load    0.02 ;# pF, a few cells plus wire

# A config can override the period:  export CLK_PERIOD = 4.5
if { [info exists ::env(CLK_PERIOD)] } { set period $::env(CLK_PERIOD) }

create_clock -name clk -period $period [get_ports clk]
set_clock_uncertainty -setup $uncertainty [get_clocks clk]
set_clock_uncertainty -hold  $hold_unc    [get_clocks clk]

set_input_delay  $imem_delay -clock clk [get_ports imem_rdata*]
set_input_delay  $dmem_delay -clock clk [get_ports dmem_rdata*]
set_output_delay $out_delay  -clock clk [all_outputs]
set_load $out_load [all_outputs]

# rst is synchronous, so it is timed like any other input
set_input_delay 1.0 -clock clk [get_ports rst]
