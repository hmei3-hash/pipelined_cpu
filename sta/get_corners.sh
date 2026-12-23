#!/usr/bin/env bash
# SKY130 liberty files for three corners (127 MB download, 37 MB kept in ./lib).
set -euo pipefail; cd "$(dirname "$0")"; mkdir -p lib
[ "$(ls lib/*.lib 2>/dev/null | wc -l)" = 3 ] && { echo "already there"; exit; }
command -v zstd >/dev/null || sudo apt-get install -y zstd
curl -fL -o lib/hd.tar.zst https://github.com/fossi-foundation/ciel-releases/releases/download/sky130-0fe599b2afb6708d281543108caf8310912f54af/sky130_fd_sc_hd.tar.zst
echo "0612e9d8f5bab0a9d44fc429e31920302ef483b3e7832639fc23442970384013  lib/hd.tar.zst" | sha256sum -c
D=sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__
tar --zstd -xf lib/hd.tar.zst -C lib --strip-components=4 ${D}ss_100C_1v60.lib ${D}tt_025C_1v80.lib ${D}ff_n40C_1v95.lib
rm lib/hd.tar.zst; ls -la lib
