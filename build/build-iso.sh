#!/bin/bash
set -euo pipefail
umask 022
export LC_ALL=C
stage=${2:-iso}
case "$stage" in
    rootfs|iso) ;;
    *) echo 'Expected stage rootfs or iso.' >&2; exit 2 ;;
esac
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
# shellcheck source=build/live-root-cache.sh
source "$repo/build/live-root-cache.sh"
if [[ $EUID != 0 || $(dpkg --print-architecture) != amd64 ]]; then
    echo 'Run the image build as root in a dedicated Debian 13 amd64 VM.' >&2
    exit 1
fi
# shellcheck disable=SC1091
. /etc/os-release
test "${ID:-}:${VERSION_CODENAME:-}" = "debian:trixie"
grub-script-check "$repo/build/grub.cfg"
snapshot=$(cat "$repo/build/snapshot.txt")
[[ $snapshot =~ ^[0-9]{8}T[0-9]{6}Z$ ]]
# HTTP bootstrap avoids requiring CA certificates in the bootstrap root.
# Debian archive metadata and packages still require valid archive signatures.
archive="http://snapshot.debian.org/archive/debian/$snapshot/"
security="http://snapshot.debian.org/archive/debian-security/$snapshot/"
out=$(realpath -m -- "${1:-$repo/out}")
mkdir -p -- "$out"
work=$(mktemp -d -- "$out/build.XXXXXXXX")
mkdir "$work/debs"
previous=${DRIFTLARK_PREVIOUS_BUILD:-}
reuse_calamares=false
if [[ -n "$previous" ]]; then
    previous=$(realpath -- "$previous")
    if ! grep -Fxq "snapshot=$snapshot" "$previous/build-info.txt"; then
        echo 'Skipping the previous build because it uses a different Debian snapshot.'
        previous=
    elif diff -qr "$repo/installer/ui" "$previous/calamares-source/ui" >/dev/null 2>&1 &&
        cmp -s "$repo/installer/patch-calamares.py" "$previous/calamares-source/patch-calamares.py" &&
        cmp -s "$repo/installer/DriftlarkDisks.h" "$previous/calamares-source/DriftlarkDisks.h"; then
        reuse_calamares=true
    fi
fi
{
    printf 'snapshot=%s\n' "$snapshot"
    if git -C "$repo" rev-parse HEAD 2>/dev/null; then
        git -C "$repo" status --porcelain
    fi
    dpkg-query -W -f='${binary:Package}\t${Version}\n' live-build debootstrap debian-archive-keyring \
        xorriso dpkg-dev cmake qt6-base-dev g++
} > "$work/build-info.txt"
bash "$repo/packaging/build-debs.sh" "$work/debs" 2>&1 | tee "$work/packages.log"
if [[ "$reuse_calamares" == true ]]; then
    calamares_name=debs/calamares_3.3.14-1+driftlark2_amd64.deb
    calamares="$previous/$calamares_name"
    (cd "$previous"; awk -v name="$calamares_name" '$2 == name { print }' SHA256SUMS |
        sha256sum --check --strict -)
    test "$(dpkg-deb -f "$calamares" Package)" = calamares
    test "$(dpkg-deb -f "$calamares" Version)" = 3.3.14-1+driftlark2
    test "$(dpkg-deb -f "$calamares" Architecture)" = amd64
    install -m 0644 "$calamares" "$work/debs/"
    cp -a --reflink=auto "$previous/calamares-source" "$work/"
    printf 'reused_calamares_sha256=%s\n' "$(sha256sum "$calamares" | cut -d ' ' -f1)" >> "$work/build-info.txt"
else
    bash "$repo/installer/build-calamares.sh" "$work/debs" "${previous:+$previous/calamares-source}" 2>&1 | tee "$work/calamares.log"
fi
cd "$work"

