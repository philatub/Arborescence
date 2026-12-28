#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
app="$PWD/build/Arborescence.app"
res="$app/Contents/Resources"
# Keep the app's designated requirement stable across station.tar updates.
# A configured identity must be available. Never silently downgrade it to ad hoc.
identity="${ARBO_SIGN_IDENTITY:-$(git config --local --get arborescence.signingIdentity 2>/dev/null || true)}"
if [[ -z "$identity" ]]; then
    identity=-
    echo "Signature ad hoc. Pour conserver l’identité de la régie, configurer ARBO_SIGN_IDENTITY." >&2
fi
mkdir -p "$app/Contents/MacOS" "$res"
cp mac/Info.plist "$app/Contents/"
cp build/Regie "$app/Contents/MacOS/Arborescence"
cp build/ArboAsk build/Arborescence.icns build/VMX.txt LICENSE "$res/"
COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata -cf "$res/station.tar" \
    pi/{station,remote,installer,update,compile,build-wayland}.sh pi/wayland.c \
    pi_station.py pi_app.py pi_media.py pi_display.py ndi_media.py common.py bridge.py codec.cpp vulkan_{camera,display}.py
codesign --force --sign "$identity" "$res/ArboAsk"
# Finder metadata on a previously built Dropbox bundle prevents signing.
if xattr -p com.apple.FinderInfo "$app" >/dev/null 2>&1; then xattr -d com.apple.FinderInfo "$app"; fi
codesign --force --sign "$identity" "$app"
codesign --verify --deep --strict --verbose=2 "$app"
