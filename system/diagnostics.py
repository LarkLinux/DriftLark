#!/usr/bin/python3
"""Emit a reviewable report made from a fixed set of non-personal fields."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys
import subprocess


UNITS = ("NetworkManager", "sddm", "bluetooth", "cups", "driftlark-firewall", "apparmor")
UNIT_STATES = frozenset(("active", "inactive", "failed", "activating", "deactivating", "reloading"))


def command(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=5,
                              env={"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"})
    except (OSError, subprocess.TimeoutExpired):
        return None


def state(unit):
    result = command("/usr/bin/systemctl", "is-active", unit + ".service")
    value = result.stdout.strip() if result else ""
    return value if value in UNIT_STATES else "unknown"


def service_states():
    # Pair names with states rather than relying on systemctl output order.
    states = dict.fromkeys(UNITS, "unknown")
    result = command("/usr/bin/systemctl", "show", "--property=Id,ActiveState,LoadState",
                     *(unit + ".service" for unit in UNITS))
    if result:
        for block in result.stdout.split("\n\n"):
            fields = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
            unit = fields.get("Id", "").removesuffix(".service")
            status = fields.get("ActiveState")
            if unit in states and fields.get("LoadState") == "loaded" and status in UNIT_STATES:
                states[unit] = status
    return states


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


def health():
    audit = command("/usr/bin/dpkg", "--audit")
    dependencies = command("/usr/bin/apt-get", "-s", "check")
    network = command("/usr/bin/nmcli", "-t", "-f", "STATE", "general")
    connection = network.stdout.strip() if network and network.returncode == 0 else ""
    if connection not in ("connected", "connected (local only)", "connected (site only)",
                          "connecting", "disconnecting", "disconnected", "asleep"):
        connection = "unknown"
    version = release()
    errors, warnings = [], []
    packages = {"audit": None if audit is None else audit.returncode == 0 and not audit.stdout.strip(),
                "dependencies": None if dependencies is None else dependencies.returncode == 0}
    services = service_states()
    for name, ok in packages.items():
        if ok is not True:
            (errors if ok is False else warnings).append("packages." + name)
    for name, value in services.items():
        if value == "failed" or (name in ("driftlark-firewall", "NetworkManager") and value == "inactive"):
            errors.append("service." + name)
        elif value == "unknown":
            warnings.append("service." + name)
    if connection != "connected":
        warnings.append("network." + connection)
    live = "boot=live" in Path("/proc/cmdline").read_text().split()
    pair = None
    if not live:
        try:
            pair = all((Path("/boot") / f"{prefix}-{version}").stat().st_size > 0
                       for prefix in ("vmlinuz", "initrd.img"))
        except FileNotFoundError:
            pair = False
        except OSError:
            warnings.append("boot.unreadable")
        if pair is False:
            errors.append("boot.missing_pair")
    modules = (Path("/lib/modules") / version).is_dir()
    if not modules:
        errors.append("boot.modules")
    free = {}
    for directory in ("/", "/boot", "/var/cache/apt"):
        try:
            free[directory] = shutil.disk_usage(directory).free
        except OSError:
            free[directory] = None
            warnings.append("space.unknown." + directory)
    try:
        import maintenance
        settings = maintenance.load()
        reserve = settings["reserve_mib"]
    except (OSError, ValueError):
        errors.append("config.invalid")
        reserve = 1024
    for directory, size in free.items():
        minimum = 384 if directory == "/boot" else reserve
        if size is not None and size < minimum * 1024**2:
            warnings.append("space.low." + directory)
    failures = firmware_failures()
    if failures is None:
        warnings.append("firmware.unknown")
    elif failures:
        warnings.append("firmware.failures")
    return {"schemaVersion": 2, "kernelRelease": version, "live": live, "bootPair": pair,
            "modules": modules, "services": services, "secureBoot": secure_boot(),
            "uefi": Path("/sys/firmware/efi").is_dir(), "firmwareFailureCount": failures,
            "network": connection, "packages": packages, "freeBytes": free,
            "errors": errors, "warnings": warnings, "ok": not errors}


def doctor():
    parser = argparse.ArgumentParser(description="Inspect DriftLark without changing the system")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = health()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("Kernel", report["kernelRelease"])
        print("Network", report["network"])
        for path, size in report["freeBytes"].items():
            print(path, f"{size // 1024**2} MiB free" if size is not None else "unknown")
        for level in ("errors", "warnings"):
            for reason in report[level]:
                print(level.upper(), reason)
        if not report["errors"] and not report["warnings"]:
            print("All checks passed")
    return 0 if report["ok"] else 1


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    report = {
        "schemaVersion": 1,
        "kernelRelease": release(),
        "uefi": Path("/sys/firmware/efi").is_dir(),
        "secureBoot": secure_boot(),
        "services": service_states(),
        "firmwareFailureCount": firmware_failures(),
        "lastInstallCheckpoint": last_install_checkpoint(),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    if Path(sys.argv[0]).name == "larkdoctor":
        sys.exit(doctor())
    main()
