#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "$W" # directory for temporary builds, dependencies and compiler
export ZIG_GLOBAL_CACHE_DIR="$W/cache" ZIG_LOCAL_CACHE_DIR="$W/local"
mkdir -p "$W/out" "$W/src"
cp -R build/vmx-31724bb96530325a989bc157c8e07538d6f1c4db/src/. "$W/src/"
cp windows/cpu.h "$W/src"
sed 's/extern "C" /extern "C" __declspec(dllexport) /' codec.cpp > "$W/src/codec.cpp"
"$W/tools/bin/python" - "$W/src" <<'PY'
from pathlib import Path
import sys
src=Path(sys.argv[1])
def change(name,a,b):
    f=src/name
    text=f.read_text()
    assert a in text
    f.write_text(text.replace(a,b))
change('vmxcodec.h','__attribute__((visibility("default")))','__declspec(dllexport)')
change('vmxcodec.cpp','__builtin_cpu_supports("avx2")','arbo_avx2()')
change('vmxcodec.cpp','!__builtin_cpu_supports("bmi2")','false')
# Baseline decoder must also work on Intel CPUs without BMI/LZCNT.
for a,b in [('__lzcnt64(', 'arbo_lz64('),('__lzcnt(', 'arbo_lz32(')]:
    change('vmxcodec_common.h',a,b)
change('vmxcodec_x86.cpp','_tzcnt_u64(', 'arbo_tz64(')
PY
zig() { "$W/tools/bin/python" -m ziglang "$@"; }
for f in vmxcodec_avx2 vmxcodec_x86 vmxcodec codec; do
  flags=(-msse4.2)
  if [[ "$f" = vmxcodec_avx2 ]]; then flags=(-mavx2 -mbmi -mbmi2 -mlzcnt); fi
  zig c++ -target x86_64-windows-gnu -O3 -std=c++17 -fdeclspec "${flags[@]}" -include "$W/src/cpu.h" -c "$W/src/$f.cpp" -o "$W/$f.o"
done
zig c++ -target x86_64-windows-gnu -O3 -s -shared "$W"/{vmxcodec_avx2,vmxcodec_x86,vmxcodec,codec}.o -o "$W/out/libarbo.dll"
zig cc -target x86_64-windows-gnu -O2 -s -municode -Wl,--subsystem,windows windows/launcher.c -o "$W/out/Arborescence.exe"
