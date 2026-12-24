#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build
clang -std=gnu11 -Wall -O3 -shared -fPIC pi/kms.c $(pkg-config --cflags --libs libdrm) -o build/kms.so
