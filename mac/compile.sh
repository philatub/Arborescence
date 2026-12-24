#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/SwiftCache
flags=(-swift-version 5 -target arm64-apple-macos14.0 -O -module-cache-path "$PWD/build/SwiftCache")
swiftc "${flags[@]}" mac/{Fleet,Regie,Dashboard,main}.swift -o build/Regie.new
mv build/Regie.new build/Regie
swiftc "${flags[@]}" mac/Ask.swift -o build/ArboAsk
swiftc "${flags[@]}" mac/Icon.swift -o build/ArboIcon
mkdir -p build/Arborescence.iconset
build/ArboIcon build/Arborescence.iconset
iconutil -c icns -o build/Arborescence.icns build/Arborescence.iconset
bash mac/package.sh
