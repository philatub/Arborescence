#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "${1-linux}" in
  linux)
    "${GLSLANG:-glslangValidator}" -V convert.comp -o convert.spv
    "${GLSLANG:-glslangValidator}" -V camera.comp -o camera.spv
    "${CC:-cc}" -std=c11 -O3 -Wall -Wextra -fPIC -shared convert.c -o convert.so -l:libvulkan.so.1
    ;;
  windows)
    # Cross compilation with zig cc. Only the loader supplied by Windows' GPU driver is needed.
    temp=$(mktemp -d)
    trap 'rm -f "$temp/vulkan-1.def" "$temp/vulkan.lib"; rmdir "$temp"' EXIT
    { echo 'LIBRARY vulkan-1.dll'; echo EXPORTS
      grep -oE 'vk[A-Z][A-Za-z0-9]+' convert.c present.h | sed -E "s/^[^:]+://; /vkCreateWaylandSurfaceKHR/d" | sort -u
    } > "$temp/vulkan-1.def"
    "${PYTHON:-python3}" -m ziglang dlltool -m i386:x86-64 -d "$temp/vulkan-1.def" -l "$temp/vulkan.lib"
    "${PYTHON:-python3}" -m ziglang cc -target x86_64-windows-gnu -std=c11 -O3 -Wall -shared \
      -I"${VULKAN_HEADERS:?Path containing vulkan/vulkan_core.h}" convert.c "$temp/vulkan.lib" -o convert.dll
    ;;
  *) exit 2 ;;
esac
