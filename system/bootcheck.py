#!/usr/bin/python3
"""Read-only checks for the DriftLark amd64 Live and installed boot layouts."""
import argparse
from pathlib import Path
import re
import subprocess
import sys


RELEASE = re.compile(r"[0-9][a-zA-Z0-9.+~-]*")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def kernel_version(image, version):
    require(RELEASE.fullmatch(version), "invalid kernel release")
    with image.open("rb") as stream:
        header = stream.read(0x210)
        require(len(header) == 0x210 and header[0x202:0x206] == b"HdrS", "missing x86 boot header")
        offset = int.from_bytes(header[0x20e:0x210], "little")
        require(offset, "missing kernel version pointer")
        stream.seek(0x200 + offset)
        found = stream.read(256).split(b"\0", 1)[0].split(b" ", 1)[0]
    require(found == version.encode("ascii"), f"kernel header does not match {version}")


def check_listing(listing, version, live, encrypted=False):
    require(RELEASE.fullmatch(version), "invalid initrd release")
    files = {line.removeprefix("./") for line in listing.splitlines()}
    require("init" in files, f"{version}: missing init")
    require(("scripts/live" in files) == live, f"{version}: incorrect live-boot profile")
    prefix = f"lib/modules/{version}/kernel/"
    paths = [path.removeprefix("usr/") for path in files]
    modules = {re.sub(r"\.ko(?:\.(?:xz|gz|zst))?$", "", path.rsplit("/", 1)[-1])
               for path in paths if path.startswith(prefix) and re.search(r"\.ko(?:\.(?:xz|gz|zst))?$", path)}
    require(modules, f"{version}: no matching kernel modules in initrd")
    if live:
        missing = {"loop", "overlay", "squashfs"} - modules
        require(not missing, f"{version}: missing Live modules {sorted(missing)}")
    if encrypted:
        require({"scripts/local-top/cryptroot", "cryptroot/crypttab"} <= files,
                f"{version}: missing encrypted root configuration")


def check_initrd(path, version, live, encrypted=False, *, require_hook=False, splash=False):
    require(path.is_file() and path.stat().st_size, f"{version}: missing or empty initrd")
    listing = subprocess.check_output(["/usr/bin/lsinitramfs", str(path)], text=True,
                                      errors="replace", timeout=180)
    check_listing(listing, version, live, encrypted)
    if splash:
        files = {line.removeprefix("./").removeprefix("usr/") for line in listing.splitlines()}
        for asset in ("driftlark.plymouth", "driftlark.script", "logo.png"):
            require("share/plymouth/themes/driftlark/" + asset in files, f"{version}: missing {asset}")
        require(any(name.endswith("/plymouth/script.so") for name in files), "Plymouth script plugin missing")
    if require_hook:
        require("scripts/init-bottom/larkramfs" in {line.removeprefix("./") for line in listing.splitlines()},
                "LarkRamfs early boot script is missing")


def entries(text):
    """Read linux/initrd commands per entry in the two generated GRUB formats."""
    current = None
    for raw in text.splitlines():
        words = raw.split()
        if not words:
            continue
        if words[0] == "menuentry":
            require(current is None, "nested GRUB menuentry")
            current = []
        elif words[0] == "}" and current is not None:
            if current:
                require([cmd[0] for cmd in current] == ["linux", "initrd"]
                        and all(len(cmd) > 1 for cmd in current), "incomplete GRUB entry")
                yield current
            current = None
        elif words[0] in ("linux", "initrd"):
            require(current is not None, "boot command outside menuentry")
            current.append(words)
    require(current is None, "unclosed GRUB menuentry")


PRIMARY = "6.12.123-1-driftlark"


