"""Check signed DriftLark snapshot policy before switching a public channel."""
import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "system"))
try:
    import larkkernel
finally:
    sys.path.pop(0)

from verify_snapshot import fields, INDEX, require


def inventory(folder):
    records = {}
    for text in (folder / INDEX).read_text(encoding="utf-8").strip().split("\n\n"):
        pkg = fields(text)
        name = pkg["package"]
        require(re.fullmatch(r"driftlark-(?:base|desktop|projects|core|base-files|release|defaults|branding|firmware|security|kernel|utils|keyring)|linux-(?:image|headers)-[0-9][a-z0-9.+~-]*-driftlark", name),
                "unexpected package " + name)
        require(name not in records, "multiple candidates in one snapshot: " + name)
        records[name] = pkg
    return records


def check_dates(release, now):
    data = fields(release.read_text(encoding="utf-8"))
    start = parsedate_to_datetime(data["date"])
    end = parsedate_to_datetime(data["valid-until"])
    require(start <= now < end and (end - start).total_seconds() <= 14 * 86400,
            "snapshot is expired, future-dated or valid for too long")


def compare(new, old):
    result = subprocess.run(["dpkg", "--compare-versions", new, "lt", old])
    require(result.returncode in (0, 1), "dpkg version comparison failed")
    return result.returncode == 0


def policy(current, previous, rollback=False):
    # Only a complete replacement may retire versioned image and header names.
    replacement = larkkernel.archive(current)
    retired = larkkernel.archive(previous) if replacement and not rollback else set()
    for name, pkg in current.items():
        # The project emits simple internal dependencies. The full Debian
        # solver checks external dependencies separately before publication.
        for value in (pkg.get("depends", ""), pkg.get("pre-depends", "")):
            for dep in value.split(","):
                if not re.match(r"(?:driftlark-|linux-(?:image|headers)-.*-driftlark)", dep.strip()):
                    continue
                match = re.fullmatch(r"([a-z0-9.+-]+)(?:\s*\(=\s*([^\s)]+)\))?", dep.strip())
                require(match, "unsupported internal dependency " + dep)
                target = current.get(match[1])
                require(target is not None, "missing dependency " + match[1])
                require(not match[2] or target["version"] == match[2], "wrong version for " + match[1])
        old = previous.get(name)
        if old:
            if old["version"] == pkg["version"]:
                require(old["sha256"] == pkg["sha256"], "changed payload without version bump: " + name)
            elif not rollback:
                require(not compare(pkg["version"], old["version"]), "downgrade blocked: " + name)
    if not rollback:
        removed = previous.keys() - current.keys() - retired
        require(not removed, "snapshot drops packages: " + ", ".join(sorted(removed)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    try:
        check_dates(args.directory / "Release", datetime.now(timezone.utc))
        policy(inventory(args.directory), inventory(args.previous) if args.previous else {}, args.rollback)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Channel policy failed: {exc}\n")
