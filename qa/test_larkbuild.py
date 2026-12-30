import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('larkbuild', ROOT / 'build/larkbuild.py')
lb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lb)


class Planning(unittest.TestCase):
    def check_change(self, changed, expected):
        original = lb.digest
        before = lb.plan()

        def modified(path):
            return 'changed' if path == ROOT / changed else original(path)

        with patch.object(lb, 'digest', modified):
            after = lb.plan()
        self.assertEqual({k for k in before if before[k] != after[k]}, set(expected.split()))

    def test_package_licenses(self):
        self.check_change('BRAND.md', 'branding rootfs iso')
        self.check_change('packaging/copyright', ' '.join(lb.ALL) + ' rootfs iso')

    def test_grub(self):
        self.check_change('build/grub.cfg', 'grub iso')

    def test_kernel_invalidates_live(self):
        self.check_change('kernel/config.fragment', 'kernel rootfs iso')

    def test_larkinstall(self):
        for source in ('larkinstall/plan.py','larkinstall/worker.py','larkinstall/apply','profile'):
            self.check_change('installer/'+source, 'installer rootfs iso')
        self.check_change('installer/disks.py', 'installer live rootfs iso')

    def test_genie(self):
        self.check_change('desktop/genie/genie.cpp', 'desktop rootfs iso')
        self.check_change('desktop/defaults/usr/share/kwin/outline/driftlark/outline.qml', 'desktop rootfs iso')

    def test_desktop_selection(self):
        self.check_change('build/desktop-optional.list', 'rootfs iso')
        optional=set((ROOT/'build/desktop-optional.list').read_text().splitlines())
        required=set((ROOT/'packaging/desktop.depends').read_text().splitlines())
        self.assertFalse(required & optional)
        self.assertTrue({'plasma-welcome','plasma-discover','kup-backup'} <= optional)
        self.assertTrue({'libkscreenlocker6','plasma-workspace','sddm','gvfs','libkscreen-bin'} <= required)
        self.assertTrue({'dolphin','systemsettings','kde-config-screenlocker'} <= optional)

    def test_installer_settings(self):
        self.check_change('installer/settings.conf', 'installer rootfs iso')

    def test_installer_source(self):
        self.check_change('installer/patch-calamares.py', 'calamares rootfs iso')

    def test_utility(self):
        self.check_change('packaging/fastfetch/driftlark.txt', 'fastfetch rootfs iso')

    def test_boot_checker(self):
        self.check_change('system/bootcheck.py', 'security initramfs rootfs iso')

    def test_task_slice(self):
        self.check_change("system/root/usr/lib/systemd/user/driftlark.slice", "security rootfs iso")

    def test_workstation(self):
        for module in ("larkkernel", "larkresources", "larkdev", "larkagent", "larkcheckpoints"):
            self.check_change("system/" + module + ".py", "security rootfs iso")

    def test_pkg(self):
        self.check_change('system/larkpkg.py', 'security rootfs iso')

    def test_early_boot(self):
        self.check_change('system/larkramfs-init-bottom', 'security initramfs rootfs iso')

    def test_larkramfs(self):
        self.check_change('system/larkramfs.py', 'security initramfs rootfs iso')

    def test_initramfs(self):
        self.check_change('build/initramfs.hook.chroot', 'initramfs rootfs iso')

    def test_default_hook_owner(self):
        self.check_change(lb.SYSTEM['defaults'], 'defaults rootfs iso')

    def test_art(self):
        self.check_change('artwork/bird.png', 'branding grub rootfs iso')

    def test_no_tool_calls(self):
        with patch.object(lb.subprocess, 'Popen', side_effect=AssertionError):
            self.assertEqual(lb.plan(), lb.plan())

    def test_version(self):
        with patch.dict(os.environ, DRIFTLARK_VERSION='1'):
            first = lb.plan()
        with patch.dict(os.environ, DRIFTLARK_VERSION='2'):
            second = lb.plan()
        self.assertEqual({k for k in first if first[k] != second[k]}, set(lb.ALL) | {'rootfs', 'iso'})

    def test_real_grub_template(self):
        template = (ROOT / 'build/grub.cfg').read_text()
        installed = template.replace('@KERNEL_BACKUP@', '/live/vmlinuz-6.11').replace(
            '@INITRD_BACKUP@', '/live/initrd.img-6.11').replace('@KERNEL_LIVE@', '/live/vmlinuz-6.12').replace(
            '@INITRD_LIVE@', '/live/initrd.img-6.12').replace('@APPEND_LIVE@', 'boot=live components')
        self.assertEqual(lb.render('# test\n' + template, template, installed), '# test\n' + installed)
        with self.assertRaises(ValueError):
            lb.render(template, template, installed.replace('vmlinuz-6.12', 'vmlinuz-6.13', 1))


