# LarkTerminal

Open the terminal from the Glass dock, application menu, or the folder actions in LarkFiles. Each tab owns a VTE pseudo-terminal. A new tab follows the shell's current directory when the process is readable, otherwise it starts in your home directory.

| Shortcut | Action |
| --- | --- |
| Ctrl+Shift+T / Ctrl+Shift+W | Open / close a tab |
| Ctrl+PageUp / Ctrl+PageDown | Switch tabs |
| Ctrl+Shift+C / Ctrl+Shift+V | Copy / paste |
| Ctrl++ / Ctrl+- / Ctrl+0 | Increase, decrease, or reset the font size |

Run a command directly, without a shell parsing the arguments. Put the command last.

```sh
larkterminal --workdir "$HOME" --hold -e git --version
```

Closing a tab can terminate its jobs. The confirmation dialog checks for a foreground job. It cannot detect every background job or unsaved shell state.

## Desktop QA

Run these checks as a regular user in a graphical session. The first test opens a temporary terminal and exercises the PTY, working directory and tab lifecycle. The second measures the whole guest after a 25-second settling period.

```sh
python3 -B qa/terminal_session.py
bash qa/glass_audit.sh "$HOME/glass-$(date +%s)"
```

Keep the VM settings and open applications identical between measurements. Memory is MemTotal minus MemAvailable. CPU is the busy fraction across all virtual CPUs excluding idle and I/O wait. The JSON includes 15 samples at two-second intervals and the median process count. The process list is a startup snapshot. Do not add RSS values across processes because shared libraries would be counted repeatedly.

New home directories skip the automatic launch of KDE Connect, XWayland Video Bridge and Discover Notifier. Existing profiles keep their own preferences. To restore one installed component's default startup behavior, move its matching override from ~/.config/autostart to a backup directory and sign in again. X11 applications that share a screen under Wayland may need the bridge. Konsole remains available for recovery and live diagnostics.
