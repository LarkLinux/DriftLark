import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "system"), str(ROOT / "release")]
import bootcheck
import updates
import repository as repo
import channel_policy as gate
import maintenance
del sys.path[:2]

URL = "https://updates.example.org/linux"
FP = "A1" * 20
POLICY = maintenance.DEFAULTS


def result(code=0, text=""):
    return subprocess.CompletedProcess([], code, text, "")


class Client(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.args = SimpleNamespace(url=URL, channel="testing", security=True, fingerprint=FP,
                                    action="enable", allow_metered=False, command="apply")
        self.enterContext(patch.object(subprocess, "Popen", side_effect=AssertionError("no external process")))
        for mod, var, name in [(repo, "SOURCE", "test.sources"), (repo, "PINS", "test.pref"),
                               (repo, "KEY", "keyring"), (updates, "TIMESTAMP", "last-refresh"),
                               (updates, "HISTORY", "history.json")]:
            self.enterContext(patch.object(mod, var, self.root / name))
        self.enterContext(patch.object(repo, "TEMPLATE", ROOT / "release/apt/driftlark.pref.example"))

    def test_channels_and_pins(self):
        source, preferences = repo.render(URL, "testing", FP, True)
        self.assertEqual(source.count("Signed-By:"), 2)
        self.assertEqual(source.count(FP), 3)
        self.assertNotIn("Trusted:", source)
        self.assertIn("/channels/security", source)
        self.assertIn("Pin: origin updates.example.org\nPin-Priority: -1", preferences)

    def test_reject_input(self):
        for url in ("http://repo.org", "https://deb.debian.org", "https://x.io/../a", URL + "\nTrusted: yes",
                    URL + "?user=me", "https://a:b@host.test"):
            with self.assertRaises(ValueError):
                repo.render(url, "testing", FP, False)
        with self.assertRaises(ValueError):
            repo.render(URL, "testing", "123", False)
        with self.assertRaises(ValueError):
            repo.render(URL, "sid", FP, False)

    def test_probe(self):
        repo.KEY.write_bytes(b"test")
        original = tempfile.TemporaryDirectory
        def fake(*args):
            path = Path(next(a.split("=", 1)[1] for a in args if a.startswith("Dir::State::lists=")))
            (path / "host_dists_stable_InRelease").write_text(
                "Origin: Driftlark\nSuite: stable\nCodename: stable\nValid-Until: date\n")
            return result()
        with patch.object(repo.tempfile, "TemporaryDirectory", side_effect=lambda **kw: original(dir=self.root)):
            repo.probe("source", ["stable"], fake)
            with self.assertRaises(ValueError):
                repo.probe("source", ["testing"], fake)
            with self.assertRaises(ValueError):
                repo.probe("source", ["stable"], lambda *a: result(100))

    def test_change_and_disable(self):
        external = self.root / "debian.sources"
        external.write_text("keep")
        with patch.object(repo, "probe"):
            repo.change(self.args, None, lambda: True)
            self.assertEqual(repo.current()["channel"], "testing")
            self.args.channel = "stable"
            with patch.object(repo, "probe", side_effect=ValueError), self.assertRaises(ValueError):
                repo.change(self.args, None, lambda: True)
            self.assertEqual(repo.current()["channel"], "testing")
            self.args.action = "disable"
            repo.change(self.args, None, lambda: False)
            self.assertIsNone(repo.current())
            self.assertEqual(external.read_text(), "keep")

    def test_partial_write(self):
        replace = repo.replace
        def fail(path, data):
            if path == repo.SOURCE:
                raise OSError
            replace(path, data)
        with patch.object(repo, "probe"), patch.object(repo, "replace", fail), self.assertRaises(OSError):
            repo.change(self.args, None, lambda: True)
        self.assertIsNone(repo.current())

    def test_unmanaged(self):
        repo.SOURCE.write_text("local")
        with self.assertRaises(ValueError):
            repo.change(self.args, None, lambda: True)
        self.assertEqual(repo.SOURCE.read_text(), "local")

    def test_plan(self):
        text = "Inst driftlark-utils [1] (2 repo [all])\nInst foo:amd64 (3 debian [amd64])\n"
        out = io.StringIO()
        with patch.object(updates, "run", return_value=result(0, text)), contextlib.redirect_stdout(out):
            self.assertEqual(updates.simulation(True), 0)
        packages = json.loads(out.getvalue())["packages"]
        self.assertEqual(packages[0]["candidate"], "2")
        self.assertIsNone(packages[1]["installed"])

    def ready(self):
        self.enterContext(patch.object(bootcheck, "verify_pair"))
        for name in ("unmetered", "apt_healthy", "known_good_kernel", "meta_installed", "on_adequate_power"):
            self.enterContext(patch.object(updates, name, return_value=True))
        self.enterContext(patch.object(updates.shutil, "disk_usage", return_value=SimpleNamespace(free=2**32)))

    def test_failed_refresh_or_simulation(self):
        self.ready()
        for responses in ([result(100)], [result(), result(100)]):
            with patch.object(updates, "run", side_effect=responses) as run:
                self.assertEqual(updates.recorded(self.args, POLICY), 100)
                self.assertEqual(run.call_count, len(responses))
                self.assertEqual(updates.history()[-1]["result"], "failed")

    def test_download(self):
        self.ready()
        self.args.command = "download"
        with patch.object(updates, "run", return_value=result()) as run:
            self.assertEqual(updates.recorded(self.args, POLICY), 0)
            self.assertIn("--download-only", run.call_args.args)
            self.assertIn("--no-remove", run.call_args.args)
            self.assertNotIn("-y", run.call_args.args)

    def test_protect_fallback(self):
        self.ready()
        with patch.object(updates, "known_good_kernel", return_value=None), self.assertRaises(ValueError):
            updates.recorded(self.args, POLICY)
        self.assertEqual(updates.history()[-1]["reason"], "validate_running_kernel_first")

    def test_broken_fallback_blocks_apt(self):
        self.ready()
        with patch.object(bootcheck, "verify_pair", side_effect=ValueError("missing init")), \
             patch.object(updates, "run") as apt, self.assertRaises(ValueError):
            updates.recorded(self.args, POLICY)
        apt.assert_not_called()
        self.assertEqual(updates.history()[-1]["result"], "failed")

    def test_auto_skip(self):
        self.args.command = "refresh-auto"
        with patch.object(updates, "unmetered", return_value=False):
            updates.recorded(self.args, POLICY)
        self.assertEqual(updates.history()[-1]["result"], "skipped")
        self.assertFalse(updates.TIMESTAMP.exists())


class Publication(unittest.TestCase):
    def test_freshness(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Release"
            path.write_text("Date: Thu, 01 Jan 2026 00:00:00 +0000\nValid-Until: Thu, 15 Jan 2026 00:00:00 +0000\n")
            gate.check_dates(path, datetime(2026, 1, 2, tzinfo=timezone.utc))
            for day in (15, 16):
                with self.assertRaises(ValueError):
                    gate.check_dates(path, datetime(2026, 1, day, tzinfo=timezone.utc))

    def test_dependency(self):
        current = {"driftlark-base": dict(version="1", depends="dpkg, driftlark-utils (= 1)")}
        with self.assertRaisesRegex(ValueError, "missing dependency"):
            gate.policy(current, {})
        current["driftlark-utils"] = dict(version="2")
        with self.assertRaisesRegex(ValueError, "wrong version"):
            gate.policy(current, {})
        current["driftlark-utils"]["version"] = "1"
        gate.policy(current, {})

    def test_rollback(self):
        old = {"driftlark-core": dict(version="2", sha256="a")}
        new = {"driftlark-core": dict(version="1", sha256="b")}
        with patch.object(gate, "compare", return_value=True), self.assertRaisesRegex(ValueError, "downgrade"):
            gate.policy(new, old)
        gate.policy(new, old, True)
        new["driftlark-core"]["version"] = "2"
        with self.assertRaisesRegex(ValueError, "version bump"):
            gate.policy(new, old, True)
        with self.assertRaisesRegex(ValueError, "drops"):
            gate.policy({}, old)


if __name__ == "__main__":
    unittest.main()
