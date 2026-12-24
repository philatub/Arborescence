#!/bin/bash
# Cross-build from macOS. W may be set to reuse a private compiler cache.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -z "${W:-}" ]]; then W=$(mktemp -d /private/tmp/arbo-win64.XXXXXX); fi
export W
mkdir -p build "$W/wheels"
rev=31724bb96530325a989bc157c8e07538d6f1c4db
if [[ ! -d build/vmx/.git ]]; then
    git clone -q https://github.com/openmediatransport/libvmx.git build/vmx
fi
git -C build/vmx cat-file -e "$rev^{commit}" || git -C build/vmx fetch origin "$rev"
mkdir -p "build/vmx-$rev"
git -C build/vmx archive "$rev" | tar -xf - -C "build/vmx-$rev"
cp "build/vmx-$rev/LICENSE.txt" build/VMX.txt
if [[ ! -x "$W/tools/bin/python" ]]; then python3 -m venv "$W/tools"; fi
py="$W/tools/bin/python"
"$py" -m pip install ziglang==0.13.0 pefile==2024.8.26
if [[ ! -f "$W/python.zip" ]]; then
    curl -fsSL https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip -o "$W/python.zip"
fi
"$py" -m pip download --only-binary=:all: --platform win_amd64 --python-version 3.13 --implementation cp \
    -d "$W/wheels" --require-hashes -r windows/requirements.txt
bash windows/compile.sh
"$py" windows/package.py
