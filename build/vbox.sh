#!/bin/bash
# Run only in the dedicated Debian builder as the non-root build user.
set -euo pipefail
umask 022
export PATH="$PATH:/usr/sbin:/sbin"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
repo=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
cd "$repo"
action=${1:-check}
case "$action" in check|prepare|packages|kernel|iso|full) ;; *) echo "Unknown build action" >&2; exit 2 ;; esac
[[ $# -le 1 && $EUID != 0 && $(uname -m) == x86_64 && $(dpkg --print-architecture) == amd64 ]]
. /etc/os-release
[[ "$ID:${VERSION_CODENAME:-}" == debian:trixie ]]
# Shared and temporary filesystems cannot host the live-build mount tree.
[[ $(findmnt -nro FSTYPE -T "$repo") == ext4 ]] || { echo 'Extract on the guest ext4 disk.' >&2; exit 1; }
[[ "$repo" != *[[:space:]]* ]]
if [[ -f INPUT.sha256 ]]; then sha256sum --quiet --strict -c INPUT.sha256; fi
out="$HOME/larkbuild/out"
mkdir -p "$out"
[[ $(findmnt -nro FSTYPE -T "$out") == ext4 ]]
export LARKBUILD_CACHE="$out/.larkbuild-$UID" LARKKERNEL_CACHE="$out/kernel-cache"
mkdir -p "$out"/{logs,tmp,inputs}
exec 9>"$out/.builder.lock"
flock -n 9 || { echo 'Another builder is active.' >&2; exit 1; }
log="$out/logs/$(date -u +%Y%m%dT%H%M%SZ)-$action.log"
exec > >(tee -a "$log") 2>&1
trap 'echo "Failed during $action at line $LINENO. See $log" >&2' ERR
export TMPDIR="$out/tmp"
cpus=$(nproc)
mem=$(awk '/^MemTotal:/ {print int($2/1048576)}' /proc/meminfo)
jobs=$cpus
if (( jobs > mem )); then jobs=$mem; fi
if (( jobs < 1 )); then jobs=1; fi
export LARKKERNEL_JOBS=$jobs DEB_BUILD_OPTIONS="parallel=$jobs" CMAKE_BUILD_PARALLEL_LEVEL=$jobs
version=${LARKKERNEL_VERSION:-6.12.123}
revision=${LARKKERNEL_REVISION:-1}
[[ $version =~ ^6\.12\.[0-9]+$ && $revision =~ ^[1-9][0-9]*$ ]]
config="/boot/config-$(uname -r)"
key="$out/inputs/kernel-org.gpg"
signer=647F28654894E3BD457199BE38DBBDC86092693E
echo "Debian trixie amd64, $cpus CPUs, $mem GiB RAM, $jobs jobs"
df -h "$out"

if [[ $action == prepare ]]; then
    source_file=/etc/apt/sources.list.d/driftlark-build.list
    line='deb-src [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://deb.debian.org/debian trixie main'
    if [[ ! -e $source_file ]]; then
        printf '%s\n' "$line" | sudo tee "$source_file" >/dev/null
    else
        grep -Fxq "$line" "$source_file"
    fi
    sudo apt-get -o APT::Update::Error-Mode=any update
    sudo apt-get --no-remove --no-install-recommends install \
        ca-certificates debian-archive-keyring git curl gnupg gpgv dirmngr python3 \
        build-essential cmake qt6-base-dev kwin-dev qt6-declarative-dev libqt6opengl6-dev libkf6coreaddons-dev libkf6config-dev libkf6windowsystem-dev libepoxy-dev pkg-config dpkg-dev debhelper fakeroot bc bison flex \
        libssl-dev libelf-dev libdw-dev libcap-dev libncurses-dev libyyjson-dev librsvg2-bin x11-apps pkg-config pahole \
        openssl cpio rsync xz-utils zstd kmod patch live-build debootstrap xorriso \
        squashfs-tools dosfstools mtools apt-utils grub-common initramfs-tools-core \
        nftables tmux pinentry-curses
    if [[ $(cat installer/profile) == fallback ]]; then
        sudo apt-get --no-remove --no-install-recommends build-dep calamares=3.3.14-1
    fi
    install -d -m0700 "$out/inputs/public-keys"
    gpg --homedir "$out/inputs/public-keys" --batch --auto-key-locate clear,wkd --locate-keys gregkh@kernel.org
    gpg --homedir "$out/inputs/public-keys" --batch --export "$signer" > "$key.new"
    test -s "$key.new"
    mv -f "$key.new" "$key"
fi

for tool in apt-ftparchive dpkg-buildpackage cmake gcc grub-script-check lsinitramfs \
    lb debootstrap xorriso mksquashfs zstd gpgv pahole rsync nft systemd-analyze; do
    command -v "$tool" >/dev/null || { echo "Missing $tool. Run prepare." >&2; exit 1; }
done
test -r "$config"
test -s "$key"
actual=$(gpg --batch --with-colons --show-keys "$key" | awk -F: '$1=="pub"{want=1} want && $1=="fpr"{print $10; want=0}')
[[ "$actual" == "$signer" ]]
audit=$(dpkg --audit)
[[ -z $audit ]] || { echo "$audit" >&2; exit 1; }
if [[ $(cat installer/profile) == fallback ]]; then
    apt-cache showsrc calamares | grep -Fx 'Version: 3.3.14-1' >/dev/null
fi
grub-script-check build/grub.cfg
if unshare --user --map-root-user --net true 2>/dev/null; then
    unshare --user --map-root-user --net nft --check -f system/root/etc/driftlark/firewall.nft
else
    sudo nft --check -f system/root/etc/driftlark/firewall.nft
fi
bash build/larktest.sh offline
python3 -B build/larkbuild.py plan
if [[ $action == check || $action == prepare ]]; then
    echo 'Preflight complete. No compilation requested.'
    exit 0
fi

free=$(df -B1 --output=avail "$out" | tail -1)
case "$action" in full) need=60 ;; iso) need=40 ;; kernel) need=25 ;; packages) need=8 ;; esac
if (( free < need * 1024**3 )); then
    echo "Builder space guard: $need GiB free required for $action" >&2
    exit 1
