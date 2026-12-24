#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
dest=build/wl
mkdir -p "$dest"
prefix="${ARBO_WL_PREFIX:-/usr}"
if test -x build/wldeps/usr/bin/wayland-scanner && test -z "${ARBO_WL_PREFIX:-}"; then
    prefix="$PWD/build/wldeps/usr"
fi
for name in xdg-shell/xdg-shell linux-dmabuf/linux-dmabuf-v1 presentation-time/presentation-time; do
    xml="$prefix/share/wayland-protocols/stable/$name.xml"
    base="$dest/${name##*/}"
    "$prefix/bin/wayland-scanner" client-header "$xml" "$base.h"
    "$prefix/bin/wayland-scanner" private-code "$xml" "$base.c"
done
cc -std=gnu11 -O3 -mcpu=cortex-a72 -Wall -Wextra -Wno-unused-parameter \
    -fPIC -shared -I"$prefix/include" -I"$dest" -I/usr/include/libdrm \
    pi/wayland.c "$dest"/{xdg-shell,linux-dmabuf-v1,presentation-time}.c \
    -l:libwayland-client.so.0 -o build/wayland.next.so
mv build/wayland.next.so build/wayland.so
