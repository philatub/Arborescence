#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/SwiftCache
flags=(-swift-version 5 -target arm64-apple-macos14.0 -O -module-cache-path "$PWD/build/SwiftCache")
bash mac/compile_multiview.sh
swiftc "${flags[@]}" -import-objc-header mac/Multiview.h mac/{Fleet,Regie,Dashboard,Multiview,main}.swift build/{vmxcodec,vmxcodec_arm,codec,vmx_dispatch,paired_metal,Multiview}.o -lc++ -framework Metal -framework QuartzCore -framework MetalKit -o build/Regie.new
mv build/Regie.new build/Regie
swiftc "${flags[@]}" mac/Ask.swift -o build/ArboAsk
swiftc "${flags[@]}" mac/Icon.swift -o build/ArboIcon
mkdir -p build/Arborescence.iconset
build/ArboIcon build/Arborescence.iconset
iconutil -c icns -o build/Arborescence.icns build/Arborescence.iconset
bash mac/package.sh
