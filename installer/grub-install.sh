#!/bin/sh
set -eu
test -d /sys/firmware/efi
/usr/bin/mountpoint -q /boot/efi
test -f /usr/lib/shim/shimx64.efi.signed
test -f /usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed
exec /usr/sbin/grub-install "$@" --uefi-secure-boot --force-extra-removable
