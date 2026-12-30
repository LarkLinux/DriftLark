"""Offline settings for the installed system. No changes to the Live session."""
from pathlib import Path
import re

LOCALES = {"uk_UA.UTF-8": "Українська", "en_US.UTF-8": "English (US)", "ru_RU.UTF-8": "Русский"}
ZONE_TAB = Path("/usr/share/zoneinfo/zone.tab")
XKB_RULES = Path("/usr/share/X11/xkb/rules/evdev.lst")
# Base letter rows only. Modifiers and dead keys are handled by XKB after install.
KEYS = {
    "us": ("English (US)", "qwertyuiop", "asdfghjkl", "zxcvbnm"),
    "ua": ("Українська", "йцукенгшщзхї", "фівапролджє", "ячсмитьбю"),
    "ru": ("Русский", "йцукенгшщзхъ", "фывапролджэ", "ячсмитьбю"),
    "gb": ("English (UK)", "qwertyuiop", "asdfghjkl", "zxcvbnm"),
    "de": ("Deutsch", "qwertzuiopü", "asdfghjklöä", "yxcvbnm"),
    "fr": ("Français", "azertyuiop", "qsdfghjklm", "wxcvbn"),
    "pl": ("Polski", "qwertyuiop", "asdfghjkl", "zxcvbnm"),
}


def zones(path=ZONE_TAB):
    result = {"UTC": ["Etc/UTC"]}
    try:
        rows = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        rows = ["UA + Europe/Kyiv", "US + America/New_York", "GB + Europe/London"]
    for line in rows:
        fields = line.split()
        if len(fields) >= 3 and re.fullmatch("[A-Z]{2}", fields[0]):
            result.setdefault(fields[0], []).append(fields[2])
    return {country: sorted(set(names)) for country, names in result.items()}


def keyboards(path=XKB_RULES):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {k: v[0] for k,v in KEYS.items()}
    layouts = {}
    section = ""
    for line in lines:
        if line.startswith("!"):
            section = line[1:].strip()
        elif section == "layout" and line.strip():
            code, name = line.split(None, 1)
            if re.fullmatch("[a-z0-9_-]+", code):
                layouts[code] = KEYS[code][0] if code in KEYS else name
    return layouts


def reserved_names():
    names = {"root","admin","sudo","users","daemon","nobody","guest","driftlark-live"}
    for path in (Path("/etc/passwd"), Path("/etc/group")):
        try:
            names.update(line.partition(":")[0] for line in path.read_text().splitlines())
        except OSError:
            pass
    return names


def account_error(name, login, host, password, repeated, reserved):
    if not name.strip() or not name.isprintable() or any(c in name for c in ":,") or len(name.encode()) > 128:
        return "name"
    if not re.fullmatch("[a-z][a-z0-9_-]{0,31}", login):
        return "login"
    if login in reserved:
        return "reserved"
    if (not re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", host)
            or host.isdigit() or host in {"localhost","localhost6"}):
        return "host"
    if len(password.encode()) > 512 or not password.strip() or not password.isprintable():
        return "password"
    if password != repeated:
        return "repeat"
    return None
