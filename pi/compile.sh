#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
src=build/native/src
mkdir -p build/native
tar xf build/vmx.tar -C build/native
cp build/native/LICENSE.txt build/VMX.txt
# GCC uses standard C++ alignas. Only edit the disposable snapshot.
python3 - <<'PY'
from pathlib import Path
import re
for file in Path('build/native/src').glob('vmxcodec*'):
    if file.suffix in ('.h','.cpp'):
        s = file.read_bytes()
        new = re.sub(rb'__declspec\(align\(([0-9]+)\)\)', rb'alignas(\1)', s)
        if new != s:
            file.write_bytes(new)
PY
flags=(-mcpu=cortex-a72)
if [[ $(getconf LONG_BIT) == 32 ]]; then
    # Select the NEON code path, using the ARMv7 implementation in sse2neon.
    flags+=(-mfpu=neon-fp-armv8 -DARM64)
fi
g++ -std=c++17 -O3 -fPIC -pthread -shared "${flags[@]}" -I"$src" \
    "$src/vmxcodec.cpp" "$src/vmxcodec_arm.cpp" codec.cpp -o build/libarbo.next.so
mv build/libarbo.next.so build/libarbo.so
