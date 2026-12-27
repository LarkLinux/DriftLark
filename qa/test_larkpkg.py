from pathlib import Path
import hashlib
import io
import contextlib
from types import SimpleNamespace
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "system"), str(ROOT / "release")]
import larkpkg as pkg
import updates
import repository
import local_repo
import maintenance
del sys.path[:2]


def result(text):
    return subprocess.CompletedProcess([], 0, text, "")


class Packages(unittest.TestCase):
    def setUp(self):
        self.api = Mock(APT=updates.APT, parse_plan=updates.parse_plan)
        self.api.run.return_value = result("Inst editor [2] (3 stable [amd64])\n")
        self.enterContext(patch.object(subprocess, "Popen", side_effect=AssertionError("external")))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_exact_names(self):
        for invalid in ("--help", "x*", "pkg-", "pkg+", "foo=1", "/tmp/test.deb", "a\nb", "bad name"):
            with self.assertRaises(ValueError):
                pkg.validate(invalid)
        self.assertEqual(pkg.validate("libc6:amd64"), "libc6:amd64")

    def test_protection(self):
        for name in ("linux-image-6.12.123-1-driftlark", "grub-efi-amd64", "systemd:amd64",
                     "driftlark-base", "initramfs-tools", "dpkg"):
            with self.assertRaises(ValueError):
                pkg.plan(self.api, "remove", name, "1")
        self.api.run.assert_not_called()

    def test_simulate(self):
        with patch.object(pkg, "installed", return_value="2"):
            self.assertEqual(pkg.cli(["install", "editor"], self.api), 0)
        self.assertEqual(self.api.run.call_count, 1)
        self.assertIn("-s", self.api.run.call_args.args)
        self.api.record.assert_not_called()

    def test_install(self):
        args = SimpleNamespace(package="editor", action="install", confirm=True, allow_metered=True)
        self.api.record.side_effect = lambda _,fn,changes: fn()
        self.api.run.side_effect = [self.api.run.return_value, result("")]
        with patch.object(pkg, "installed", side_effect=["2","2","3"]), patch.object(
                pkg.shutil, "disk_usage", return_value=SimpleNamespace(free=2**34)):
            self.assertEqual(pkg.apply(self.api, args, maintenance.DEFAULTS), 0)
        self.api.run.assert_called_with(updates.APT, "--no-remove", "install", "editor=3")

    def test_cascade(self):
        self.api.run.return_value = result("Remv editor [2]\nRemv systemd [1]")
        with self.assertRaisesRegex(ValueError, "other packages"):
            pkg.plan(self.api, "remove", "editor", "2")

    def test_rollback(self):
        event = {"result":"ok","changes":[{"package":"editor","installed":"1","candidate":"2"}]}
        self.api.history.return_value = [event]
        self.api.run.return_value = result("Inst editor [2] (1 stable [amd64])")
        self.assertEqual(pkg.plan(self.api, "rollback", "editor", "2")[0]["candidate"], "1")
        with self.assertRaises(ValueError):
            pkg.plan(self.api, "rollback", "editor", "3")
        self.api.run.return_value = result("Inst editor [2] (1 stable [amd64])\nInst other (1 stable [all])")
        with self.assertRaises(ValueError):
            pkg.plan(self.api, "rollback", "editor", "2")

    def test_parse_error(self):
        with self.assertRaises(ValueError):
            updates.parse_plan("Inst malformed")
        with patch.object(updates, "run", return_value=result("Remv apt [2]")), self.assertRaises(ValueError):
            updates.simulation()

    def test_switch(self):
        data = dict(url="https://repo.example.org", channel="stable", fingerprint="A"*40, security=True)
        args = SimpleNamespace(action="switch", channel="testing")
        with patch.object(repository, "current", return_value=data), patch.object(repository, "change") as change:
            repository.existing_action(args, None, None)
            change.assert_called_once()
            self.assertEqual((args.url,args.fingerprint,args.security), (data["url"],data["fingerprint"],True))

    def test_combined_exports(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(local_repo,"HOME",Path(tmp)), \
             patch.object(local_repo,"LAB",Path(tmp)), patch.object(local_repo,"publish") as publish:
            for stage, names in [("packages",["driftlark-utils_1_all.deb"]),
                                 ("kernel",["linux-image-k.deb","linux-headers-k.deb","driftlark-kernel_1.deb"])]:
                folder = Path(tmp)/"out"/("latest-"+stage)
                folder.mkdir(parents=True)
                lines = []
                for name in names:
                    (folder/name).write_bytes(b"package")
                    lines.append(hashlib.sha256(b"package").hexdigest()+"  "+name)
                (folder/"SHA256SUMS").write_text("\n".join(lines))
            local_repo.publish_combined(folder)
            publish.assert_called_once()
            (folder/names[0]).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "checksum"):
                local_repo.publish_combined(folder)
            publish.assert_called_once()
