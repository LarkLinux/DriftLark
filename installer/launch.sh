#!/bin/sh
set -eu
grep -Eq '(^| )boot=live( |$)' /proc/cmdline
test -d /sys/firmware/efi
/usr/bin/xhost +si:localuser:root
trap '/usr/bin/xhost -si:localuser:root >/dev/null' EXIT HUP INT TERM
/usr/bin/pkexec /usr/bin/calamares
