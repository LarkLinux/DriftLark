#!/usr/bin/python3
"""Run native APT operations and expose a read-only snapshot for the desktop."""
import argparse
import json
import os
import re
import time
from contextlib import contextmanager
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
    if KNOWN_GOOD.is_symlink() or not KNOWN_GOOD.is_file():
        return None
    version = KNOWN_GOOD.read_text().strip()
    if not re.fullmatch(r"[0-9][0-9A-Za-z.+~-]*", version) or not all(
            p.is_file() and not p.is_symlink() and p.stat().st_size
            for p in (Path(f"/boot/vmlinuz-{version}"), Path(f"/boot/initrd.img-{version}"))):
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


def simulation(machine=False):
    args = (APT, "-s", "--no-remove", "--with-new-pkgs", "upgrade")
    if not machine:
        return run(*args).returncode
    result = run(*args, capture=True)
    packages = []
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            if not line.startswith("Inst "):
                continue
            match = re.match(r"Inst ([a-z0-9.+:-]+) (?:\[([^\]]+)\] )?\(([^ )]+)", line)
            if not match:
                raise ValueError("unrecognized APT simulation output")
            packages.append(dict(package=match[1], installed=match[2], candidate=match[3]))
    print(json.dumps({"ok": result.returncode == 0, "packages": packages}))
    return result.returncode


@contextmanager
def lock():
    import fcntl
    with open("/run/driftlark-update.lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def refresh():
    code = run(APT, "-o", "APT::Update::Error-Mode=any", "update").returncode
    if code == 0:
        TIMESTAMP.parent.mkdir(exist_ok=True, mode=0o755)
        TIMESTAMP.touch()
    return code


def transaction(args, policy):
    if args.command == "mark-kernel-good":
        return run("/usr/lib/driftlark/kernel-guard", "--mark-good").returncode
    if args.command in ("apply", "repair") and not on_adequate_power(policy["min_battery_percent"]):
        raise ValueError("power_required")
    if args.command == "repair":
        return run("/usr/bin/dpkg", "--configure", "-a").returncode
    if not args.allow_metered and not unmetered():
        if args.command == "refresh-auto":
            return None
        raise ValueError("network_consent_required")
    if args.command in ("refresh", "refresh-auto"):
        return refresh()
    if args.command not in ("apply", "download"):
        raise ValueError("unknown transaction")
    if not apt_healthy():
        raise ValueError("repair_required")
    if args.command == "apply":
        if not meta_installed():
            raise ValueError("kernel_meta_required")
        backup = known_good_kernel()
        if not backup:
            raise ValueError("validate_running_kernel_first")
        import bootcheck
        bootcheck.verify_pair(Path("/"), backup)
    if min(shutil.disk_usage(path).free for path in ("/", "/var/cache/apt")) < policy["reserve_mib"] * 1024**2:
        raise ValueError("insufficient_space")
    code = refresh() or simulation()
    if code:
        return code
    options = ["--download-only"] if args.command == "download" else []
    return run(APT, "--no-remove", "--with-new-pkgs", *options, "upgrade").returncode


HISTORY = Path("/var/lib/driftlark/update-history.json")


def history():
    if not HISTORY.exists():
        return []
    entries = json.loads(HISTORY.read_text())
    if not isinstance(entries, list):
        raise ValueError("invalid_update_history")
    return entries


def recorded(args, policy):
    import maintenance
    entries = history()[-49:]
    event = {"command": args.command, "started": int(time.time()), "result": "started"}
    entries.append(event)
    maintenance.write(HISTORY, entries)
    try:
        code = transaction(args, policy)
        event.update(result="skipped" if code is None else "failed" if code else "ok", exitCode=code)
        return code or 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        event.update(result="failed", reason=str(error) if isinstance(error, ValueError) else "io_error")
        raise
    finally:
        event["finished"] = int(time.time())
        maintenance.write(HISTORY, entries)


def main():
    if Path(sys.argv[0]).name == "larkrepo":
        import repository
        return repository.cli(sys.argv[1:], run, unmetered, lock)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("status", "plan", "refresh", "refresh-auto", "download",
                                            "apply", "repair", "history", "mark-kernel-good"))
    parser.add_argument("--allow-metered", action="store_true")
    parser.add_argument("--json", action="store_true", help="machine-readable plan")
    args = parser.parse_args()
    if args.command == "history":
        print(json.dumps(history(), indent=2))
        return 0
    if args.command == "plan":
        return simulation(args.json)
    import maintenance
    policy = maintenance.load()
    if args.command == "refresh-auto" and not policy["auto_refresh"]:
        return 0
    if args.command == "status":
        print(json.dumps(status(policy["min_battery_percent"])))
        return 0
    if os.geteuid() != 0:
        raise ValueError("administrator_required")
    if args.command == "refresh-auto" and args.allow_metered:
        raise ValueError("automatic_refresh_requires_unmetered_network")
    with lock():
        return recorded(args, policy)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
