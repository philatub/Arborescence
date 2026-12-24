#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
exec bash pi/station.sh relay
