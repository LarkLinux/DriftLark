#!/bin/bash
set -euo pipefail
src=$(dirname "$(realpath "$0")")
out=$(realpath -m "$1")
mkdir -p "$(dirname "$out")"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
inc=${KWIN_INCLUDE:-/usr/include}
flags=(-I"$inc" -I"$inc/kwin" -I"$inc/KF6" -I"$inc/KDecoration3" -I"$tmp")
for path in /usr/include/KF6/* "$inc"/KF6/*; do flags+=("-I$path"); done
read -ra qt <<< "$(pkg-config --cflags --libs Qt6Core Qt6Gui Qt6DBus Qt6OpenGL Qt6Quick)"
/usr/lib/qt6/libexec/moc $(pkg-config --cflags Qt6Core Qt6Quick Qt6DBus) "${flags[@]}" "$src/genie.cpp" -o "$tmp/genie.moc"
g++ -std=c++20 -fPIC -O2 -shared "$src/genie.cpp" "${flags[@]}" "${qt[@]}" -lkwin -lKF6CoreAddons -Wl,-z,defs -o "$out"
