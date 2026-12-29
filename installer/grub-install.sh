#!/bin/sh
set -eu
test -d /sys/firmware/efi
/usr/bin/mountpoint -q /boot/efi
test -f /usr/lib/shim/shimx64.efi.signed
test -f /usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed
/usr/sbin/grub-install "$@" --uefi-secure-boot --force-extra-removable
# Debian's signed GRUB has a fixed prefix even when shim uses EFI/BOOT.
esp=/boot/efi/EFI
source="$esp/Driftlark/grub.cfg"
test -s "$source"
test -s "$esp/BOOT/grubx64.efi"
mkdir -p "$esp/debian"
# Never silently replace another installation's boot configuration.
if [ -e "$esp/debian/grub.cfg" ] && ! cmp -s "$source" "$esp/debian/grub.cfg"; then
    echo 'Conflicting EFI/debian/grub.cfg' >&2
    exit 1
fi
cp "$source" "$esp/debian/grub.cfg"
