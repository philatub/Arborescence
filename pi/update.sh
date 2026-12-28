#!/bin/bash
# Called over an authenticated SSH stream with the bundled station archive.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
state="$HOME/.local/state/arborescence"
mkdir -p "$state"
exec 9>"$state/upgrade.lock"
flock -n 9 || exit 1
stage=$(mktemp -d "$state/update.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
files=(pi/{station,remote,installer,update,compile,build-wayland}.sh pi/wayland.c pi_station.py pi_app.py pi_media.py pi_display.py ndi_media.py common.py bridge.py codec.cpp)
# Keep the optional Vulkan adapters in sync on GPU installations. Native
# binaries and their matching shaders ship together in the platform kit.
if test -f vulkan_camera.py && test -f vulkan_display.py; then
    files+=(vulkan_camera.py vulkan_display.py)
fi
tar xf - -C "$stage" --no-same-owner --no-same-permissions "${files[@]}"
function check_idle() {
  printf '%s\n' '{"op":"status"}' | bash pi/remote.sh | python3 -c 'import json,sys; s=json.load(sys.stdin); sys.exit("Arrêter les flux et confirmer les écrans avant de mettre à jour") if s["confirming"] or any(l["active"] for l in s["lanes"]) else None'
}
check_idle
mkdir -p "$stage/build"
cp build/vmx.tar "$stage/build/"
if test -d build/wldeps; then ln -s "$PWD/build/wldeps" "$stage/build/wldeps"; fi
(
  cd "$stage"
  python3 -B -c 'import pi_app,pi_station'
  bash pi/compile.sh
  bash pi/build-wayland.sh
  python3 -B -c 'from common import Codec; from pi_display import library; Codec(1).close(); library()'
)
check_idle
files+=(build/libarbo.so build/wayland.so)
backup="$state/station-$(date +%Y%m%d-%H%M%S).tar"
tar cf "$backup" "${files[@]}"
function rollback() {
  trap - ERR
  systemctl --user stop arborescence.service || true
  tar xf "$backup"
  bash pi/installer.sh
  exit 1
}
trap rollback ERR
systemctl --user stop arborescence.service
for f in "${files[@]}"; do install -m 600 "$stage/$f" "$f.next"; mv "$f.next" "$f"; done
chmod 700 pi/{station,remote,installer,update,compile,build-wayland}.sh
bash pi/installer.sh
sleep 3
check_idle_after_update() {
  printf '%s\n' '{"op":"status"}' | bash pi/remote.sh | python3 -c 'import json,sys; print(json.load(sys.stdin)["version"])'
}
check_idle_after_update
trap - ERR
