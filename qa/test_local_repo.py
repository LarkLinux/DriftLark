import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "build"), str(ROOT / "release")]
import local_repo as lab
import vbox_seed as seed
del sys.path[:2]


class LocalRepoTests(unittest.TestCase):
    def test_serve_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = Path(tmp) / "public"
            payload.write_bytes(b"test")
            handler = lab.handler({"pool/pkg.deb": payload})
            self.assertEqual(handler.protocol_version, "HTTP/1.1")
            req = object.__new__(handler)
            req.wfile = io.BytesIO()
            req.command = "GET"
            req.send_error = req.send_response = lambda value: setattr(req, "code", value)
            req.end_headers = lambda: None
            req.send_header = lambda *args: None
            for path in ("/", "/pool/pkg.deb", "/channels/testing/%2e%2e/localhost.key",
                         "/channels/testing/signing/", "/channels/testing/pool/"):
                req.path = path
                req.do_GET()
                self.assertEqual(req.code, 404)
            req.path = "/channels/testing/pool/pkg.deb"
            req.do_GET()
            self.assertEqual(req.wfile.getvalue(), b"test")
            self.assertEqual(req.code, 200)

    def test_apt_isolation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lab, "run", side_effect=RuntimeError) as run:
            root = Path(tmp)
            with self.assertRaises(RuntimeError):
                lab.apt_check(root, {})
            source = (root / "testing.sources").read_text()
            self.assertIn("https://127.0.0.1:8443/channels/testing", source)
            self.assertIn("Signed-By:", source)
            self.assertNotIn("Trusted:", source)
            self.assertIn("Acquire::https::Verify-Peer=true", run.call_args.args)
            self.assertIn("Acquire::https::Verify-Host=true", run.call_args.args)
            self.assertIn(f"Dir::Etc::sourceparts={root / 'empty'}/", run.call_args.args)
            self.assertIn(f"Dir::Etc::preferencesparts={root / 'empty'}/", run.call_args.args)
            self.assertEqual(list((root / "empty").iterdir()), [])
            self.assertEqual(run.call_args.kwargs["env"]["APT_CONFIG"], str(root / "apt.conf"))

    def test_tampered_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            name = "driftlark-core_1_all.deb"
            (root / name).write_bytes(b"tampered")
            (root / "SHA256SUMS").write_text("0" * 64 + "  " + name + "\n")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                seed.stage(root, root / "out")

    def test_no_incomplete_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "SHA256SUMS").write_text("")
            with self.assertRaisesRegex(ValueError, "incomplete"):
                seed.stage(root, root / "out")

    def test_truncated_deb(self):
        with self.assertRaises(ValueError):
            seed.control(b"!<arch>\nshort")


if __name__ == "__main__":
    unittest.main()
