#!/usr/bin/python3
"""Inventory candidate disks and revalidate a confirmed identity without writing to a disk."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

MIN_DISK_BYTES = 64 * 1024**3
COLUMNS = "NAME,KNAME,PATH,TYPE,SIZE,RO,RM,MODEL,SERIAL,WWN,MAJ:MIN,MOUNTPOINTS,PARTUUID,FSTYPE,PTTYPE,PARTTYPE,START"
DEVICE_ID = re.compile(r"[0-9]+:[0-9]+\Z")


def command(*args):
    return subprocess.check_output(args, text=True, timeout=20, stderr=subprocess.DEVNULL)


def flatten(node):
    yield node
    for child in node.get("children", ()):
        yield from flatten(child)


def live_media_device():
    for path in ("/run/live/medium", "/lib/live/mount/medium"):
        try:
            value = command("/usr/bin/findmnt", "--mountpoint", path, "--noheadings",
                            "--output", "MAJ:MIN").strip()
        except subprocess.CalledProcessError:
            continue
        if DEVICE_ID.fullmatch(value):
            return value
    raise ValueError("live_medium_unidentified")


def disk_sequence(kernel_name):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", kernel_name):
        return None
    try:
        sequence = (Path("/sys/class/block") / kernel_name / "diskseq").read_text().strip()
    except OSError:
        return None
    return sequence if sequence.isascii() and sequence.isdigit() else None


def has_holders(kernel_name):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", kernel_name):
        return True
    try:
        return any((Path("/sys/class/block") / kernel_name / "holders").iterdir())
    except OSError:
        return True


def identity(node, sequence):
    devices = sorted((d["maj:min"], d["type"], d["size"], d.get("partuuid") or "")
                     for d in flatten(node))
    properties = [str(Path("/proc/sys/kernel/random/boot_id").read_text().strip()),
                  node["path"], node["maj:min"], node.get("wwn"), node.get("serial"),
                  node.get("model"), sequence, devices]
    return hashlib.sha256(json.dumps(properties, ensure_ascii=True).encode()).hexdigest()


def candidates(tree, live, sequence=disk_sequence, holders=has_holders, fingerprint=identity):
    if not any(device["maj:min"] == live for disk in tree for device in flatten(disk)):
        raise ValueError("live_medium_unidentified")
    results = []
    for node in tree:
        if node["type"] != "disk" or node["ro"] or node["size"] < MIN_DISK_BYTES:
            continue
        parts = list(flatten(node))
        if any(p["maj:min"] == live or any(p.get("mountpoints") or ())
               or holders(p["kname"]) or p["type"] not in ("disk", "part") for p in parts):
            continue
        seq = sequence(node["kname"])
        if seq is None:
            continue
        results.append({
            "path": node["path"],
            "bytes": node["size"],
            "model": (node.get("model") or "").strip(),
            "serialSuffix": (node.get("serial") or "")[-4:],
            "confirmation": fingerprint(node, seq),
            "table": node.get("pttype"),
            "partitions": [{"type": p.get("parttype"), "start": p.get("start"), "path": p["path"], "bytes": p["size"], "filesystem": p.get("fstype")}
                           for p in parts[1:]],
        })
    return results


def inventory():
    if not Path("/sys/firmware/efi").is_dir():
        raise ValueError("uefi_required")
    live = live_media_device()
    command("/usr/bin/udevadm", "settle", "--timeout=10")
    data = json.loads(command("/usr/bin/lsblk", "--json", "--bytes", "--tree", "--output", COLUMNS))
    return candidates(data["blockdevices"], live)


def confirm(disks, path, token):
    if not any(d["path"] == path and d["confirmation"] == token for d in disks):
        raise ValueError("disk_changed_or_in_use")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(required=True, dest="command")
    subcommands.add_parser("list")
    recheck = subcommands.add_parser("verify")
    recheck.add_argument("path")
    recheck.add_argument("token")
    args = parser.parse_args()
    try:
        disks = inventory()
        if args.command == "verify":
            confirm(disks, args.path, args.token)
            result = {"ok": True}
        else:
            result = {"ok": True, "disks": disks}
    except (OSError, subprocess.SubprocessError, KeyError, TypeError):
        result = {"ok": False, "code": "inventory_unavailable"}
    except json.JSONDecodeError:
        result = {"ok": False, "code": "inventory_unavailable"}
    except ValueError as error:
        result = {"ok": False, "code": str(error)}
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
