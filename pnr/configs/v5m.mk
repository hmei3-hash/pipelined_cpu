# V5: branch in EX, redirect registered. ADDER 2 = Kogge-Stone, same options as the best point in results/summary.md
export PLATFORM        = sky130hd
export DESIGN_NAME     = arm_core
export DESIGN_NICKNAME = cpu
export VERILOG_FILES   = /repo/rtl/arm_adder.sv /repo/rtl/arm_core.sv
export VERILOG_TOP_PARAMS = BR_STAGE 1 RF_COMB_FWD 1 REDIRECT_REG 1 BTB_ENTRIES 0 ADDER 2 PRECOMP_TGT 1 FWD_PRESEL 1 TRACE 0
export SDC_FILE        = /pnr/cpu.sdc

# How full the core area is, in percent
export CORE_UTILIZATION = 40
# Worst endpoints to repair, in percent. 100 tries all of them and is slow.
export TNS_END_PERCENT  = 100
# Repair setup until 50 ps are left, to cover the change from global to detailed routing.
export SETUP_SLACK_MARGIN = 0.05
