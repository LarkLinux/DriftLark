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
GRUB_ENV = Path("/boot/grub/grubenv")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
TIMESTAMP = Path("/var/lib/driftlark/last-refresh")
KNOWN_GOOD = Path("/var/lib/driftlark/known-good-kernel")


def run(*args, capture=False):
    return subprocess.run(args, text=True, env=ENV, capture_output=capture, check=False)


def unmetered():
    result = run("/usr/bin/busctl", "--system", "get-property", "org.freedesktop.NetworkManager",
                 "/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager", "Metered", capture=True)
    # NetworkManager NM_METERED_NO is 2. Unknown and guessed connections require consent.
    if result.returncode or result.stdout.strip() != "u 2":
        return False
    online = run("/usr/bin/nmcli", "-t", "-f", "STATE", "general", capture=True)
    return online.returncode == 0 and online.stdout.strip() == "connected"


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


def parse_plan(text):
    changes = []
    for line in text.splitlines():
        if line.startswith("Inst "):
            match = re.match(r"Inst ([a-z0-9.+:-]+) (?:\[([^\]]+)\] )?\(([^ )]+)", line)
            if not match:
                raise ValueError("unrecognized APT simulation output")
            changes.append(dict(package=match[1], installed=match[2], candidate=match[3]))
        elif line.startswith(("Remv ", "Purg ")):
            match = re.match(r"(?:Remv|Purg) ([a-z0-9.+:-]+) \[([^\]]+)\]", line)
            if not match:
                raise ValueError("unrecognized APT removal")
            changes.append(dict(package=match[1], installed=match[2], candidate=None))
    return changes


def simulation(machine=False, changes=None):
    args = (APT, "-s", "--no-remove", "--with-new-pkgs", "upgrade")
    result = run(*args, capture=True)
    packages = [] if result.returncode else parse_plan(result.stdout)
    if any(p["candidate"] is None for p in packages):
        raise ValueError("unexpected removal during upgrade")
    if changes is not None:
        changes.extend(packages)
    if machine:
        print(json.dumps({"ok": result.returncode == 0, "packages": packages}))
    else:
        print(result.stdout, end="")
        if result.stderr:
            print(result.stderr, file=sys.stderr, end="")
    return result.returncode


def check_fallback():
    if not meta_installed():
        raise ValueError("kernel_meta_required")
    backup = known_good_kernel()
    if not backup:
        raise ValueError("validate_running_kernel_first")
    import bootcheck
    bootcheck.verify_pair(Path("/"), backup)


@contextmanager
def lock():
    import fcntl
    with open("/run/driftlark-update.lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def auto_defer(policy):
    # Called under the update lock. A successful manual refresh counts too.
    try:
        age = time.time() - TIMESTAMP.stat().st_mtime
        if 0 <= age < 20 * 3600:
            return "fresh"
    except FileNotFoundError:
        pass
    if not on_adequate_power(policy["min_battery_percent"]):
        return "battery"
    import larkresources
    available, pressure = larkresources.memory_load()
    if available < 512 or pressure >= 5:
        return "memory"
    return None


def refresh():
    code = run(APT, "-o", "APT::Update::Error-Mode=any", "update").returncode
    if code == 0:
        TIMESTAMP.parent.mkdir(exist_ok=True, mode=0o755)
        TIMESTAMP.touch()
    return code


def check_boot_idle():
    import larkkernel
    if GRUB_ENV.exists():
        output = subprocess.check_output(["/usr/bin/grub-editenv", str(GRUB_ENV), "list"],
                                         env=ENV, text=True, timeout=15)
        larkkernel.require_idle(dict(line.split("=", 1) for line in output.splitlines() if "=" in line))


def transaction(args, policy, changes=None):
    if args.command in ("mark-kernel-good", "apply", "repair"):
        check_boot_idle()
    if args.command == "mark-kernel-good":
        return run("/usr/lib/driftlark/kernel-guard", "--mark-good").returncode
    if args.command in ("apply", "repair") and not on_adequate_power(policy["min_battery_percent"]):
        raise ValueError("power_required")
    if args.command == "clean":
        return run(APT, "autoclean").returncode
    if args.command == "repair":
        code = run("/usr/bin/dpkg", "--configure", "-a").returncode
        if code or not apt_healthy():
            raise ValueError("package_configuration_incomplete")
        return run(APT, "check").returncode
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
        check_fallback()
    if min(shutil.disk_usage(path).free for path in ("/", "/var/cache/apt")) < policy["reserve_mib"] * 1024**2:
        raise ValueError("insufficient_space")
    code = refresh() or simulation(changes=changes if args.command == "apply" else None)
    if code:
        return code
    if args.command == "apply" and changes:
        import larkcheckpoints
        print("Checkpoint", larkcheckpoints.create("before-upgrade"), flush=True)
    options = ["--download-only"] if args.command == "download" else []
    result = run(APT, "--no-remove", "--with-new-pkgs", *options, "upgrade")
    if not result.returncode and args.command == "apply":
        if not apt_healthy():
            raise ValueError("post_upgrade_audit_failed")
        check_fallback()
    return result.returncode


HISTORY = Path("/var/lib/driftlark/update-history.json")


def history():
    if not HISTORY.exists():
        return []
    entries = json.loads(HISTORY.read_text())
    if not isinstance(entries, list):
        raise ValueError("invalid_update_history")
    return entries


def recorded(args, policy):
    changes = []
    return record(args.command, lambda: transaction(args, policy, changes), changes)


def record(command, operation, changes):
    import maintenance
    entries = history()[-49:]
    event = {"command": command, "changes": changes, "started": int(time.time()), "result": "started"}
    entries.append(event)
    maintenance.write(HISTORY, entries)
    try:
        if command.startswith("pkg-") and changes:
            import larkcheckpoints
            event["checkpoint"] = larkcheckpoints.create(command)
            maintenance.write(HISTORY, entries)
        code = operation()
        event.update(result="skipped" if code is None else "failed" if code else "ok", exitCode=code)
        return code or 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        event.update(result="failed", reason=str(error) if isinstance(error, ValueError) else "io_error")
        raise
    finally:
        event["finished"] = int(time.time())
        maintenance.write(HISTORY, entries)


def main(argv=None):
    if argv is None and Path(sys.argv[0]).name in ("lark", "larkpkg"):
        import larkpkg
        return larkpkg.cli(sys.argv[1:], sys.modules[__name__])
    if argv is None and Path(sys.argv[0]).name == "larkrepo":
        import repository
        return repository.cli(sys.argv[1:], run, unmetered, lock)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("status", "plan", "refresh", "refresh-auto", "download",
                                            "apply", "repair", "history", "clean", "mark-kernel-good"))
    parser.add_argument("--allow-metered", action="store_true")
    parser.add_argument("--json", action="store_true", help="machine-readable plan")
    args = parser.parse_args(argv)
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
    if args.command == "refresh-auto":
        try:
            with lock():
                reason = auto_defer(policy)
                if reason:
                    print("Metadata refresh deferred:", reason)
                    return 0
                return recorded(args, policy)
        except BlockingIOError:
            print("Metadata refresh deferred: update in progress")
            return 0
    with lock():
        return recorded(args, policy)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