class Storage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.entry = self.base / 'cache'
        self.output = self.base / 'out'
        self.calls = 0

    def writer(self, dest):
        self.calls += 1
        (dest / 'test_1_all.deb').write_bytes(b'artifact')

    def use(self, stamp='A'):
        return lb.materialize(self.entry, stamp, self.output, self.writer)

    def test_repeat_and_repair(self):
        out = self.use()
        out.write_bytes(b'broken')
        self.assertEqual(self.use().read_bytes(), b'artifact')
        self.assertEqual(self.calls, 1)
        (self.entry / out.name).write_bytes(b'broken')
        self.use()
        self.assertEqual(self.calls, 2)
        self.use('B')
        self.assertEqual(self.calls, 3)

    def test_failed_build_preserves_cache(self):
        self.use()

        def fail(dest):
            self.writer(dest)
            raise RuntimeError('interrupted')

        with self.assertRaises(RuntimeError):
            lb.materialize(self.entry, 'B', self.output, fail)
        self.assertIsNotNone(lb.valid(self.entry, 'A'))
        self.assertIsNone(lb.valid(self.entry, 'B'))

    def test_missing_and_bad_state(self):
        self.use()
        (self.entry / 'state.json').write_bytes(b'{')
        self.use()
        (self.entry / 'test_1_all.deb').unlink()
        self.use()
        self.assertEqual(self.calls, 3)

    def test_rootfs_reuse_and_rejection(self):
        first = self.base / 'build.first'
        second = self.base / 'build.second'
        with patch.object(lb, 'image_keys', return_value=('key', 'media')), \
                patch.object(lb, 'tree_digest', return_value='verified') as check:
            lb.rootfs(first, False)
            lb.rootfs(first, True)
            lb.rootfs(second, False)
            self.assertEqual((second / 'reuse-path').read_text().strip(), str(first / 'chroot'))
            check.return_value = 'modified'
            third = self.base / 'build.third'
            lb.rootfs(third, False)
            self.assertFalse((third / 'reuse-path').exists())

    def test_package_dispatch(self):
        from contextlib import nullcontext
        calls = []

        def recipe(shell, script, dest, profile, name):
            calls.append(name)
            (dest / f'driftlark-{name}_1_all.deb').write_bytes(name.encode())

        original = lb.digest

        def changed(path):
            return 'changed' if path == ROOT / 'system/diagnostics.py' else original(path)

        with patch.object(lb, 'lock', return_value=nullcontext()), \
                patch.object(lb, 'cache', return_value=self.base), \
                patch.object(lb, 'run', recipe), patch.object(lb, 'tool_versions', return_value={}), \
                patch.object(lb.subprocess, 'Popen', side_effect=AssertionError):
            lb.packages(self.output, 'system')
            self.assertEqual(set(calls), set(lb.SYSTEM))
            calls.clear()
            lb.packages(self.output, 'system')
            self.assertEqual(calls, [])
            with patch.object(lb, 'digest', changed):
                lb.packages(self.output, 'all')
                self.assertEqual(set(calls), {'utils'} | (set(lb.ALL) - set(lb.SYSTEM)))
                calls.clear()
                lb.packages(self.output, 'all')
                self.assertEqual(calls, [])

    def test_change_during_build(self):
        work = self.base / 'build.test'
        with patch.object(lb, 'image_keys', side_effect=[('a', 'one'), ('b', 'two')]):
            lb.rootfs(work, False)
            with self.assertRaises(RuntimeError):
                lb.rootfs(work, True)
            self.assertFalse((self.base / '.larkbuild-last-rootfs.json').exists())

    def test_source_tree(self):
        f = self.base / 'file'
        f.write_bytes(b'a')
        a = lb.sources('.', self.base)
        f.touch()
        self.assertEqual(lb.sources('.', self.base), a)
        f.write_bytes(b'b')
        self.assertNotEqual(lb.sources('.', self.base), a)
        f.unlink()
        self.assertNotEqual(lb.sources('.', self.base), a)


if __name__ == '__main__':
    unittest.main()
