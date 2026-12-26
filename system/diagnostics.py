#!/usr/bin/python3
"""Emit a reviewable report made from a fixed set of non-personal fields."""
import argparse
import json
from pathlib import Path
import re
import subprocess


UNITS = ("NetworkManager", "sddm", "bluetooth", "cups", "driftlark-firewall", "apparmor")
UNIT_STATES = frozenset(("active", "inactive", "failed", "activating", "deactivating", "reloading"))


def command(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None


def state(unit):
    result = command("/usr/bin/systemctl", "is-active", unit + ".service")
    value = result.stdout.strip() if result else ""
    return value if value in UNIT_STATES else "unknown"


def release():
    candidate = Path("/proc/sys/kernel/osrelease").read_text().strip()
    return candidate if re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}(?:-[A-Za-z0-9.+]+)*", candidate) else "unknown"


def secure_boot():
    entries = Path("/sys/firmware/efi/efivars").glob("SecureBoot-*")
    try:
        value = next(entries).read_bytes()
    except (OSError, StopIteration):
        return "unknown"
    return {0: "disabled", 1: "enabled"}.get(value[4], "unknown") if len(value) == 5 else "unknown"


def firmware_failures():
    result = command("/usr/bin/journalctl", "--boot", "--dmesg", "--quiet", "--no-pager",
                     "--output=cat", "--grep=Direct firmware load .* failed|failed to load firmware")
    if not result or result.returncode != 0:
        return None
    return len(result.stdout.splitlines())


def last_install_checkpoint():
    try:
        status = json.loads(Path("/run/driftlark-installer/status.json").read_text())
        value = status.get("lastCompleted") if isinstance(status, dict) else None
        return value if value in ("confirmed", "partitioned", "copied", "configured") else None
    except (OSError, ValueError):
        return None


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    report = {
        "schemaVersion": 1,
        "kernelRelease": release(),
        "uefi": Path("/sys/firmware/efi").is_dir(),
        "secureBoot": secure_boot(),
        "services": {unit: state(unit) for unit in UNITS},
        "firmwareFailureCount": firmware_failures(),
        "lastInstallCheckpoint": last_install_checkpoint(),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
