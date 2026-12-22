#!/usr/bin/env bash
# Download the SkyWater sky130_fd_sc_hd typical-corner liberty file and build the filtered copy.
set -euo pipefail
cd "$(dirname "$0")"
curl -sSfL -o sky130_fd_sc_hd__tt_025C_1v80.lib \
  https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/master/flow/platforms/sky130hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
python3 filter_lib.py sky130_fd_sc_hd__tt_025C_1v80.lib sky130_hd_tt_filtered.lib
