#!/bin/bash
# Artwork-only refresh of the verified nightly4. Run inside the dedicated builder.
set -euo pipefail
export LC_ALL=C
umask 022
repo=$(cd "$(dirname "$0")/.." && pwd)
cd "$repo"
old=$(realpath "$1")
out=$(realpath -m "$2")
image=Driftlark-Linux-amd64-nightly5.iso
test ! -e "$out/$image"
mkdir -p "$out"
work=$(mktemp -d "$out/wing.XXXXXXXX")
trap 'mountpoint -q "$work/root" && umount "$work/root"; mountpoint -q "$work/lower" && umount "$work/lower"; mountpoint -q "$work/media" && umount "$work/media"; if ! mountpoint -q "$work/root" && ! mountpoint -q "$work/lower" && ! mountpoint -q "$work/media"; then rm -rf -- "$work"; fi' EXIT
mkdir "$work"/{root,lower,media,upper,overlay,changes}
root=$work/root
media=$work/media
changes=$work/changes
echo 'Checking nightly4 SHA-256'
echo "f4a76f7d5aef28519c821c8b3899ee791580c648f2fb70c86ea890c2ab8f2b24  $old" | sha256sum -c -
mount -o loop,ro "$old" "$media"
mount -o loop,ro "$media/live/filesystem.squashfs" "$work/lower"
mount -t overlay overlay -o "lowerdir=$work/lower,upperdir=$work/upper,workdir=$work/overlay" "$root"
sh artwork/install-grub.sh "$changes"
sh artwork/install-grub.sh "$root"
install -Dm755 build/0999-driftlark-name "$root/usr/lib/live/config/0999-driftlark-name"
cp -a --no-preserve=ownership desktop/defaults/. "$root/"
install -Dm644 artwork/wing.png "$root/usr/share/wallpapers/Driftlark/contents/images/1672x941.png"
install -Dm644 artwork/driftlark.png "$root/usr/share/pixmaps/driftlark.png"
install -Dm644 artwork/icon.png "$root/usr/share/icons/hicolor/64x64/apps/driftlark.png"
install -m644 installer/driftlark-install.desktop "$root/usr/share/applications/"
install -m644 system/root/etc/default/grub.d/40-driftlark.cfg "$root/etc/default/grub.d/"
for hook in installer branding; do chroot "$root" /bin/sh -s < "build/$hook.hook.chroot"; done
# Use the tested Live boot arguments and kernel from nightly4.
sed '/^menuentry /,$d' build/grub.cfg > "$changes/boot/grub/grub.cfg"
sed -n '/^menuentry /,$p' "$media/boot/grub/grub.cfg" |
    sed 's/ hostname=driftlark / user-fullname=Driftlark hostname=driftlark /' >> "$changes/boot/grub/grub.cfg"
grub-script-check "$changes/boot/grub/grub.cfg"
chroot "$root" /bin/sh -ec '
    . /etc/default/grub.d/40-driftlark.cfg
    test -s "$GRUB_THEME"
    test -s /usr/share/calamares/branding/driftlark/driftlark.png
    test -s /etc/skel/.face.icon
    test "$(plymouth-set-default-theme)" = driftlark
    test "$(kreadconfig6 --file kdeglobals --group KDE --key LookAndFeelPackage)" = org.driftlark.desktop
    test "$(kreadconfig6 --file kcm-about-distrorc --group General --key LogoPath)" = driftlark
'
echo 'Checked GRUB, Calamares logo, desktop profile and boot splash'
if [[ ${CHECK_ONLY:-0} = 1 ]]; then exit 0; fi
mkdir "$changes/live"
sq=$changes/live/filesystem.squashfs
echo 'Compressing cached Live filesystem'
mksquashfs "$root" "$sq" -noappend -comp zstd -Xcompression-level 3 -processors 4 -mem 1024M -no-progress
for path in var/lib/dpkg/status boot/grub/themes/driftlark/theme.txt etc/default/grub.d/40-driftlark.cfg usr/share/pixmaps/driftlark.png usr/share/wallpapers/Driftlark/contents/images/1672x941.png etc/xdg/kdeglobals; do
    unsquashfs -cat "$sq" "$path" | cmp - "$root/$path"
done
cmp "$root/var/lib/dpkg/status" "$work/lower/var/lib/dpkg/status"
umount "$root"
umount "$work/lower"
(
    cd "$changes"
    awk '$2 != "./live/filesystem.squashfs" && $2 != "./boot/grub/grub.cfg" && $2 !~ /^\.\/boot\/grub\/themes\/driftlark\//' "$media/sha256sum.txt" > sha256sum.txt
    sha256sum ./live/filesystem.squashfs ./boot/grub/grub.cfg ./boot/grub/themes/driftlark/* >> sha256sum.txt
)
umount "$media"
echo 'Writing UEFI ISO'
xorriso -abort_on FAILURE -indev "$old" -outdev "$work/$image" -overwrite on \
    -map "$sq" /live/filesystem.squashfs \
    -map "$changes/boot/grub/grub.cfg" /boot/grub/grub.cfg \
    -map "$changes/boot/grub/themes/driftlark" /boot/grub/themes/driftlark \
    -map "$changes/sha256sum.txt" /sha256sum.txt -boot_image any replay
bash build/verify-iso.sh "$work/$image"
cd "$work"
sha256sum "$image" > SHA256SUMS
mv "$image" SHA256SUMS "$out/"
cat "$out/SHA256SUMS"
