#!/bin/bash
# Accept exactly the one final newline stripped by cleartext signature decoding.
set -euo pipefail
[[ $# == 3 ]] || exit 2
index=$1
keyring=$(realpath -- "$2")
output=$3
test ! -e "$output"
for file in InRelease Release Release.gpg; do
    [[ -s "$index/$file" && ! -L "$index/$file" ]]
done
gpgv --keyring "$keyring" --output "$output" "$index/InRelease"
gpgv --keyring "$keyring" "$index/Release.gpg" "$index/Release"
if ! cmp -s "$output" "$index/Release"; then
    { cat "$output"; printf '\n'; } | cmp - "$index/Release"
fi
