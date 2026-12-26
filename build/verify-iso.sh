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

[[ $(grep -Ec '^[[:space:]]*linux .* user-fullname=Driftlark ' "$work/grub.cfg") -eq 3 ]] ||
    fail 'Missing Live display name'
mapfile -t kernels < <(awk '$1 == "linux" { print $2 }' "$work/grub.cfg" | sort -u)
mapfile -t initrds < <(awk '$1 == "initrd" { print $2 }' "$work/grub.cfg" | sort -u)
[[ ${#kernels[@]} -eq 1 && ${#initrds[@]} -eq 1 ]] || fail 'GRUB must use one kernel/initrd pair'
[[ $(awk '$1 == "linux" { count++ } END { print count+0 }' "$work/grub.cfg") -eq 3 ]] ||
    fail 'The three Live modes must each load the kernel'
[[ $(awk '$1 == "initrd" { count++ } END { print count+0 }' "$work/grub.cfg") -eq 3 ]] ||
    fail 'The three Live modes must each load the initramfs'

kernel=${kernels[0]}
initrd=${initrds[0]}
[[ $kernel =~ ^/live/vmlinuz-([0-9][0-9A-Za-z.+~-]*)$ ]] || fail "Unexpected kernel path: $kernel"
release=${BASH_REMATCH[1]}
[[ $initrd == "/live/initrd.img-$release" ]] || fail "Kernel and initramfs names differ: $kernel and $initrd"
extract "$kernel" "$work/vmlinuz"
extract "$initrd" "$work/initrd"
python3 - "$work/vmlinuz" "$release" <<'PY'
from pathlib import Path
import struct
import sys

kernel = Path(sys.argv[1]).read_bytes()
if kernel[0x202:0x206] != b"HdrS":
    sys.exit("Missing Linux x86 boot header")
start = 0x200 + struct.unpack_from("<H", kernel, 0x20e)[0]
header_release = kernel[start:].split(b"\0", 1)[0].split(b" ", 1)[0]
if header_release != sys.argv[2].encode("ascii"):
    sys.exit("GRUB kernel release differs from the kernel's embedded release")
PY
bash "$repo/build/check-initramfs.sh" "$work/initrd" "$release"
printf 'Verified UEFI catalog, %s, %s, and Live initramfs contents\n' "$kernel" "$initrd"
