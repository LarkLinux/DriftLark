#!/bin/sh
set -eu
test "$#" -eq 2
initrd=$1
release=$2
test -s "$initrd"
listing=$(mktemp)
trap 'rm -f -- "$listing"' EXIT HUP INT TERM
lsinitramfs "$initrd" > "$listing"
if ! grep -Fxq init "$listing" || ! grep -Fxq scripts/live "$listing"; then
    echo "Missing init or live-boot in $initrd" >&2
    exit 1
fi
if ! awk -v version="$release" '
    { p=$0; sub(/^\.\//, "", p); sub(/^usr\//, "", p) }
    index(p, "lib/modules/" version "/kernel/") == 1 { found=1 }
    END { exit !found }
' "$listing"; then
    echo "The initramfs lacks modules for $release" >&2
    exit 1
fi
for module in loop overlay squashfs; do
    if ! grep -Eq "/$module\.ko(\.(xz|zst|gz))?$" "$listing"; then
        echo "Missing $module in the live initramfs for $release" >&2
        exit 1
    fi
done
