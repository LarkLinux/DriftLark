#!/bin/sh
# Run inside the installed target through a Calamares chroot job after unpacking and user creation.
set -eu
target_root=$(stat -c %d /)
live_root=$(stat -c %d /proc/1/root/)
if ! grep -Eq '(^| )boot=live( |$)' /proc/cmdline || [ "$target_root" = "$live_root" ]; then
    echo 'Target finalization cannot run in the live root.' >&2
    exit 1
fi
# Do not purge packages or rebuild initramfs on an incomplete mount tree.
mountpoint -q /boot
mountpoint -q /boot/efi
/usr/bin/python3 -B /usr/lib/driftlark/bootcheck.py layout
test -s /boot/efi/EFI/BOOT/BOOTX64.EFI
# Purge the live profile without removing its shared desktop dependencies.
dpkg --purge driftlark-installer driftlark-live calamares \
    live-boot-initramfs-tools live-boot live-config-systemd live-config
if getent passwd driftlark-live >/dev/null; then
    userdel -r driftlark-live
fi
machine_id=$(systemd-id128 new)
printf '%s\n' "$machine_id" > /etc/machine-id
ln -sfn /etc/machine-id /var/lib/dbus/machine-id
rm -f /etc/apt/sources.list
cat > /etc/apt/sources.list.d/debian.sources <<'EOF'
Types: deb deb-src
URIs: https://deb.debian.org/debian
Suites: trixie trixie-updates
Components: main non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg

Types: deb deb-src
URIs: https://security.debian.org/debian-security
Suites: trixie-security
Components: main non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF
install -d -m 0755 /etc/initramfs-tools/conf.d
printf '%s\n' 'UMASK=0077' > /etc/initramfs-tools/conf.d/70-driftlark
/usr/bin/python3 -B /usr/lib/driftlark/larkramfs.py --target
init=$(readlink -f /sbin/init)
test -x "$init"
"$init" --version >/dev/null
update-grub
/usr/bin/python3 -B /usr/lib/driftlark/bootcheck.py initial-boot
grub-set-default 0
grub-editenv /boot/grub/grubenv list | grep -qx saved_entry=0
