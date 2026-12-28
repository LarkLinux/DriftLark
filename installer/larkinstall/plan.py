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


def review(selected, current, encrypted):
    match = next((d for d in current if d["path"] == selected["path"]), None)
    if match != selected:
        raise ValueError("disk_changed_or_in_use")
    # Keep alignment space at both ends, including the secondary GPT.
    end = selected["bytes"] // MIB - 1
    return {
        "format": "larkinstall-preview-v1", "previewOnly": True,
        "target": selected["path"], "capacityBytes": selected["bytes"],
        "table": "GPT", "replacesEntireDisk": True,
        "partitions": [
            {"mount": "/boot/efi", "startMiB": 1, "sizeMiB": 1024, "fs": "FAT32"},
            {"mount": "/boot", "startMiB": 1025, "sizeMiB": 2048, "fs": "ext4"},
            {"mount": "/", "startMiB": 3073, "sizeMiB": end - 3073,
             "fs": "ext4", "encryption": "LUKS2" if encrypted else None},
        ],
    }
