"""Verify APT indices and their package files against an authenticated Release."""
import argparse
import gzip
import hashlib
from pathlib import Path
import re

INDEX = "main/binary-amd64/Packages"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def fields(text):
    result = {}
    key = None
    for line in text.splitlines():
        if line.startswith((" ", "\t")):
            require(key is not None, "unexpected continuation")
            result[key] += "\n" + line.strip()
        else:
            key, sep, value = line.partition(":")
            key = key.lower()
            require(sep and key and key not in result, "invalid or duplicate field " + key)
            result[key] = value.strip()
    return result


def checked(root, name, size, digest):
    require(re.fullmatch(r"[0-9a-f]{64}", digest), "invalid SHA256 " + name)
    path = root / name
    require(path.resolve() == path and path.is_file(), "missing or linked file " + name)
    require(str(path.stat().st_size) == size, "size mismatch " + name)
    with path.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    require(actual == digest, "SHA256 mismatch " + name)
    return path


def verify(snapshot, suite, authenticated):
    root = snapshot.resolve(strict=True)
    directory = root / "dists" / suite
    release = fields(authenticated.read_text(encoding="utf-8"))
    for key, expected in (("origin", "Driftlark"), ("label", "Driftlark"),
                          ("suite", suite), ("codename", suite),
                          ("architectures", "amd64"), ("components", "main")):
        require(release.get(key) == expected, "unexpected Release field " + key)
    manifest = {}
    indices = {}
    for row in release["sha256"].splitlines():
        if not row:
            continue
        digest, size, name = row.split()
        require(name in (INDEX, INDEX + ".gz") and name not in indices,
                "unexpected or duplicate index " + name)
        indices[name] = checked(directory, name, size, digest)
        manifest[f"dists/{suite}/{name}"] = digest
    data = indices[INDEX].read_bytes()
    with gzip.open(indices[INDEX + ".gz"], "rb") as source:
        require(source.read(len(data) + 1) == data, "Packages.gz differs from Packages")

    packages = set()
    for paragraph in data.decode("utf-8").strip().split("\n\n"):
        package = fields(paragraph)
        name = package["filename"]
        require(re.fullmatch(r"pool/[a-z0-9][a-zA-Z0-9._+~:%-]*\.deb", name)
                and name not in manifest, "invalid or duplicate package path " + name)
        identity = package["package"], package["version"], package["architecture"]
        require(identity[2] in ("all", "amd64") and identity not in packages,
                "invalid or duplicate package " + str(identity))
        packages.add(identity)
        checked(root, name, package["size"], package["sha256"])
        manifest[name] = package["sha256"]
    require(packages, "empty package index")
    require({p.relative_to(root).as_posix() for p in (root / "pool").iterdir()}
            == {n for n in manifest if n.startswith("pool/")}, "unindexed pool entry")
    checksums = root / "SHA256SUMS"
    require(not checksums.is_symlink(), "linked checksum file")
    lines = checksums.read_text(encoding="utf-8").splitlines()
    require(sorted(lines) == sorted(f"{h}  {n}" for n, h in manifest.items()),
            "SHA256SUMS differs from authenticated indices")
    return len(packages)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("suite", choices=("stable", "testing", "security", "unstable", "trixie"))
    parser.add_argument("authenticated_release", type=Path)
    args = parser.parse_args()
    try:
        count = verify(args.snapshot, args.suite, args.authenticated_release)
    except (KeyError, ValueError, OSError, EOFError) as exc:
        parser.exit(1, f"Invalid snapshot: {exc}\n")
    print(f"{args.suite}: {count} packages verified")
