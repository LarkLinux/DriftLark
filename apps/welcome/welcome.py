#!/usr/bin/python3
"""Persist first-run progress separately from the settings owned by KDE."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

SCHEMA_VERSION = 1
FLOW_VERSION = 1
STEPS = ("language", "appearance", "updates")


def default_state():
    return {"schemaVersion": SCHEMA_VERSION, "flowVersion": FLOW_VERSION, "disposition": "pending"}


def read_state(path):
    try:
        with path.open(encoding="utf-8") as stream:
            raw = stream.read(8193)
    except FileNotFoundError:
        return default_state()
    if len(raw) > 8192:
        raise ValueError("state_corrupt")
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("state_corrupt") from None
    if not isinstance(data, dict) or type(data.get("schemaVersion")) is not int:
        raise ValueError("state_corrupt")
    if data["schemaVersion"] != SCHEMA_VERSION:
        raise ValueError("schema_unsupported")
    if type(data.get("flowVersion")) is not int or data["flowVersion"] < 1:
        raise ValueError("state_corrupt")
    if data["flowVersion"] > FLOW_VERSION:
        raise ValueError("schema_unsupported")
    if data.get("disposition") not in ("pending", "completed", "skipped"):
        raise ValueError("state_corrupt")
    return data if data["flowVersion"] == FLOW_VERSION else default_state()


def change_state(path, disposition):
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read_state(path)
        data["disposition"] = disposition
        fd, temporary = tempfile.mkstemp(prefix=".welcome-", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("status", "complete", "skip"))
    command = parser.parse_args().command
    configured = Path(os.environ.get("XDG_CONFIG_HOME", ""))
    root = configured if configured.is_absolute() else Path.home() / ".config"
    path = root / "driftlark" / "welcome.json"
    try:
        if command == "status":
            result = read_state(path)
        else:
            result = change_state(path, {"complete": "completed", "skip": "skipped"}[command])
        print(json.dumps({"ok": True, **result, "steps": STEPS,
                          "offerOnLogin": result["disposition"] == "pending"}))
        return 0
    except (OSError, UnicodeError):
        code = "storage_unavailable"
    except ValueError as error:
        code = str(error)
    print(json.dumps({"ok": False, "code": code}))
    return 1


if __name__ == "__main__":
    sys.exit(main())
