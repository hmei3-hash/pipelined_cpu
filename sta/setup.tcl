# Loads one run in three corners ("scenes" in this OpenSTA version).
set res /repo/pnr/runs/$::env(RUN)/results/sky130hd/cpu/base
set spef {}
foreach {scene lib} {ss ss_100C_1v60 tt tt_025C_1v80 ff ff_n40C_1v95} {
  read_liberty lib/sky130_fd_sc_hd__$lib.lib
}
if { $::env(STAGE) eq "pre" } {
  set lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef
  read_lef $lef/sky130_fd_sc_hd.tlef; read_lef $lef/sky130_fd_sc_hd_merged.lef
  read_verilog $res/1_synth_lec.v; link_design arm_core
} else {
  read_db $res/6_final.odb   ;# the database, because the .v leaves out the antenna diodes
  read_spef -name wires $res/6_final.spef; set spef {-spef wires}
}
foreach {scene lib} {ss ss_100C_1v60 tt tt_025C_1v80 ff ff_n40C_1v95} {
  define_scene $scene -liberty lib/sky130_fd_sc_hd__$lib.lib {*}$spef
}
source /repo/pnr/cpu.sdc
if { $::env(STAGE) eq "post" } { set_propagated_clock [all_clocks] }
if { $::env(SCRIPT) ne "" } { source $::env(SCRIPT) }
