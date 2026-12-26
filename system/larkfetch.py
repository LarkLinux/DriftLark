#!/usr/bin/python3
"""Report platform information from the host filesystem."""
import argparse
import json
import os
from pathlib import Path
import platform
import shlex


def read(path):
    try:
        return Path(path).read_text(errors="replace")
    except OSError:
        return ""


def fields(source, delimiter):
    result = {}
    for line in source.splitlines():
        name, found, value = line.partition(delimiter)
        if found:
            result.setdefault(name.strip(), value.strip())
    return result


def inventory():
    release = fields(read("/etc/os-release") or read("/usr/lib/os-release"), "=")
    name = release.get("PRETTY_NAME", "Linux")
    try:
        name = " ".join(shlex.split(name)) or "Linux"
    except ValueError:
        name = "Linux"
    cpu = fields(read("/proc/cpuinfo"), ":")
    memory = fields(read("/proc/meminfo"), ":")
    total = memory.get("MemTotal", "").split()
    available = memory.get("MemAvailable", "").split()
    uptime = read("/proc/uptime").split()
    return {
        "os": name,
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "processor": cpu.get("model name") or platform.processor() or None,
        "cpus": os.cpu_count(),
        "memory_total_bytes": int(total[0]) * 1024 if total else None,
        "memory_available_bytes": int(available[0]) * 1024 if available else None,
        "uptime_seconds": int(float(uptime[0])) if uptime else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if platform.system() != "Linux":
        parser.exit(2, "larkfetch requires Linux\n")
    data = inventory()
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        for key, value in data.items():
            if value is not None:
                print(f"{key}: {value}")


if __name__ == "__main__":
    main()
