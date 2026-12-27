#!/bin/bash
# Run inside the private mount namespace after Plymouth has been configured.
set -euo pipefail
root=$1
store=$2
hook=$3
if [[ ${DRIFTLARK_LIVE_CACHE:-1} == 0 ]]; then
    exec chroot "$root" /bin/sh -s < "$hook"
fi
install -d -m 0700 "$store"
fingerprint=$(
    {
        sha256sum < "$hook"
        chroot "$root" /bin/bash -euo pipefail -s <<'INPUTS'
export LC_ALL=C
dpkg-query -W -f='${Package} ${Version} ${Architecture}\n' | sed '/^driftlark-/d' | sort
for path in /boot/vmlinuz-* /boot/config-* /etc/initramfs-tools /etc/crypttab /etc/fstab \
    /etc/modprobe.d /etc/plymouth /usr/share/initramfs-tools /usr/share/plymouth \
    /usr/lib/firmware /usr/lib/modules /usr/lib/modprobe.d /usr/lib/driftlark/bootcheck.py /usr/lib/driftlark/larkramfs.py /usr/lib/driftlark/check-live-initramfs; do
    if [[ -e $path ]]; then
        find "$path" -type l -printf '%p -> %l\n' | sort
        find "$path" -type f -print0 | sort -z | xargs -0 -r sha256sum
    fi
done
INPUTS
    } | sha256sum | cut -d ' ' -f1
)
for kernel in "$root"/boot/vmlinuz-*; do
    release=${kernel##*/vmlinuz-}
    [[ $release =~ ^[0-9][0-9A-Za-z.+~-]*$ ]]
    image="initrd.img-$release"
    entry="$store/$fingerprint-$release"
    if [[ -s "$entry/sha256" && -s "$entry/image" ]] &&
        [[ $(sha256sum < "$entry/image" | cut -d ' ' -f1) == "$(cat "$entry/sha256")" ]] &&
        chroot "$root" /bin/test -x /sbin/init; then
        install -m0644 "$entry/image" "$root/boot/$image"
        if chroot "$root" /usr/lib/driftlark/check-live-initramfs "/boot/$image" "$release"; then
            echo "REUSE $image"
            continue
        fi
    fi
    chroot "$root" /bin/sh -s -- "$release" < "$hook"
    install -d -m0700 "$entry"
    install -m0600 "$root/boot/$image" "$entry/image.tmp"
    sha256sum < "$entry/image.tmp" | cut -d ' ' -f1 > "$entry/sha256.tmp"
    mv -f "$entry/image.tmp" "$entry/image"
    mv -f "$entry/sha256.tmp" "$entry/sha256"
done
