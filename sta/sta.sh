#!/usr/bin/env bash
# Static timing analysis of a ../pnr run in three corners.
#   ./sta.sh pre  v5 [script.tcl]    netlist after synthesis: no wires, ideal clock
#   ./sta.sh post v5 [script.tcl]    netlist after routing: extracted wires, real clock tree
# Default script: report.tcl. With "-" you get an interactive prompt.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"; source ../tools/orfs.sh
stage=${1:?pre or post}; run=${2:?run name}; script=${3:-report.tcl}
R=../pnr/runs/$run/results/sky130hd/cpu/base
[ $stage = pre ] && f=1_synth_lec.v || f=6_final.v
[ -f $R/$f ] || { echo "missing $R/$f. First: cd ../pnr && ./pd.sh $([ $stage = pre ] && echo synth || echo run) $run"; exit 1; }
[ "$(ls lib/*.lib 2>/dev/null | wc -l)" = 3 ] || { echo "first: ./get_corners.sh"; exit 1; }
[ "$script" = - ] && { x=; script=; } || x=-exit
orfs -v "$(readlink -f ..):/repo" -e STAGE=$stage -e RUN=$run -e SCRIPT=$script -- "cd /repo/sta; openroad -no_splash $x setup.tcl"
