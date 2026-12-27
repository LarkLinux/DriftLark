"""Bounded configuration and package checkpoints for the installed ext4 profile."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

import maintenance
import repository

STORE = maintenance.STATE / "checkpoints"
FILES = {"maintenance": maintenance.CONFIG, "firewall": Path("/etc/driftlark/firewall.nft"),
         "grub": Path("/etc/default/grub.d/40-driftlark.cfg"),
         "zram": Path("/etc/systemd/zram-generator.conf.d/90-larkmemory.conf")}
IDENT = re.compile(r"[0-9]{19,20}-[a-f0-9]{8}")
KEEP = 5


def inventory():
    data = subprocess.check_output(["/usr/bin/dpkg-query", "-W", "-f=${binary:Package}\t${Version}\t${db:Status-Status}\n"],
                                   text=True, timeout=45, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    return {name: version for name, version, status in (line.split("\t") for line in data.splitlines())
            if status == "installed"}


def config(path):
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("refusing linked configuration")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 256 * 1024:
        raise ValueError("invalid configuration")
    return path.read_text(encoding="utf8")


def entries():
    if STORE.is_symlink() or STORE.parent.is_symlink():
        raise ValueError("unsafe checkpoint storage")
    if STORE.exists() and os.name == "posix" and (STORE.stat().st_uid != os.geteuid()
                                                or STORE.stat().st_mode & 0o077):
        raise ValueError("checkpoint directory must be private")
    return sorted((p for p in STORE.glob("*.json") if IDENT.fullmatch(p.stem)), reverse=True)


def load(name):
    if not IDENT.fullmatch(name):
        raise ValueError("invalid checkpoint id")
    file = STORE / (name + ".json")
    if file not in entries() or file.is_symlink():
        raise ValueError("unknown checkpoint")
    raw = file.read_bytes()
    digest, _, payload = raw.partition(b"\n")
    if hashlib.sha256(payload).hexdigest().encode() != digest:
        raise ValueError("checkpoint checksum mismatch")
    result = json.loads(payload)
    if result["id"] != name or result["schema"] != 1 or set(result["files"]) != set(FILES):
        raise ValueError("incompatible checkpoint")
    return result


def create(reason):
    STORE.mkdir(mode=0o700, exist_ok=True, parents=True)
    entries()
    name = f"{time.time_ns()}-{uuid.uuid4().hex[:8]}"
    data = {"schema": 1, "id": name, "reason": reason, "created": int(time.time()),
            "packages": inventory(), "files": {key: config(path) for key, path in FILES.items()}}
    payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    with tempfile.NamedTemporaryFile(dir=STORE, delete=False) as fp:
        temp = Path(fp.name)
        try:
            fp.write(hashlib.sha256(payload).hexdigest().encode() + b"\n" + payload)
            fp.flush()
            os.fsync(fp.fileno())
            fp.close()
            temp.replace(STORE / (name + ".json"))
        finally:
            temp.unlink(missing_ok=True)
    load(name)
    for older in entries()[KEEP:]:
        if older.stem != name and not older.is_symlink():
            older.unlink()
    return name


def diff(data):
    before, after = data["packages"], inventory()
    return {"settings": [key for key, path in FILES.items() if data["files"][key] != config(path)],
            "packages": [{"package": p, "before": before.get(p), "now": after.get(p)}
                         for p in sorted(before.keys() | after.keys()) if before.get(p) != after.get(p)]}


def restore(name, key):
    data = load(name)
    value = data["files"][key]
    path = FILES[key]
    if value is None:
        raise ValueError("file absent at this checkpoint; no files deleted")
    if config(path) == value:
        return {"changed": False}
    if key == "maintenance":
        maintenance.validate(json.loads(value, object_pairs_hook=maintenance.unique))
    if key == "firewall":
        subprocess.run(["/usr/sbin/nft", "--check", "-f", "-"], input=value, text=True,
                       check=True, env={"PATH": "/usr/sbin:/usr/bin", "LC_ALL": "C"})
    undo = create("before-restore")
    path.parent.mkdir(mode=0o755, exist_ok=True)
    repository.replace(path, value)
    return {"changed": True, "restored": key, "undo": undo, "path": str(path),
            "activation": {"maintenance": "next command", "grub": "review then update-grub",
                           "zram": "next boot", "firewall": "review then reload firewall"}[key]}


def cli(argv, api):
    parser = argparse.ArgumentParser(prog="lark recovery", allow_abbrev=False)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    actions.add_parser("save")
    actions.add_parser("diff").add_argument("id")
    cmd = actions.add_parser("restore", allow_abbrev=False)
    cmd.add_argument("id")
    cmd.add_argument("setting", choices=tuple(FILES))
    cmd.add_argument("--confirm", required=True, action="store_true")
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        raise PermissionError("administrator_required")
    with api.lock():
        if args.action == "list":
            result = [{key: item[key] for key in ("id", "created", "reason")}
                      for item in (load(p.stem) for p in entries())]
        elif args.action == "save":
            result = {"checkpoint": create("manual")}
        elif args.action == "diff":
            result = diff(load(args.id))
        else:
            result = restore(args.id, args.setting)
    print(json.dumps(result, indent=2))
    return 0
