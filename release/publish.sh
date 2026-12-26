#!/bin/bash
# Publish a complete channel from a dedicated, unprivileged Debian amd64 builder.
set -euo pipefail
umask 022
[[ $# == 6 && $EUID != 0 && $(dpkg --print-architecture) == amd64 ]] || {
    echo "Usage: bash release/publish.sh DEB_DIR PUBLIC_ROOT CHANNEL ID SIGNER TRUSTED_KEYRING" >&2
    exit 2
}
scripts=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(realpath -- "$2")
case "$3" in stable|testing|unstable|security) ;; *) exit 2 ;; esac
[[ $4 =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]]
test -s "$6"
mkdir -p "$root/snapshots"
snapshot="$root/snapshots/$4"
test ! -L "$snapshot"
bash "$scripts/archive.sh" "$1" "$snapshot" "$5" "$3"
bash "$scripts/promote.sh" "$root" "$3" "$4" "$6"
printf 'Published %s at %s\n' "$3" "$snapshot"