lb config --ignore-system-defaults --mode debian --distribution trixie --architecture amd64 \
    --archive-areas 'main non-free-firmware' --binary-image iso-hybrid \
    --chroot-squashfs-compression-type zstd --chroot-squashfs-compression-level 8 \
    --bootloaders grub-efi --uefi-secure-boot enable --debian-installer none \
    --mirror-bootstrap "$archive" --mirror-chroot "$archive" --mirror-chroot-security "$security" \
    --mirror-binary https://deb.debian.org/debian --mirror-binary-security https://security.debian.org/debian-security \
    --apt apt-get --apt-secure true --apt-options '--yes -o Acquire::Check-Valid-Until=false' \
    --apt-source-archives false --backports false --updates true --security true \
    --linux-packages linux-image --linux-flavours amd64 \
    --image-name driftlark --iso-volume DRIFTLARK_LIVE --checksums sha256 \
    --iso-application 'Driftlark Linux Live' --iso-publisher 'Driftlark Linux' \
    --iso-preparer 'Driftlark Linux' \
    --bootappend-live 'boot=live components username=driftlark-live locales=en_US.UTF-8' \
    --bootappend-live-failsafe 'boot=live components username=driftlark-live locales=en_US.UTF-8 driftlark.mode=diagnostics'
mkdir -p config/packages.chroot config/package-lists config/hooks/live config/bootloaders/grub-pc
cp debs/*.deb config/packages.chroot/
printf '%s\n' driftlark-installer driftlark-utils > config/package-lists/driftlark.list.chroot
install -m 0644 "$repo/build/grub.cfg" config/bootloaders/grub-pc/grub.cfg
sh "$repo/artwork/install-grub.sh" config/includes.binary
install -Dm0644 "$repo/build/media-id" config/includes.binary/.disk/driftlark-id
install -Dm0644 "$repo/build/media-info" config/includes.binary/.disk/info
install -Dm0644 "$repo/build/live-profile.conf" config/includes.binary/live/config.conf.d/driftlark.conf
(
    reuse=none
    if [[ ${DRIFTLARK_LIVE_CACHE:-1} != 0 ]]; then
        command -v zstd >/dev/null || { echo 'Install zstd on the build host.' >&2; exit 1; }
        cache_parent="$out/.live-cache"
        install -d -m 0700 "$cache_parent"
        cache_key=$(live_root_cache_key "$work")
        cache_entry="$cache_parent/$cache_key"
        live_root_package_manifest "$work" > live-packages.tsv
        if live_root_restore; then
            echo "Restored installed Live system from $cache_entry"
            live_root_queue_refresh "$cache_entry/packages.tsv"
            reuse=cache
        elif live_root_seed_from_iso; then
            echo "Restored installed Live system from the verified ISO in $previous"
            live_root_queue_refresh /dev/null
            reuse=iso
        fi
    fi
    if [[ "$reuse" == none ]]; then
        echo 'Building the Live system from Debian packages'
        if [[ -n "$previous" ]]; then
            mkdir -p cache
            for stage in bootstrap packages.bootstrap packages.chroot packages.binary; do
                if [[ -d "$previous/cache/$stage" ]]; then
                    cp -a --reflink=auto "$previous/cache/$stage" cache/
                fi
            done
        fi
        lb bootstrap
    else
        # live-build requires this marker before configuring the restored root.
        mkdir -p .build
        touch .build/bootstrap
    fi
    lb chroot
    if [[ ${DRIFTLARK_LIVE_CACHE:-1} != 0 && "$reuse" != cache ]]; then
        if ! live_root_save; then
            echo 'The Live system could not be cached. Continuing the ISO build.' >&2
        fi
    fi
    apply_live_product_hooks
    if [[ "$stage" == rootfs ]]; then
        exit 0
    fi
    lb installer
    lb binary
    lb source
) 2>&1 | tee live-build.log

if [[ "$stage" == rootfs ]]; then
    printf '%s\n' "$work/chroot"
    exit 0
fi

iso=$(find . -maxdepth 1 -type f -name '*.iso')
manifest=$(find . -maxdepth 1 -type f -name '*.packages')
[[ -f "$iso" && -f "$manifest" ]]
test "$(stat -c %s "$iso")" -le $((5 * 1024 * 1024 * 1024))
bash "$repo/build/verify-iso.sh" "$iso" 2>&1 | tee iso-verification.log
sha256sum "$iso" debs/*.deb > SHA256SUMS
printf '%s\n' "$work/"
