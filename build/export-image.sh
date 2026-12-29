#!/bin/bash
# Only the checksum header and the verified ISO go to stdout.
set -euo pipefail
export LC_ALL=C
repo=$(cd "$(dirname "$0")/.." && pwd)
out=$(realpath -m "$1")
log=$(mktemp)
trap 'rm -f -- "$log"' EXIT
bash "$repo/build/build-iso.sh" "$out" iso "$2" "$3" | tee "$log" >&2
directory=$(tail -n1 "$log")
directory=${directory%/}
[[ $directory == "$out/build."* && ${directory##*/} =~ ^build\.[A-Za-z0-9]+$ ]]
cd "$directory"
sha256sum --strict --quiet -c SHA256SUMS >&2
image=(*.iso)
[[ ${#image[@]} == 1 && -f $image && ! -L $image && $image =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*\.iso$ ]]
awk -v file="$image" '$2 == file || $2 == "./"file {print $1, file; n++} END {exit n!=1}' SHA256SUMS
cat -- "$image"
