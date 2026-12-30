#!/bin/bash
# Build the native Fastfetch CLI. Keep upstream flag parsing and user configuration.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dest=$1
tarball=fastfetch_2.40.4+dfsg.orig.tar.xz
cache=${LARKBUILD_CACHE:-$HOME/.cache/larkbuild}/sources
mkdir -p "$cache"
if [[ ! -f $cache/$tarball ]]; then
    apt-get source --download-only fastfetch=2.40.4+dfsg-1
    install -m644 "$tarball" "$cache/$tarball"
fi
echo "b911f8d802bd79efc6d15d6c9f3e032fe65d7a9eaaf14e1728d873bfc3f15ee0  $cache/$tarball" | sha256sum -c -
mkdir source
tar -xf "$cache/$tarball" --strip-components=1 -C source
install -m644 "$here/driftlark.txt" source/src/logo/ascii/driftlark.txt
python3 - <<'PY'
from pathlib import Path
p=Path('source/src/logo/builtin.c')
text=p.read_text()
anchor='    // Debian\n'
assert text.count(anchor)==1
text=text.replace(anchor, """    // DriftLark
    {
        .names = {"DriftLark", "driftlark-linux", "driftlark_small"},
        .lines = FASTFETCH_DATATEXT_LOGO_DRIFTLARK,
        .colors = { FF_COLOR_FG_BLUE, FF_COLOR_FG_CYAN },
        .colorKeys = FF_COLOR_FG_CYAN,
        .colorTitle = FF_COLOR_FG_BLUE,
    },
"""+anchor)
p.write_text(text)
PY
cmake -S source -B obj -DCMAKE_BUILD_TYPE=Release -DCMAKE_SKIP_RPATH=ON -DENABLE_SYSTEM_YYJSON=ON \
    -DBUILD_FLASHFETCH=OFF -DSET_TWEAK=OFF -DENABLE_PROPRIETARY_GPU_DRIVER_API=OFF
cmake --build obj --target fastfetch --parallel "${CMAKE_BUILD_PARALLEL_LEVEL:-4}"
install -Dm755 obj/fastfetch "$dest/usr/bin/fastfetch"
install -Dm644 source/LICENSE "$dest/usr/share/doc/driftlark-fastfetch/LICENSE.fastfetch"
"$dest/usr/bin/fastfetch" --list-logos | grep -i driftlark >/dev/null
