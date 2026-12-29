#!/bin/bash
# Run as the logged-in desktop user. Choose a new output prefix for each sample.
set -eu
test "$#" = 1 || { echo 'Usage: bash qa/glass_audit.sh OUTPUT_PREFIX' >&2; exit 2; }
out=$1
umask 077
set -C
ps -eo rss,comm --sort=-rss | head -60 > "$out.ps"
systemctl --user list-units --type service --state running --no-legend --no-pager > "$out.user"
systemctl list-units --type service --state running --no-legend --no-pager > "$out.sys"
dpkg-query -W -f='${db:Status-Abbrev} ${Package} ${Version} ${Installed-Size}\n' > "$out.list"
dpkg --audit > "$out.audit"
apt-get -s check >> "$out.audit" 2>&1
python3 -B "$(dirname "$0")/glass_idle.py" > "$out.json"
