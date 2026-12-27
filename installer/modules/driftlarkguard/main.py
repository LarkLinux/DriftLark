"""Stop before the partition module can run any action jobs."""
import json
import subprocess

import libcalamares


def run():
    selection = libcalamares.globalstorage.value("driftlarkDiskSelection")
    if (not isinstance(selection, dict) or not isinstance(selection.get("path"), str)
            or not isinstance(selection.get("confirmation"), str)):
        return ("disk_confirmation_required", "driftlarkDiskSelection")
    try:
        check = subprocess.run(
            ["/usr/bin/driftlark-installer-disks", "verify", "--",
             selection["path"], selection["confirmation"]],
            check=False, capture_output=True, text=True, timeout=45)
        verified = check.returncode == 0 and json.loads(check.stdout).get("ok") is True
    except (OSError, ValueError, subprocess.TimeoutExpired):
        verified = False
    if not verified:
        return ("disk_changed_or_in_use", "driftlarkDiskSelection")
    return None
