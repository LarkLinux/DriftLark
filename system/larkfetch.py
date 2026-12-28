#!/usr/bin/python3
"""DriftLark system overview for terminals and scripts."""
import argparse
from itertools import chain, zip_longest
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import unicodedata


# Braille silhouette sampled from artwork/icon.png. The divider separates the wings.
BIRD = (
    " ⢀",
    " ⠸⣷⣤⣀",
    "  ⢻⣿⣿⣿⣶⣤⣀⡀",
    "   ⠻⣿⣿⣿⣿⣿⣿⣿⣶⣦⣤⣀⡀        |⢀⣀⣀⡀",
    "    ⠙⢿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣷⣦⣄⡀ |⠙⢛⣿⣿⣿⣿⡷⠟⠁",
    "      ⠙⠿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣦ |⣾⣿⣿⣿⡟",
    "        ⠈⠙⠿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⢋|⣼⣿⣿⣿⡿⠁",
    "            ⠉⠙⢿⣿⣿⣿⡿⠟|⣡⣿⣿⣿⣿⡿⠁",
    "              ⣸⣿⠟⣋|⣴⣿⣿⣿⣿⡿⠋",
    "             |⢐⣩⣴⣾⣿⣿⣿⣿⠟⠋",
    "        |⢀⣠⣤⣶⣿⣿⣿⣿⡿⠟⠛⠉",
    "     |⣠⠴⠾⠛⢛⣿⣿⠿⠛⠉⠁",
    "   |⠐⠉  ⢀⣴⠟⠋⠁",
    "      |⠠⠋",
)


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def fields(source, delimiter):
    result = {}
    for line in source.splitlines():
        name, found, value = line.partition(delimiter)
        if found:
            result.setdefault(name.strip(), value.strip())
    return result


def number(value, multiplier=1):
    try:
        result = int(value.split()[0].split(".")[0]) * multiplier
        return result if result >= 0 else None
    except (IndexError, ValueError):
        return None


def graphics():
    try:
        result = subprocess.run(["/usr/bin/lspci", "-mm"], text=True, errors="replace",
                                env={"LC_ALL": "C"}, timeout=2, capture_output=True)
        if result.returncode:
            return []
        names = []
        for line in result.stdout.splitlines():
            row = shlex.split(line)
            if len(row) >= 4 and row[1].startswith(("VGA compatible", "3D controller", "Display controller")):
                names.append(row[2] + " " + row[3])
        return names
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def packages(path=Path("/var/lib/dpkg/status")):
    # Skip descriptions, file lists and unrelated fields without decoding them.
    count, core = 0, None
    name = version = None
    installed = False
    try:
        with path.open("rb") as stream:
            for line in chain(stream, (b"\n",)):
                if line[0] not in b"PSV\r\n":
                    continue
                if line in (b"\n", b"\r\n"):
                    if name and installed:
                        count += 1
                        if name == b"driftlark-core":
                            core = version
                    name = version = None
                    installed = False
                elif line.startswith(b"Package:"):
                    name = line[8:].strip()
                elif line.startswith(b"Status:"):
                    installed = line.split()[-2:] == [b"ok", b"installed"]
                elif line.startswith(b"Version:"):
                    version = line[8:].strip().decode("ascii", "replace")
            return count if stream.tell() else None, core
    except OSError:
        return None, None


def channel():
    path = Path("/etc/apt/sources.list.d/driftlark.sources")
    if not path.exists():
        return "disabled"
    first = read(path).partition("\n")[0]
    prefix = "# Managed by LarkRepo "
    if first.startswith(prefix):
        try:
            config = json.loads(first[len(prefix):])
            if isinstance(config, dict) and config.get("channel") in ("stable", "testing", "unstable"):
                return config["channel"] + (" + security" if config.get("security") is True else "")
        except ValueError:
            pass
    return "unmanaged"


