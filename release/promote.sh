#!/bin/bash
set -euo pipefail
umask 022
export LC_ALL=C
[[ $# == 4 || ( $# == 5 && $5 == --rollback ) ]] || {
    echo "Usage: bash release/promote.sh PUBLIC_ROOT CHANNEL SNAPSHOT_ID TRUSTED_KEYRING [--rollback]" >&2
    exit 2
}
root=$(realpath -- "$1")
channel=$2
identifier=$3
keyring=$(realpath -- "$4")
scripts=$(cd -- "$(dirname -- "$0")" && pwd)
case "$channel" in stable|testing|unstable|security) ;; *) exit 2 ;; esac
[[ $identifier =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]]
snapshot="$root/snapshots/$identifier"
test -s "$keyring"
exec 9>"$root/.promotion.lock"
flock 9
mkdir -p "$root/channels"
stage=$(mktemp -d -- "$root/channels/.promotion.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
verify() {
    local path=$1 output=$2 index="$1/dists/$channel"
    [[ -d $path && ! -L $path && $(realpath -- "$index") == "$index" ]]
    bash "$scripts/verify-release.sh" "$index" "$keyring" "$output"
    python3 -B "$scripts/verify_snapshot.py" "$path" "$channel" "$output"
}
verify "$snapshot" "$stage/Release"
target="$root/channels/$channel"
options=()
if [[ -L "$target" ]]; then
    link=$(readlink -- "$target")
    [[ $link =~ ^\.\./snapshots/([a-zA-Z0-9][a-zA-Z0-9_.-]*)$ ]]
    prior="$root/snapshots/${BASH_REMATCH[1]}"
    verify "$prior" "$stage/previous"
    options+=(--previous "$prior/dists/$channel")
elif [[ -e "$target" ]]; then
    echo "Channel path is not a symlink: $target" >&2
    exit 1
fi
if [[ $# == 5 ]]; then options+=(--rollback); fi
python3 -B "$scripts/channel_policy.py" "$snapshot/dists/$channel" "${options[@]}"
# Resolve against the builder's Debian indices without treating installed
# packages as dependencies available to a clean machine.
: > "$stage/status"
apt-get -s --no-remove -o "Dir::State::status=$stage/status" \
    -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= install "$snapshot"/pool/*.deb
ln -s -- "../snapshots/$identifier" "$stage/channel"
mv -Tf -- "$stage/channel" "$target"
