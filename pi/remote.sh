#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Use only the logged-in user's existing graphical session. Never bypass X access.
if [[ -z "${DISPLAY:-}" && -S /tmp/.X11-unix/X0 ]]; then export DISPLAY=:0; fi
if [[ -z "${WAYLAND_DISPLAY:-}" && -S "/run/user/$(id -u)/wayland-0" ]]; then
  export XDG_RUNTIME_DIR="/run/user/$(id -u)"
  export WAYLAND_DISPLAY=wayland-0
fi
if [[ -z "${WAYLAND_DISPLAY:-}" ]] && ! xrandr --listmonitors >/dev/null 2>&1; then
  export QT_QPA_PLATFORM=offscreen ARBO_NO_SCREEN=1
fi
exec python3 pi_app.py --stdio