fi
run=$(mktemp -d "$out/run.XXXXXXXX")
mkdir "$run/export"
if [[ $action == iso ]]; then
    mkdir "$run/kernel"
    cd "$out/latest-kernel"
    sha256sum --strict -c SHA256SUMS
    cp --reflink=auto -- *.deb SHA256SUMS "$run/kernel/"
    cd "$repo"
elif [[ $action == kernel || $action == full ]]; then
    bash build/larkkernel.sh "$version" "$revision" "$config" "$key" "$run/kernel"
    (cd "$run/kernel"; sha256sum --strict --quiet -c SHA256SUMS)
    cp --reflink=auto "$run/kernel"/*.deb "$run/export/"
    python3 -B system/larkkernel.py "$run/export"
fi
if [[ $action != kernel ]]; then
    mkdir "$run/debs"
    bash packaging/build-debs.sh "$run/debs" all
    if [[ $(cat installer/profile) == fallback ]]; then
        python3 -B build/larkbuild.py packages "$run/debs" calamares
    fi
    python3 -B build/vbox_kit.py check-debs "$run/debs"
    (cd "$run/debs"; sha256sum -- *.deb > SHA256SUMS)
    cp --reflink=auto "$run/debs"/*.deb "$run/export/"
fi
if [[ $action == full || $action == iso ]]; then
    bash build/check-dependencies.sh "$run/debs" "$run/kernel"
    if [[ $action == iso ]]; then cp --reflink=auto "$run/kernel"/*.deb "$run/export/"; fi
    # Keep a single sudo session across the build and read-only export.
    sudo bash build/export-image.sh "$out/live" "$run/debs" "$run/kernel" | (
        read -r expected filename
        [[ $expected =~ ^[0-9a-f]{64}$ && $filename =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*\.iso$ ]]
        cat > "$run/export/$filename"
        printf '%s  %s\n' "$expected" "$run/export/$filename" | sha256sum --strict -c -
    )
fi
(cd "$run/export"; sha256sum -- * > SHA256SUMS; sha256sum --strict -c SHA256SUMS)
ln -s "$run/export" "$run/ready"
mv -Tf "$run/ready" "$out/latest-$action"
echo "Verified export: $out/latest-$action"
