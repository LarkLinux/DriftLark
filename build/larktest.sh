#!/bin/bash
set -euo pipefail
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
case "${1:-source}" in
    source)
        [[ $# -le 1 ]]
        exec bash "$repo/ci/check.sh"
        ;;
    iso)
        [[ $# == 2 ]]
        exec bash "$repo/build/verify-iso.sh" "$2"
        ;;
    *)
        echo "Usage: bash build/larktest.sh [source | iso IMAGE]" >&2
        exit 2
        ;;
esac
