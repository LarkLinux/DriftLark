#!/usr/bin/python3
"""Run native APT operations and expose a read-only snapshot for the desktop."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

APT = "/usr/bin/apt-get"
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
TIMESTAMP = Path("/var/lib/driftlark/last-refresh")
KNOWN_GOOD = Path("/var/lib/driftlark/known-good-kernel")


def run(*args, capture=False):
    return subprocess.run(args, text=True, env=ENV, capture_output=capture, check=False)


def unmetered():
    result = run("/usr/bin/busctl", "--system", "get-property", "org.freedesktop.NetworkManager",
                 "/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager", "Metered", capture=True)
    # NetworkManager NM_METERED_NO is 2. Unknown and guessed connections require consent.
    online = run("/usr/bin/nmcli", "-t", "-f", "STATE", "general", capture=True)
    return result.returncode == 0 and result.stdout.strip() == "u 2" and online.stdout.strip() == "connected"


def on_adequate_power(minimum=30):
    batteries = [p for p in Path("/sys/class/power_supply").glob("*")
                 if (p / "type").read_text().strip() == "Battery"]
    if not batteries:
        return True
    return all(int((p / "capacity").read_text()) >= minimum or
               (p / "status").read_text().strip() in ("Charging", "Full") for p in batteries)


def apt_healthy():
    result = run("/usr/bin/dpkg", "--audit", capture=True)
    return result.returncode == 0 and not result.stdout.strip()


def meta_installed():
    result = run("/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status}", "linux-image-amd64", capture=True)
    return result.returncode == 0 and result.stdout == "installed"


def known_good_kernel():
    if not KNOWN_GOOD.is_file():
        return None
    version = KNOWN_GOOD.read_text().strip()
    if not version or "/" in version or not all(
            Path(f"/boot/{prefix}-{version}").is_file() for prefix in ("vmlinuz", "initrd.img")):
        return None
    return version


def status(minimum=30):
    return {
        "ok": True,
        "unmetered": unmetered(),
        "powerReady": on_adequate_power(minimum),
        "rebootRequired": Path("/run/reboot-required").exists(),
        "dpkgReady": apt_healthy(),
        "kernelMetaInstalled": meta_installed(),
        "knownGoodKernel": known_good_kernel(),
        "lastRefreshUnix": int(TIMESTAMP.stat().st_mtime) if TIMESTAMP.is_file() else None,
        "freeBootBytes": shutil.disk_usage("/boot").free,
        "freeAptBytes": shutil.disk_usage("/var/cache/apt").free,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "plan", "refresh", "refresh-auto", "apply",
                                            "repair", "mark-kernel-good"))
    parser.add_argument("--allow-metered", action="store_true")
    args = parser.parse_args()
    import maintenance
    policy = maintenance.load()
    if args.command == "refresh-auto" and not policy["auto_refresh"]:
        return 0
    if args.command == "status":
        print(json.dumps(status(policy["min_battery_percent"])))
        return 0
    if args.command == "plan":
        return run(APT, "-s", "--no-remove", "upgrade").returncode
    if os.geteuid() != 0:
        raise ValueError("administrator_required")
    if args.command == "mark-kernel-good":
        return run("/usr/lib/driftlark/kernel-guard", "--mark-good").returncode
    if args.command in ("apply", "repair") and not on_adequate_power(policy["min_battery_percent"]):
        raise ValueError("power_required")
    if args.command == "repair":
        return run("/usr/bin/dpkg", "--configure", "-a").returncode
    if not unmetered() and not args.allow_metered:
        if args.command == "refresh-auto":
            return 0
        raise ValueError("network_consent_required")
    if args.command in ("refresh", "refresh-auto"):
        code = run(APT, "-o", "APT::Update::Error-Mode=any", "update").returncode
        if code == 0:
            TIMESTAMP.parent.mkdir(exist_ok=True, mode=0o755)
            TIMESTAMP.touch()
        return code
    if not apt_healthy():
        raise ValueError("repair_required")
    if not meta_installed():
        raise ValueError("kernel_meta_required")
    if not known_good_kernel():
        raise ValueError("validate_running_kernel_first")
    if min(shutil.disk_usage(path).free for path in ("/", "/var/cache/apt")) < policy["reserve_mib"] * 1024**2:
        raise ValueError("insufficient_space")
    # APT owns the dpkg frontend lock throughout the upgrade and handles prompts.
    return run(APT, "--no-remove", "upgrade").returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
