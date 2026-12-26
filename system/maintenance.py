"""Local DriftLark maintenance policy. No code or arbitrary paths in settings."""
import json
import os
from pathlib import Path
import tempfile

CONFIG = Path("/etc/driftlark/maintenance.json")
STATE = Path("/var/lib/driftlark")
BACKUP = STATE / "maintenance.previous.json"
DEFAULTS = {"auto_refresh": True, "min_battery_percent": 30, "reserve_mib": 1024}
LIMITS = {"min_battery_percent": (30, 100), "reserve_mib": (1024, 1048576)}


def validate(data):
    if not isinstance(data, dict) or set(data) - DEFAULTS.keys():
        raise ValueError("unknown maintenance setting")
    for name, value in data.items():
        if type(value) is not type(DEFAULTS[name]):
            raise ValueError(f"invalid type for {name}")
        if name in LIMITS:
            low, high = LIMITS[name]
            if not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}")
    return {**DEFAULTS, **data}


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("duplicate maintenance setting")
    return dict(items)


def load(path=None):
    path = CONFIG if path is None else path
    if path.is_symlink():
        raise ValueError("refusing a linked policy file")
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        if path == CONFIG:
            return DEFAULTS.copy()
        raise
    return validate(json.loads(raw, object_pairs_hook=unique))


def write(path, data):
    path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("unsafe policy path")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write((json.dumps(data, sort_keys=True, indent=2) + "\n").encode())
            f.flush()
            os.fsync(f.fileno())
            f.close()
            tmp.chmod(0o644)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def save(data):
    new = validate(data)
    old = load()
    if new == old and CONFIG.exists():
        return False
    if new != old:
        write(BACKUP, old)
    write(CONFIG, new)
    return True


def restore():
    previous = load(BACKUP)
    if set(json.loads(BACKUP.read_text(encoding="utf-8"))) != DEFAULTS.keys():
        raise ValueError("incomplete backup")
    # Preserve the last good backup, even when the active JSON cannot be parsed.
    write(CONFIG, previous)
    return previous
