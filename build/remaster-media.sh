#!/bin/bash
# Reuse the verified squashfs and EFI boot records for media-only edits.
set -euo pipefail
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
old=$1
cd "$2"
xorriso -osirrox on -indev "$old" -extract /boot/grub/grub.cfg installed.cfg \
    -extract /sha256sum.txt original.sha256
python3 -B "$repo/build/larkbuild.py" render "$PWD"
grub-script-check grub.cfg
mkdir -p boot/grub .disk live/config.conf.d
mv grub.cfg boot/grub/
cp "$repo/build/media-id" .disk/driftlark-id
cp "$repo/build/media-info" .disk/info
cp "$repo/build/live-profile.conf" live/config.conf.d/driftlark.conf
awk '$2 != "./boot/grub/grub.cfg" && $2 != "./.disk/driftlark-id" && $2 != "./.disk/info" &&
     $2 != "./live/config.conf.d/driftlark.conf"' original.sha256 > sha256sum.txt
sha256sum ./boot/grub/grub.cfg ./.disk/driftlark-id ./.disk/info ./live/config.conf.d/driftlark.conf >> sha256sum.txt
image=$(basename "$old")
xorriso -abort_on FAILURE -indev "$old" -outdev "$image" -overwrite on \
    -map boot/grub/grub.cfg /boot/grub/grub.cfg \
    -map .disk/driftlark-id /.disk/driftlark-id \
    -map .disk/info /.disk/info \
    -map live/config.conf.d/driftlark.conf /live/config.conf.d/driftlark.conf \
    -map sha256sum.txt /sha256sum.txt -boot_image any replay
bash "$repo/build/verify-iso.sh" "$image"
