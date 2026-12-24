#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x build/Regie || mac/Regie.swift -nt build/Regie ]]; then bash mac/compile.sh; fi
echo 'Arborescence · Régie Raspberry Pi'
read -rp 'Compte et adresse du Pi (utilisateur@adresse) : ' target
if [[ ! "$target" =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]; then
    echo 'Adresse invalide'; exit 1
fi
folder=$(mktemp -d /private/tmp/arbo-regie.XXXXXX)
socket="$folder/ctrl"
function arbo_close_session() {
    ssh -S "$socket" -O exit "$target" 2>/dev/null || true
    rmdir "$folder" 2>/dev/null || true
}
trap arbo_close_session EXIT
ssh -S "$socket" -o ForwardAgent=no -o ConnectTimeout=8 -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -M -N -f "$target"
build/Regie "$socket" "$target"
