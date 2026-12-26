#!/bin/bash
# Check package script decisions without touching the host dpkg database.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export trace="$tmp/trace"
dpkg-divert() {
    case "$1" in
        --listpackage)
            if [[ $2 == /etc/os-release ]]; then
                echo "$etc_owner"
            else
                echo "$usr_owner"
            fi ;;
        --truename) echo /etc/os-release.debootstrap ;;
        *) echo "$*" >> "$trace" ;;
    esac
}
export -f dpkg-divert
export etc_owner=LOCAL usr_owner=''
bash packaging/base.preinst install
grep -qx -- '--local --remove --no-rename --divert /etc/os-release.debootstrap /etc/os-release' "$trace"
for path in /etc/os-release /usr/lib/os-release; do
    grep -qx -- "--package driftlark-base --add --rename --divert $path.debian $path" "$trace"
done
: > "$trace"
etc_owner=driftlark-base usr_owner=other
if bash packaging/base.preinst upgrade 2>"$tmp/error"; then exit 1; fi
test ! -s "$trace"
grep -q 'Conflicting diversion' "$tmp/error"
usr_owner=driftlark-base
bash packaging/base.preinst upgrade
bash packaging/base.postrm upgrade
test "$(wc -l < "$trace")" -eq 2
bash packaging/base.postrm remove
for path in /etc/os-release /usr/lib/os-release; do
    grep -qx -- "--package driftlark-base --remove --rename --divert $path.debian $path" "$trace"
done
. system/root/usr/lib/driftlark/os-release
test "$ID" = driftlark
test "$ID_LIKE" = debian
for file in issue issue.net motd; do
    grep -q "^$NAME" "system/root/usr/share/driftlark/$file"
done
