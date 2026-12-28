#!/bin/sh
set -eu
if ! grep -Eq '(^| )boot=live( |$)' /proc/cmdline; then
    exit 0
fi
if grep -Eq '(^| )driftlark.mode=diagnostics( |$)' /proc/cmdline; then
    exec /usr/bin/konsole --hold -e /usr/bin/driftlark-diagnostics
fi
if grep -Eq '(^| )driftlark.mode=install( |$)' /proc/cmdline; then
    if [ -x /usr/bin/larkinstall ]; then
        exec /usr/bin/larkinstall
    fi
    exec /usr/bin/driftlark-install
fi
