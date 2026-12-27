#!/bin/sh
set -eu
test "$#" -eq 2
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
checker="$here/bootcheck.py"
if [ ! -f "$checker" ]; then checker="$here/../system/bootcheck.py"; fi
exec /usr/bin/python3 -B "$checker" live-initrd "$1" "$2"
