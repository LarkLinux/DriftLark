import gzip
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "verify_snapshot", Path(__file__).resolve().parents[1] / "release/verify_snapshot.py")
archive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Snapshot(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.release = self.root / "authenticated"
        self.pkg = self.root / "pool/driftlark-base_0.1~nightly8_all.deb"
        self.pkg.parent.mkdir()
        self.pkg.write_bytes(b"original")
        self.index = self.root / "dists/testing" / archive.INDEX
        self.index.parent.mkdir(parents=True)
        self.generate()

    def generate(self, filename=None, compressed=None):
        contents = self.pkg.read_bytes()
        data = ("Package: driftlark-base\nArchitecture: all\nVersion: 0.1~nightly8\n"
                f"Filename: {filename or self.pkg.relative_to(self.root).as_posix()}\n"
                f"Size: {len(contents)}\nSHA256: {sha(contents)}\n"
                "Description: example\n continuation\n\n").encode()
        self.index.write_bytes(data)
        self.index.with_suffix(".gz").write_bytes(gzip.compress(compressed or data))
        release = ("Origin: Driftlark\nLabel: Driftlark\nSuite: testing\nCodename: testing\n"
                   "Architectures: amd64\nComponents: main\nSHA256:\n")
        for path in [self.index, self.index.with_suffix(".gz")]:
            blob = path.read_bytes()
            release += f" {sha(blob)} {len(blob)} main/binary-amd64/{path.name}\n"
        self.release.write_text(release, encoding="utf-8")
        self.manifest()

    def manifest(self):
        items = [self.index, self.index.with_suffix(".gz"), self.pkg]
        (self.root / "SHA256SUMS").write_text("".join(
            f"{sha(p.read_bytes())}  {p.relative_to(self.root).as_posix()}\n" for p in items),
            encoding="utf-8")

    def check(self):
        return archive.verify(self.root, "testing", self.release)

    def test_valid(self):
        self.assertEqual(self.check(), 1)

    def test_replaced_package_and_manifest(self):
        self.pkg.write_bytes(b"tampered")
        self.manifest()
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            self.check()

    def test_extra_package(self):
        (self.pkg.parent / "extra.deb").touch()
        with self.assertRaisesRegex(ValueError, "unindexed"):
            self.check()

    def test_cross_channel(self):
        with self.assertRaisesRegex(ValueError, "suite"):
            archive.verify(self.root, "stable", self.release)

    def test_traversal(self):
        self.generate(filename="pool/../outside.deb")
        with self.assertRaisesRegex(ValueError, "package path"):
            self.check()

    def test_gzip_disagrees(self):
        self.generate(compressed=b"other")
        with self.assertRaisesRegex(ValueError, "differs"):
            self.check()

    def test_changed_index(self):
        self.index.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "size mismatch"):
            self.check()

    def test_extra_checksum(self):
        with (self.root / "SHA256SUMS").open("a") as f:
            f.write("0" * 64 + "  ../outside\n")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            self.check()


if __name__ == "__main__":
    unittest.main()