def inventory():
    release = fields(read("/etc/os-release") or read("/usr/lib/os-release"), "=")
    try:
        name = " ".join(shlex.split(release.get("PRETTY_NAME", ""))) or "Linux"
    except ValueError:
        name = "Linux"
    cpu = fields(read("/proc/cpuinfo"), ":")
    memory = fields(read("/proc/meminfo"), ":")
    count, core = packages()
    try:
        disk = shutil.disk_usage("/")
    except OSError:
        disk = None
    return {
        "os": name, "kernel": platform.release(), "architecture": platform.machine(),
        "processor": cpu.get("model name") or platform.processor() or None,
        "cpus": os.cpu_count(), "graphics": graphics(),
        "memory_total_bytes": number(memory.get("MemTotal", ""), 1024),
        "memory_available_bytes": number(memory.get("MemAvailable", ""), 1024),
        "uptime_seconds": number(read("/proc/uptime")),
        "disk_total_bytes": disk.total if disk else None, "disk_used_bytes": disk.used if disk else None,
        "packages": count, "core_version": core, "channel": channel(),
        "shell": Path(os.getenv("SHELL", "")).name or None,
        "session": os.getenv("XDG_SESSION_TYPE") or None,
    }


def clean(text):
    return " ".join("".join(c for c in str(text) if c.isprintable()).split())


def clip(text, limit):
    result, used = "", 0
    for c in text:
        size = 0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1
        if used + size > limit:
            if limit < 4:
                return result
            while used > limit - 3:
                last, result = result[-1], result[:-1]
                used -= 0 if unicodedata.combining(last) else 2 if unicodedata.east_asian_width(last) in "WF" else 1
            return result + "..."
        result += c
        used += size
    return result


def usage(used, total):
    if used is None or not total or not 0 <= used <= total:
        return None
    return f"{used / 2**30:.1f} / {total / 2**30:.1f} GiB  ({used * 100 // total}%)"


def duration(seconds):
    if seconds is None:
        return None
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    return (f"{days}d " if days else "") + f"{hours}h {rest // 60}m"


def render(data, width, color, logo):
    width = max(1, width)
    logo = logo and width >= 76
    space = width - (35 if logo else 0)
    def ink(text, code):
        return f"\033[{code}m{text}\033[0m" if color and text else text
    total, available = data["memory_total_bytes"], data["memory_available_bytes"]
    used = total - available if None not in (total, available) else None
    cpu = data["processor"]
    if cpu and data["cpus"]:
        cpu = f"{cpu} ({data['cpus']})"
    rows = [
        ("Kernel", data["kernel"]), ("LarkCore", data["core_version"]),
        ("Arch", data["architecture"]), ("CPU", cpu),
        *[("GPU", name) for name in data["graphics"]],
        ("Memory", usage(used, total)), ("Disk /", usage(data["disk_used_bytes"], data["disk_total_bytes"])),
        ("Packages", data["packages"]), ("Shell", data["shell"]), ("Session", data["session"]),
        ("Uptime", duration(data["uptime_seconds"])), ("LarkRepo", data["channel"]),
    ]
    title = clean(data["os"])
    lines = [ink(clip(title, space), "1;96"), ink("-" * min(len(title), space), "94")]
    for label, value in rows:
        if value is None:
            continue
        if space < 15:
            lines.append(clip(label + " " + clean(value), space))
        else:
            lines.append(ink(label.ljust(10), "96") + clip(clean(value), space - 10))
    if logo:
        blue = ("38;2;82;103;255", "38;2;72;119;255", "38;2;60;147;255")
        bird = []
        for i, row in enumerate(BIRD):
            wing, _, body = row.partition("|")
            bird.append(ink(wing, blue[min(i // 3, 2)]) + ink(body, "38;2;0;228;255")
                        + " " * (35 - len(wing) - len(body)))
        lines = [(a + b).rstrip() for a, b in zip_longest(bird, lines, fillvalue="")]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument("--json", action="store_true")
    formats.add_argument("--plain", action="store_true", help="print unstyled key/value fields")
    parser.add_argument("--no-logo", action="store_true")
    parser.add_argument("--no-color", action="store_true")
    args = parser.parse_args()
    if platform.system() != "Linux":
        parser.exit(2, "larkfetch requires Linux\n")
    data = inventory()
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    elif args.plain:
        for name, value in data.items():
            if value is not None:
                print(f"{name}: {clean(value)}")
    else:
        tty = sys.stdout.isatty() and os.getenv("TERM") != "dumb"
        color = tty and not args.no_color and "NO_COLOR" not in os.environ
        utf8 = (sys.stdout.encoding or "").lower().replace("-", "") == "utf8"
        print(render(data, shutil.get_terminal_size().columns if tty else 4096, color,
                     tty and utf8 and not args.no_logo))


if __name__ == "__main__":
    main()
