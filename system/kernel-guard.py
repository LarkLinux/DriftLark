#!/usr/bin/python3
"""Keep space for a new initramfs and preserve the validated kernel from APT autoremove."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

STATE = Path("/var/lib/driftlark/known-good-kernel")
BOOT = Path("/boot")
KERNEL = re.compile(r"[0-9][A-Za-z0-9.+~-]*\Z")


def available_boot_bytes():
    return shutil.disk_usage(BOOT).free


def check_space(target):
    if not KERNEL.fullmatch(target):
        raise ValueError("invalid kernel version")
    # This runs in the Debian kernel preinst and also covers other APT frontends.
    # An installer creates the target filesystem before installing packages.
    largest = max((image.stat().st_size for image in BOOT.glob("initrd.img-*")), default=0)
    required = max(384 * 1024**2, largest * 2 + 96 * 1024**2)
    if available_boot_bytes() < required:
        raise ValueError(f"/boot needs {required // 1024**2} MiB free for the kernel and initramfs")


def mark_good():
    if os.geteuid() != 0:
        raise ValueError("administrator privileges required")
    version = os.uname().release
    if not KERNEL.fullmatch(version):
        raise ValueError("invalid running kernel version")
    package = f"linux-image-{version}"
    if not all((BOOT / f"{prefix}-{version}").is_file() for prefix in ("vmlinuz", "initrd.img")):
        raise ValueError("running kernel or initramfs is missing from /boot")
    result = subprocess.check_output(
        ["/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status}", package], text=True)
    if result != "installed":
        raise ValueError("running kernel package is not installed")
    import bootcheck
    bootcheck.verify_pair(Path("/"), version)
    # Keep validated versions installed until an administrator explicitly removes one.
    subprocess.run(["/usr/bin/apt-mark", "manual", package], check=True)
    STATE.parent.mkdir(exist_ok=True, mode=0o755)
    with tempfile.NamedTemporaryFile(dir=STATE.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write((version + "\n").encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            temp.chmod(0o644)
            temp.replace(STATE)
        finally:
            temp.unlink(missing_ok=True)


def main(argv):
    if argv == ["--mark-good"]:
        mark_good()
    elif argv:
        check_space(argv[0])
    else:
        raise ValueError("kernel version required")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Driftlark: {error}", file=sys.stderr)
        sys.exit(1)