def prepare_live(root, template):
    versions = {p.name.removeprefix("vmlinuz-") for p in (root / "boot").glob("vmlinuz-*")}
    fallback, = versions - {PRIMARY}
    require(PRIMARY in versions and fallback.endswith("-amd64"), "expected both boot kernels")
    text = template.read_text()
    for tag, version in (("LIVE", PRIMARY), ("BACKUP", fallback)):
        kernel = "vmlinuz-" + version
        initrd = "initrd.img-" + version
        kernel_version(root / "boot" / kernel, version)
        check_initrd(root / "boot" / initrd, version, True, require_hook=True, splash=True)
        text = text.replace("@KERNEL_" + tag + "@", "/live/" + kernel)
        text = text.replace("@INITRD_" + tag + "@", "/live/" + initrd)
    live_menu(text.replace("@APPEND_LIVE@", "boot=live components"))
    template.write_text(text)


def live_menu(text, both=False):
    require(re.findall(r"(?m)^\s*set default=(\S+)", text) == ["0"], "unexpected default")
    versions = []
    modes = []
    for linux, initrd in entries(text):
        match = re.fullmatch(r"/live/vmlinuz-(" + RELEASE.pattern + ")", linux[1])
        require(match, "unexpected Live kernel path")
        version = match[1]
        require(initrd == ["initrd", "/live/initrd.img-" + version], "wrong Live initrd")
        args = linux[2:]
        for item in ("boot=live", "user-fullname=Driftlark", "live-media-path=/live"):
            require([arg for arg in args if arg.startswith(item.split("=")[0] + "=")] == [item],
                    "invalid Live argument " + item)
        require(not any(arg.startswith(("init=", "rdinit=")) for arg in args), "unexpected init override")
        mode = [arg for arg in args if arg.startswith("driftlark.mode=")]
        require(len(mode) <= 1, "duplicate Live mode")
        modes.append(mode[0] if mode else "try")
        versions.append(version)
    require(modes == ["try", "driftlark.mode=install", "driftlark.mode=diagnostics",
                      "driftlark.mode=recovery"], "incorrect Live menu order")
    require(versions[:3] == [PRIMARY]*3 and versions[3].endswith("-amd64"), "incorrect boot kernel")
    return (PRIMARY, versions[3]) if both else PRIMARY


def installed_menu(text, versions):
    found = set()
    for linux, initrd in entries(text):
        if not linux[1].startswith("/vmlinuz-"):
            continue
        version = linux[1].removeprefix("/vmlinuz-")
        require(version in versions and initrd[-1] == "/initrd.img-" + version,
                f"{version}: GRUB kernel/initrd mismatch")
        roots = [arg for arg in linux[2:] if arg.startswith("root=")]
        require(len(roots) == 1 and len(roots[0]) > 5 and "boot=live" not in linux
                and not any(arg.startswith(("init=", "rdinit=")) for arg in linux[2:]),
                f"{version}: invalid installed root")
        if "single" not in linux and "recovery" not in linux:
            found.add(version)
    require(found and found == versions, f"missing normal GRUB entries for {sorted(versions - found)}")


def layout(root):
    mounts = {}
    for line in (root / "etc/fstab").read_text().splitlines():
        parts = line.partition("#")[0].split()
        if len(parts) >= 3 and parts[1] in ("/", "/boot", "/boot/efi"):
            require(parts[1] not in mounts, "duplicate fstab entry " + parts[1])
            mounts[parts[1]] = parts[0], parts[2]
    for mount, fs in (("/", "ext4"), ("/boot", "ext4"), ("/boot/efi", "vfat")):
        require(mount in mounts and mounts[mount][1] == fs, "unexpected fstab entry " + mount)
    require(len({dev for dev, _ in mounts.values()}) == 3, "duplicate boot device in fstab")
    crypttab = root / "etc/crypttab"
    mappings = [line.partition("#")[0].split() for line in crypttab.read_text().splitlines()
                if line.partition("#")[0].strip()] if crypttab.is_file() else []
    device = mounts["/"][0]
    if device.startswith("/dev/mapper/"):
        require(any(len(row) >= 2 and row[0] == device.removeprefix("/dev/mapper/") for row in mappings),
                "encrypted root missing from crypttab")
    # The installer supports only one encrypted mapping, the root partition.
    return bool(mappings)


