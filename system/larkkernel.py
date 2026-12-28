"""Shared contract for the signed archive and installed LarkKernel."""
from pathlib import Path
import re

META = "driftlark-kernel"
RELEASE = re.compile(r"(6\.12\.[0-9]+-[1-9][0-9]*)-driftlark")


def package_set(version, depends):
    """Signing changes the image and meta versions, but not the headers."""
    match = re.fullmatch(r"(6\.12\.[0-9]+-[1-9][0-9]*)\+driftlark(?:\+signed[1-9][0-9]*)?", version)
    if not match:
        raise ValueError("invalid LarkKernel package version")
    release = match[1] + "-driftlark"
    pins = {"linux-image-" + release: version,
            "linux-headers-" + release: match[1] + "+driftlark"}
    required = {"driftlark-base", "linux-image-amd64"}
    required.update(f"{name} (= {pin})" for name, pin in pins.items())
    actual = [item.strip() for item in depends.split(",")]
    if len(actual) != len(required) or set(actual) != required:
        raise ValueError("LarkKernel requires matching image, headers and Debian fallback")
    return release, pins


def archive(records):
    members = {name for name in records if name.startswith(("linux-image-", "linux-headers-"))
               and name.endswith("-driftlark")}
    if META not in records and not members:
        return set()
    if META not in records:
        raise ValueError("missing LarkKernel metapackage")
    meta = records[META]
    _, pins = package_set(meta["version"], meta.get("depends", ""))
    if members != set(pins):
        raise ValueError("incomplete or mixed LarkKernel releases")
    for name, version in {META: meta["version"], **pins}.items():
        if records[name].get("architecture") != "amd64" or records[name]["version"] != version:
            raise ValueError("unexpected LarkKernel package " + name)
    return members


def installed_release(read):
    query = ("/usr/bin/dpkg-query", "-W")
    fmt = "-f=${db:Status-Status} ${Architecture} ${Version}"
    data = read(*query, fmt + " ${Depends}", META).split(maxsplit=3)
    if len(data) != 4 or data[:2] != ["installed", "amd64"]:
        raise ValueError("LarkKernel metapackage is not configured")
    release, pins = package_set(*data[2:])
    for name, version in pins.items():
        if read(*query, fmt, name) != "installed amd64 " + version:
            raise ValueError("missing or mismatched " + name)
    if read(*query, "-f=${db:Status-Status}", "linux-image-amd64") != "installed":
        raise ValueError("Debian recovery metapackage missing")
    return release


def dkms_modules(text, version):
    modules = set()
    for line in text.splitlines():
        if not line.strip():
            continue
        info, sep, state = line.partition(":")
        fields = [s.strip() for s in info.split(",")]
        if not sep or len(fields) != 3 or fields[1] != version or fields[2] != "x86_64":
            raise ValueError("unrecognized DKMS status for " + version)
        if state.strip() != "installed":
            raise ValueError("DKMS module needs attention: " + fields[0])
        modules.add(fields[0].split("/", 1)[0])
    return modules


def readiness(read, version, running, root=Path("/")):
    if not RELEASE.fullmatch(version):
        raise ValueError("unsupported LarkKernel release")
    tree = root / "lib/modules" / version
    for item in ("modules.dep", "build/Makefile", "build/include/config/kernel.release"):
        file = tree / item
        if not file.is_file() or not file.stat().st_size:
            raise ValueError("missing LarkKernel build or module file " + item)
    if (tree / "build/include/config/kernel.release").read_text().strip() != version:
        raise ValueError("kernel header release mismatch")
    dkms = root / "usr/sbin/dkms"
    modules = set()
    if dkms.is_file():
        def status(target):
            return dkms_modules(read(str(dkms), "status", "-k", target), target)
        modules = status(version)
        missing = status(running) - modules
        if missing:
            raise ValueError("missing DKMS modules for candidate: " + ", ".join(sorted(missing)))
    return sorted(modules)


def require_idle(env):
    if any(env.get(k) for k in ("lark_candidate", "next_entry", "prev_saved_entry")):
        raise ValueError("boot selection pending; finish the trial before changing boot files")


def check_export(folder):
    """Inspect actual DEB controls, including the signed-image version split."""
    import subprocess
    from email.parser import Parser
    records = {}
    for path in sorted(folder.glob("*.deb")):
        if path.is_symlink() or not path.is_file():
            raise ValueError("invalid kernel export path")
        control = subprocess.check_output(["dpkg-deb", "-f", str(path)], text=True)
        data = Parser().parsestr(control)
        name = data["Package"]
        if not name or name in records:
            raise ValueError("missing or duplicate kernel package")
        records[name] = {key.lower(): value for key, value in data.items()}
    if len(records) != 3 or not archive(records):
        raise ValueError("expected exactly three kernel packages")
    return records[META]["version"]


if __name__ == "__main__":
    import sys
    print(check_export(Path(sys.argv[1]).resolve(strict=True)))
