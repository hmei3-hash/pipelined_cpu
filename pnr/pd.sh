#!/usr/bin/env bash
# RTL to GDS for the CPU, with OpenROAD-flow-scripts and SKY130.
#   ./pd.sh run  NAME        full flow for configs/NAME.mk, results in runs/NAME
#   ./pd.sh synth NAME       stop after synthesis (enough for ../sta/sta.sh pre)
#   ./pd.sh gui  NAME [STEP] open the layout: floorplan, place, cts, route, final
#   ./pd.sh report [NAME..]  one line of numbers per run
#   ./pd.sh clean NAME       remove runs/NAME, for example after a config change
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"; source ../tools/orfs.sh
cmd=${1:-help}; name=${2:-}
need() { [ -f "configs/$name.mk" ] || { echo "no configs/$name.mk; there is: $(ls configs | sed 's/.mk$//' | xargs)"; exit 1; }; }
m() { mkdir -p "runs/$name"; orfs -v "$PWD:/pnr" -v "$(readlink -f ..):/repo:ro" -- \
      "make --no-print-directory WORK_HOME=/pnr/runs/$name DESIGN_CONFIG=/pnr/configs/$name.mk $1"; }
case $cmd in
  run|synth) need; mkdir -p runs; t=; [ $cmd = synth ] && t=synth
       echo "log: runs/$name.log  (follow it with: tail -f runs/$name.log)"
       m "$t" >"runs/$name.log" 2>&1 </dev/null || { grep -aE "^\[ERROR|^Error|ERROR:" "runs/$name.log" | sort -u | head || true; echo "failed; the end of runs/$name.log:"; tail -8 "runs/$name.log"; exit 1; }
       [ $cmd = synth ] || ./report.py "runs/$name" ;;
  gui) need; m "gui_${3:-final}" ;;
  report) shift; [ $# -gt 0 ] || set -- $(ls -d runs/*/ | xargs -n1 basename); ./report.py "${@/#/runs/}" ;;
  clean) [ -n "$name" ] && [ -d "runs/$name" ] || { echo "no run called '$name'"; exit 1; }; rm -rf "runs/$name" "runs/$name.log" ;;
  *) sed -n '2,7p' "$0" ;;
esac
