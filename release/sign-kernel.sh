#!/bin/bash
# Offline release step. Never run on a machine that builds untrusted packages.
set -euo pipefail
umask 077
export LC_ALL=C
[[ $# == 4 && $EUID != 0 ]] || { echo 'Usage: sign-kernel.sh VERIFIED_EXPORT NEW_DIR KEY.pem CERT.pem' >&2; exit 2; }
validator=$(realpath "$(dirname "$0")/../system/larkkernel.py")
src=$(realpath "$1")
dest=$(realpath -m "$2")
key=$(realpath "$3")
cert=$(realpath "$4")
[[ -f $key && -f $cert && ! -e $dest && ! -L $dest && -O $key ]]
[[ $(stat -c %a "$key") =~ ^[46]00$ ]]
[[ "$key" != "$src/"* ]]
for tool in sbsign sbverify openssl dpkg-deb modinfo; do command -v "$tool" >/dev/null; done
cd "$src"
sha256sum --strict --quiet -c SHA256SUMS
shopt -s nullglob
images=(linux-image-*-driftlark_*_amd64.deb)
headers=(linux-headers-*-driftlark_*_amd64.deb)
meta=(driftlark-kernel_*_amd64.deb)
[[ ${#images[@]} == 1 && ${#headers[@]} == 1 && ${#meta[@]} == 1 ]]
for file in "$images" "$headers" "$meta"; do
    [[ ! -L $file && $file =~ ^[a-z0-9._+~-]+$ ]]
    grep -Fxq "$(sha256sum -- "$file")" SHA256SUMS
done
python3 -B "$validator" "$src"
name=$(dpkg-deb -f "$images" Package)
release=${name#linux-image-}
[[ $release =~ ^6\.12\.[0-9]+-[0-9]+-driftlark$ ]]
version=$(dpkg-deb -f "$images" Version)
[[ $version =~ ^6\.12\.[0-9]+-[0-9]+\+driftlark$ ]]
[[ $(dpkg-deb -f "$headers" Package) == "linux-headers-$release" ]]
[[ $(dpkg-deb -f "$headers" Version) == "$version" && $(dpkg-deb -f "$meta" Version) == "$version" ]]
work=$(mktemp -d "$(dirname "$dest")/.signed.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
umask 022
mkdir "$work/export"
dpkg-deb -R "$images" "$work/image"
dpkg-deb -R "$meta" "$work/meta"
image="$work/image/boot/vmlinuz-$release"
[[ -f $image && ! -L $image ]]
grep -Fxq 'CONFIG_MODULE_SIG_ALL=y' "$work/image/boot/config-$release"
# Modules are signed by Kbuild before compression with the key embedded in this kernel.
find "$work/image" -type f -name '*.ko*' -print0 > "$work/modules"
test -s "$work/modules"
while IFS= read -r -d '' module; do
    test -n "$(modinfo -F signer "$module")"
done < "$work/modules"
sbsign --key "$key" --cert "$cert" --output "$work/vmlinuz" "$image"
sbverify --cert "$cert" "$work/vmlinuz"
install -m644 "$work/vmlinuz" "$image"
openssl x509 -in "$cert" -outform DER -out "$work/cert.der"
install -Dm644 "$work/cert.der" "$work/image/usr/share/driftlark/secureboot/$release.der"
for part in image meta; do
    cd "$work/$part"
    sed -i "s/^Version:.*/Version: $version+signed1/" DEBIAN/control
    if [[ $part == meta ]]; then
        sed -i "s/$name (= $version)/$name (= $version+signed1)/" DEBIAN/control
        grep -Fq "$name (= $version+signed1)" DEBIAN/control
    fi
    find . -path ./DEBIAN -prune -o -type f -printf '%P\0' | sort -z | xargs -0 -r md5sum > DEBIAN/md5sums
    chmod 644 DEBIAN/control DEBIAN/md5sums
    dpkg-deb --root-owner-group --build . "$work/export"
done
cp "$src/$headers" "$work/export/"
cd "$work/export"
python3 -B "$validator" "$PWD"
sha256sum -- *.deb > SHA256SUMS
sha256sum --strict -c SHA256SUMS
mv -T "$work/export" "$dest"
