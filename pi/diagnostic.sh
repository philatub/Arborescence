#!/bin/bash
# Lecture seule. Ne relève aucune adresse du réseau.
set -u
if [[ $(uname -s) != Linux ]]; then echo "À lancer sur le Pi" >&2; exit 2; fi
if [[ -r /proc/device-tree/model ]]; then tr -d '\0' </proc/device-tree/model; echo; fi
uname -smr
printf 'Environnement utilisateur : %s bits\n' "$(getconf LONG_BIT)"
if command -v dpkg >/dev/null; then dpkg --print-architecture; fi
if command -v findmnt >/dev/null; then findmnt -no SOURCE /; fi
grep MemTotal /proc/meminfo
for entry in /sys/class/drm/card*-HDMI-A-*/status /sys/class/net/eth*/speed /sys/class/net/end*/speed /sys/class/thermal/thermal_zone0/temp; do
  if [[ -r "$entry" ]]; then echo "$entry $(cat "$entry")"; fi
done
if command -v vcgencmd >/dev/null; then vcgencmd get_throttled; fi
if command -v chronyc >/dev/null; then chronyc tracking | grep -E 'System time|Last offset|RMS offset|Leap status'; fi
if command -v modetest >/dev/null; then modetest -M vc4 -p | grep -E '1920x1080|^CRTCs:|^id\s+fb'; fi
