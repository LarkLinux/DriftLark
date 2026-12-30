import hashlib
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "build"))
import vbox_kit as kit
import vbox_transfer as host
import larkbuild
sys.path.pop(0)


class BuilderTests(unittest.TestCase):
    def test_bundle_scope(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(kit, "PARTS", ("build",)):
            base = Path(tmp)
            (base / "build").mkdir()
            (base / "build/start.sh").write_bytes(b"set -eu\r\n")
            (base / "other").write_text("ignore")
            kit.bundle(base, base / "out")
            result = base / "out" / kit.ARCHIVE
            expected = (base / "out/SHA256SUMS").read_text().split()[0]
            self.assertEqual(hashlib.sha256(result.read_bytes()).hexdigest(), expected)
            with tarfile.open(result) as archive:
                self.assertEqual(archive.getnames(), ["DriftLark/build/start.sh", "DriftLark/INPUT.sha256"])
                self.assertEqual(archive.extractfile(archive.getmembers()[0]).read(), b"set -eu\n")
            (base / "build/secret").write_text("-----BEGIN OPENSSH PRIVATE KEY-----")
            with self.assertRaises(ValueError):
                kit.bundle(base, base / "out")
            self.assertEqual(hashlib.sha256(result.read_bytes()).hexdigest(), expected)

    def test_manifest(self):
        names = ["a.deb", "b.deb", "c.deb"]
        def listing(files):
            return "".join("a" * 64 + "  " + name + "\n" for name in files)
        self.assertEqual(list(host.manifest(listing(names), "kernel")), names)
        for files in (names[:1], ["a.deb", "A.deb", "c.deb"], ["../a.deb", "b.deb", "c.deb"]):
            with self.assertRaises(ValueError):
                host.manifest(listing(files), "kernel")

    def test_package_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            records = {"driftlark-" + name: "1" for name in larkbuild.ALL}
            if (ROOT / "installer/profile").read_text().strip() == "fallback":
                records["calamares"] = "3.3.14-1+driftlark2"
            for name in records:
                (root / (name + ".deb")).touch()
            def query(args, **kwargs):
                name = Path(args[-1]).stem
                arch = "amd64" if name in ("calamares", "driftlark-projects", "driftlark-fastfetch", "driftlark-desktop") else "all"
                return "\t".join([name, records[name], arch])
            with patch.object(kit.subprocess, "check_output", query):
                kit.check_debs(root)
                records["driftlark-core"] = "0"
                with self.assertRaises(ValueError):
                    kit.check_debs(root)
                (root / "driftlark-core.deb").unlink()
                with self.assertRaises(ValueError):
                    kit.check_debs(root)

    def test_service_policy(self):
        units = ROOT / "system/root/usr/lib/systemd/system"
        for service in ("firewall", "refresh"):
            data = (units / f"driftlark-{service}.service").read_text().splitlines()
            self.assertIn("NoNewPrivileges=yes", data)
            self.assertIn("ProtectHome=yes", data)
            if service == "firewall":
                self.assertIn("CapabilityBoundingSet=CAP_NET_ADMIN", data)
                self.assertIn("ExecStartPre=/usr/sbin/nft --check -f /etc/driftlark/firewall.nft", data)
            else:
                self.assertIn("ExecStart=/usr/lib/driftlark/updates refresh-auto", data)

    def test_background_units(self):
        units = ROOT / "system/root/usr/lib/systemd/system"
        for kind in ("timer", "service"):
            text = (units / ("driftlark-refresh." + kind)).read_text()
            self.assertIn("ConditionKernelCommandLine=!boot=live", text)
        timer = (units / "driftlark-refresh.timer").read_text()
        self.assertIn("OnUnitActiveSec=6h", timer)
        self.assertNotIn("OnCalendar", timer)
        service = (units / "driftlark-boot.service").read_text()
        self.assertIn("ExecCondition=/usr/bin/grep -aq ^lark_candidate=. /boot/grub/grubenv", service)

    def test_firewall_cache_owner(self):
        original = larkbuild.digest
        before = larkbuild.fingerprints(larkbuild.SYSTEM)
        with patch.object(larkbuild, "digest", lambda p: "diff" if p.name == "firewall.nft" else original(p)):
            after = larkbuild.fingerprints(larkbuild.SYSTEM)
        self.assertEqual([n for n in before if before[n] != after[n]], ["security"])


if __name__ == "__main__":
    unittest.main()
