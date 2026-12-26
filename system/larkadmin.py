#!/usr/bin/python3
"""Administration commands for installed DriftLark systems."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import maintenance as policy
import bootcheck

ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
UNITS = ("driftlark-firewall.service", "driftlark-refresh.timer")
STAMP = policy.STATE / "initialization.json"
BOOT = Path("/boot")
GOOD = policy.STATE / "known-good-kernel"
VERSION = re.compile(r"[0-9][0-9A-Za-z.+~-]*")
SYSTEMCTL = "/usr/bin/systemctl"
UPDATES = "/usr/lib/driftlark/updates"


def execute(*args):
    subprocess.run(args, env=ENV, check=True)


def read(*args):
    return subprocess.check_output(args, text=True, env=ENV, timeout=15).strip()


def installed():
    return ("boot=live" not in Path("/proc/cmdline").read_text().split()
            and not Path("/run/live/medium").exists()
            and "ID=driftlark" in Path("/etc/os-release").read_text().splitlines())


@contextmanager
def exclusive():
    if os.geteuid() != 0:
        raise PermissionError("administrator privileges required")
    if not installed():
        raise ValueError("requires an installed DriftLark system")
    import fcntl
    with open("/run/driftlark-maintenance.lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def configure(args):
    data = policy.load()
    if args.action == "show":
        return data
    if args.action == "get":
        return data[args.key]
    if args.action == "set":
        data[args.key] = json.loads(args.value)
    elif args.action == "reset":
        if args.key:
            data[args.key] = policy.DEFAULTS[args.key]
        else:
            data = policy.DEFAULTS.copy()
    policy.save(data)
    return data


def unit_state(unit, command):
    result = subprocess.run([SYSTEMCTL, command, unit], env=ENV, capture_output=True,
                            text=True, timeout=15)
    state = result.stdout.strip()
    if state not in ("active", "inactive", "failed", "enabled", "disabled", "masked"):
        raise ValueError(f"cannot determine {command} for {unit}")
    return state


def initialization():
    data = policy.load()
    units = UNITS if data["auto_refresh"] else UNITS[:1]
    return {"installed": installed(), "configured": policy.CONFIG.is_file(),
            "initialized": STAMP.is_file(),
            "units": {u: [unit_state(u, "is-enabled"), unit_state(u, "is-active")] for u in units}}


def initialize():
    state = initialization()
    if not state["installed"] or not Path("/run/systemd/system").is_dir():
        raise ValueError("initialization requires the installed system running systemd")
    if any("masked" in pair for pair in state["units"].values()):
        raise ValueError("a required unit is masked")
    execute("/usr/sbin/nft", "--check", "-f", "/etc/driftlark/firewall.nft")
    policy.save(policy.load())
    for unit, (enabled, active) in state["units"].items():
        if enabled != "enabled":
            execute(SYSTEMCTL, "enable", unit)
        if active != "active":
            execute(SYSTEMCTL, "start", unit)
    after = initialization()
    if any(pair != ["enabled", "active"] for pair in after["units"].values()):
        raise ValueError("initialization incomplete")
    if not after["initialized"]:
        policy.write(STAMP, {"schema": 1})
    return {**after, "initialized": True}


def kernels():
    versions = []
    for image in BOOT.glob("vmlinuz-*"):
        version = image.name.removeprefix("vmlinuz-")
        initrd = BOOT / ("initrd.img-" + version)
        if (VERSION.fullmatch(version) and all(
                p.is_file() and not p.is_symlink() and p.stat().st_size for p in (image, initrd))):
            versions.append(version)
    good = GOOD.read_text().strip() if GOOD.is_file() else ""
    return {"running": os.uname().release, "bootPairs": sorted(versions),
            "knownGood": good if good in versions else None,
            "configBackup": policy.BACKUP.is_file()}


def menu_target(text, version):
    if not VERSION.fullmatch(version) or not re.search(r"(?m)^\s*save_env next_entry\s*$", text):
        raise ValueError("unsupported GRUB configuration")
    matches = []
    submenu = None
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("submenu "):
            found = re.search(r"['\"](gnulinux-advanced-([a-zA-Z0-9-]+))['\"]\s*\{", line)
            submenu = found.groups() if found else None
        elif line.startswith("}"):
            submenu = None
        elif submenu and line.lstrip().startswith("menuentry "):
            entry = f"gnulinux-{version}-advanced-{submenu[1]}"
            if re.search(r"""['"]""" + re.escape(entry) + r"""['"]\s*\{""", line):
                kernel, initrd = [], []
                for item in lines[index + 1:]:
                    fields = item.split()
                    if item.strip() == "}" or fields[:1] == ["menuentry"]:
                        break
                    if fields[:1] == ["linux"]:
                        kernel.extend(fields[1:2])
                    if fields[:1] == ["initrd"]:
                        initrd.extend(fields[-1:])
                # DriftLark uses a separate /boot. GRUB paths are relative to it.
                if kernel != ["/vmlinuz-" + version] or initrd != ["/initrd.img-" + version]:
                    raise ValueError("GRUB entry points at different boot files")
                matches.append(submenu[0] + ">" + entry)
    if len(matches) != 1:
        raise ValueError("no unique GRUB entry for the validated kernel")
    return matches[0]


