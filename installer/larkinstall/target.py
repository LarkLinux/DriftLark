"""Provision a freshly unpacked DriftLark target, inside the installer's chroot.

Not a CLI. The preview wizard cannot invoke this module. A future deployment
worker must supply explicit settings and a fresh password separately.
"""
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile

import preferences as prefs


def require_target():
    if (sys.platform != "linux" or os.geteuid() != 0 or "boot=live" not in Path("/proc/cmdline").read_text().split()
            or os.stat("/").st_dev == os.stat("/proc/1/root/").st_dev
            or not os.path.ismount("/boot") or not os.path.ismount("/boot/efi")
            or "ID=driftlark" not in Path("/usr/lib/os-release").read_text().splitlines()):
        raise RuntimeError("not_install_target")


def validate(settings, password, confirmation):
    if settings.get("previewOnly") or set(settings) != {"account", "locale", "timeZone", "territory", "keyboard"}:
        raise ValueError("settings_required")
    account = settings["account"]
    error = prefs.account_error(account["fullName"], account["username"], account["hostname"],
                                password, confirmation, prefs.reserved_names())
    if error:
        raise ValueError(error)
    if account.get("sudo") is not True or type(account.get("autologin")) is not bool:
        raise ValueError("account_policy")
    if settings["locale"] not in prefs.LOCALES:
        raise ValueError("locale")
    if settings["timeZone"] not in prefs.zones().get(settings["territory"], ()):
        raise ValueError("timezone")
    keys = settings["keyboard"]
    if not keys or keys != (["us"] if keys[0] == "us" else [keys[0], "us"]):
        raise ValueError("keyboard")
    if not set(keys).issubset(prefs.keyboards()):
        raise ValueError("keyboard")


def replace_config(name, contents):
    dst = Path(name)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=dst.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(contents)
            f.flush()
            os.fchmod(f.fileno(), 0o644)
            os.replace(tmp, dst)
        finally:
            tmp.unlink(missing_ok=True)


def provision(settings, password, confirmation):
    require_target()
    validate(settings, password, confirmation)
    account = settings["account"]
    login = account["username"]
    host = account["hostname"]
    if os.path.lexists("/home/" + login):
        raise ValueError("home_exists")
    zone = Path("/usr/share/zoneinfo") / settings["timeZone"]
    if not zone.is_file():
        raise ValueError("timezone")
    hosts = Path("/etc/hosts").read_text()
    hosts = re.sub(r"(?m)^127\.0\.1\.1[ \t]+.*\n?", "", hosts)
    keys = settings["keyboard"]
    options = "grp:alt_shift_toggle" if len(keys) == 2 else ""
    replace_config("/etc/default/keyboard",
                   f'XKBMODEL="pc105"\nXKBLAYOUT="{",".join(keys)}"\nXKBVARIANT=""\nXKBOPTIONS="{options}"\n')
    replace_config("/etc/hostname", host + "\n")
    replace_config("/etc/hosts", hosts.rstrip() + "\n127.0.1.1\t" + host + "\n")
    with tempfile.TemporaryDirectory(dir="/etc") as folder:
        link = Path(folder) / "localtime"
        link.symlink_to(zone)
        os.replace(link, "/etc/localtime")
    if Path("/etc/timezone").exists():
        replace_config("/etc/timezone", settings["timeZone"] + "\n")
    env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"}
    subprocess.run(["/usr/sbin/update-locale", "--reset", "LANG=" + settings["locale"]],
                   check=True, env=env)
    # New accounts are locked until chpasswd succeeds. Never set a root password.
    subprocess.run(["/usr/sbin/useradd", "-m", "-U", "-s", "/bin/bash", "-G", "sudo",
                    "-c", account["fullName"].strip(), "--", login], check=True, env=env)
    subprocess.run(["/usr/sbin/chpasswd"], input=(login + ":" + password + "\n").encode(),
                   check=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if account["autologin"]:
        replace_config("/etc/sddm.conf.d/95-larkinstall-login.conf",
                       f"[Autologin]\nUser={login}\nSession=plasma.desktop\nRelogin=false\n")
