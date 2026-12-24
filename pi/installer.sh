#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
test -e build/libarbo.so || bash build.sh
python3 -c 'from PyQt5 import QtWidgets; import dbus,gi; from common import Codec; Codec(1).close()'
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/arborescence.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Arborescence
Comment=Projection et capture vidéo OMT ou NDI
Icon=video-display
Exec=/usr/bin/python3 "$PWD/pi_app.py"
Terminal=false
Categories=AudioVideo;Video;
DESKTOP
