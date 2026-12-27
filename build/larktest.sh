#!/bin/bash
set -euo pipefail
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
case "${1:-source}" in
    source)
        [[ $# -le 1 ]]
        exec bash "$repo/ci/check.sh"
        ;;
    offline)
        [[ $# == 1 ]]
        exec "${PYTHON:-python3}" -B "$repo/qa/offline.py"
        ;;
    installed)
        [[ $# == 1 ]]
        exec python3 -B "$repo/system/bootcheck.py" installed
        ;;
    iso)
        [[ $# == 2 ]]
        exec bash "$repo/build/verify-iso.sh" "$2"
        ;;
    *)
        echo "Usage: bash build/larktest.sh [offline | source | installed | iso IMAGE]" >&2
        exit 2
        ;;
esac
