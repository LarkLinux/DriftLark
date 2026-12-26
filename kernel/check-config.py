"""Fail when Kconfig drops a required Driftlark option."""
from pathlib import Path
import re
import sys


def read_config(path):
    options = {}
    for line in Path(path).read_text().splitlines():
        if match := re.fullmatch(r"(CONFIG_\w+)=(.*)", line):
            options[match[1]] = match[2]
        elif match := re.fullmatch(r"# (CONFIG_\w+) is not set", line):
            options[match[1]] = "n"
    return options


if __name__ == "__main__":
    configured = read_config(sys.argv[1])
    required = read_config(sys.argv[2])
    differences = [
        f"{key} must be {value}, got {configured.get(key, 'unset')}"
        for key, value in required.items()
        if configured.get(key, "n") != value
    ]
    if differences:
        sys.exit("\n".join(differences))
