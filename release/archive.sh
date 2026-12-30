#!/bin/bash
set -euo pipefail
export LC_ALL=C
umask 022

usage() {
    echo "Usage: $0 DEB_DIRECTORY NEW_ARCHIVE_DIRECTORY SIGNING_FINGERPRINT [CHANNEL]" >&2
    exit 2
}
[[ $# == 3 || $# == 4 ]] || usage
packages=$(realpath -- "$1")
destination=$(realpath -m -- "$2")
signer=$3
suite=${4:-trixie}
case "$suite" in
    trixie|stable|testing|unstable|security) ;;
    *) usage ;;
esac
index="dists/$suite/main/binary-amd64"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(date +%s)}"
[[ $SOURCE_DATE_EPOCH =~ ^[0-9]+$ ]]
script_dir=$(cd -- "$(dirname -- "$0")" && pwd)
for tool in python3 apt-ftparchive dpkg-deb gzip gpg gpgv flock; do
    command -v "$tool" >/dev/null
done
exec 9>"$(dirname -- "$destination")/.driftlark-archive.lock"
flock 9
[[ $signer =~ ^[[:xdigit:]]{40}$ || $signer =~ ^[[:xdigit:]]{64}$ ]] || usage
test ! -e "$destination"
shopt -s nullglob
pool=()
declare -A seen=()
for deb in "$packages"/*.deb; do
    name=$(dpkg-deb -f "$deb" Package)
    case "$name" in
        driftlark-base|driftlark-desktop|driftlark-projects|driftlark-fastfetch|driftlark-core|driftlark-base-files|driftlark-release|driftlark-defaults|driftlark-branding|driftlark-firmware|driftlark-security|driftlark-kernel|driftlark-utils|driftlark-keyring|linux-image-*-driftlark|linux-headers-*-driftlark) ;;
        *) continue ;;
    esac
    arch=$(dpkg-deb -f "$deb" Architecture)
    case "$arch" in amd64|all) ;; *) echo "Unsupported architecture: $deb" >&2; exit 1 ;; esac
    version=$(dpkg-deb -f "$deb" Version)
    identity="$name:$version:$arch"
    if [[ ${seen[$identity]+present} ]]; then
        echo "Duplicate package: $identity" >&2
        exit 1
    fi
    seen[$identity]=1
    pool+=("$deb")
done
test "${#pool[@]}" -gt 0
if [[ $suite == trixie ]]; then
    for required in driftlark-base driftlark-desktop driftlark-projects; do
        found=false
        for identity in "${!seen[@]}"; do
            [[ $identity != "$required:"* ]] || found=true
        done
        "$found"
    done
fi
stage=$(mktemp -d -- "$(dirname -- "$destination")/.driftlark-publish.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
cd "$stage"
mkdir -p pool "$index"
cp -- "${pool[@]}" pool/
apt-ftparchive packages pool > "$index/Packages"
gzip -n -k "$index/Packages"
apt-ftparchive \
    -o APT::FTPArchive::Release::Origin=Driftlark \
    -o APT::FTPArchive::Release::Label=Driftlark \
    -o "APT::FTPArchive::Release::Suite=$suite" \
    -o "APT::FTPArchive::Release::Codename=$suite" \
    -o "APT::FTPArchive::Release::Date=$(date -Ru -d "@$SOURCE_DATE_EPOCH")" \
    -o APT::FTPArchive::Release::Architectures=amd64 \
    -o APT::FTPArchive::Release::Components=main \
    release "dists/$suite" > Release.tmp
# The signed validity interval is independent of the package build timestamps.
expires=$(date -Ru -d "@$((SOURCE_DATE_EPOCH + 14 * 86400))")
{ printf 'Valid-Until: %s\n' "$expires"; cat Release.tmp; } > "dists/$suite/Release"
rm -- Release.tmp
gpg --batch --local-user "$signer" --clearsign --output "dists/$suite"/InRelease "dists/$suite"/Release
gpg --batch --local-user "$signer" --armor --detach-sign --output "dists/$suite"/Release.gpg "dists/$suite"/Release
gpg --batch --export "$signer" > driftlark-archive.gpg
test -s driftlark-archive.gpg
bash "$script_dir/verify-release.sh" "dists/$suite" "$stage/driftlark-archive.gpg" "$stage/verified.tmp"
rm -- "$stage/verified.tmp"
sha256sum -- pool/*.deb "$index/Packages" "$index/Packages.gz" > SHA256SUMS
python3 "$script_dir/verify_snapshot.py" "$stage" "$suite" "dists/$suite/Release"
chmod 0755 "$stage"
chmod 0644 pool/*.deb
mv -T -- "$stage" "$destination"
trap - EXIT
