#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
case "${1:-}" in
  run)
    export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
    for i in {1..90}; do
        if test -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY"; then break; fi
        sleep 1
    done
    test -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" || exit 1
    export QT_QPA_PLATFORM=wayland
    exec python3 -B pi_station.py run ;;
  relay|show)
    systemctl --user start arborescence.service
    for i in {1..60}; do
        if test -S "$XDG_RUNTIME_DIR/arborescence.sock"; then break; fi
        sleep .15
    done
    exec python3 -B pi_station.py "$1" ;;
  *) exit 2 ;;
esac
