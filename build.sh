#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build
out="$PWD/build"
checkout() {
  local repo="$1" rev="$2" tree="$out/$3"
  if [[ ! -d "$tree/.git" ]]; then
    git clone -q "https://github.com/$repo.git" "$tree"
  fi
  git -C "$tree" cat-file -e "$rev^{commit}" || git -C "$tree" fetch origin "$rev"
  mkdir -p "$tree-$rev"
  git -C "$tree" archive -o "$out/$3.tar" "$rev"
  tar xf "$out/$3.tar" -C "$tree-$rev"
}
vmx=31724bb96530325a989bc157c8e07538d6f1c4db
checkout openmediatransport/libvmx "$vmx" vmx
src="$out/vmx-$vmx/src"
cp "$src/../LICENSE.txt" "$out/VMX.txt"
case "$(uname -sm)" in
  'Linux aarch64'|'Linux armv7l') exec bash pi/compile.sh;;
  'Darwin arm64') flags=(-dynamiclib -install_name @executable_path/libarbo.so);;
  *) echo "Cible attendue : macOS Apple Silicon ou Linux ARM64." >&2; exit 1;;
esac
clang++ -O3 -std=c++17 -fdeclspec -fPIC "${flags[@]}" -I"$src" "$src"/vmxcodec{,_arm}.cpp codec.cpp -o "$out/libarbo.so"
if [[ $(uname) == Linux ]]; then exit 0; fi
sy=f4761677a45b8034a3c2069ec0f3d2553da81fba
if [[ ! -d "$out/Release/Syphon.framework" ]]; then
  checkout Syphon/Syphon-Framework "$sy" syphon
  (
    cd "$out/syphon-$sy"
    # Compilation Metal à l’exécution, sans composant Metal hors ligne.
    python3 - <<'PY'
from pathlib import Path
import json
p = Path("Syphon.xcodeproj/project.pbxproj")
p.write_text("".join(l for l in p.read_text().splitlines(True) if "SyphonMetalShaders.metal in Sources" not in l))
p = Path("SyphonServerRendererMetal.m")
source = Path("SyphonMetalShaders.metal").read_text().replace('#include "SyphonServerMetalTypes.h"',Path("SyphonServerMetalTypes.h").read_text())
p.write_text(p.read_text().replace("newDefaultLibraryWithBundle:bundle error:&error", "newLibraryWithSource:@" + json.dumps(source) + " options:nil error:&error"))
PY
    xcodebuild -quiet -project Syphon.xcodeproj -scheme Syphon -configuration Release -destination generic/platform=macOS -derivedDataPath "$out/Derived" SYMROOT="$out" OBJROOT="$out/obj" ARCHS=arm64 ONLY_ACTIVE_ARCH=NO CODE_SIGNING_ALLOWED=NO MACOSX_DEPLOYMENT_TARGET=14.0 build
    cp License.txt "$out/Syphon.txt"
  )
fi
clang++ -std=c++17 -O3 -fobjc-arc -Wall -F"$out/Release" -framework Syphon -framework Metal -framework Cocoa -Wl,-rpath,@loader_path/Release -dynamiclib mac/syphon.mm -o "$out/syphon.dylib"
