#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
xcrun clang++ -O3 -std=c++17 -fobjc-arc -Wall -Wextra -dynamiclib \
    -framework Foundation -framework Metal mac/paired_metal.mm -o build/libpaired_metal.dylib
