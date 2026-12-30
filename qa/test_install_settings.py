"""Run without root, hardware, or an installer target."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer/larkinstall"))
import preferences
import target
sys.path.pop(0)


class Settings(unittest.TestCase):
    def setUp(self):
        self.config = {"locale":"uk_UA.UTF-8", "territory":"UA", "timeZone":"Europe/Kyiv",
                       "keyboard":["ua","us"], "account":{"fullName":"Олена Коваль",
                       "username":"testuser", "hostname":"test-pc", "sudo":True, "autologin":False}}
        self.secret = "Fixture-only-123"
        for key, value in [("reserved_names", {"root","daemon"}), ("zones", {"UA":["Europe/Kyiv"]}),
                           ("keyboards", {"ua":"Українська","us":"English"})]:
            mock = patch.object(preferences, key, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_account(self):
        target.validate(self.config, self.secret, self.secret)
        for field, bad in (("fullName","X:Y"), ("username","root"), ("username","user\n"),
                           ("username","-option"), ("hostname","localhost"), ("hostname","-bad"),
                           ("hostname","abc-"), ("hostname","bad host"), ("autologin","yes"),
                           ("sudo",False)):
            with self.subTest(field=field, value=bad), self.assertRaises(ValueError):
                cfg = dict(self.config, account={**self.config["account"], field:bad})
                target.validate(cfg,self.secret,self.secret)
        target.validate(self.config, "x", "x")
        target.validate(dict(self.config, account={**self.config["account"], "autologin":True}),
                        self.secret, self.secret)
        for password, repeat in [("",""), ("        ","        "),
                                 (self.secret,"mismatch"), ("line\nbreak","line\nbreak")]:
            with self.assertRaises(ValueError):
                target.validate(self.config,password,repeat)

    def test_settings(self):
        for field, bad in (("keyboard", ["ua"]), ("keyboard", ["fake","us"]), ("locale","unknown"),
                           ("timeZone","../etc"), ("territory","US"), ("previewOnly",True)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                target.validate({**self.config, field:bad}, self.secret, self.secret)

    def test_guard(self):
        from types import SimpleNamespace
        with patch.object(target.sys, "platform","linux"), \
             patch.object(target.os,"geteuid",return_value=0,create=True), \
             patch.object(Path,"read_text",return_value="boot=live"), \
             patch.object(target.os,"stat",return_value=SimpleNamespace(st_dev=3)), \
             patch.object(target.subprocess,"run") as run, patch.object(target,"replace_config") as write:
            with self.assertRaisesRegex(RuntimeError,"not_install_target"):
                target.provision(self.config,self.secret,self.secret)
            run.assert_not_called()
            write.assert_not_called()

    def test_provision_commands(self):
        with patch.object(target,"require_target"), patch.object(target.os.path,"lexists",return_value=False), \
             patch.object(target,"replace_config") as write, patch.object(target.subprocess,"run") as run, \
             patch.object(Path,"is_file",return_value=True), patch.object(Path,"exists",return_value=False), \
             patch.object(Path,"read_text",return_value="127.0.0.1 localhost\n127.0.1.1 old\n"), \
             patch.object(target.tempfile,"TemporaryDirectory") as temp, patch.object(Path,"symlink_to"), \
             patch.object(target.os,"replace"):
            temp.return_value.__enter__.return_value = "/test"
            target.provision(self.config,self.secret,self.secret)
            args = [call.args[0] for call in run.call_args_list]
            self.assertEqual([Path(a[0]).name for a in args], ["update-locale","useradd","chpasswd"])
            self.assertNotIn(self.secret,repr(args))
            self.assertIn("sudo",args[1])
            self.assertEqual(run.call_args.kwargs["input"], f"testuser:{self.secret}\n".encode())
            self.assertNotIn(self.secret,repr(write.call_args_list))
            self.assertIn('XKBLAYOUT="ua,us"',write.call_args_list[0].args[1])
            write.assert_any_call("/etc/hosts","127.0.0.1 localhost\n127.0.1.1\ttest-pc\n")