def verify_pair(root, version, encrypted=None):
    require(RELEASE.fullmatch(version), "invalid installed kernel release")
    if encrypted is None:
        encrypted = layout(root)
    kernel_version(root / "boot" / ("vmlinuz-" + version), version)
    require((root / "lib/modules" / version).is_dir(), f"{version}: no installed modules")
    check_initrd(root / "boot" / ("initrd.img-" + version), version, False, encrypted)


def installed(root):
    encrypted = layout(root)
    grub = root / "boot/grub/grub.cfg"
    subprocess.run(["/usr/bin/grub-script-check", str(grub)], check=True, timeout=30)
    fallback = root / "boot/efi/EFI/BOOT/BOOTX64.EFI"
    require(fallback.is_file() and fallback.stat().st_size, "missing UEFI fallback loader")
    require((fallback.parent / "grubx64.efi").is_file(), "missing signed UEFI GRUB")
    stub = fallback.parents[1] / "debian/grub.cfg"
    require(stub.is_file(), "missing signed GRUB prefix configuration")
    text = stub.read_text()
    devices = [row.split()[0] for row in (root / "etc/fstab").read_text().splitlines()
               if len(row.split()) >= 2 and row.split()[1] == "/boot"]
    require(len(devices) == 1, "missing /boot device")
    uuid = devices[0].removeprefix("UUID=")
    if not devices[0].startswith("UUID="):
        uuid = subprocess.check_output(["blkid", "-s", "UUID", "-o", "value", devices[0]], text=True).strip()
    require(uuid and re.search(r"(?m)^search\.fs_uuid\s+" + re.escape(uuid) + r"\s+root\b", text)
            and "/grub" in text and "configfile $prefix/grub.cfg" in text,
            "signed GRUB configuration does not point to /boot")
    subprocess.run(["/usr/bin/grub-script-check", str(stub)], check=True, timeout=30)
    versions = set()
    for image in (root / "boot").glob("vmlinuz-*"):
        version = image.name.removeprefix("vmlinuz-")
        verify_pair(root, version, encrypted)
        versions.add(version)
    installed_menu(grub.read_text(), versions)
    return sorted(versions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("live-menu").add_argument("file", type=Path)
    for command in ("kernel", "live-initrd"):
        cmd = sub.add_parser(command)
        cmd.add_argument("file", type=Path)
        cmd.add_argument("version")
    prepare = sub.add_parser("prepare-live")
    prepare.add_argument("root", type=Path)
    prepare.add_argument("template", type=Path)
    sub.add_parser("initial-boot")
    sub.add_parser("layout")
    sub.add_parser("installed")
    args = parser.parse_args()
    if args.action == "layout":
        layout(Path("/"))
    elif args.action == "live-menu":
        print(*live_menu(args.file.read_text(), both=True))
    elif args.action == "prepare-live":
        prepare_live(args.root, args.template)
    elif args.action == "initial-boot":
        versions = installed(Path("/"))
        require(PRIMARY in versions and any(v.endswith("-amd64") for v in versions), "missing backup or primary")
        first, _ = next(entries(Path("/boot/grub/grub.cfg").read_text()))
        require(first[1] == "/vmlinuz-" + PRIMARY, "wrong first kernel")
        for version in versions:
            check_initrd(Path("/boot/initrd.img-" + version), version, False, layout(Path("/")),
                         require_hook=True, splash=True)
    elif args.action == "kernel":
        kernel_version(args.file, args.version)
    elif args.action == "live-initrd":
        check_initrd(args.file, args.version, True, require_hook=True, splash=True)
    else:
        print("Verified installed boot files for", *installed(Path("/")))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"DriftLark boot check failed: {exc}")
