import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bootcheck", ROOT / "system/bootcheck.py")
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)

VERSION = "6.12.123-1-driftlark"
MODULE = f"usr/lib/modules/{VERSION}/kernel/"
LIST = "init\n" + MODULE + "drivers/block/virtio_blk.ko.xz\n"
LIVE = (LIST + "./scripts/live\n" + MODULE + "drivers/block/loop.ko.zst\n"
        + MODULE + "fs/overlayfs/overlay.ko\n" + MODULE + "fs/squashfs/squashfs.ko.gz\n")
MENU = f"""menuentry 'DriftLark' {{
    linux /vmlinuz-{VERSION} root=UUID=example ro quiet
    initrd /intel-ucode.img /initrd.img-{VERSION}
}}
"""
FSTAB = "UUID=1 / ext4 defaults 0 1\nUUID=2 /boot ext4 defaults 0 2\nUUID=3 /boot/efi vfat defaults 0 2\n"


class BootTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(boot.subprocess, "Popen", side_effect=AssertionError("external command")))
        template = (ROOT / "build/grub.cfg").read_text()
        template = template.replace("@KERNEL_BACKUP@", "/live/vmlinuz-6.12.122+deb13-amd64").replace(
            "@INITRD_BACKUP@", "/live/initrd.img-6.12.122+deb13-amd64")
        self.menu = template.replace("@KERNEL_LIVE@", "/live/vmlinuz-" + VERSION).replace(
            "@INITRD_LIVE@", "/live/initrd.img-" + VERSION).replace("@APPEND_LIVE@", "boot=live components")

    def test_real_live_template(self):
        self.assertEqual(boot.live_menu(self.menu), VERSION)

    def test_fallback(self):
        for menu in (self.menu.replace("6.12.122+deb13-amd64", VERSION),
                     self.menu.replace("set default=0", "set default=3"),
                     self.menu.replace("6.12.122+deb13-amd64", "6.12.99-amd64", 1)):
            with self.assertRaises(ValueError):
                boot.live_menu(menu)

    def test_cross_entry_mixup(self):
        line = "    initrd /live/initrd.img-" + VERSION
        broken = self.menu.replace(line, "", 1).replace(line, line + "\n" + line, 1)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            boot.live_menu(broken)

    def test_unsafe_arguments(self):
        for before, after in (("boot=live", "boot=live init=/wrong"),
                              ("boot=live", "boot=local"),
                              ("driftlark.mode=install", "driftlark.mode=diagnostics"),
                              ("/live/initrd.img-", "/boot/initrd.img-")):
            with self.subTest(after=after), self.assertRaises(ValueError):
                boot.live_menu(self.menu.replace(before, after, 1))

    def test_live_modules(self):
        boot.check_listing(LIVE, VERSION, True)
        with self.assertRaisesRegex(ValueError, "overlay"):
            boot.check_listing(LIVE.replace(MODULE + "fs/overlayfs", "lib/modules/6.1/kernel/fs/overlayfs"),
                               VERSION, True)

    def test_missing_init(self):
        with self.assertRaisesRegex(ValueError, "missing init"):
            boot.check_listing(LIVE.removeprefix("init\n"), VERSION, True)

    def test_profiles(self):
        for content, live in ((LIVE, False), (LIST, True)):
            with self.assertRaisesRegex(ValueError, "profile"):
                boot.check_listing(content, VERSION, live)

    def test_empty_initrd(self):
        image = self.root / "initrd"
        image.touch()
        with self.assertRaisesRegex(ValueError, "empty initrd"):
            boot.check_initrd(image, VERSION, False)

    def test_cryptroot(self):
        with self.assertRaisesRegex(ValueError, "encrypted"):
            boot.check_listing(LIST, VERSION, False, True)
        boot.check_listing(LIST + "scripts/local-top/cryptroot\ncryptroot/crypttab\n", VERSION, False, True)

    def test_installed_grub(self):
        boot.installed_menu(MENU, {VERSION})
        for bad in (MENU.replace("root=", "boot=live root="), MENU.replace("initrd.img-", "initrd.img-0"),
                    MENU.replace("quiet", "single")):
            with self.assertRaises(ValueError):
                boot.installed_menu(bad, {VERSION})
        with self.assertRaisesRegex(ValueError, "missing normal"):
            boot.installed_menu(MENU, {VERSION, "6.1-backup"})

    def test_two_kernels(self):
        older = "6.12.1-amd64"
        boot.installed_menu(MENU + MENU.replace(VERSION, older), {VERSION, older})

    def test_mapper(self):
        etc = self.root / "etc"
        etc.mkdir()
        (etc / "fstab").write_text(FSTAB.replace("UUID=1", "/dev/mapper/rootfs"))
        with self.assertRaisesRegex(ValueError, "crypttab"):
            boot.layout(self.root)
        (etc / "crypttab").write_text("rootfs UUID=4 none luks\n")
        self.assertTrue(boot.layout(self.root))

    def test_fstab(self):
        etc = self.root / "etc"
        etc.mkdir()
        for value in (FSTAB.replace("UUID=2", "UUID=1"), FSTAB.replace("/boot/efi", "/mnt"), FSTAB + FSTAB):
            (etc / "fstab").write_text(value)
            with self.assertRaises(ValueError):
                boot.layout(self.root)

    def test_installed_files(self):
        for folder in ("boot/grub", "boot/efi/EFI/BOOT", "etc", "lib/modules/" + VERSION):
            (self.root / folder).mkdir(parents=True)
        (self.root / "etc/fstab").write_text(FSTAB)
        (self.root / "boot/grub/grub.cfg").write_text(MENU)
        image = self.root / "boot" / ("vmlinuz-" + VERSION)
        content = bytearray(0x240)
        content[0x202:0x206] = b"HdrS"
        content[0x20e:0x210] = (0x40).to_bytes(2, "little")
        image.write_bytes(content + VERSION.encode() + b" test\0")
        with patch.object(boot.subprocess, "run"), patch.object(boot.subprocess, "check_output", return_value=LIST):
            with self.assertRaisesRegex(ValueError, "UEFI"):
                boot.installed(self.root)
            (self.root / "boot/efi/EFI/BOOT/BOOTX64.EFI").write_bytes(b"fixture")
            (self.root / "boot" / ("initrd.img-" + VERSION)).write_bytes(b"fixture")
            (self.root / "boot/efi/EFI/BOOT/grubx64.efi").write_bytes(b"fixture")
            stub = self.root / "boot/efi/EFI/debian/grub.cfg"
            with self.assertRaisesRegex(ValueError, "prefix"):
                boot.installed(self.root)
            stub.parent.mkdir()
            stub.write_text("search.fs_uuid 22 root hd0,gpt2\nset prefix=($root)/grub\nconfigfile $prefix/grub.cfg\n")
            with self.assertRaisesRegex(ValueError, "/boot"):
                boot.installed(self.root)
            stub.write_text(stub.read_text().replace("22 root", "2 root"))
            self.assertEqual(boot.installed(self.root), [VERSION])
            image.write_bytes(content + b"6.1.0\0")
            with self.assertRaisesRegex(ValueError, "does not match"):
                boot.installed(self.root)
            image.write_bytes(b"broken")
            with self.assertRaisesRegex(ValueError, "header"):
                boot.installed(self.root)

    def test_installer_sequence(self):
        settings = (ROOT / "installer/settings.conf").read_text()
        sequence = settings.split("  - exec:\n")[1].split("  - show:")[0].splitlines()
        names = [line.strip().removeprefix("- ") for line in sequence]
        steps = ["driftlarkguard", "partition", "driftlarklayout", "mount", "unpackfs",
                 "fstab", "users", "bootloader", "shellprocess", "umount", "driftlarktrace@configured"]
        self.assertEqual([n for n in names if n in steps], steps)
        self.assertIn("dontChroot: false", (ROOT / "installer/modules/shellprocess.conf").read_text())


if __name__ == "__main__":
    unittest.main()
