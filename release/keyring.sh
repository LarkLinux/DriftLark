#!/bin/bash
set -euo pipefail
umask 022
[[ $# == 3 && $1 =~ ^[[:xdigit:]]{40}$ && $(id -u) != 0 ]] || {
    echo "Usage: bash release/keyring.sh TRUSTED_PRIMARY_FINGERPRINT VERSION OUTPUT_DEB" >&2
    exit 2
}
fingerprint=${1^^}
dpkg --validate-version "$2"
output=$(realpath -m -- "$3")
test ! -e "$output"
work=$(mktemp -d -- "$(dirname -- "$output")/.driftlark-keyring.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/pkg/usr/share/keyrings" "$work/pkg/DEBIAN"
key="$work/pkg/usr/share/keyrings/driftlark-archive.gpg"
gpg --batch --export-options export-minimal --export "$fingerprint" > "$key"
test -s "$key"
actual=$(gpg --batch --with-colons --show-keys "$key" |
    awk -F: '$1 == "pub" { want=1; next } want && $1 == "fpr" { print $10; want=0 }')
test "$actual" = "$fingerprint"
cat > "$work/pkg/DEBIAN/control" <<EOF
Package: driftlark-keyring
Version: $2
Architecture: all
Maintainer: Driftlark Linux <maintainers@driftlark.invalid>
Description: Driftlark APT archive public key
EOF
dpkg-deb --root-owner-group --build "$work/pkg" "$work/keyring.deb"
mv -T --no-clobber "$work/keyring.deb" "$output"
test ! -e "$work/keyring.deb"
