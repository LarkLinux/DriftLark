"""LarkPkg uses the authenticated system APT configuration and LarkUpdate lock."""
import argparse
import json
import os
import re
import shutil

import maintenance

NAME = re.compile(r"[a-z0-9][a-z0-9.+-]*[a-z0-9](?::(?:amd64|i386))?")
VERSION = re.compile(r"[0-9][a-zA-Z0-9.+:~-]*")
CORE = {"apt", "dpkg", "sudo", "init", "libc6", "systemd", "systemd-sysv", "udev",
        "shim-signed", "mokutil", "sbsigntool", "nftables", "apparmor", "network-manager",
        "dbus", "python3", "debian-archive-keyring", "ca-certificates", "e2fsprogs"}


def validate(name):
    if not NAME.fullmatch(name):
        raise ValueError("expected one exact binary package name")
    return name


def protected(name):
    base = name.partition(":")[0]
    return base in CORE or base.startswith(("driftlark-", "linux-image", "linux-headers",
                                             "initramfs-", "grub", "cryptsetup", "firmware-"))


def installed(api, name):
    result = api.run("/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", name, capture=True)
    if result.returncode == 1:
        return None
    if result.returncode:
        raise ValueError("dpkg query failed")
    status, _, version = result.stdout.partition(" ")
    if status == "installed" and VERSION.fullmatch(version):
        return version
    if status in ("config-files", "not-installed"):
        return None
    raise ValueError("package state needs repair")


def rollback_version(entries, name, active):
    for event in reversed(entries):
        if event.get("result") != "ok":
            continue
        for item in event.get("changes", []):
            if item["package"] != name:
                continue
            prior = item.get("installed")
            if item.get("candidate") != active or not prior or not VERSION.fullmatch(prior):
                raise ValueError("no matching previous version")
            return prior
    raise ValueError("no recorded version for this package")


def plan(api, action, name, active):
    request = validate(name)
    if action not in ("install", "remove", "rollback"):
        raise ValueError("invalid package action")
    remove = action == "remove"
    if (remove or action == "rollback") and protected(name):
        raise ValueError("protected system package")
    if remove and not active:
        raise ValueError("package not installed")
    if action == "rollback":
        request += "=" + rollback_version(api.history(), name, active)
    args = ["remove", request] if remove else ["--no-remove", "install", request]
    result = api.run(api.APT, "-s", *args, capture=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "APT cannot resolve this request")
    changes = api.parse_plan(result.stdout)
    if not changes:
        return []
    requested = [c for c in changes if c["package"] == name]
    if len(requested) != 1 or requested[0]["installed"] != active:
        raise ValueError("unexpected APT target or version")
    if remove:
        if len(changes) != 1 or requested[0]["candidate"] is not None:
            raise ValueError("removal would affect other packages")
    elif any(not item["candidate"] for item in changes):
        raise ValueError("unexpected removal")
    if action == "rollback" and (len(changes) != 1 or request != name + "=" + requested[0]["candidate"]):
        raise ValueError("rollback requires a single available version")
    return changes


def apply(api, args, policy):
    if not api.apt_healthy():
        raise ValueError("repair_required")
    name = validate(args.package)
    active = installed(api, name)
    changes = plan(api, args.action, name, active)
    print(json.dumps({"action": args.action, "changes": changes}, indent=2), flush=True)
    if not changes or not args.confirm:
        return 0
    api.check_boot_idle()
    if not api.on_adequate_power(policy["min_battery_percent"]):
        raise ValueError("power_required")
    if args.action == "remove":
        # dpkg never cascades to a second package and still checks dependencies.
        command = ["/usr/bin/dpkg", "--remove", name]
        expected = None
    else:
        if not args.allow_metered and not api.unmetered():
            raise ValueError("network_consent_required")
        if min(shutil.disk_usage(p).free for p in ("/", "/var/cache/apt")) < policy["reserve_mib"] * 1024**2:
            raise ValueError("insufficient_space")
        if any(protected(c["package"]) for c in changes):
            api.check_fallback()
        expected = next(c["candidate"] for c in changes if c["package"] == name)
        command = [api.APT, "--no-remove", "install", name + "=" + expected]
    def perform():
        if installed(api, name) != active:
            raise ValueError("package state changed")
        code = api.run(*command).returncode
        if not code and (installed(api, name) != expected or not api.apt_healthy()):
            raise ValueError("post_install_check_failed")
        return code
    return api.record("pkg-" + args.action, perform, changes=changes)


def cli(argv, api):
    parser = argparse.ArgumentParser(prog="lark", allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    groups = {"perf": "report boot time, resource pressure and memory use",
              "dev": "inspect a project or run a resource-limited task",
              "agent": "create and review an offline agent workspace",
              "drivers": "show device and kernel module candidates",
              "power": "inspect or change CPU energy preferences",
              "memory": "show memory pressure or configure ZRAM",
              "recovery": "manage package and configuration checkpoints"}
    for name, description in groups.items():
        commands.add_parser(name, help=description)
    if argv and argv[0] in groups:
        name = argv[0]
        if name in ("dev", "agent"):
            import larkdev
            return larkdev.cli(name, argv[1:])
        if name == "recovery":
            import larkcheckpoints
            return larkcheckpoints.cli(argv[1:], api)
        import larkresources
        return larkresources.cli(name, argv[1:], api)
    for action in ("install", "remove", "rollback"):
        cmd = commands.add_parser(action, allow_abbrev=False)
        cmd.add_argument("package")
        cmd.add_argument("--confirm", action="store_true", help="apply the transaction")
        cmd.add_argument("--allow-metered", action="store_true")
    commands.add_parser("search").add_argument("term")
    commands.add_parser("show").add_argument("package")
    for action in ("history", "plan", "status", "update", "upgrade", "repair", "clean"):
        cmd = commands.add_parser(action, allow_abbrev=False)
        if action in ("upgrade", "repair", "clean"):
            cmd.add_argument("--confirm", required=True, action="store_true")
        if action in ("update", "upgrade"):
            cmd.add_argument("--allow-metered", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "search":
        if not 1 <= len(args.term) <= 100 or args.term.startswith("-") or not args.term.isprintable():
            raise ValueError("invalid search term")
        return api.run("/usr/bin/apt-cache", "search", "--names-only", re.escape(args.term)).returncode
    if args.action == "show":
        return api.run("/usr/bin/apt-cache", "policy", validate(args.package)).returncode
    if args.action in ("history", "plan", "status", "update", "upgrade", "repair", "clean"):
        command = {"update": "refresh", "upgrade": "apply"}.get(args.action, args.action)
        return api.main([command] + (["--allow-metered"] if getattr(args, "allow_metered", False) else []))
    policy = maintenance.load()
    if not args.confirm:
        return apply(api, args, policy)
    if os.geteuid() != 0:
        raise PermissionError("administrator_required")
    with api.lock():
        return apply(api, args, policy)
