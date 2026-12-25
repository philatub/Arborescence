#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
app="$PWD/build/Bureaux LAN.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" build/SwiftCache
if [[ "${1:-}" == "--regenerate-icon" ]]; then
    swiftc -swift-version 5 -module-cache-path "$PWD/build/SwiftCache" mac/Bureaux/Icon.swift -o build/BureauxIcon
    build/BureauxIcon build/BureauxLAN.iconset
    iconutil -c icns -o mac/Bureaux/BureauxLAN.icns build/BureauxLAN.iconset
    cp build/BureauxLAN.iconset/icon_128x128.png mac/Bureaux/BureauxLAN.png
fi
cp mac/Bureaux/BureauxLAN.icns "$app/Contents/Resources/"
swiftc -swift-version 5 -target arm64-apple-macos14.0 -O -module-cache-path "$PWD/build/SwiftCache" mac/Bureaux/main.swift -o "$app/Contents/MacOS/Bureaux LAN"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Bureaux LAN</string>
<key>CFBundleExecutable</key><string>Bureaux LAN</string>
<key>CFBundleIdentifier</key><string>fr.philatub.bureauxlan</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>4</string>
<key>CFBundleIconFile</key><string>BureauxLAN.icns</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSLocalNetworkUsageDescription</key><string>Relier le partage d’écran aux bureaux du réseau local par SSH.</string>
<key>CFBundleDocumentTypes</key><array><dict>
<key>CFBundleTypeExtensions</key><array><string>bureau</string></array>
<key>CFBundleTypeName</key><string>Bureau local</string>
<key>CFBundleTypeRole</key><string>Viewer</string>
<key>LSHandlerRank</key><string>Alternate</string>
</dict></array>
</dict></plist>
PLIST
codesign --force --sign "${BUREAUX_SIGN_IDENTITY:--}" "$app"
codesign --verify --strict "$app"
