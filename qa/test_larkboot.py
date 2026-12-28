import contextlib
import io
import os
from types import SimpleNamespace
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "system"))
import larkadmin as admin
import larkramfs as ram
sys.path.pop(0)

OLD = "6.12.122+deb13-amd64"
NEW = "6.12.123-1-driftlark"
MENU = '''if [ "${next_entry}" ]; then
  set default="${next_entry}"
  set next_entry=
  save_env next_entry
else
  set default="${saved_entry}"
fi
submenu 'Advanced' $menuentry_id_option 'gnulinux-advanced-ab12' {
''' + "".join(f"""    menuentry 'Linux' $menuentry_id_option 'gnulinux-{v}-advanced-ab12' {{
        linux /vmlinuz-{v} root=UUID=abc ro
        initrd /initrd.img-{v}
    }}
""" for v in (NEW, OLD)) + "}\n"


class Trial(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "grub").mkdir()
        self.cfg = root / "grub/grub.cfg"
        self.cfg.write_text(MENU)
        self.enterContext(patch.object(admin, "BOOT", root))
        self.enterContext(patch.object(admin, "kernels", return_value={
            "knownGood": OLD, "running": OLD, "bootPairs": [NEW, OLD]}))
        self.enterContext(patch.object(admin, "read", side_effect=lambda cmd, *args:
            {"/usr/bin/findmnt": "/dev/sda2", "/usr/bin/lsblk": "part",
             "/usr/bin/dpkg-query": "installed"}[cmd]))
        self.efi = self.enterContext(patch.object(admin, "secure_boot", return_value=False))
        self.verify = self.enterContext(patch.object(admin.bootcheck, "verify_pair"))
        self.commands = self.enterContext(patch.object(admin, "execute"))
        self.env = self.enterContext(patch.object(admin, "boot_environment", return_value={}))
        self.old = admin.menu_target(MENU, OLD)
        self.new = admin.menu_target(MENU, NEW)

    def test_one_shot(self):
        self.env.side_effect = [{}, {"saved_entry": self.old, "next_entry": self.new}]
        self.assertFalse(admin.select_boot(NEW)["rebooted"])
        self.assertEqual(self.commands.call_args.args[2:],
                         ("set", "saved_entry=" + self.old, "next_entry=" + self.new))
        self.assertEqual(self.verify.call_count, 2)

    def test_read_only_preflight(self):
        with patch.object(admin.bootcheck, "layout", return_value=False), \
             patch.object(admin.bootcheck, "check_initrd"), \
             patch.object(admin.larkkernel, "readiness", return_value=["driver"]), \
             patch.object(admin, "save_environment") as save:
            admin.read.side_effect = lambda cmd, *a: {
                "/usr/bin/findmnt": "/dev/sda2", "/usr/bin/lsblk": "part",
                "/usr/bin/dpkg-query": "installed", admin.SYSTEMCTL: "enabled"}[cmd]
            report = admin.select_boot(NEW, adopt=True, preview=True)
            self.assertEqual(report["dkms"], ["driver"])
            self.assertEqual(report["fallback"], OLD)
            save.assert_not_called()

    def test_previous_after_adoption(self):
        (self.cfg.parent / "grubenv").write_bytes(b"test")
        admin.kernels.return_value.update(knownGood=NEW, running=NEW)
        self.env.return_value = {"lark_previous": OLD, "lark_result": "accepted", "saved_entry": self.new}
        admin.read.side_effect = ["installed", "/dev/sda2", "part", "", "next_entry=" + self.old]
        self.assertEqual(admin.boot_good(previous=True)["nextKernel"], OLD)
        self.commands.assert_any_call("/usr/sbin/grub-reboot", self.old)
        self.env.return_value["lark_result"] = "pending"
        with self.assertRaises(ValueError):
            admin.boot_good(previous=True)

    def test_deploy_order(self):
        calls = []
        with patch.object(admin, "update_lock", contextlib.nullcontext), \
             patch.object(admin, "select_boot", side_effect=lambda *a, **kw: calls.append((a, kw))), \
             patch.object(admin.larkkernel, "installed_release", return_value=NEW) as release, \
             patch.object(os, "uname", create=True, return_value=SimpleNamespace(release=OLD)):
            self.commands.side_effect = lambda *a: calls.append(a)
            admin.deploy_kernel()
            self.assertEqual(calls, [((), {}), ("/usr/bin/lark", "install", "driftlark-kernel", "--confirm"),
                                     ((NEW,), {"adopt": True})])
            calls.clear()
            release.side_effect = ValueError("bad package")
            with self.assertRaises(ValueError):
                admin.deploy_kernel()
            self.assertEqual(len(calls), 2)

    def test_pin(self):
        self.env.side_effect = [{}, {"saved_entry": self.old}]
        self.assertEqual(admin.select_boot()["defaultKernel"], OLD)
        self.assertEqual(self.commands.call_args.args[2:], ("set", "saved_entry=" + self.old))

    def test_pending(self):
        self.env.return_value = {"next_entry": "other"}
        with self.assertRaisesRegex(ValueError, "pending"):
            admin.select_boot(NEW)
        self.assertEqual(self.commands.call_count, 1)

    def test_secure_boot(self):
        for flag in (True, None):
            self.efi.return_value = flag
            with self.assertRaisesRegex(ValueError, "Secure Boot"):
                admin.select_boot(NEW)
        self.env.assert_not_called()

    def test_wrong_grub(self):
        for text in (MENU.replace("${saved_entry}", "0"), MENU.replace(" ro", " init=/bad"),
                     MENU.replace(" ro", " root=other"), MENU.replace(NEW, OLD),
                     MENU.replace("set next_entry=", "savedefault"), MENU + "savedefault\n"):
            self.cfg.write_text(text)
            with self.assertRaises(ValueError):
                admin.select_boot(NEW)
        self.env.assert_not_called()

    def test_readback(self):
        with self.assertRaisesRegex(ValueError, "could not be verified"):
            admin.select_boot(NEW)

    def test_confirmation(self):
        for tool, action in (("larkboot", "try"), ("larkramfs", "rebuild")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                admin.main(tool, [action, NEW])
        self.commands.assert_not_called()


    @unittest.skipUnless(sys.platform == "linux" and shutil.which("grub-script-check")
                         and shutil.which("grub-editenv"), "requires GRUB on Linux")
    def test_real_grub_environment(self):
        path = self.cfg.parent / "grubenv"
        subprocess.run(["grub-script-check", str(self.cfg)], check=True)
        subprocess.run(["grub-editenv", str(path), "create"], check=True)
        subprocess.run(["grub-editenv", str(path), "set", "saved_entry=" + self.old,
                        "next_entry=" + self.new], check=True)
        entries = subprocess.check_output(["grub-editenv", str(path), "list"], text=True)
        self.assertEqual(set(entries.splitlines()), {"saved_entry=" + self.old, "next_entry=" + self.new})



class Adoption(unittest.TestCase):
    def setUp(self):
        Trial.setUp(self)
        self.enterContext(patch.object(admin.larkkernel, "readiness", return_value=[]))
        self.active = dict(lark_candidate=NEW, lark_previous=OLD, lark_origin="before",
                           saved_entry=self.old, next_entry="")
        self.saved = self.enterContext(patch.object(admin, "save_environment"))
        self.enterContext(patch.object(admin, "boot_id", return_value="after"))
        self.enterContext(patch.object(admin.policy, "write"))
        self.uname = self.enterContext(patch.object(os, "uname", create=True, return_value=SimpleNamespace(release=NEW)))
        self.enterContext(patch.object(admin.bootcheck, "installed"))
        self.enterContext(patch.object(admin, "read", side_effect=lambda cmd,*a:
            "running" if cmd == admin.SYSTEMCTL else "installed"))
        self.env.return_value = self.active

    def test_settle_accepted(self):
        original = Path.read_text
        with patch.object(Path, "read_text", lambda p: NEW if p.name == "larkramfs" else original(p)):
            self.assertEqual(admin.finish_trial()["trial"], "accepted")
        self.assertEqual(self.saved.call_args.args[0]["saved_entry"], self.new)
        self.commands.assert_any_call("/usr/lib/driftlark/kernel-guard", "--mark-good")

    def test_unhealthy(self):
        with patch.object(admin.bootcheck, "installed", side_effect=ValueError("bad boot")):
            self.assertEqual(admin.finish_trial()["trial"], "rejected")
        self.assertEqual(self.saved.call_args.args[0]["saved_entry"], self.old)

    def test_reverted(self):
        self.uname.return_value.release = OLD
        self.assertEqual(admin.finish_trial()["trial"], "fallback")
        self.assertEqual(self.saved.call_args.args[0]["saved_entry"], self.old)

    def test_wait(self):
        self.active.update(lark_origin="after", next_entry=self.new)
        self.assertEqual(admin.finish_trial()["trial"], "pending")
        self.saved.assert_not_called()

    def test_cancel(self):
        self.active["next_entry"] = self.new
        self.assertEqual(admin.finish_trial(True)["trial"], "cancelled")
        self.assertEqual(self.saved.call_args.args[0]["next_entry"], "")

    def test_cancel_missing_menu_item(self):
        self.cfg.write_text(MENU.replace(NEW, "missing"))
        self.active["next_entry"] = self.new
        self.assertEqual(admin.finish_trial(True)["trial"], "cancelled")
        self.assertEqual(self.saved.call_args.args[0]["saved_entry"], self.old)

    def test_external(self):
        self.active["next_entry"] = "other"
        with self.assertRaises(ValueError):
            admin.finish_trial()
        self.saved.assert_not_called()

    def test_marker(self):
        listing = "init\nusr/lib/modules/" + NEW + "/kernel/fs/test.ko\n"
        with patch.object(subprocess, "check_output", return_value=listing) as output:
            with self.assertRaisesRegex(ValueError, "early boot"):
                admin.bootcheck.check_initrd(self.cfg, NEW, False, require_hook=True)
            output.return_value += "scripts/init-bottom/larkramfs\n"
            admin.bootcheck.check_initrd(self.cfg, NEW, False, require_hook=True)

class Images(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.target = self.root / ("initrd.img-" + NEW)
        self.target.write_bytes(b"old")
        self.verify = self.enterContext(patch.object(ram.bootcheck, "check_initrd"))
        self.generate = self.enterContext(patch.object(subprocess, "run",
            side_effect=lambda args, **kw: Path(args[2]).write_bytes(b"new")))
        self.enterContext(patch.object(ram, "sync"))

    def test_auto_restore(self):
        self.verify.side_effect = [ValueError("missing init"), None, None]
        with patch.object(ram, "publish") as publish:
            self.assertEqual(ram.repair(self.root, NEW, True)["result"], "restored")
            publish.assert_called_once_with(self.root, NEW, False, True, restore=True)

    def test_no_rebuild(self):
        self.assertEqual(ram.repair(self.root, NEW, False)["result"], "unchanged")
        self.generate.assert_not_called()

    def test_restore(self):
        self.assertTrue(ram.publish(self.root, NEW, False, True)["backup"])
        self.assertEqual(self.target.read_bytes(), b"new")
        self.assertFalse(ram.publish(self.root, NEW, False, True, restore=True)["backup"])
        self.verify.assert_called_with(self.root / (".larkramfs-" + NEW + ".previous"), NEW, False, True)
        self.assertEqual(self.target.read_bytes(), b"old")

    def test_rejected(self):
        self.verify.side_effect = ValueError("no init")
        with self.assertRaises(ValueError):
            ram.publish(self.root, NEW, False, False)
        self.assertEqual(list(self.root.iterdir()), [self.target])
        self.assertEqual(self.target.read_bytes(), b"old")

    def test_failed_generation(self):
        self.generate.side_effect = subprocess.CalledProcessError(1, "mkinitramfs")
        with self.assertRaises(subprocess.CalledProcessError):
            ram.publish(self.root, NEW, False, False)
        self.assertEqual(self.target.read_bytes(), b"old")

    def test_live(self):
        self.assertFalse(ram.publish(self.root, NEW, True, False)["backup"])
        self.assertEqual(self.verify.call_args.args[1:], (NEW, True, False))

    def test_release(self):
        with self.assertRaises(ValueError):
            ram.publish(self.root, "1/../../tmp", False, False)
        self.generate.assert_not_called()
