#!/usr/bin/python3
"""Build a verified initramfs on the same filesystem as its destination."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import bootcheck

ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}


def sync(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(boot, version, live, encrypted, restore=False):
    bootcheck.require(bootcheck.RELEASE.fullmatch(version), "invalid kernel version")
    target = boot / ("initrd.img-" + version)
    backup = boot / (".larkramfs-" + version + ".previous")
    for item in (target, backup):
        bootcheck.require(not item.is_symlink() and (not item.exists() or item.is_file()),
                          "unsafe initramfs path")
    if restore:
        bootcheck.require(not live and backup.is_file(), "no previous installed initramfs")
        bootcheck.check_initrd(backup, version, False, encrypted)
        backup.replace(target)
    else:
        with tempfile.TemporaryDirectory(prefix=".larkramfs-", dir=boot) as work:
            candidate = Path(work) / "initrd"
            subprocess.run(["/usr/sbin/mkinitramfs", "-o", str(candidate), version],
                           env=ENV, check=True, timeout=900)
            bootcheck.require(not candidate.is_symlink(), "unexpected initramfs link")
            bootcheck.check_initrd(candidate, version, live, encrypted, require_hook=True)
            candidate.chmod(0o644 if live else 0o600)
            sync(candidate)
            if not live and target.exists():
                # Keep the last valid backup when repairing a damaged image.
                try:
                    bootcheck.check_initrd(target, version, False, encrypted)
                except (ValueError, subprocess.CalledProcessError):
                    pass
                else:
                    old = Path(work) / "previous"
                    if not backup.exists() or not target.samefile(backup):
                        os.link(target, old)
                        old.replace(backup)
                        sync(boot)
            candidate.replace(target)
    sync(boot)
    return {"kernel": version, "image": str(target), "backup": backup.is_file()}


def repair(boot, version, encrypted):
    """Prefer an intact local image. Only regenerate if neither copy passes."""
    bootcheck.require(bootcheck.RELEASE.fullmatch(version), "invalid kernel version")
    for prefix, suffix, action in (("initrd.img-", "", "unchanged"),
                                   (".larkramfs-", ".previous", "restored")):
        image = boot / (prefix + version + suffix)
        bootcheck.require(not image.is_symlink(), "unsafe initramfs path")
        try:
            bootcheck.check_initrd(image, version, False, encrypted, require_hook=True)
        except (ValueError, subprocess.CalledProcessError):
            continue
        if action == "restored":
            publish(boot, version, False, encrypted, restore=True)
        return {"kernel": version, "result": action}
    subprocess.run(["/usr/lib/driftlark/kernel-guard", version], env=ENV, check=True)
    return dict(publish(boot, version, False, encrypted), result="rebuilt")


def build(version, *, live=False, restore=False, recover=False):
    root = Path("/")
    boot = root / "boot"
    bootcheck.require(os.geteuid() == 0 and bootcheck.RELEASE.fullmatch(version),
                      "root and a valid kernel version required")
    bootcheck.require((root / "lib/modules" / version).is_dir(), "missing modules")
    kernel = boot / ("vmlinuz-" + version)
    bootcheck.require(kernel.is_file() and not kernel.is_symlink(), "invalid kernel image")
    bootcheck.kernel_version(kernel, version)
    bootcheck.require(os.access("/sbin/init", os.X_OK), "missing system init")
    if live:
        bootcheck.require(os.access("/usr/share/initramfs-tools/hooks/live", os.X_OK)
                          and Path("/usr/lib/driftlark/check-live-initramfs").is_file(), "requires DriftLark Live hooks")
        encrypted = False
    else:
        bootcheck.require(os.path.ismount(boot), "mount the separate /boot partition first")
        encrypted = bootcheck.layout(root)
        if recover:
            return repair(boot, version, encrypted)
        if not restore:
            subprocess.run(["/usr/lib/driftlark/kernel-guard", version], env=ENV, check=True)
    return publish(boot, version, live, encrypted, restore)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Internal Live image hook")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--live")
    modes.add_argument("--target", action="store_true")
    try:
        args = parser.parse_args()
        if args.live:
            build(args.live, live=True)
        else:
            bootcheck.require("boot=live" in Path("/proc/cmdline").read_text().split()
                              and not Path("/").samefile("/proc/1/root")
                              and not Path("/usr/share/initramfs-tools/hooks/live").exists(),
                              "requires an installed target chroot after Live removal")
            images = sorted(Path("/boot").glob("vmlinuz-*"))
            bootcheck.require(images, "missing installed kernel")
            for image in images:
                build(image.name.removeprefix("vmlinuz-"))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"LarkRamfs: {exc}")
