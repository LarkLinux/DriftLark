import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


disks = load("disks", "installer/disks.py")
welcome = load("welcome", "apps/welcome/welcome.py")
updates = load("updates", "system/updates.py")
kernel = load("kernel_guard", "system/kernel-guard.py")
diagnostics = load("diagnostics", "system/diagnostics.py")
with patch.dict(sys.modules, {"libcalamares": SimpleNamespace()}):
    layout = load("layout", "installer/modules/driftlarklayout/main.py")


def device(name, major_minor, kind="disk", children=None, mounts=None):
    return {"path": "/dev/" + name, "kname": name, "maj:min": major_minor, "ro": False,
            "model": "Test model", "serial": "private0001", "size": disks.MIN_DISK_BYTES,
            "type": kind, "children": children or [], "mountpoints": mounts or [None]}


class DiskTests(unittest.TestCase):
    def candidates(self, entries, live="8:1", busy=(), seq="4"):
        return disks.candidates(entries, live, sequence=lambda _: seq, holders=lambda dev: dev in busy,
                                fingerprint=lambda disk, sequence: disk["path"] + ":" + sequence)

    def test_live_media_and_mounted_disks_are_excluded(self):
        live = device("sda", "8:0", children=[device("sda1", "8:1", "part")])
        used = device("sdb", "8:16", children=[device("sdb1", "8:17", "part", mounts=["/data"])])
        blank = device("sdc", "8:32")
        result = self.candidates([live, used, blank])
        self.assertEqual([record["path"] for record in result], ["/dev/sdc"])
        self.assertEqual(result[0]["serialSuffix"], "0001")
        self.assertNotIn("private", json.dumps(result))

    def test_busy_and_missing_identity(self):
        self.assertEqual(self.candidates([device("sda", "8:1"), device("sdb", "8:2")], busy=("sdb",)), [])
        self.assertEqual(self.candidates([device("sda", "8:1"), device("sdb", "8:2")], seq=None), [])

    def test_unknown_medium_blocks_inventory(self):
        with self.assertRaisesRegex(ValueError, "live_medium_unidentified"):
            self.candidates([device("sda", "8:0")])

    def test_recheck_rejects_replacement(self):
        entries = [device("sda", "8:1"), device("sdb", "8:2")]
        old, = self.candidates(entries)
        disks.confirm([old], old["path"], old["confirmation"])
        with self.assertRaisesRegex(ValueError, "disk_changed_or_in_use"):
            disks.confirm(self.candidates(entries, seq="5"), old["path"], old["confirmation"])


class WelcomeTests(unittest.TestCase):
    def test_skip_and_reopen(self):
        if sys.platform != "linux":
            self.skipTest("fcntl write locking requires Linux")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "driftlark" / "welcome.json"
            self.assertEqual(welcome.read_state(path)["disposition"], "pending")
            self.assertEqual(welcome.change_state(path, "skipped")["disposition"], "skipped")
            self.assertEqual(welcome.read_state(path)["disposition"], "skipped")
            welcome.change_state(path, "completed")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_unknown_schema_and_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "welcome.json"
            path.write_text('{"schemaVersion":2}')
            with self.assertRaisesRegex(ValueError, "schema_unsupported"):
                welcome.read_state(path)
            path.write_text('{oops')
            with self.assertRaisesRegex(ValueError, "state_corrupt"):
                welcome.read_state(path)


class LayoutTests(unittest.TestCase):
    def check_layout(self, efi_parent, root_version):
        target = {"kname": "vda", "pttype": "gpt"}
        efi = {"pkname": efi_parent, "size": layout.GIB, "fstype": "vfat", "fsver": "FAT32"}
        boot = {"pkname": "vda", "size": layout.GIB * 2, "fstype": "ext4", "fsver": "1.0"}
        root = {"pkname": "vda", "size": layout.GIB * 61, "fstype": "crypto_LUKS", "fsver": root_version}
        partitions = [{"mountPoint": mount, "device": f"/dev/vda{index}"}
                      for index, mount in enumerate(("/boot/efi", "/boot", "/"), start=1)]
        with patch.object(layout, "lsblk", side_effect=([target], [efi], [boot], [root])):
            return layout.verify("/dev/vda", partitions)

    def test_rejects_esp_on_second_disk(self):
        self.assertFalse(self.check_layout("vdb", "2"))

    def test_requests_luks2(self):
        self.assertTrue(self.check_layout("vda", "2"))
        self.assertFalse(self.check_layout("vda", "1"))


class MaintenanceTests(unittest.TestCase):
    def test_reject_kernel_if_boot_lacks_space(self):
        with patch.object(kernel, "available_boot_bytes", return_value=0):
            with self.assertRaisesRegex(ValueError, "/boot needs"):
                kernel.check_space("6.12.0-amd64")

    def test_automatic_refresh_requires_explicitly_unmetered_connection(self):
        for metered, expected in (("u 2", True), ("u 0", False), ("u 4", False)):
            with self.subTest(metered=metered):
                reply = subprocess_result(metered)
                with patch.object(updates, "run", side_effect=(reply, subprocess_result("connected"))):
                    self.assertEqual(updates.unmetered(), expected)

    def test_diagnostics_emit_codes_instead_of_arbitrary_logs(self):
        fixture = "password=test\nserial=123\nssid=office"
        with patch.object(diagnostics, "command", return_value=subprocess_result(fixture)):
            self.assertEqual(diagnostics.state("sddm"), "unknown")
            self.assertEqual(diagnostics.firmware_failures(), 3)


def subprocess_result(output):
    import subprocess
    return subprocess.CompletedProcess([], 0, output, "")


if __name__ == "__main__":
    unittest.main()
