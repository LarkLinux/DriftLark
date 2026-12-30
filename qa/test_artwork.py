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
        self.assertEqual(len(entries), 4)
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

    def test_glass_access_layers(self):
        share = DESKTOP / "usr/share"
        login = share / "sddm/themes/driftlark"
        lock = share / "plasma/wallpapers/org.driftlark.lock"
        config = (DESKTOP / "etc/sddm.conf.d/70-driftlark.conf").read_text()
        self.assertIn("Current=" + login.name, config)
        self.assertIn("sddm-theme-breeze", (ROOT / "packaging/desktop.depends").read_text().splitlines())
        self.assertIn("Native.Main", (login / "Main.qml").read_text())
        policy = (DESKTOP / "etc/xdg/kscreenlockerrc").read_text()
        for setting in ("LockOnResume=true", "RequirePassword=true", "LockGrace=0",
                        "WallpaperPlugin=" + lock.name, "[Greeter][LnF][General]\nalwaysShowClock=false"):
            self.assertIn(setting, policy)
        self.assertEqual(json.loads((lock / "metadata.json").read_text())["KPlugin"]["Id"], lock.name)
        for path in (login / "Main.qml", lock / "contents/ui/main.qml"):
            source = path.read_text()
            directory = re.search(r'import "([^"]+)" as Glass', source)[1]
            self.assertEqual((path.parent / directory).resolve(), (share / "driftlark/access").resolve())
            component = "LockFace"
            self.assertIn("Glass." + component, source)
            self.assertTrue((path.parent / directory / (component + ".qml")).is_file())

    def test_session_surfaces(self):
        share = DESKTOP / "usr/share"
        lock = (share / "driftlark/access/LockFace.qml").read_text()
        self.assertIn("field.background = entry", lock)
        self.assertNotIn("field.text", lock)
        menu = (share / "plasma/look-and-feel/org.driftlark.desktop/contents/logout/Logout.qml").read_text()
        for kind, signal in (("sleep", "suspendRequested(2)"), ("hibernate", "suspendRequested(4)"),
                             ("off", "haltRequested()"), ("restart", "rebootRequested()"),
                             ("offUpdate", "haltUpdateRequested()"), ("restartUpdate", "rebootUpdateRequested()"),
                             ("logout", "logoutRequested()")):
            self.assertIn(f'case "{kind}": {signal}', menu)
        self.assertIn('sequence: "Escape"', menu)
        self.assertIn('!action.available', menu)
        self.assertNotIn("Timer {", menu)

    def test_glass_application_defaults(self):
        share = DESKTOP / "usr/share"
        config = DESKTOP / "etc/xdg"
        kwin = (config / "kwinrc").read_text()
        name = re.search(r"^theme=(.+)$", kwin, re.M)[1]
        decor = share / "kwin/decorations" / name
        self.assertEqual(json.loads((decor / "metadata.json").read_text())["KPlugin"]["Id"], name)
        self.assertIn("ButtonsOnLeft=XIA", kwin)
        self.assertIn("decoration.installTitleItem", (decor / "contents/ui/main.qml").read_text())
        scheme = re.search(r"^ColorScheme=(.+)$", (config / "kdeglobals").read_text(), re.M)[1]
        colors = (share / "color-schemes" / (scheme + ".colors")).read_text()
        self.assertIn(colors[colors.index("[Colors:Window]"):], (config / "kdeglobals").read_text())
        for version in ("gtk-3.0", "gtk-4.0"):
            settings = (config / version / "settings.ini").read_text()
            self.assertIn("gtk-theme-name=" + scheme, settings)
            self.assertIn("gtk-decoration-layout=close,minimize,maximize:", settings)
            self.assertIn("Breeze-Dark/" + version, (share / "themes" / scheme / version / "gtk.css").read_text())
