# Sourced by the scripts: orfs <mounts> -- <command inside the OpenROAD image>
IMAGE=${IMAGE:-mirror.gcr.io/openroad/orfs@sha256:61fdbf43560c62c5067b209f0c4933f7b1010e581c0f80f843bcb2a82613a3ab}
if docker info >/dev/null 2>&1; then DOCKER=docker; else DOCKER="sudo docker"; fi
orfs() {
  local a=(); while [ "$1" != -- ]; do a+=("$1"); shift; done; shift
  # WSLg / X11, so that the OpenROAD GUI can open a window
  [ -n "${DISPLAY:-}" ] && a+=(-e "DISPLAY=$DISPLAY" -v /tmp/.X11-unix:/tmp/.X11-unix)
  [ -t 0 ] && [ -t 1 ] && a+=(-it)
  $DOCKER run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp "${a[@]}" "$IMAGE" bash -c \
    'source /OpenROAD-flow-scripts/env.sh >/dev/null; cd /OpenROAD-flow-scripts/flow; eval "$0"' "$*"
}
