#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
test -e build/libarbo.so || bash build.sh
python3 -B -c 'from PyQt5 import QtWidgets,QtNetwork; import dbus,gi,pi_station,pi_app; from common import Codec; Codec(1).close()'
mkdir -p "$HOME/.local/share/applications" "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/arborescence.service" <<UNIT
[Unit]
Description=Arborescence · Station vidéo
After=graphical-session-pre.target
[Service]
Type=simple
ExecStart=/bin/bash "$PWD/pi/station.sh" run
Restart=on-failure
RestartSec=5
TimeoutStopSec=18
UMask=0077
[Install]
WantedBy=default.target
UNIT
cat > "$HOME/.local/share/applications/arborescence.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Arborescence
Comment=Projection et capture vidéo OMT ou NDI
Icon=video-display
Exec=/bin/bash "$PWD/pi/station.sh" show
Terminal=false
Categories=AudioVideo;Video;
DESKTOP
systemctl --user daemon-reload
systemctl --user enable --now arborescence.service
