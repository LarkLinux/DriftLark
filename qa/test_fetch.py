import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class FastfetchTests(unittest.TestCase):
    def test_native_branding(self):
        logo=(ROOT/"packaging/fastfetch/driftlark.txt").read_text()
        self.assertIn("$2",logo)
        self.assertTrue(all(row.startswith("$1") for row in logo.splitlines()))
        self.assertIn("driftlark-fastfetch",(ROOT/"packaging/desktop.depends").read_text().splitlines())
        self.assertNotIn("/usr/bin/larkfetch",(ROOT/"packaging/build-debs.sh").read_text())
