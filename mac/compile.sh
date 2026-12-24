#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build
swiftc -swift-version 5 -target arm64-apple-macos14.0 -O -module-cache-path "$PWD/build/SwiftCache" mac/Regie.swift -o build/Regie
