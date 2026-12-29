#!/bin/bash
set -euo pipefail
export LC_ALL=C
repo=$(cd "$(dirname "$0")/.." && pwd)
packages=$(realpath "$1")
kernel=$(realpath "$2")
python3 -B "$repo/build/vbox_kit.py" check-debs "$packages"
python3 -B "$repo/system/larkkernel.py" "$kernel"
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
touch "$temp/status"
mkdir "$temp/preferences.d"
printf 'Package: %s\nPin: version *\nPin-Priority: -1\n' "$(paste -sd' ' "$repo/build/desktop-optional.list")" > "$temp/pin"
apt-get -s --no-remove -o Dir::State::status="$temp/status" \
    -o Dir::Etc::preferences="$temp/pin" -o Dir::Etc::preferencesparts="$temp/preferences.d" \
    install "$packages"/*.deb "$kernel"/*.deb > "$temp/plan" || { tail -60 "$temp/plan"; exit 1; }
grep -E '^Inst (driftlark-|linux-image-|linux-headers-|plymouth |sddm )' "$temp/plan"
