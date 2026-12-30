#!/bin/sh
set -eu
if ! grep -Eq '(^| )boot=live( |$)' /proc/cmdline; then
    exit 0
fi
# Only the live user's home gets a trusted desktop launcher.
desktop=$(xdg-user-dir DESKTOP || true)
case "$desktop" in
    "$HOME"/*) ;;
    *) desktop="$HOME/Desktop" ;;
esac
source=/usr/share/applications/larkinstall.desktop
if [ -f "$source" ] && [ -x /usr/bin/larkinstall ]; then
    if [ ! -e "$desktop/larkinstall.desktop" ]; then
        install -Dm755 "$source" "$desktop/larkinstall.desktop" || echo 'Could not create LarkInstall shortcut' >&2
    fi
fi
if grep -Eq '(^| )driftlark.mode=diagnostics( |$)' /proc/cmdline; then
    exec /usr/bin/larkterminal --hold -e /usr/bin/driftlark-diagnostics
fi
if grep -Eq '(^| )driftlark.mode=install( |$)' /proc/cmdline; then
    if [ -x /usr/bin/larkinstall ]; then
        exec /usr/bin/larkinstall
    fi
    exec /usr/bin/driftlark-install
fi
