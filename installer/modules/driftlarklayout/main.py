"""Validate the written partition layout before mounting or copying the image."""
import json
import subprocess

import libcalamares

GIB = 1024**3
MIB = 1024**2


def lsblk(*args):
    output = subprocess.check_output(
        ["/usr/bin/lsblk", "--json", "--bytes", *args],
        text=True, timeout=20, stderr=subprocess.DEVNULL)
    return json.loads(output)["blockdevices"]


def verify(target, partitions):
    device, = lsblk("--nodeps", "--output", "KNAME,PTTYPE", "--", target)
    if device["pttype"] != "gpt":
        return False
    selected = {}
    for part in partitions:
        mount = part.get("mountPoint")
        if mount in ("/boot/efi", "/boot", "/"):
            if mount in selected:
                return False
            selected[mount] = part["device"]
        elif mount:
            return False
    if set(selected) != {"/boot/efi", "/boot", "/"} or len(set(selected.values())) != 3:
        return False
    for mount, path in selected.items():
        info, = lsblk("--nodeps", "--output", "PKNAME,SIZE,FSTYPE,FSVER", "--", path)
        if info["pkname"] != device["kname"]:
            return False
        if mount == "/boot/efi":
            if (info["fstype"] != "vfat" or (info["fsver"] or "").upper() != "FAT32"
                    or abs(info["size"] - GIB) > 4 * MIB):
                return False
        elif mount == "/boot":
            if info["fstype"] != "ext4" or abs(info["size"] - 2 * GIB) > 4 * MIB:
                return False
        elif info["fstype"] == "crypto_LUKS":
            if info["fsver"] != "2":
                return False
        elif info["fstype"] != "ext4":
            return False
    return True


def run():
    storage = libcalamares.globalstorage
    try:
        subprocess.run(["/usr/bin/udevadm", "settle", "--timeout=10"],
                       check=True, capture_output=True, timeout=15)
        target = storage.value("driftlarkDiskSelection")["path"]
        if verify(target, storage.value("partitions")):
            return None
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
        pass
    return ("partition_layout_unexpected", "")
