import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop/defaults"


class ArtworkTests(unittest.TestCase):
    def test_boot_theme(self):
        live = (ROOT / "build/grub.cfg").read_text()
        installed = (ROOT / "system/root/etc/default/grub.d/40-driftlark.cfg").read_text()
        path = re.search(r"^GRUB_THEME=(.+)$", installed, re.M).group(1)
        self.assertIn("set theme=" + path, live)
        art = ROOT / "artwork"
        theme = (art / Path(path).name).read_text()
        for name in re.findall(r'(?:desktop-image:|file =) "([^"]+)"', theme):
            header = (art / name).read_bytes()[:29]
            self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(header[24], 8)
            self.assertIn(header[25], (2, 6))
            self.assertEqual(header[28], 0)
        for name in re.findall(r"loadfont .*/driftlark/(.+\.pf2)", live):
            self.assertTrue((art / name).read_bytes().startswith(b"FILE"))

    def test_live_name_and_splash(self):
        entries = [line.split() for line in (ROOT / "build/grub.cfg").read_text().splitlines()
                   if line.strip().startswith("linux ")]
        self.assertEqual(len(entries), 3)
        for args in entries:
            self.assertIn("user-fullname=Driftlark", args)
            self.assertEqual("splash" in args, "driftlark.mode=diagnostics" not in args)
        hook = "0999-driftlark-name"
        self.assertIn("/usr/lib/live/config/" + hook, (ROOT / "packaging/build-debs.sh").read_text())
        self.assertIn("Driftlark Live", (ROOT / "build" / hook).read_text())

    def test_initial_session(self):
        profile = DESKTOP / "usr/share/plasma/look-and-feel/org.driftlark.desktop"
        identifier = json.loads((profile / "metadata.json").read_text())["KPlugin"]["Id"]
        self.assertEqual(identifier, profile.name)
        for name in ("kdeglobals", "ksplashrc"):
            self.assertIn(identifier, (DESKTOP / "etc/xdg" / name).read_text())
        wallpaper = re.search(r"^background=(.+)$", (
            DESKTOP / "usr/share/sddm/themes/breeze/theme.conf.user").read_text(), re.M).group(1)
        for path in [DESKTOP / "etc/xdg/kscreenlockerrc", profile / "contents/splash/Splash.qml",
                     profile / "contents/layouts/org.kde.plasma.desktop-layout.js",
                     ROOT / "packaging/build-debs.sh"]:
            self.assertIn(wallpaper, path.read_text(), path)
        session = DESKTOP / "usr/share/driftlark/wayland-sessions/plasma.desktop"
        self.assertIn("TryExec=/usr/bin/startplasma-wayland", session.read_text())
