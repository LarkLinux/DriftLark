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
import larkkernel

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


def boot_good(previous=False):
    status = kernels()
    version = status["knownGood"]
    if previous:
        state = boot_environment()
        version = state.get("lark_previous")
        if (state.get("lark_result") != "accepted" or state.get("lark_candidate")
                or status["knownGood"] != status["running"] or version not in status["bootPairs"]):
            raise ValueError("no previous validated boot available")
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
    text = cfg.read_text()
    target = menu_target(text, version)
    if previous and state.get("saved_entry") != menu_target(text, status["running"]):
        raise ValueError("default boot entry changed outside LarkBoot")
    command = ("/usr/bin/grub-editenv", env, "list")
    values = dict(item.split("=", 1) for item in read(*command).splitlines() if "=" in item)
    larkkernel.require_idle(values)
    bootcheck.verify_pair(Path("/"), version)
    if version.endswith("-driftlark"):
        verify_trust(version)
    execute("/usr/sbin/grub-reboot", target)
    if "next_entry=" + target not in read(*command).splitlines():
        raise ValueError("GRUB selection could not be verified")
    return {"nextKernel": version, "rebooted": False}


def recover(action):
    if action == "status":
        return kernels()
    if action == "boot-good":
        with update_lock():
            return boot_good()
    if action == "restore-config":
        return policy.restore()
    execute(UPDATES, {"repair-packages": "repair", "mark-good": "mark-kernel-good"}[action])
    return {"completed": action}


def boot_environment():
    env = BOOT / "grub/grubenv"
    if not env.is_file() or env.is_symlink():
        raise ValueError("missing GRUB environment")
    lines = read("/usr/bin/grub-editenv", env, "list").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


def secure_boot():
    flag = Path("/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c")
    try:
        data = flag.read_bytes()
    except OSError:
        return None
    return bool(data[4]) if len(data) == 5 and data[4] in (0, 1) else None


def boot_target(text, version):
    entry = menu_target(text, version)
    if read("/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status}", "linux-image-" + version) != "installed":
        raise ValueError("kernel package missing")
    bootcheck.verify_pair(Path("/"), version)
    verify_trust(version)
    return entry


def verify_trust(version):
    secure = secure_boot()
    if version.endswith("-driftlark") and secure is not False:
        if secure is None:
            raise ValueError("Secure Boot state unavailable")
        trusted_image(version)


def trusted_image(version):
    """The exact certificate used by sbverify must also be enrolled in MOK."""
    import tempfile
    if not VERSION.fullmatch(version):
        raise ValueError("invalid release")
    cert = Path("/usr/share/driftlark/secureboot") / (version + ".der")
    if not cert.is_file() or cert.is_symlink():
        raise ValueError("missing LarkKernel Secure Boot certificate")
    with tempfile.TemporaryDirectory() as tmp:
        pem = Path(tmp) / "signer.pem"
        execute("/usr/bin/openssl", "x509", "-inform", "DER", "-in", cert, "-out", pem)
        execute("/usr/bin/sbverify", "--cert", pem, BOOT / ("vmlinuz-" + version))
        execute("/usr/bin/mokutil", "--test-key", cert)


