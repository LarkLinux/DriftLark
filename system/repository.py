"""Manage the two APT files owned by LarkRepo. Debian sources stay untouched."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

SOURCE = Path("/etc/apt/sources.list.d/driftlark.sources")
PINS = Path("/etc/apt/preferences.d/driftlark.pref")
KEY = Path("/usr/share/keyrings/driftlark-archive.gpg")
TEMPLATE = Path("/usr/share/driftlark/driftlark.pref.example")
CHANNELS = ("stable", "testing", "unstable")
HEADER = "# Managed by LarkRepo "
APT = "/usr/bin/apt-get"


def render(url, channel, fingerprint, security):
    url = url.rstrip("/")
    match = re.fullmatch(r"https://([a-z0-9.-]+)(?:/[A-Za-z0-9._~-]+)*", url)
    if not match or channel not in CHANNELS or type(security) is not bool:
        raise ValueError("invalid repository address or channel")
    host = match[1]
    if (len(host) > 253 or "." not in host or host.endswith((".debian.org", ".invalid"))
            or host == "debian.org" or any(
                not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in host.split(".")) or any(s in (".", "..") for s in url.split("/"))):
        raise ValueError("use a dedicated HTTPS repository host")
    if not re.fullmatch("[0-9A-Fa-f]{40}", fingerprint):
        raise ValueError("expected a full archive key fingerprint")
    fingerprint = fingerprint.upper()
    settings = dict(url=url, channel=channel, fingerprint=fingerprint, security=security)
    header = HEADER + json.dumps(settings, sort_keys=True) + "\n"
    suites = [channel] + (["security"] if security else [])
    entries = [f"Types: deb\nURIs: {url}/channels/{suite}\nSuites: {suite}\n"
               "Components: main\nArchitectures: amd64\n"
               f"Signed-By: {KEY} {fingerprint}\nCheck-Valid-Until: yes\nValid-Until-Max: 1209600\n"
               for suite in suites]
    pins = TEMPLATE.read_text().replace("archive.example.invalid", host)
    return header + "\n".join(entries), header + pins


def current():
    files = []
    for path in (SOURCE, PINS):
        if path.is_symlink():
            raise ValueError("linked repository configuration")
        files.append(path.read_text() if path.exists() else None)
    if files == [None, None]:
        return None
    if not all(value and value.startswith(HEADER) for value in files):
        raise ValueError("unmanaged or incomplete repository configuration")
    data = json.loads(files[0].splitlines()[0][len(HEADER):])
    if (not isinstance(data, dict) or set(data) != {"url", "channel", "fingerprint", "security"}
            or tuple(files) != render(**data)):
        raise ValueError("local repository settings differ from the managed files")
    return data


def replace(path, text):
    if text is None:
        path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(text.encode())
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            temp.chmod(0o644)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def probe(source, suites, run):
    if not KEY.is_file() or KEY.is_symlink() or not KEY.stat().st_size:
        raise ValueError("install the trusted driftlark-keyring package first")
    with tempfile.TemporaryDirectory(prefix="larkrepo-", dir="/var/lib/apt") as folder:
        root = Path(folder)
        root.chmod(0o755)
        file = root / "probe.sources"
        replace(file, source)
        lists = root / "lists"
        lists.mkdir(mode=0o755)
        result = run(APT, "-o", f"Dir::Etc::sourcelist={file}", "-o", "Dir::Etc::sourceparts=-",
                     "-o", f"Dir::State::lists={lists}/", "-o", "Dir::Cache::pkgcache=",
                     "-o", "Dir::Cache::srcpkgcache=", "-o", "APT::Update::Error-Mode=any",
                     "-o", "Acquire::AllowInsecureRepositories=false", "update")
        if result.returncode:
            raise ValueError("APT did not authenticate the requested channels")
        for suite in suites:
            matches = list(lists.glob(f"*_dists_{suite}_InRelease"))
            if len(matches) != 1:
                raise ValueError("missing signed channel metadata")
            lines = matches[0].read_text().splitlines()
            for field, value in (("Origin", "Driftlark"), ("Suite", suite), ("Codename", suite)):
                if [line for line in lines if line.startswith(field + ":")] != [f"{field}: {value}"]:
                    raise ValueError("unexpected signed channel metadata")
            if not any(line.startswith("Valid-Until: ") for line in lines):
                raise ValueError("missing expiry date")


def change(args, run, unmetered):
    before = current()
    if args.action == "disable":
        if before:
            source, pins = render(**before)
            replace(SOURCE, None)
            try:
                replace(PINS, None)
            except OSError:
                replace(SOURCE, source)
                raise
        return
    if before and before["url"] != args.url.rstrip("/"):
        raise ValueError("disable the previous host before switching repositories")
    source, pins = render(args.url, args.channel, args.fingerprint, args.security)
    if not args.allow_metered and not unmetered():
        raise ValueError("network_consent_required")
    probe(source, [args.channel] + (["security"] if args.security else []), run)
    previous = render(**before)[1] if before else None
    replace(PINS, pins)
    try:
        replace(SOURCE, source)
    except OSError:
        replace(PINS, previous)
        raise


def existing_action(args, run, unmetered):
    data = current()
    if not data:
        raise ValueError("no managed repository")
    if args.action == "check":
        if not args.allow_metered and not unmetered():
            raise ValueError("network_consent_required")
        suites = [data["channel"]] + (["security"] if data["security"] else [])
        probe(render(**data)[0], suites, run)
        return
    # Switching channels must never silently change the host, key or security policy.
    args.url, args.fingerprint, args.security = data["url"], data["fingerprint"], data["security"]
    change(args, run, unmetered)


def cli(argv, run, unmetered, lock):
    parser = argparse.ArgumentParser(prog="larkrepo", allow_abbrev=False)
    actions = parser.add_subparsers(dest="action")
    actions.add_parser("status")
    enable = actions.add_parser("enable", allow_abbrev=False)
    enable.add_argument("url")
    enable.add_argument("channel", choices=CHANNELS)
    enable.add_argument("--fingerprint", required=True)
    enable.add_argument("--security", action="store_true", help="also subscribe to security")
    enable.add_argument("--allow-metered", action="store_true")
    switch = actions.add_parser("switch", allow_abbrev=False)
    switch.add_argument("channel", choices=CHANNELS)
    switch.add_argument("--allow-metered", action="store_true")
    actions.add_parser("check", allow_abbrev=False).add_argument("--allow-metered", action="store_true")
    for command in (enable, switch, actions.add_parser("disable", allow_abbrev=False)):
        command.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args(argv)
    if args.action in ("enable", "disable", "check", "switch"):
        if os.geteuid() != 0:
            raise PermissionError("administrator_required")
        with lock():
            if args.action in ("switch", "check"):
                existing_action(args, run, unmetered)
            else:
                change(args, run, unmetered)
    data = current()
    print(json.dumps({"enabled": bool(data), "repository": data,
                      "keyringPresent": KEY.is_file()}, indent=2))
    return 0
