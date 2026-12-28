#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/SwiftCache
src=build/vmx-31724bb96530325a989bc157c8e07538d6f1c4db/src
test -e "$src/vmxcodec.cpp" || bash build.sh
flags=(-O3 -std=c++17 -arch arm64 -mmacosx-version-min=14.0 -fdeclspec)
for name in vmxcodec vmxcodec_arm codec; do
    file="$src/$name.cpp"
    if [[ $name == codec ]]; then file=codec.cpp; fi
    xcrun clang++ "${flags[@]}" -I"$src" -c "$file" -o "build/$name.o"
done
xcrun clang++ "${flags[@]}" -I"$src" -c mac/vmx_dispatch.cpp -o build/vmx_dispatch.o
for name in paired_metal Multiview; do
    xcrun clang++ "${flags[@]}" -fobjc-arc -Wall -Wextra -c "mac/$name.mm" -o "build/$name.o"
done
