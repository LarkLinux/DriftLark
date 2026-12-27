#!/usr/bin/python3
"""Discover the current 6.12 LTS release for the next verified kernel build."""
import json
import re
import urllib.request


def main():
    with urllib.request.urlopen("https://www.kernel.org/releases.json", timeout=20) as stream:
        releases = json.load(stream)["releases"]
    versions = [
        entry["version"]
        for entry in releases
        if entry["moniker"] == "longterm"
        and re.fullmatch(r"6\.12\.\d+", entry["version"])
        and not entry.get("iseol")
    ]
    if not versions:
        raise SystemExit("No supported 6.12 release in the upstream feed.")
    print(max(versions, key=lambda version: int(version.rsplit(".", 1)[1])))


if __name__ == "__main__":
    main()
