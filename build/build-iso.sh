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
if [[ -n "$previous" ]]; then
    previous=$(realpath -- "$previous")
    if ! grep -Fxq "snapshot=$snapshot" "$previous/build-info.txt"; then
        previous=
    fi
fi
exec 8>"$out/.larkbuild.lock"
flock 8
{
    printf 'snapshot=%s\n' "$snapshot"
    if git -C "$repo" rev-parse HEAD 2>/dev/null; then
        git -C "$repo" status --porcelain
    fi
    dpkg-query -W -f='${binary:Package}\t${Version}\n' live-build debootstrap debian-archive-keyring \
        xorriso dpkg-dev cmake qt6-base-dev kwin-dev qt6-declarative-dev libqt6opengl6-dev libkf6coreaddons-dev libkf6config-dev libkf6windowsystem-dev libepoxy-dev pkg-config g++
} > "$work/build-info.txt"
# A dedicated builder may prepare the complete package set as a normal user.
# Validate a private copy before allowing live-build to install anything.
if [[ -n "${3:-}" ]]; then
    prepared=$(realpath -- "$3")
    cp -- "$prepared"/*.deb "$work/debs/"
    (cd "$work/debs"; sha256sum -- *.deb) > "$work/input.sha256"
    cmp "$prepared/SHA256SUMS" "$work/input.sha256"
    python3 -B "$repo/build/vbox_kit.py" check-debs "$work/debs"
else
    bash "$repo/packaging/build-debs.sh" "$work/debs" 2>&1 | tee "$work/packages.log"
    if [[ $(cat "$repo/installer/profile") == fallback ]]; then
        python3 -B "$repo/build/larkbuild.py" packages "$work/debs" calamares \
            "${previous:+$previous/calamares-source}" 2>&1 | tee "$work/calamares.log"
    fi
fi
kernel_input=$(realpath -- "${4:?Supply the verified LarkKernel DEB directory as argument 4}")
mkdir "$work/kernel"
cp -- "$kernel_input"/*.deb "$work/kernel/"
(cd "$work/kernel"; sha256sum -- *.deb) > "$work/kernel.sha256"
sed -nE 's/^([0-9a-f]{64}  )(\.\/)?([^/]+\.deb)$/\1\3/p' "$kernel_input/SHA256SUMS" | sort -k2 > "$work/kernel.expected"
cmp "$work/kernel.expected" "$work/kernel.sha256"
test "$(python3 -B "$repo/system/larkkernel.py" "$work/kernel")" = '6.12.123-1+driftlark'
cp -- "$work/kernel"/*.deb "$work/debs/"
cd "$work"
if [[ ${DRIFTLARK_LIVE_CACHE:-1} != 0 ]]; then
    mode=media
    if [[ "$stage" == rootfs ]]; then mode=rootfs; fi
    python3 -B "$repo/build/larkbuild.py" "$mode" "$work"
    if [[ -s reuse-path ]]; then
        echo "Reusing verified $stage"
        cat reuse-path
        exit 0
    fi
fi
compose_live() {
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
    # Keep APT recommendations for hardware support. These exclusions only
    # apply while composing the desktop, never to the installed user's APT.
    mapfile -t optional < "$repo/build/desktop-optional.list"
    for pkg in "${optional[@]}"; do
        [[ "$pkg" =~ ^[a-z0-9][a-z0-9+.-]+$ ]] || exit 1
    done
    mkdir -p config/archives
    {
        printf 'Package: %s\n' "${optional[*]}"
        printf 'Pin: version *\nPin-Priority: -1\n'
    } > config/archives/driftlark-optional.build
    cp debs/*.deb config/packages.chroot/
    printf '%s\n' driftlark-installer driftlark-utils driftlark-kernel > config/package-lists/driftlark.list.chroot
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
                for cached_stage in bootstrap packages.bootstrap packages.chroot packages.binary; do
                    if [[ -d "$previous/cache/$cached_stage" ]]; then
                        cp -a --reflink=auto "$previous/cache/$cached_stage" cache/
                    fi
                done
            fi
            lb bootstrap
        else
            # live-build requires this marker before configuring the restored root.
            mkdir -p .build
            touch .build/bootstrap
        fi
        # Stage the temporary pin explicitly. The copy in config/archives is
        # part of the live-root cache key, not a preference for the final OS.
        pin="$work/chroot/etc/apt/preferences.d/90-driftlark-build.pref"
        [[ ! -e "$pin" && ! -L "$pin" ]] || exit 1
        install -Dm0644 config/archives/driftlark-optional.build "$pin"
        lb chroot
        if [[ -f "$pin" ]]; then
            cmp config/archives/driftlark-optional.build "$pin"
            unlink "$pin"
        fi
        for tool in bin/larkfiles bin/larksettings bin/larkterminal bin/fastfetch bin/larkinstall lib/driftlark/larkinstall-apply lib/x86_64-linux-gnu/libexec/kscreenlocker_greet; do
            [[ -x "$work/chroot/usr/$tool" ]] || { echo "Missing desktop executable: $tool" >&2; exit 1; }
        done
        # Check both fresh and restored roots before publishing either one.
        chroot "$work/chroot" dpkg-query -W -f='${Package}\t${db:Status-Status}\n' > desktop-packages.tsv
        awk -F '\t' '
            NR==FNR { optional[$1]=1; next }
            $2=="installed" && ($1 in optional) {
                print "Unexpected optional desktop package: " $1 > "/dev/stderr"
                failed=1
            }
            END { exit failed }
        ' "$repo/build/desktop-optional.list" desktop-packages.tsv
        if [[ ${DRIFTLARK_LIVE_CACHE:-1} != 0 && "$reuse" != cache ]]; then
            if ! live_root_save; then
                echo 'The Live system could not be cached. Continuing the ISO build.' >&2
            fi
        fi
        chroot "$work/chroot" apt-get --no-download check
        for deb in debs/*.deb; do
            pkg=$(dpkg-deb -f "$deb" Package)
            test "$(chroot "$work/chroot" dpkg-query -W -f='${db:Status-Status} ${Version}' "$pkg")" = "installed $(dpkg-deb -f "$deb" Version)"
        done
        apply_live_product_hooks
        python3 -B "$repo/system/bootcheck.py" prepare-live "$work/chroot" config/bootloaders/grub-pc/grub.cfg
        grub-script-check config/bootloaders/grub-pc/grub.cfg
        # Check packaged executable paths and service dependencies in the real root.
        systemd-analyze --root="$work/chroot" --man=no verify \
            driftlark-firewall.service driftlark-refresh.service driftlark-refresh.timer
        if [[ "$stage" == rootfs ]]; then
            exit 0
        fi
        # The installer stage requires a bootstrap cache even with
        # --debian-installer none; restored Live roots do not carry one.
        if [[ -d cache/bootstrap ]]; then
            lb installer
        fi
        lb binary
        lb source
    ) 2>&1 | tee live-build.log

    if [[ "$stage" == rootfs ]]; then
        if [[ ${DRIFTLARK_LIVE_CACHE:-1} != 0 ]]; then
            python3 -B "$repo/build/larkbuild.py" rootfs "$work" --publish
        fi
        printf '%s\n' "$work/chroot"
        exit 0
    fi
}
if [[ ! -f media-ready ]]; then
    compose_live
fi
iso=$(find . -maxdepth 1 -type f -name '*.iso')
manifest=$(find . -maxdepth 1 -type f -name '*.packages')
[[ -f "$iso" && ( -f "$manifest" || -f media-ready ) ]]
test "$(stat -c %s "$iso")" -le $((5 * 1024 * 1024 * 1024))
bash "$repo/build/verify-iso.sh" "$iso" 2>&1 | tee iso-verification.log
sha256sum "$iso" debs/*.deb > SHA256SUMS
if [[ ${DRIFTLARK_LIVE_CACHE:-1} != 0 ]]; then
    python3 -B "$repo/build/larkbuild.py" media "$work" --publish
fi
printf '%s\n' "$work/"
