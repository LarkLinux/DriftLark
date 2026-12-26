#!/bin/bash
set -euo pipefail
umask 022
export LC_ALL=C
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
usage() {
    echo "Usage: bash build/larkkernel.sh 6.12.PATCH REVISION BASE_CONFIG KERNEL_ORG_KEYRING NEW_OUTPUT" >&2
    exit 2
}

if [[ $# == 5 ]]; then
    exec python3 -B "$repo/build/larkbuild.py" kernel "$@"
fi
[[ $# == 7 && $6 == --uncached && $7 =~ ^[0-9a-f]{64}$ && $1 =~ ^6\.12\.[0-9]+$ && $2 =~ ^[1-9][0-9]*$ ]] || usage
[[ $(id -u) != 0 && $(uname -s):$(uname -m) == Linux:x86_64 ]] || {
    echo 'Build on amd64 Linux as an unprivileged user.' >&2
    exit 1
}
version=$1
revision=$2
config=$(realpath -- "$3")
keyring=$(realpath -- "$4")
output=$(realpath -m -- "$5")
test -s "$config"
test -s "$keyring"
test ! -e "$output"
for tool in curl xz gpgv tar patch make gcc bc bison flex openssl pahole cpio \
    dpkg-buildpackage dpkg-deb dpkg-checkbuilddeps rsync flock sha256sum python3; do
    command -v "$tool" >/dev/null
done
parent=$(dirname "$output")
mkdir -p "$parent"
cache=$(realpath -m -- "${LARKKERNEL_CACHE:-$repo/out/kernel-cache}")
mkdir -p "$cache"
command -v git >/dev/null
work=$(mktemp -d -- "$parent/.larkkernel.XXXXXXXX")
cleanup() {
    result=$?
    if [[ $result != 0 && -s "$work/artifacts/kernel-build.log" ]]; then
        log=$(mktemp -- "$parent/larkkernel-failed.XXXXXXXX.log")
        cp -- "$work/artifacts/kernel-build.log" "$log"
        printf 'Build log: %s\n' "$log" >&2
    fi
    rm -rf -- "$work"
}
trap cleanup EXIT
mkdir "$work/artifacts"
base="linux-$version"
(
    flock 9
    for file in "$base.tar.xz" "$base.tar.sign"; do
        if [[ ! -s "$cache/$file" ]]; then
            curl --fail --silent --show-error --location --retry 3 \
                --output "$work/$file" "https://cdn.kernel.org/pub/linux/kernel/v6.x/$file"
            mv -- "$work/$file" "$cache/$file"
        fi
        cp -- "$cache/$file" "$work/$file"
    done
) 9>"$cache/$base.lock"
# kernel.org signs the uncompressed archive.
xz -dc "$work/$base.tar.xz" | gpgv --keyring "$keyring" "$work/$base.tar.sign" -
# Only the unprivileged builder can read these objects and module keys.
# The caller holds the kernel cache lock and fingerprints all build inputs.
objects="$cache/objects"
install -d -m 0700 "$objects"
tree="$objects/$7"
if [[ -e "$tree" ]]; then
    [[ -d "$tree" && ! -L "$tree" && -O "$tree" && -s "$tree/config.sha256" ]]
    (cd "$tree/$base"; sha256sum --strict -c ../config.sha256)
    echo 'Resuming a configured LarkKernel tree'
    cd "$tree/$base"
else
    mkdir "$work/source"
    tar -xJf "$work/$base.tar.xz" -C "$work/source"
    cd "$work/source/$base"
fi
# An explicit empty LOCALVERSION also suppresses a VCS suffix in packaging.
export LOCALVERSION=
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(stat -c %Y Makefile)}"
[[ $SOURCE_DATE_EPOCH =~ ^[0-9]+$ ]]
export KBUILD_BUILD_TIMESTAMP
KBUILD_BUILD_TIMESTAMP=$(date -u -d "@$SOURCE_DATE_EPOCH" '+%a %b %d %T UTC %Y')
export KBUILD_BUILD_USER=driftlark KBUILD_BUILD_HOST=larkbuild KBUILD_BUILD_VERSION="$revision"
export KDEB_PKGVERSION="$version-$revision+driftlark"
export KDEB_SOURCENAME=larkkernel
unset KBUILD_OUTPUT KCONFIG_CONFIG
{
    sha256sum "$config" "$repo/kernel/config.fragment"
    while IFS= read -r file || [[ -n "$file" ]]; do
        [[ -z "$file" || "$file" == \#* ]] && continue
        [[ $file =~ ^[0-9A-Za-z._-]+\.patch$ ]]
        path="$repo/kernel/patches/6.12/$file"
        install -Dm644 -- "$path" "$work/artifacts/patches/$file"
        sha256sum "$path"
        if [[ ! -d "$tree" ]]; then patch --batch --forward --fuzz=0 -p1 < "$path"; fi
    done < "$repo/kernel/patches/6.12/series"
    if [[ ! -d "$tree" ]]; then
        scripts/kconfig/merge_config.sh -m "$config" "$repo/kernel/config.fragment"
        scripts/config --set-str LOCALVERSION "-$revision-driftlark"
        make olddefconfig
        python3 "$repo/kernel/check-config.py" .config "$repo/kernel/config.fragment"
        sha256sum .config > ../config.sha256
        mv -T "$work/source" "$tree"
        cd "$tree/$base"
    fi
    python3 "$repo/kernel/check-config.py" .config "$repo/kernel/config.fragment"
    release=$(make -s kernelrelease)
    [[ $release == "$version-$revision-driftlark" ]]
    cp .config "$work/artifacts/config-$release"
    make -j "${LARKKERNEL_JOBS:-$(nproc)}" bindeb-pkg
} 2>&1 | tee "$work/artifacts/kernel-build.log"
cd "$tree/$base"
release=$(make -s kernelrelease)
image="linux-image-$release"
headers="linux-headers-$release"
for pkg in "$image" "$headers"; do
    file="$tree/${pkg}_${KDEB_PKGVERSION}_amd64.deb"
    [[ $(dpkg-deb -f "$file" Package) == "$pkg" ]]
    [[ $(dpkg-deb -f "$file" Version) == "$KDEB_PKGVERSION" ]]
    mv -- "$file" "$work/artifacts/"
done
cp -- "$repo/kernel/config.fragment" "$repo/kernel/patches/6.12/series" "$work/artifacts/"
cp -- "$work/$base.tar.xz" "$work/$base.tar.sign" "$work/artifacts/"
meta="$work/meta"
mkdir -p "$meta/DEBIAN"
cat > "$meta/DEBIAN/control" <<EOF
Package: driftlark-kernel
Version: $KDEB_PKGVERSION
Architecture: amd64
Maintainer: Driftlark Linux <maintainers@driftlark.invalid>
Depends: driftlark-base, linux-image-amd64, $image (= $KDEB_PKGVERSION), $headers (= $KDEB_PKGVERSION)
Suggests: dkms
Description: LarkKernel image and headers with Debian recovery kernel
EOF
dpkg-deb --root-owner-group --build "$meta" "$work/artifacts/"
cd "$work/artifacts"
find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
mv -T -- "$work/artifacts" "$output"
