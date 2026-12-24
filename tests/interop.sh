#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
sdk="${1:?Indiquer le répertoire Libraries/MacOS du SDK libomt}"
clang++ -std=c++17 tests/interop.cpp -I"$sdk" -L"$sdk" -Wl,-rpath,"$sdk" -lomt -lvmx -o build/interop
python3 bridge.py --fps 60 --source @test --detail &
pid=$!
trap 'kill -TERM "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
sleep 2
kill -0 "$pid"
build/interop
