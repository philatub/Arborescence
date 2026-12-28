#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
d=build/mobile/stability
mkdir -p "$d"
sed '/^import NIOCore$/d' Mobile/Sources/Remote.swift > "$d/Remote.swift"
swiftc -swift-version 5 -target "$(uname -m)-apple-macos14.0" -module-cache-path "$PWD/build/SwiftCache" mac/Fleet.swift "$d/Remote.swift" Mobile/Tests/{RelayDouble,Polling}.swift -o "$d/Polling"
"$d/Polling"
