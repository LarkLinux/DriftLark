#!/bin/bash
set -euo pipefail
export LC_ALL=C
test "$#" -eq 1
image=$(realpath -- "$1")
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
fail() { printf '%s\n' "$*" >&2; exit 1; }
extract() { xorriso -osirrox on -indev "$image" -extract "$1" "$2" > /dev/null; }

xorriso -indev "$image" -report_el_torito plain > "$work/catalog"
grep -Eq 'El Torito boot img.*UEFI' "$work/catalog" || fail 'UEFI boot image missing'
extract /.disk/driftlark-id "$work/driftlark-id"
grep -Fxq DRIFTLARK_LIVE "$work/driftlark-id" || fail 'Driftlark media marker missing'
extract /.disk/info "$work/media-info"
cmp -s "$repo/build/media-info" "$work/media-info" || fail 'Unexpected Live media product name'
xorriso -indev "$image" -ls /live/filesystem.squashfs >/dev/null
extract /boot/grub/grub.cfg "$work/grub.cfg"
grub-script-check "$work/grub.cfg"
grep -Fq 'set theme=/boot/grub/themes/driftlark/theme.txt' "$work/grub.cfg" || fail 'Missing Live theme'
extract /boot/grub/themes/driftlark "$work/theme"
for file in theme.txt bird.png wing.png wing18.pf2 wing26.pf2 font-license.txt; do
    cmp "$work/theme/$file" "$repo/artwork/$file" || fail "Wrong GRUB asset: $file"
done
extract /boot/grub/unicode.pf2 "$work/unicode.pf2"
test -s "$work/unicode.pf2"

checker="$repo/system/bootcheck.py"
releases=$(python3 -B "$checker" live-menu "$work/grub.cfg")
for release in $releases; do
    kernel="/live/vmlinuz-$release"
    initrd="/live/initrd.img-$release"
    extract "$kernel" "$work/vmlinuz-$release"
    extract "$initrd" "$work/initrd-$release"
    python3 -B "$checker" kernel "$work/vmlinuz-$release" "$release"
    bash "$repo/build/check-initramfs.sh" "$work/initrd-$release" "$release"
    printf 'Verified UEFI catalog, %s, %s, and Live initramfs contents\n' "$kernel" "$initrd"
done
