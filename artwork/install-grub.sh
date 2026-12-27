#!/bin/sh
set -eu
src=$(dirname "$0")
dest=$1/boot/grub/themes/driftlark
install -d "$dest"
for file in theme.txt bird.png wing.png wing18.pf2 wing26.pf2 font-license.txt; do
    install -m 0644 "$src/$file" "$dest/"
done
