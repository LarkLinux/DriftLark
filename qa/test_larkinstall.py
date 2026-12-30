import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("plan", ROOT / "installer/larkinstall/plan.py")
plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plan)


class Planner(unittest.TestCase):
    def setUp(self):
        self.disk = dict(path="/dev/nvme0n1", bytes=plan.MIN_DISK, model="Demo",
                         partitions=[], serialSuffix="XXXX", confirmation="a"*64)

    def parse(self, *disks):
        return plan.inventory(json.dumps(dict(ok=True, disks=disks)))

    def test_layout(self):
        for encrypted in [True, False]:
            result = plan.review(self.disk, self.parse(self.disk), encrypted)
            self.assertTrue(result["previewOnly"])
            self.assertNotIn("XXXX", json.dumps(result))
            self.assertNotIn(self.disk["confirmation"], json.dumps(result))
            efi, boot, root = result["partitions"]
            self.assertEqual((efi["sizeMiB"], boot["sizeMiB"]), (1024, 2048))
            self.assertEqual(efi["startMiB"]+efi["sizeMiB"], boot["startMiB"])
            self.assertEqual(boot["startMiB"]+boot["sizeMiB"], root["startMiB"])
            self.assertEqual(root["startMiB"]+root["sizeMiB"], 65535)
            self.assertEqual(root["encryption"], "LUKS2" if encrypted else None)

    def test_changed_or_unavailable(self):
        for disks in [[], [dict(self.disk, confirmation="b"*64)],
                      [dict(self.disk, bytes=plan.MIN_DISK+1)]]:
            with self.assertRaisesRegex(ValueError, "disk_changed_or_in_use"):
                plan.review(self.disk, self.parse(*disks), False)

    def test_bad_inventory(self):
        for changes in [dict(bytes=plan.MIN_DISK-1), dict(confirmation="bad"),
                        dict(path="/dev/../tmp"), dict(partitions=None)]:
            with self.assertRaises(ValueError):
                self.parse(dict(self.disk, **changes))
        with self.assertRaises(ValueError):
            self.parse(self.disk, self.disk)
        with self.assertRaisesRegex(ValueError, "uefi_required"):
            plan.inventory('{"ok":false,"code":"uefi_required"}')

class DeploymentTests(unittest.TestCase):
    def setUp(self):
        import sys
        from unittest.mock import patch
        with patch.object(sys, "path", [str(ROOT/"installer"), str(ROOT/"installer/larkinstall"), *sys.path]):
            import worker
        self.worker = worker
        self.disk = dict(path="/dev/test", bytes=plan.MIN_DISK, model="Demo",
                         partitions=[], serialSuffix="1234", confirmation="f"*64)
        self.req = dict(disk=self.disk, erase="/dev/test", settings={}, password="SampleOnly123",
                        repeat="SampleOnly123", encrypted=False, key="", keyRepeat="")
        for mock in (patch.object(worker.target, "validate"), patch.object(worker.disks, "inventory",return_value=[self.disk])):
            mock.start()
            self.addCleanup(mock.stop)

    def test_reject_stale_confirmation(self):
        for diff in ({"erase":"/dev/other"}, {"disk":dict(self.disk,confirmation="0"*64)},
                     {"encrypted":True}, {"key":"unexpected"}, {"encrypted":"no"}, {"previewOnly":True}):
            with self.assertRaises(ValueError):
                self.worker.validate(dict(self.req,**diff))

    def test_manual_sizes(self):
        req = dict(self.req, manual=[768, 3072, 40960])
        layout = self.worker.validate(req)
        self.assertEqual([p["startMiB"] for p in layout["partitions"]], [1,769,3841])
        for invalid in ([], None, [512,2048,65536], [512,1,40960], [True,2048,40960]):
            with self.assertRaises(ValueError):
                self.worker.validate(dict(req, manual=invalid))

    def test_existing_partitions(self):
        from unittest.mock import patch
        import stat
        self.disk.update(table="gpt",partitions=[
            dict(path=f"/dev/test{n}", type=kind, bytes=size*plan.MIB, start=start*2048)
            for n,kind,size,start in [(1,plan.EFI,1024,1),(2,plan.LINUX,2048,1025),
                                      (3,plan.LINUX,40960,3073),(4,plan.LINUX,4096,44033)]])
        choices = dict(zip(plan.MOUNTS, [p["path"] for p in self.disk["partitions"]]))
        req = dict(self.req, manual=choices, erase="FORMAT /dev/test")
        with self.assertRaises(ValueError):
            self.worker.validate(dict(self.req, erase="FORMAT /dev/test"))
        with self.assertRaises(ValueError):
            self.worker.validate(dict(self.req, manual=choices))
        layout = self.worker.validate(req)
        self.assertFalse(layout["replacesEntireDisk"])
        self.assertEqual([p["path"] for p in layout["partitions"]], list(choices.values()))
        for mount,path in [("/", "/dev/test4"),("/boot", "/dev/test3"),
                           ("/boot/efi","/dev/test4"),("/", "/dev/other3")]:
            with self.assertRaises(ValueError):
                self.worker.validate(dict(req,manual={**choices,mount:path}))
        with patch.object(self.worker.os,"lstat") as info, patch.object(self.worker,"run") as run:
            info.return_value.st_mode=stat.S_IFBLK
            with patch.object(self.worker.disks,"inventory",return_value=[]):
                with self.assertRaises(ValueError):
                    self.worker.partition(req,layout)
            run.assert_not_called()

    def test_layout_sectors(self):
        for size in (512,4096):
            for secret in ("","SampleOnly123"):
                layout=self.worker.validate(dict(self.req,encrypted=bool(secret),key=secret,keyRepeat=secret))
                table=self.worker.script(layout,size).decode()
                self.assertIn(f"start={3073*plan.MIB//size},", table)
                self.assertEqual("CA7D7CCB" in table, bool(secret))
        with self.assertRaises(ValueError):
            self.worker.script(layout,8192)