def boot_good():
    status = kernels()
    version = status["knownGood"]
    if not version or version == status["running"]:
        raise ValueError("no different validated kernel with an initramfs")
    if read("/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status}", "linux-image-" + version) != "installed":
        raise ValueError("validated kernel package is missing")
    device = read("/usr/bin/findmnt", "-rn", "-M", "/boot", "-t", "ext4", "-o", "SOURCE")
    if not device.startswith("/dev/") or read("/usr/bin/lsblk", "-dnro", "TYPE", device) != "part":
        raise ValueError("requires a separate plain ext4 boot partition")
    grub = BOOT / "grub"
    cfg = grub / "grub.cfg"
    env = grub / "grubenv"
    if any(not p.is_file() or p.is_symlink() for p in (cfg, env)):
        raise ValueError("missing GRUB files")
    execute("/usr/bin/grub-script-check", cfg)
    target = menu_target(cfg.read_text(), version)
    command = ("/usr/bin/grub-editenv", env, "list")
    if any(s.startswith("next_entry=") and s != "next_entry=" for s in read(*command).splitlines()):
        raise ValueError("another boot selection is already pending")
    bootcheck.verify_pair(Path("/"), version)
    execute("/usr/sbin/grub-reboot", target)
    if "next_entry=" + target not in read(*command).splitlines():
        raise ValueError("GRUB selection could not be verified")
    return {"nextKernel": version, "rebooted": False}


def recover(action):
    if action == "status":
        return kernels()
    if action == "boot-good":
        return boot_good()
    if action == "restore-config":
        return policy.restore()
    execute(UPDATES, {"repair-packages": "repair", "mark-good": "mark-kernel-good"}[action])
    return {"completed": action}


def main(program, argv):
    parser = argparse.ArgumentParser(prog=program, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action")
    if program not in ("larkconfig", "larkinit", "larkrecovery"):
        parser.error("use larkconfig, larkinit or larkrecovery")
    if program == "larkconfig":
        commands.add_parser("show")
        for action in ("get", "set", "reset"):
            cmd = commands.add_parser(action)
            cmd.add_argument("key", choices=tuple(policy.DEFAULTS), nargs="?" if action == "reset" else None)
            if action == "set":
                cmd.add_argument("value", help="JSON boolean or integer")
        parser.set_defaults(action="show")
    else:
        commands.add_parser("status")
        actions = ("apply",) if program == "larkinit" else (
            "repair-packages", "mark-good", "boot-good", "restore-config")
        for action in actions:
            commands.add_parser(action, allow_abbrev=False).add_argument(
                "--confirm", action="store_true", required=True, help="authorize this change")
        parser.set_defaults(action="status")
    args = parser.parse_args(argv)

    def dispatch():
        if program == "larkconfig":
            return configure(args)
        if program == "larkinit":
            return initialization() if args.action == "status" else initialize()
        return recover(args.action)

    if args.action in ("status", "get", "show"):
        result = dispatch()
    else:
        with exclusive():
            result = dispatch()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main(Path(sys.argv[0]).name, sys.argv[1:])
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
