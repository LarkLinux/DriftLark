"""Read-only layout calculations. No command generation or disk writes."""
import json
import re

MIB = 1024**2
GIB = 1024 * MIB
MIN_DISK = 64 * GIB
MIN_RAM = 3584 * MIB


def inventory(data):
    response = json.loads(data)
    if not isinstance(response, dict) or response.get("ok") is not True:
        raise ValueError(response.get("code", "inventory_unavailable")
                         if isinstance(response, dict) else "inventory_unavailable")
    disks = response["disks"]
    seen = set()
    if not isinstance(disks, list):
        raise ValueError("inventory_unavailable")
    for disk in disks:
        path = disk["path"]
        if (not re.fullmatch(r"/dev/[a-zA-Z0-9_-]+", path) or path in seen
                or type(disk["bytes"]) is not int or disk["bytes"] < MIN_DISK
                or not re.fullmatch("[a-f0-9]{64}", disk["confirmation"])
                or not isinstance(disk["partitions"], list)
                or not isinstance(disk["model"], str)):
            raise ValueError("inventory_unavailable")
        for part in disk["partitions"]:
            if (not isinstance(part["path"], str) or type(part["bytes"]) is not int
                    or not isinstance(part.get("filesystem") or "", str)
                    or not 0 < part["bytes"] <= disk["bytes"]):
                raise ValueError("inventory_unavailable")
        seen.add(path)
    return disks


EFI = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
LINUX = "0fc63daf-8483-4772-8e79-3d69d8477de4"
MOUNTS = ("/boot/efi", "/boot", "/")
MINIMUM = (512, 2048, 32768)


def existing_layout(disk, choices):
    if (disk.get("table") != "gpt" or type(choices) is not dict or
            set(choices) != set(MOUNTS) or len(set(choices.values())) != 3):
        raise ValueError("invalid_partition_selection")
    parts = {}
    spans = []
    for part in disk["partitions"]:
        start = part.get("start")
        path = part["path"]
        prefix = disk["path"] + ("p" if disk["path"][-1].isdigit() else "")
        if (type(start) is not int or start < 1 or path in parts or
                not re.fullmatch(re.escape(prefix) + r"[1-9][0-9]*", path)):
            raise ValueError("invalid_partition")
        end = start*512 + part["bytes"]
        if end > disk["bytes"] or any(start*512 < b and end > a for a,b in spans):
            raise ValueError("invalid_partition")
        spans.append((start*512, end))
        parts[path] = part
    result = []
    for mount, minimum, kind in zip(MOUNTS, MINIMUM, (EFI, LINUX, LINUX)):
        part = parts.get(choices[mount])
        if (not part or (part.get("type") or "").lower() != kind or
                part["bytes"] < minimum*MIB):
            raise ValueError("invalid_partition_selection")
        result.append(dict(mount=mount, path=part["path"], sizeMiB=part["bytes"]/MIB,
                           fs="FAT32" if kind == EFI else "ext4"))
    return result


def review(selected, current, encrypted, manual=None):
    match = next((d for d in current if d["path"] == selected["path"]), None)
    if match != selected:
        raise ValueError("disk_changed_or_in_use")
    # Keep alignment space at both ends, including the secondary GPT.
    end = selected["bytes"] // MIB - 1
    if manual is not None and encrypted:
        raise ValueError("manual_encryption_unsupported")
    if isinstance(manual, dict):
        return dict(format="larkinstall-preview-v1", previewOnly=True, target=selected["path"],
                    capacityBytes=selected["bytes"], table="GPT", replacesEntireDisk=False,
                    partitions=existing_layout(selected, manual))
    if manual is not None:
        if (type(manual) is not list or len(manual) != 3 or
                any(type(v) is not int or v < m for v,m in zip(manual, MINIMUM)) or sum(manual) > end-1):
            raise ValueError("invalid_sizes")
        efi, boot, root = manual
    else:
        efi, boot, root = 1024, 2048, end-3073
    return {
        "format": "larkinstall-preview-v1", "previewOnly": True,
        "target": selected["path"], "capacityBytes": selected["bytes"],
        "table": "GPT", "replacesEntireDisk": True,
        "partitions": [
            {"mount": "/boot/efi", "startMiB": 1, "sizeMiB": efi, "fs": "FAT32"},
            {"mount": "/boot", "startMiB": 1+efi, "sizeMiB": boot, "fs": "ext4"},
            {"mount": "/", "startMiB": 1+efi+boot, "sizeMiB": root,
             "fs": "ext4", "encryption": "LUKS2" if encrypted else None},
        ],
    }