def boot_id():
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def finish_trial(cancel=False):
    env = boot_environment()
    candidate = env.get("lark_candidate")
    if not candidate:
        return {"trial": "none"}
    if not VERSION.fullmatch(candidate) or not candidate.endswith("-driftlark"):
        raise ValueError("invalid trial state")
    previous = env.get("lark_previous", "")
    if not VERSION.fullmatch(previous) or previous == candidate:
        raise ValueError("invalid fallback state")
    cfg = BOOT / "grub/grub.cfg"
    execute("/usr/bin/grub-script-check", cfg)
    text = cfg.read_text()
    fallback = menu_target(text, previous)
    # Cancellation must still work if a broken candidate disappeared from grub.cfg.
    if cancel:
        target = fallback.replace("gnulinux-" + previous + "-advanced-",
                                  "gnulinux-" + candidate + "-advanced-")
    else:
        target = menu_target(text, candidate)
    if (env.get("saved_entry") != fallback or env.get("prev_saved_entry")
            or env.get("next_entry") not in (None, "", target)):
        raise ValueError("boot selection changed outside LarkBoot")
    if not cancel and env.get("lark_origin") == boot_id():
        return {"trial": "pending"}
    running = os.uname().release
    result = "cancelled" if cancel else "fallback"
    selected = fallback
    reason = None
    if not cancel and running == candidate and not env.get("next_entry"):
        try:
            marker = Path("/run/initramfs/larkramfs")
            if marker.read_text().strip() != candidate:
                raise ValueError("early boot marker mismatch")
            execute(SYSTEMCTL, "is-active", "--quiet", "multi-user.target")
            execute(SYSTEMCTL, "is-active", "--quiet", "local-fs.target")
            if read(SYSTEMCTL, "is-system-running") != "running":
                raise ValueError("system not healthy")
            bootcheck.installed(Path("/"))
            boot_target(text, candidate)
            larkkernel.readiness(read, candidate, previous)
            execute("/usr/lib/driftlark/kernel-guard", "--mark-good")
            selected, result = target, "accepted"
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            reason = str(exc)
            result = "rejected"
    desired = {"saved_entry": selected, "next_entry": "", "lark_candidate": "",
               "lark_origin": "", "lark_result": result}
    try:
        save_environment(desired)
    except (ValueError, OSError, subprocess.SubprocessError):
        if result == "accepted":
            # Restore the matching safety marker if GRUB could not commit.
            import tempfile
            with tempfile.NamedTemporaryFile(dir=GOOD.parent, delete=False) as marker:
                marker.write((previous + "\n").encode("ascii"))
                marker.flush()
                os.fsync(marker.fileno())
            Path(marker.name).chmod(0o644)
            Path(marker.name).replace(GOOD)
        raise
    report = {"trial": result, "candidate": candidate, "previous": previous,
              "running": running, "reason": reason, "rebooted": False}
    policy.write(policy.STATE / "last-trial.json", report)
    return report


def save_environment(desired):
    execute("/usr/bin/grub-editenv", BOOT / "grub/grubenv", "set",
            *(f"{key}={value}" for key, value in desired.items()))
    updated = boot_environment()
    if not all(updated.get(k, "") == v for k, v in desired.items()):
        raise ValueError("GRUB selection could not be verified; inspect grubenv before reboot")


def select_boot(version=None, adopt=False, *, preview=False):
    """Pin the validated running kernel, optionally trying another for one boot."""
    status = kernels()
    running = status["running"]
    if status["knownGood"] != running:
        raise ValueError("validate the running kernel with larkrecovery mark-good first")
    if version is not None and (version == running or version not in status["bootPairs"]
                                or not version.endswith("-driftlark")):
        raise ValueError("choose a different installed LarkKernel")
    device = read("/usr/bin/findmnt", "-rn", "-M", "/boot", "-t", "ext4", "-o", "SOURCE")
    if not device.startswith("/dev/") or read("/usr/bin/lsblk", "-dnro", "TYPE", device) != "part":
        raise ValueError("GRUB needs a separate plain ext4 boot partition")
    cfg = BOOT / "grub/grub.cfg"
    if not cfg.is_file() or cfg.is_symlink():
        raise ValueError("missing GRUB configuration")
    execute("/usr/bin/grub-script-check", cfg)
    text = cfg.read_text()
    defaults = [line.strip() for line in text.splitlines() if line.strip().startswith("set default=")]
    if not re.search(r"(?m)^\s*set next_entry=\s*\n\s*save_env next_entry\s*$", text):
        raise ValueError("GRUB cannot clear a one-time boot selection")
    if re.search(r"(?m)^\s*savedefault\s*$", text):
        raise ValueError("disable GRUB_SAVEDEFAULT before a trial boot")
    if defaults != ['set default="${next_entry}"', 'set default="${saved_entry}"']:
        raise ValueError("expected DriftLark saved-entry policy; check update-grub")
    bootcheck.installed_menu(text, set(status["bootPairs"]))
    desired = {"saved_entry": boot_target(text, running)}
    if version:
        desired["next_entry"] = boot_target(text, version)
    previous = boot_environment()
    if previous.get("next_entry") or previous.get("prev_saved_entry"):
        raise ValueError("another boot selection is pending")
    if previous.get("lark_candidate"):
        raise ValueError("finish the pending adoption first")
    if adopt:
        if not version:
            raise ValueError("missing candidate")
        bootcheck.check_initrd(BOOT / ("initrd.img-" + version), version, False,
                              bootcheck.layout(Path("/")), require_hook=True)
        modules = larkkernel.readiness(read, version, running)
        if read(SYSTEMCTL, "is-enabled", "driftlark-boot.timer") != "enabled":
            raise ValueError("enable driftlark-boot.timer before adoption")
        if preview:
            return {"candidate": version, "fallback": running, "dkms": modules,
                    "secureBoot": secure_boot(), "ready": True, "rebooted": False}
        desired.update(lark_candidate=version, lark_previous=running,
                       lark_origin=boot_id(), lark_result="pending")
    save_environment(desired)
    return {"defaultKernel": running, "nextKernel": version or running, "rebooted": False}


