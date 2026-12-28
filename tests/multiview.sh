#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash mac/compile_multiview.sh
xcrun clang++ -O2 -std=c++17 -arch arm64 -mmacosx-version-min=14.0 -fobjc-arc -Wall -Wextra \
    tests/TestMultiview.mm build/{vmxcodec,vmxcodec_arm,codec,paired_metal}.o \
    -framework Foundation -framework Metal -framework QuartzCore -o build/TestMultiview
build/TestMultiview
