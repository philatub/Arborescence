#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
ulimit -c 0
python3 -m unittest discover -s tests -v
bash pi/diagnostic.sh
python3 pi_app.py --devices
python3 pi_media.py
QT_QPA_PLATFORM=offscreen python3 pi_app.py --snapshot build/console.png
timeout 15 python3 tests/pi_remote.py
timeout 25 python3 tests/desktop.py
