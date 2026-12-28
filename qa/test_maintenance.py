import contextlib
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "system"))
import maintenance as settings
import diagnostics
import updates
import larkadmin as admin
sys.path.pop(0)

VERSION = "6.12.123-1-driftlark"
GRUB = f"""save_env next_entry
submenu 'Advanced options' $menuentry_id_option 'gnulinux-advanced-ab12' {{
    menuentry 'DriftLark' $menuentry_id_option 'gnulinux-{VERSION}-advanced-ab12' {{
        linux /vmlinuz-{VERSION} ro
        initrd /initrd.img-{VERSION}
    }}
}}
"""


class Maintenance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for module, name, filename in [(settings, "CONFIG", "policy.json"), (settings, "BACKUP", "old.json"),
                                       (admin, "STAMP", "stamp"), (admin, "BOOT", "boot"),
                                       (admin, "GOOD", "good")]:
            self.enterContext(patch.object(module, name, self.root / filename))
        self.enterContext(patch.object(subprocess, "Popen", side_effect=AssertionError("external process")))

    def cli(self, name, *args):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            admin.main(name, list(args))
        return json.loads(stream.getvalue())

    def test_defaults_read_only(self):
        self.assertEqual(self.cli("larkconfig"), settings.DEFAULTS)
        self.assertTrue(self.cli("larkconfig", "get", "auto_refresh"))
        self.assertFalse(settings.CONFIG.exists())

    def test_change_and_restore(self):
        with patch.object(admin, "exclusive", contextlib.nullcontext):
            self.cli("larkconfig", "set", "reserve_mib", "2048")
            self.assertEqual(settings.load()["reserve_mib"], 2048)
            self.assertFalse(settings.save(settings.load()))
            settings.CONFIG.write_text("invalid")
            self.cli("larkrecovery", "restore-config", "--confirm")
            self.assertEqual(settings.load(), settings.DEFAULTS)
            self.cli("larkconfig", "set", "auto_refresh", "false")
            self.cli("larkconfig", "reset")
            self.assertTrue(settings.load()["auto_refresh"])

    def test_reject_policy(self):
        for data in ({"auto_refresh": 1}, {"reserve_mib": True}, {"reserve_mib": 100},
                     {"min_battery_percent": 29}, {"min_battery_percent": 101}, {"run": "foo"}):
            with self.assertRaises(ValueError):
                settings.save(data)
        self.assertFalse(settings.CONFIG.exists())
        settings.CONFIG.write_text('{"reserve_mib":1024,"reserve_mib":2048}')
        with self.assertRaises(ValueError):
            settings.load()

    def test_auto_refresh_disabled(self):
        settings.save({"auto_refresh": False})
        with patch.object(os, "geteuid", return_value=0, create=True), \
             patch.object(sys, "argv", ["updates", "refresh-auto"]):
            self.assertEqual(updates.main(), 0)

    def test_unsafe_context(self):
        with patch.object(os, "geteuid", return_value=1000, create=True):
            with self.assertRaises(PermissionError):
                self.cli("larkconfig", "reset")
        with patch.object(os, "geteuid", return_value=0, create=True), patch.object(admin, "installed", return_value=False):
            with self.assertRaises(ValueError):
                self.cli("larkinit", "apply", "--confirm")

    def test_require_confirmation(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.cli("larkrecovery", "repair-packages")

    def test_init_idempotent(self):
        state = {"installed": True, "initialized": False, "units": {"unit": ["disabled", "inactive"]}}
        ready = {**state, "units": {"unit": ["enabled", "active"]}}
        with patch.object(admin, "initialization", side_effect=[state, ready, {**ready, "initialized": True}, ready]), \
             patch.object(Path, "is_dir", return_value=True), patch.object(admin, "execute") as run:
            admin.initialize()
            self.assertTrue(admin.STAMP.exists())
            self.assertEqual(run.call_count, 3)
            run.reset_mock()
            admin.initialize()
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[1], "--check")

    def test_failed_init(self):
        state = {"installed": True, "units": {"unit": ["disabled", "failed"]}}
        with patch.object(admin, "initialization", return_value=state), patch.object(Path, "is_dir", return_value=True), \
             patch.object(admin, "execute"), self.assertRaises(ValueError):
            admin.initialize()
        self.assertFalse(admin.STAMP.exists())

    def test_valid_kernel_pairs(self):
        admin.BOOT.mkdir()
        admin.GOOD.write_text(VERSION)
        (admin.BOOT / ("vmlinuz-" + VERSION)).write_bytes(b"test")
        with patch.object(os, "uname", return_value=SimpleNamespace(release="6.12.1"), create=True):
            self.assertIsNone(admin.kernels()["knownGood"])
            (admin.BOOT / ("initrd.img-" + VERSION)).write_bytes(b"test")
            self.assertEqual(admin.kernels()["knownGood"], VERSION)

    def test_grub_selection(self):
        target = admin.menu_target(GRUB, VERSION)
        self.assertEqual(target, f"gnulinux-advanced-ab12>gnulinux-{VERSION}-advanced-ab12")
        for cfg in (GRUB + GRUB, "", GRUB.replace("save_env", "disabled")):
            with self.assertRaises(ValueError):
                admin.menu_target(cfg, VERSION)

    def test_grub_mismatched_initrd(self):
        with self.assertRaisesRegex(ValueError, "different boot files"):
            admin.menu_target(GRUB.replace("/initrd.img-", "/other-"), VERSION)

    def test_incomplete_backup(self):
        settings.BACKUP.write_text("{}")
        with self.assertRaises(ValueError):
            settings.restore()
        self.assertFalse(settings.CONFIG.exists())

    def test_battery_policy(self):
        battery = self.root / "battery"
        battery.mkdir()
        for name, value in (("type", "Battery"), ("capacity", "45"), ("status", "Discharging")):
            (battery / name).write_text(value)
        with patch.object(Path, "glob", return_value=[battery]):
            self.assertTrue(updates.on_adequate_power())
            self.assertFalse(updates.on_adequate_power(50))

    def test_boot_good(self):
        grub = admin.BOOT / "grub"
        grub.mkdir(parents=True)
        (grub / "grub.cfg").write_text(GRUB)
        (grub / "grubenv").write_bytes(b"test")
        target = admin.menu_target(GRUB, VERSION)
        with patch.object(admin, "kernels", return_value={"knownGood": VERSION, "running": "6.12.1"}), \
             patch.object(admin, "execute") as run, patch.object(admin, "read") as read, patch.object(admin, "secure_boot", return_value=False):
            read.side_effect = ["installed", "/dev/sda2", "part", "next_entry=other"]
            with self.assertRaises(ValueError):
                admin.boot_good()
            self.assertEqual(run.call_count, 1)
            read.side_effect = ["installed", "/dev/sda2", "part", "", "next_entry=" + target]
            with patch.object(admin.bootcheck, "verify_pair") as verified:
                self.assertFalse(admin.boot_good()["rebooted"])
                verified.assert_called_once_with(Path("/"), VERSION)
            read.side_effect = ["installed", "/dev/sda2", "part", ""]
            with patch.object(admin.bootcheck, "verify_pair", side_effect=ValueError), self.assertRaises(ValueError):
                admin.boot_good()
            self.assertEqual(sum(c.args[0] == "/usr/sbin/grub-reboot" for c in run.call_args_list), 1)
            run.assert_any_call("/usr/sbin/grub-reboot", target)

    def test_repair_native(self):
        with patch.object(admin, "execute") as run:
            admin.recover("repair-packages")
            run.assert_called_once_with(admin.UPDATES, "repair")

    def test_batch_services(self):
        text = ("Id=cups.service\nLoadState=not-found\nActiveState=inactive\n\n"
                "Id=NetworkManager.service\nActiveState=active\nLoadState=loaded\n\n"
                "Id=driftlark-firewall.service\nActiveState=failed\nLoadState=loaded\n")
        with patch.object(diagnostics, "command", return_value=subprocess.CompletedProcess([], 0, text)) as cmd:
            states = diagnostics.service_states()
            self.assertEqual(cmd.call_count, 1)
            self.assertEqual(states["cups"], "unknown")
            self.assertEqual(states["NetworkManager"], "active")
            self.assertEqual(states["driftlark-firewall"], "failed")
            self.assertEqual(states["bluetooth"], "unknown")

    def test_private_report(self):
        result = subprocess.CompletedProcess([], 0, "ssid=private", "")
        with patch.object(diagnostics, "command", return_value=result), \
             patch.object(Path, "read_text", return_value="boot=live"), \
             patch.object(diagnostics.shutil, "disk_usage", return_value=SimpleNamespace(free=2**31)), \
             patch.object(settings, "load", return_value=settings.DEFAULTS):
            data = diagnostics.health()
        self.assertIn("packages.audit", data["errors"])
        self.assertEqual(data["network"], "unknown")
        self.assertIsNone(data["bootPair"])
        self.assertNotIn("private", json.dumps(data))


if __name__ == "__main__":
    unittest.main()
