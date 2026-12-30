"""Root-only installer. The UI sends a single bounded request over stdin."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import disks
import plan
import target

SOURCE = Path("/run/live/rootfs/filesystem.squashfs")
MEDIUM = Path("/run/live/medium")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8",
       "DEBIAN_FRONTEND": "noninteractive", "HOME": "/root"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def run(*argv, data=None, capture=False):
    result = subprocess.run(argv, env=ENV, check=True, input=data,
                            stdin=subprocess.DEVNULL if data is None else None,
                            stdout=subprocess.PIPE if capture else sys.stderr)
    if capture:
        return result.stdout.decode().strip()


def stage(name):
    print(name, flush=True)


def validate(req):
    check(set(req) - {"manual"} == {"disk", "erase", "settings", "password", "repeat", "encrypted", "key", "keyRepeat"},
          "invalid_request")
    disk = req["disk"]
    check(type(req["encrypted"]) is bool, "erase_confirmation")
    for field in ("password", "repeat", "key", "keyRepeat"):
        check(type(req[field]) is str and len(req[field].encode()) <= 512, "invalid_secret")
    target.validate(req["settings"], req["password"], req["repeat"])
    key = req["key"]
    if req["encrypted"]:
        check(re.fullmatch(r"[!-~]{12,128}", key) and key == req["keyRepeat"], "invalid_disk_key")
    else:
        check(not key and not req["keyRepeat"], "unexpected_key")
    manual = req.get("manual")
    check("manual" not in req or manual is not None, "invalid_layout")
    if isinstance(manual, dict):
        check(req["erase"] == "FORMAT " + disk["path"], "partition_confirmation")
    else:
        check(req["erase"] == disk["path"], "erase_confirmation")
    return plan.review(disk, disks.inventory(), req["encrypted"], manual)


def preflight():
    check("boot=live" in Path("/proc/cmdline").read_text().split(), "not_live")
    check((MEDIUM / ".disk/driftlark-id").read_text().strip() == "DRIFTLARK_LIVE", "wrong_medium")
    check((MEDIUM / "live/filesystem.squashfs").is_file() and
          run("findmnt", "-n", "-M", SOURCE, "-o", "FSTYPE", capture=True) == "squashfs", "missing_image")
    check("ID=driftlark" in (SOURCE / "etc/os-release").read_text().splitlines(), "wrong_image")
    for name in ("sfdisk", "mkfs.ext4", "mkfs.fat", "rsync", "blkid", "cryptsetup", "chroot", "udevadm"):
        check(shutil.which(name, path=ENV["PATH"]), "missing_" + name)
    for name in ("usr/lib/driftlark/finalize-target", "usr/lib/driftlark/grub-install",
                 "usr/lib/driftlark/larkramfs.py", "usr/lib/driftlark/bootcheck.py",
                 "usr/lib/shim/shimx64.efi.signed", "usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed",
                 "usr/sbin/grub-install", "usr/bin/python3", "usr/lib/systemd/systemd"):
        check((SOURCE / name).is_file(), "incomplete_source:" + name)
    check("ID=driftlark" in (SOURCE / "usr/lib/os-release").read_text().splitlines(), "wrong_release")
    check(any((SOURCE / "boot").glob("vmlinuz-*")), "missing_kernel")
    total = int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemTotal:")))
    check(total * 1024 >= plan.MIN_RAM, "insufficient_memory")


def script(layout, sector):
    check(sector in (512, 4096), "sector_size")
    scale = plan.MIB // sector
    lines = ["label: gpt", "unit: sectors", ""]
    for p in layout["partitions"]:
        kind = "U" if p["mount"] == "/boot/efi" else "L"
        if p.get("encryption"):
            kind = "CA7D7CCB-63ED-4C53-861C-1742536059CC"
        lines.append(f"start={p['startMiB']*scale}, size={p['sizeMiB']*scale}, type={kind}")
    return ("\n".join(lines) + "\n").encode()


def partition(req, layout):
    path = layout["target"]
    check(stat.S_ISBLK(os.lstat(path).st_mode), "not_block_device")
    if not layout["replacesEntireDisk"]:
        check(validate(req) == layout, "disk_changed_or_in_use")
        parts = []
        for spec in layout["partitions"]:
            device = spec["path"]
            info = os.lstat(device)
            node = Path("/sys/class/block", Path(device).name).resolve(strict=True)
            actual = f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"
            check(stat.S_ISBLK(info.st_mode) and node.parent.name == Path(path).name
                  and (node / "partition").exists() and (node / "dev").read_text().strip() == actual
                  and int((node / "size").read_text()) * 512 == spec["sizeMiB"] * plan.MIB
                  and not disks.has_holders(node.name)
                  and not run("lsblk", "-no", "MOUNTPOINTS", device, capture=True), "unsafe_partition")
            parts.append(device)
        check(validate(req) == layout, "disk_changed_or_in_use")
        return parts
    sector = int(run("blockdev", "--getss", path, capture=True))
    table = script(layout, sector)
    # Check identity and all mount points again after the user has authenticated.
    check(validate(req) == layout, "disk_changed_or_in_use")
    stage("partition")
    run("sfdisk", "--lock=yes", "--wipe", "always", "--wipe-partitions", "always", path, data=table)
    run("udevadm", "settle", "--timeout=30")
    parts = []
    for i, spec in enumerate(layout["partitions"], 1):
        part = path + ("p" if path[-1].isdigit() else "") + str(i)
        sysdev = Path("/sys/class/block", Path(part).name).resolve(strict=True)
        check(sysdev.parent.name == Path(path).name and
              int((sysdev / "partition").read_text()) == i and
              int((sysdev / "start").read_text()) * 512 == spec["startMiB"] * plan.MIB and
              int((sysdev / "size").read_text()) * 512 == spec["sizeMiB"] * plan.MIB and
              not disks.has_holders(Path(part).name) and
              not run("lsblk", "-no", "MOUNTPOINTS", part, capture=True), "unsafe_partition")
        parts.append(part)
    return parts


def uuid(dev):
    value = run("blkid", "-p", "-s", "UUID", "-o", "value", dev, capture=True)
    check(re.fullmatch("[A-Fa-f0-9-]+", value), "invalid_uuid")
    return "UUID=" + value


def deploy(req, layout, root, cleanup):
    esp, boot, system = partition(req, layout)
    stage("format")
    if not layout["replacesEntireDisk"]:
        check(shutil.which("wipefs", path=ENV["PATH"]), "missing_wipefs")
        for device in (esp, boot, system):
            run("wipefs", "--lock=yes", "--all", device)
    run("mkfs.fat", "-F", "32", esp)
    run("mkfs.ext4", "-q", boot)
    crypttab = ""
    if req["encrypted"]:
        key = req["key"].encode()
        name = "larkroot"
        run("cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", "--key-file=-", system, data=key)
        crypttab = f"{name} {uuid(system)} none luks,initramfs\n"
        run("cryptsetup", "open", "--key-file=-", system, name, data=key)
        cleanup.callback(run, "cryptsetup", "close", name)
        system = "/dev/mapper/" + name
    run("mkfs.ext4", "-q", system)
    rootid = system if crypttab else uuid(system)
    fstab = (f"{rootid} / ext4 defaults 0 1\n{uuid(boot)} /boot ext4 defaults 0 2\n"
             f"{uuid(esp)} /boot/efi vfat umask=0077 0 2\n")

    def mount(where, *args):
        dest = root / where
        dest.mkdir(parents=True, exist_ok=True)
        run("mount", *args, dest)
        cleanup.callback(run, "umount", dest)

    mount("", system)
    mount("boot", boot)
    stage("copy")
    run("rsync", "-aHAX", "--numeric-ids", "--exclude=/boot/efi/*", str(SOURCE) + "/", root)
    mount("boot/efi", "-o", "umask=0077", esp)
    for item in ("dev", "dev/pts", "proc", "sys"):
        mount(item, "--bind", "/" + item)
    mount("run", "-t", "tmpfs", "tmpfs")
    for name, contents in (("fstab", fstab), ("crypttab", crypttab)):
        target.replace_config(root / "etc" / name, contents)
    stage("account")
    # The target purges the live installer; run finalization from its private tmpfs.
    for name in ("preferences.py", "target.py"):
        shutil.copyfile(HERE / name, root / "run" / name)
    shutil.copyfile(SOURCE / "usr/lib/driftlark/finalize-target", root / "run/finalize")
    args = [req["settings"], req["password"], req["repeat"]]
    run("chroot", root, "/usr/bin/python3", "-IB", "-c",
        "import sys,json;sys.path.insert(0,'/run');import target;target.provision(*json.load(sys.stdin))",
        data=json.dumps(args).encode())
    stage("boot")
    run("chroot", root, "/usr/lib/driftlark/grub-install", "--target=x86_64-efi",
        "--efi-directory=/boot/efi", "--bootloader-id=Driftlark", "--no-nvram")
    stage("verify")
    run("chroot", root, "/bin/sh", "/run/finalize")
    run("sync", "-f", root)


def main():
    import fcntl
    check(os.geteuid() == 0 and len(sys.argv) == 1, "privileges")
    os.umask(0o022)
    with open("/run/larkinstall.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raw = sys.stdin.buffer.read(65537)
        check(0 < len(raw) <= 65536, "invalid_request")
        req = json.loads(raw)
        stage("check")
        preflight()
        layout = validate(req)
        check(not req["encrypted"] or not Path("/dev/mapper/larkroot").exists(), "mapper_busy")
        root = Path(tempfile.mkdtemp(prefix="larkinstall-", dir="/run"))
        # Never recursively remove a mount point, even when cleanup fails.
        with ExitStack() as cleanup:
            cleanup.callback(root.rmdir)
            deploy(req, layout, root, cleanup)
    stage("done")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        print("LarkInstall:", type(error).__name__, file=sys.stderr)
        if type(error) is ValueError and re.fullmatch("[a-z_]+", str(error)):
            print(str(error), file=sys.stderr)
        sys.exit(1)
