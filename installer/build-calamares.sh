#!/bin/bash
set -euo pipefail
export LC_ALL=C
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
out=$(realpath -- "$1")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
version=3.3.14-1
cd "$work"
if [[ -n "${2:-}" && -f "$2/calamares_${version}.dsc" ]]; then
    cp "$2"/calamares_*.dsc "$2"/calamares_*.tar.* .
    echo "6dcf28679e2e8bb1010627e5d52b448f3273023fab39f99b4ea12ea8ba5fcaa7  calamares_${version}.dsc" | sha256sum --check --strict -
    dpkg-source -x "calamares_${version}.dsc"
else
    apt-get source "calamares=$version"
fi
mkdir -p "$out/../calamares-source"
cp -- calamares_*.dsc calamares_*.tar.* "$repo/installer/patch-calamares.py" "$repo/installer/DriftlarkDisks.h" \
    "$out/../calamares-source/"
cp -R "$repo/installer/ui" "$out/../calamares-source/"
cd calamares-3.3.14
python3 "$repo/installer/patch-calamares.py" "$PWD"
dpkg-parsechangelog --show-field Version | grep -Fx "$version"
{
    printf 'calamares (%s+driftlark2) trixie; urgency=medium\n\n' "$version"
    printf '  * Add the Driftlark desktop installer shell and searchable language list.\n'
    printf '  * Require explicit selection and revalidate the whole-disk target.\n\n'
    printf ' -- Driftlark Linux <maintainers@driftlark.invalid>  Tue, 15 Dec 2026 00:00:00 +0000\n\n'
    cat debian/changelog
} > debian/changelog.driftlark
mv debian/changelog.driftlark debian/changelog
# Preserve the upstream copyright file and document our installer additions.
cat >> debian/copyright <<'NOTICE'

Files: src/modules/partition/core/DriftlarkDisks.h
 src/modules/welcome/DriftlarkLanguageForm.h
 src/calamares/Pages.h
 src/calamares/DriftlarkShell.h
Copyright: DriftLark contributors
License: GPL-3+
 The DriftLark additions are licensed under GNU GPL version 3 or later.
 See /usr/share/common-licenses/GPL-3 for the full license.
NOTICE
dpkg-buildpackage -b -us -uc
install -m 0644 "../calamares_${version}+driftlark2_amd64.deb" "$out/"
