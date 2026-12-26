#!/bin/bash
set -euo pipefail
[[ $# == 4 ]] || {
    echo "Usage: bash release/promote.sh PUBLIC_ROOT CHANNEL SNAPSHOT_ID TRUSTED_KEYRING" >&2
    exit 2
}
root=$(realpath -- "$1")
channel=$2
identifier=$3
keyring=$(realpath -- "$4")
case "$channel" in stable|testing|unstable|security) ;; *) exit 2 ;; esac
[[ $identifier =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]]
snapshot="$root/snapshots/$identifier"
test -d "$snapshot"
test -s "$keyring"
exec 9>"$root/.promotion.lock"
flock 9
index="$snapshot/dists/$channel"
mkdir -p "$root/channels"
stage=$(mktemp -d -- "$root/channels/.promotion.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
gpgv --keyring "$keyring" --output "$stage/Release" "$index/InRelease"
cmp "$stage/Release" "$index/Release"
gpgv --keyring "$keyring" "$index/Release.gpg" "$index/Release"
python3 "$(dirname -- "$0")/verify_snapshot.py" "$snapshot" "$channel" "$stage/Release"
target="$root/channels/$channel"
if [[ -e "$target" && ! -L "$target" ]]; then
    echo "Channel path is not a symlink: $target" >&2
    exit 1
fi
ln -s -- "../snapshots/$identifier" "$stage/channel"
mv -Tf -- "$stage/channel" "$target"
