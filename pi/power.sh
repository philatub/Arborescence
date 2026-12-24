#!/bin/bash
# Keep the firmware's persistent flags distinct from a fault happening now.
set -eu
while true; do
    raw=$(vcgencmd get_throttled)
    value=${raw#*=}
    flags=""
    if (( value & 1 )); then flags+=" SOUS-TENSION"; fi
    if (( value & 2 )); then flags+=" FRÉQUENCE LIMITÉE"; fi
    if (( value & 4 )); then flags+=" BRIDAGE"; fi
    if (( value & 8 )); then flags+=" LIMITE THERMIQUE"; fi
    printf '%s  %s  %s  %s  %s\n' "$(date -Iseconds)" "$(vcgencmd measure_temp)" "$(vcgencmd measure_clock arm)" "$value" "${flags:-aucun défaut actif}"
    sleep 2
done