@contextmanager
def update_lock():
    import fcntl
    with open("/run/driftlark-update.lock", "a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def deploy_kernel():
    """Reserve the running fallback before APT can make a new image the first menu entry."""
    with update_lock():
        select_boot()
    # LarkPkg owns the update lock during the APT transaction.
    execute("/usr/bin/lark", "install", "driftlark-kernel", "--confirm")
    with update_lock():
        version = larkkernel.installed_release(read)
        if version == os.uname().release:
            larkkernel.readiness(read, version, version)
            return select_boot()
        return select_boot(version, adopt=True)


def boot_command(program, args):
    if program == "larkboot" and args.action == "check":
        return select_boot(args.version, adopt=True, preview=True)
    if program == "larkboot" and args.action == "deploy":
        return deploy_kernel()
    if args.action == "status":
        result = kernels()
        result["secureBoot"] = secure_boot()
        try:
            env = boot_environment()
            result.update(defaultEntry=env.get("saved_entry"), nextEntry=env.get("next_entry"),
                          trial=env.get("lark_candidate") or None, lastResult=env.get("lark_result"),
                          previous=env.get("lark_previous"))
        except (ValueError, OSError, subprocess.SubprocessError):
            result["grubEnvironmentReadable"] = False
        return result
    if args.action == "verify":
        if program == "larkboot":
            return {"verified": bootcheck.installed(Path("/"))}
        bootcheck.verify_pair(Path("/"), args.version)
        return {"verified": args.version}
    with update_lock():
        if program == "larkboot":
            if args.action == "previous":
                return boot_good(previous=True)
            if args.action in ("settle", "cancel"):
                return finish_trial(args.action == "cancel")
            return select_boot(getattr(args, "version", None), args.action == "adopt")
        larkkernel.require_idle(boot_environment())
        import larkramfs
        return larkramfs.build(args.version, restore=args.action == "restore", recover=args.action == "repair")


def main(program, argv):
    parser = argparse.ArgumentParser(prog=program, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action")
    boot_cli = program in ("larkboot", "larkramfs")
    if boot_cli:
        commands.add_parser("status")
        verify = commands.add_parser("verify")
        if program == "larkramfs":
            verify.add_argument("version")
        else:
            commands.add_parser("check", allow_abbrev=False).add_argument("version")
        for action in (("try", "previous", "pin", "adopt", "settle", "cancel", "deploy") if program == "larkboot" else ("rebuild", "restore", "repair")):
            cmd = commands.add_parser(action, allow_abbrev=False)
            if action not in ("previous", "pin", "settle", "cancel", "deploy"):
                cmd.add_argument("version")
            cmd.add_argument("--confirm", action="store_true", required=True)
        parser.set_defaults(action="status")
    elif program not in ("larkconfig", "larkinit", "larkrecovery"):
        parser.error("use larkconfig, larkinit or larkrecovery")
    elif program == "larkconfig":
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
        if boot_cli:
            return boot_command(program, args)
        if program == "larkconfig":
            return configure(args)
        if program == "larkinit":
            return initialization() if args.action == "status" else initialize()
        return recover(args.action)

    if args.action in ("status", "get", "show", "verify", "check"):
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
