#!/bin/bash
# Offline test using an existing signed Release directory and independently trusted keyring.
set -euo pipefail
[[ $# == 2 ]] || { echo 'Usage: bash qa/check-archive-signatures.sh INDEX TRUSTED_KEYRING' >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
cp -- "$1"/{Release,Release.gpg,InRelease} "$temp/"
bash "$repo/release/verify-release.sh" "$temp" "$2" "$temp/plain"
printf '\n' >> "$temp/Release"
if bash "$repo/release/verify-release.sh" "$temp" "$2" "$temp/second" 2>/dev/null; then
    echo 'Accepted a modified Release' >&2
    exit 1
fi
echo 'Both signatures verified, altered metadata rejected.'
