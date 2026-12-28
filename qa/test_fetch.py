import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "system"))
import larkfetch as fetch
sys.path.pop(0)


def sample():
    return dict(os="Driftlark Linux 0.1.0", kernel="6.12.123-1-driftlark", core_version="0.1.0~nightly8",
                processor="AMD Ryzen 5 2600", cpus=6, architecture="x86_64", graphics=["Virtual graphics"],
                memory_total_bytes=8 * 2**30, memory_available_bytes=6 * 2**30,
                disk_used_bytes=11 * 2**30, disk_total_bytes=120 * 2**30, packages=1234,
                shell="bash", session="wayland", uptime_seconds=5430, channel="testing")


class FetchTests(unittest.TestCase):
    def test_terminal_sizes(self):
        for width in [8, 20, 40, 75, 76, 80, 100, 160]:
            text = fetch.render(sample(), width, True, True)
            plain = re.sub(r"\x1b\[[0-9;]+m", "", text)
            self.assertTrue(all(len(line) <= width for line in plain.splitlines()))
            self.assertEqual(fetch.BIRD[2] in plain, width >= 76)
            self.assertNotIn("|", plain)

    def test_clean_output(self):
        data = sample()
        data["processor"] = "\x1b[0mCPU\nspoof"
        self.assertNotIn("\x1b", fetch.render(data, 80, False, True))
        self.assertNotIn("\nspoof", fetch.render(data, 80, False, False))

    def test_pipe_and_json(self):
        for args in ([], ["--json"], ["--plain"]):
            output = io.StringIO()
            with patch.object(fetch, "inventory", return_value=sample()), \
                    patch.object(fetch.platform, "system", return_value="Linux"), \
                    patch.object(sys, "argv", ["larkfetch", *args]), contextlib.redirect_stdout(output):
                fetch.main()
            self.assertNotIn("\x1b", output.getvalue())
            self.assertNotIn(fetch.BIRD[2], output.getvalue())
            if args == ["--json"]:
                self.assertEqual(json.loads(output.getvalue()), sample())

    def test_package_states(self):
        database = ("Package: driftlark-core\nStatus: hold ok installed\nVersion: 1.2\n\n"
                    "Package: absent\nStatus: deinstall ok config-files\n\n"
                    "Package: linux-base\nStatus: install ok installed\n")
        with patch.object(Path, "open", return_value=io.BytesIO(database.encode())):
            self.assertEqual(fetch.packages(), (2, "1.2"))

    def test_streaming_status(self):
        data = (b"Package: other\nStatus: deinstall ok config-files\n\n"
                b"Version: 3\nPackage: driftlark-core\nDescription: demo\n"
                b" Status: not a real field\nStatus: install ok installed")
        with patch.object(Path, "open", return_value=io.BytesIO(data)):
            self.assertEqual(fetch.packages(), (1, "3"))
        with patch.object(Path, "open", side_effect=PermissionError):
            self.assertEqual(fetch.packages(), (None, None))

    def test_missing_data(self):
        with patch.object(fetch, "packages", return_value=(None, None)), \
             patch.object(fetch, "read", return_value=""), patch.object(fetch, "graphics", return_value=[]), \
                patch.object(fetch, "channel", return_value="disabled"), patch.dict(os.environ, SHELL=""):
            data = fetch.inventory()
            self.assertIsNone(data["memory_total_bytes"])
            self.assertIsNone(data["packages"])
            self.assertNotIn("None", fetch.render(data, 80, False, True))

    def test_channels(self):
        header = '# Managed by LarkRepo {"channel":"testing","security":true}'
        with patch.object(Path, "exists", return_value=True), patch.object(fetch, "read", return_value=header):
            self.assertEqual(fetch.channel(), "testing + security")
        with patch.object(Path, "exists", return_value=False):
            self.assertEqual(fetch.channel(), "disabled")

    def test_duration(self):
        self.assertEqual(fetch.duration(90000), "1d 1h 0m")
        self.assertIsNone(fetch.usage(100, 0))
        self.assertIsNone(fetch.number("missing"))


if __name__ == "__main__":
    unittest.main()
