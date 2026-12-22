#!/usr/bin/env bash
# Verilator 5.054 next to Ubuntu's 5.020, without root, for covergroups. About 1.6 GB on disk.
set -euo pipefail
D=${SV_TOOLS:-$HOME/.cache/sv-tools}; mkdir -p "$D"; cd "$D"
if [ ! -x bin/micromamba ]; then
  curl -fsSL -o m.tar.bz2 https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.10.0-1.tar.bz2
  echo "ac4e93e4e20c41525042e7c789efc6a3a615a954dfed52afebe83ddafe4199ad  m.tar.bz2" | sha256sum -c
  python3 -c "import tarfile; tarfile.open('m.tar.bz2').extract('bin/micromamba', '.', filter='data')"; rm m.tar.bz2
fi
[ -x root/envs/sv/bin/verilator ] || ./bin/micromamba create -y -q -r "$D/root" -n sv -c conda-forge verilator=5.054 gxx_linux-64 make z3-solver ccache
"$D/root/envs/sv/bin/verilator" --version
