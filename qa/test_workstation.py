import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "system"))
import larkcheckpoints as cp
import larkresources as hw
import larkdev as dev
import larkagent as agent
import updates
import larkpkg
sys.path.pop(0)


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)


class Resources(Folder):
    def test_memory_pressure(self):
        self.assertFalse(hw.budget(1, 300, False, 0)["ready"])
        self.assertEqual(hw.budget(8, 9000, False, 0)["jobs"], 7)
        self.assertEqual(hw.budget(8, 9000, True, 0)["jobs"], 4)
        self.assertEqual(hw.budget(8, 9000, False, 6)["jobs"], 1)
        self.assertEqual(hw.budget(2, 1000, False, 0)["jobs"], 1)
        with self.assertRaises(ValueError):
            dev.limits(hw.budget(1, 300, False, 0))

    def test_nested_limits(self):
        with patch.object(hw, "PROC", self.root), patch.object(hw, "SYS", self.root):
            (self.root / "self").mkdir()
            path = self.root / "self/cgroup"
            path.write_text("0::/users/tasks")
            parent = self.root / "fs/cgroup/users"
            child = parent / "tasks"
            child.mkdir(parents=True)
            (parent / "memory.high").write_text(str(2048 << 20))
            (parent / "memory.current").write_text(str(1024 << 20))
            (child / "memory.max").write_text("max")
            (child / "cpu.max").write_text("200000 100000")
            self.assertEqual(hw.effective_limits(8, 4096), (2, 1024))
            (parent / "memory.current").write_text(str(2500 << 20))
            self.assertEqual(hw.effective_limits(8, 4096), (2, 0))
            path.write_text("0::/../users/tasks")
            self.assertEqual(hw.effective_limits(8, 4096), (8, 4096))

    def test_perf_snapshot(self):
        proc = self.root / "proc"
        proc.mkdir()
        (proc / "meminfo").write_text("MemTotal: 2097152 kB\nMemAvailable: 1048576 kB\n")
        device = self.root / "block/zram0"
        device.mkdir(parents=True)
        (device / "disksize").write_text(str(1024 << 20))
        (device / "mm_stat").write_text("268435456 12345678 67108864 0 0 0")
        info = "UserspaceTimestampMonotonic=2000\nFinishTimestampMonotonic=7502000\n"
        with patch.object(hw, "PROC", proc), patch.object(hw, "SYS", self.root), \
             patch.object(os, "sched_getaffinity", return_value={0, 1}, create=True), \
             patch.object(hw.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, info)) as call:
            report = hw.performance()
            self.assertEqual(report["userspaceBootMs"], 7500)
            self.assertEqual(report["zramAllocatedMiB"], 64)
            self.assertEqual(report["zramDataMiB"], 256)
            self.assertEqual(report["zramMiB"], 1024)
            self.assertIsNone(report["pressure10"]["memory"])
            call.side_effect = OSError
            self.assertIsNone(hw.performance()["userspaceBootMs"])

    def test_fresh_auto_refresh_no_side_effects(self):
        with patch.object(updates, "lock", contextlib.nullcontext), \
             patch.object(os, "geteuid", return_value=0, create=True), \
             patch.object(updates, "auto_defer", return_value="fresh"), \
             patch.object(updates, "recorded", return_value=0) as record, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(updates.main(["refresh-auto"]), 0)
            record.assert_not_called()
            self.assertEqual(updates.main(["refresh"]), 0)
            record.assert_called_once()

    def test_background_budget(self):
        with patch.object(updates, "TIMESTAMP", self.root / "stamp"), \
             patch.object(updates, "on_adequate_power", return_value=False) as power, \
             patch.object(hw, "memory_load", return_value=(2048, 0)) as load:
            policy = {"min_battery_percent": 30}
            self.assertEqual(updates.auto_defer(policy), "battery")
            load.assert_not_called()
            power.return_value = True
            self.assertIsNone(updates.auto_defer(policy))
            for sample in ((511, 0), (2048, 5)):
                load.return_value = sample
                self.assertEqual(updates.auto_defer(policy), "memory")
            updates.TIMESTAMP.touch()
            with patch.object(updates.time, "time", return_value=updates.TIMESTAMP.stat().st_mtime + 60):
                self.assertEqual(updates.auto_defer(policy), "fresh")
            with patch.object(updates.time, "time", return_value=updates.TIMESTAMP.stat().st_mtime + 72000):
                self.assertEqual(updates.auto_defer(policy), "memory")

    def test_zram(self):
        file = self.root / "systemd/90-larkmemory.conf"
        with patch.object(hw, "ZRAM", file):
            self.assertFalse(hw.configure_memory("compact")["rebooted"])
            self.assertIn("2048", file.read_text())
            hw.configure_memory("default")
            self.assertFalse(file.exists())
            file.write_text("local")
            with self.assertRaises(ValueError):
                hw.configure_memory("adaptive")
            self.assertEqual(file.read_text(), "local")

    def test_nvidia_no_match(self):
        device = self.root / "bus/pci/devices/gpu"
        device.mkdir(parents=True)
        (device / "class").write_text("0x030000")
        (device / "vendor").write_text("0x10de")
        (device / "modalias").write_text("pci:v000010DE")
        with patch.object(hw, "SYS", self.root), patch.object(Path, "is_dir", return_value=True), \
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "")):
            report = hw.drivers("6.12-test")["devices"][0]
        self.assertEqual(report["brand"], "NVIDIA")
        self.assertTrue(report["needsReview"])
        self.assertIsNone(report["boundNow"])

    def test_power(self):
        paths = []
        for name in ("policy0", "policy1"):
            p = self.root / "devices/system/cpu/cpufreq" / name
            p.mkdir(parents=True)
            (p / "energy_performance_available_preferences").write_text("performance power")
            paths.append(p / "energy_performance_preference")
            paths[-1].write_text("performance")
        with patch.object(hw, "SYS", self.root):
            with self.assertRaises(ValueError):
                hw.power("balanced")
            original = Path.write_text
            def fail(path, text):
                if path == paths[1]:
                    raise OSError("permission")
                return original(path, text)
            with patch.object(Path, "write_text", fail), self.assertRaises(OSError):
                hw.power("eco")
            self.assertEqual(paths[0].read_text().strip(), "performance")
            self.assertEqual(hw.power("eco")["policies"]["policy0"]["preference"], "power")

    def test_modprobe(self):
        device = self.root / "bus/pci/devices/0000:01:00.0".replace(":", "-")
        device.mkdir(parents=True)
        (device / "class").write_text("0x028000")
        (device / "modalias").write_text("pci:v00008086")
        fake = Mock(side_effect=[subprocess.CompletedProcess([], 0, "iwlwifi\n"),
                                 subprocess.CompletedProcess([], 0, "installed")])
        old = hw.value
        with patch.object(hw, "SYS", self.root), patch.object(Path, "is_dir", return_value=True), \
                patch.object(hw, "value", lambda p: "" if p.name=="cpuinfo" else old(p)), \
                patch.object(subprocess, "run", fake):
            data = hw.drivers("6.12-test")
        self.assertIn("--resolve-alias", fake.call_args_list[0].args[0])
        self.assertEqual(data["installed"], {"firmware-iwlwifi": True})

    def test_cli(self):
        with patch.object(hw, "memory", return_value={}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(larkpkg.cli(["memory"], None), 0)


class Checkpoints(Folder):
    def setUp(self):
        super().setUp()
        self.file = self.root / "maintenance.json"
        self.file.write_text('{"min_battery_percent":40}')
        self.enterContext(patch.object(cp, "STORE", self.root / "checkpoints"))
        self.enterContext(patch.object(cp, "FILES", {"maintenance": self.file}))
        self.packages = self.enterContext(patch.object(cp, "inventory", return_value={"demo":"1"}))

    def test_restore(self):
        name = cp.create("manual")
        self.file.write_text("{}")
        self.packages.return_value = {"demo":"2"}
        changes = cp.diff(cp.load(name))
        self.assertEqual(changes["packages"][0]["before"], "1")
        self.assertEqual(changes["settings"], ["maintenance"])
        undo = cp.restore(name, "maintenance")["undo"]
        self.assertIn("40", self.file.read_text())
        cp.restore(undo, "maintenance")
        self.assertEqual(self.file.read_text(), "{}")

    def test_retention(self):
        for _ in range(7):
            cp.create("test")
        self.assertEqual(len(cp.entries()), cp.KEEP)

    def test_checksum(self):
        name = cp.create("manual")
        cp.entries()[0].write_text("modified")
        with self.assertRaises(ValueError):
            cp.restore(name, "maintenance")
        with self.assertRaises(ValueError):
            cp.load("../outside")

    def test_no_changes_on_failed_checkpoint(self):
        op = Mock()
        with patch.object(updates, "HISTORY", self.root / "history"), \
                patch.object(cp, "create", side_effect=OSError), self.assertRaises(OSError):
            updates.record("pkg-install", op, [{"package":"demo"}])
        op.assert_not_called()

    def test_record(self):
        with patch.object(updates, "HISTORY", self.root / "history"):
            self.assertEqual(updates.record("pkg-install", lambda: 0, [{"package":"demo"}]), 0)
            self.assertEqual(cp.load(updates.history()[-1]["checkpoint"])["reason"], "pkg-install")


class Agent(Folder):
    def test_project_tasks(self):
        dev.init_tasks(self.root, "python3")
        self.assertEqual(dev.test_command(self.root), ["python3", "-m", "unittest", "discover"])
        with self.assertRaises(FileExistsError):
            dev.init_tasks(self.root, "go")
        file = self.root / ".lark.toml"
        with contextlib.chdir(self.root), patch.object(dev, "execute", return_value=0) as run:
            file.write_text('[tasks]\nlint=["tool", "a; b"]')
            self.assertEqual(dev.cli("dev", ["task", "lint"]), 0)
            run.assert_called_once_with(["tool", "a; b"])
            for data in ('[tasks]\ntest="cmd"', '[tasks]\nbad=[]', '[tasks]\ntest=[1]'):
                file.write_text(data)
                with self.assertRaises(ValueError):
                    dev.tasks(self.root)

    def test_local_model_selection(self):
        response = {"models": [{"name": "coder:7b"}, {"name": "test:cloud"},
                               {"name": "alias", "remote_host": "remote"}]}
        with patch.object(agent, "request", return_value=response):
            self.assertEqual(agent.models(), ["coder:7b"])

    def test_local_edit(self):
        import json
        file = self.root / "app.py"
        file.write_bytes(b"one\ntwo\n")
        (self.root / "other").write_text("private")
        reply = {"done": True, "message": {"content": json.dumps({"before": "two", "after": "three"})}}
        with patch.object(agent, "request", side_effect=[{"models":[{"name":"demo"}]}, reply]) as send:
            agent.edit(self.root, "app.py", "demo", "edit line 2")
            self.assertEqual(file.read_bytes(), b"one\nthree\n")
            endpoint, payload = send.call_args.args
            self.assertEqual(endpoint, "/api/chat")
            self.assertEqual(payload["keep_alive"], 0)
            self.assertNotIn("private", json.dumps(payload))

    def test_question_is_read_only(self):
        file = self.root / "demo"
        file.write_bytes(b"example")
        answer = {"done": True, "message": {"content": "no changes"}}
        with patch.object(agent, "models", return_value=["demo"]), \
             patch.object(agent, "request", return_value=answer) as send:
            self.assertEqual(agent.ask(self.root, "demo", "demo", "explain")["answer"], "no changes")
            self.assertNotIn("format", send.call_args.args[1])
        self.assertEqual(file.read_bytes(), b"example")

    def test_invalid_edit(self):
        file = self.root / "demo"
        file.write_bytes(b"dup dup")
        with patch.object(agent, "models", return_value=["demo"]), patch.object(agent, "request") as send:
            for content in ('{"before":"dup","after":"new"}', '{"before":"absent","after":"x"}',
                            '{"before":"dup dup","after":"value","command":"run"}', "broken"):
                send.return_value = {"done": True, "message": {"content": content}}
                with self.assertRaises(ValueError):
                    agent.edit(self.root, "demo", "demo", "task")
                self.assertEqual(file.read_bytes(), b"dup dup")
            send.reset_mock()
            with self.assertRaises(ValueError):
                agent.edit(self.root, "../demo", "demo", "task")
            send.assert_not_called()
            self.assertTrue(dev.excluded(Path("sub/.env.local")))

    def test_loopback_only(self):
        with patch.object(agent.http.client, "HTTPConnection") as connect:
            conn = connect.return_value
            conn.getresponse.return_value.status = 302
            with self.assertRaises(ValueError):
                agent.models()
            connect.assert_called_once_with("127.0.0.1", 11434, timeout=4)
            conn.close.assert_called_once()


    def test_reject_name(self):
        for name in ("", ".", "../p", "/root", "a b", "a"*49):
            with self.assertRaises(ValueError):
                dev.location(name)

    def test_compare(self):
        left, right = self.root/"left", self.root/"right"
        for path in (left, right):
            (path/"base").mkdir(parents=True)
            (path/"work").mkdir()
            (path/"session.json").write_text('{"source":"project","commit":"abc"}')
            (path/"base"/"gone").write_text("deleted in both")
            (path/"work"/"common").write_text("same")
            (path/"work"/"mixed").write_text(path.name)
        (right/"work"/"unique").write_text("extra")
        result = dev.compare(left, right)
        self.assertEqual(result["rightOnly"], ["unique"])
        self.assertEqual(result["sameChange"], ["common", "gone"])
        self.assertEqual(result["reviewTogether"], ["mixed"])
        (right/"session.json").write_text('{"source":"project","commit":"new"}')
        with self.assertRaises(ValueError):
            dev.compare(left, right)

    def test_sandbox(self):
        cmd = dev.sandbox(self.root, ["python3","agent.py"], 2)
        for flag in ("--clearenv", "--unshare-all", "--disable-userns", "--new-session"):
            self.assertIn(flag, cmd)
        self.assertNotIn("--share-net", cmd)
        self.assertEqual(cmd.count("--bind"), 1)
        self.assertNotIn("SSH_AUTH_SOCK", cmd)
        self.assertIn("--slice=driftlark.slice", dev.limits(hw.budget(3, 4096, False, 0)))
        self.assertIn("CPUQuota=200%", dev.limits(hw.budget(3, 4096, False, 0)))

    def test_unsafe_archive(self):
        f = tarfile.TarInfo("../outside")
        with self.assertRaises(ValueError):
            dev.export_tree([f], self.root)
        f = tarfile.TarInfo("big")
        f.size = dev.LIMIT+1
        with self.assertRaises(ValueError):
            dev.export_tree([f], self.root)

    @unittest.skipUnless(shutil.which("git"), "requires git")
    def test_real_git(self):
        git = shutil.which("git")
        repo = self.root / "project"
        repo.mkdir()
        def run(*args):
            subprocess.run([git, "-c", "user.name=Test", "-c", "user.email=test@localhost",
                            "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
                           cwd=repo, check=True, capture_output=True)
        run("init", "-q")
        source = repo / "demo.py"
        source.write_bytes(b"one\n")
        (repo / ".env").write_text("skip")
        run("add", "-f", ".env", "demo.py")
        run("commit", "-qm", "fixture")
        with patch.object(dev, "STORE", self.root / "sessions"), patch.object(dev, "GIT", git), \
                contextlib.chdir(repo), contextlib.redirect_stdout(io.StringIO()):
            info = dev.start("attempt")
            work = Path(info["path"])
            self.assertFalse((work / ".env").exists())
            self.assertFalse((work / ".git").exists())
            self.assertEqual((work / "demo.py").read_bytes(), b"one\n")
            (work / "demo.py").write_bytes(b"two\n")
            (work / "new.py").write_bytes(b"new\n")
            source.write_bytes(b"local edit\n")
            with self.assertRaises(ValueError):
                dev.review(work.parent, "apply", True)
            source.write_bytes(b"one\n")
            dev.review(work.parent, "apply")
            self.assertEqual(source.read_bytes(), b"one\n")
            def check(command, directory):
                self.assertNotEqual(directory, work)
                (directory / "generated").write_bytes(b"temporary")
                return 0
            with patch.object(dev, "test_command", return_value=["tool"]), \
                 patch.object(dev, "execute", return_value=1):
                self.assertEqual(dev.test_session(work.parent), 1)
                with self.assertRaises(ValueError):
                    dev.review(work.parent, "apply", True, True)
            with patch.object(dev, "test_command", return_value=["tool"]) as task, \
                 patch.object(dev, "execute", side_effect=check):
                self.assertEqual(dev.test_session(work.parent), 0)
                task.assert_called_once_with(work.parent / "base", None)
            self.assertFalse((work / "generated").exists())
            self.assertTrue(dev.test_report(work.parent)["current"])
            (work / "demo.py").write_bytes(b"untested\n")
            with self.assertRaises(ValueError):
                dev.review(work.parent, "apply", True, True)
            self.assertEqual(source.read_bytes(), b"one\n")
            (work / "demo.py").write_bytes(b"two\n")
            dev.review(work.parent, "apply", True, True)
            self.assertEqual(source.read_bytes(), b"two\n")
            self.assertEqual((repo / "new.py").read_bytes(), b"new\n")
