#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if test -d /Applications/Arborescence.app; then
    open /Applications/Arborescence.app
else
    bash mac/compile.sh
    open build/Arborescence.app
fi
