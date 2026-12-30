"""Prepare a portable, source-only VirtualBox builder input on Windows or Linux."""
import argparse
import hashlib
import io
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PARTS = ("LICENSE", "LICENSES", "LICENSING.md", "BRAND.md",
         "CMakeLists.txt", "apps/projects", "apps/welcome/welcome.py", "artwork",
         "build", "ci", "desktop/defaults", "desktop/genie", "installer", "kernel", "packaging",
         "qa", "release", "system", "docs/virtualbox.md", "docs/local-repo.md")
ARCHIVE = "driftlark-input.tar"


def inputs(root):
    for part in PARTS:
        top = root / part
        if not top.exists():
            raise FileNotFoundError(top)
        for path in sorted([top, *top.rglob("*")]):
            rel = path.relative_to(root)
            if ("__pycache__" in rel.parts or path.suffix == ".pyc"
                    or rel.parts[:2] == ("artwork", "concepts")):
                continue
            if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                raise ValueError(f"linked source: {rel}")
            if not path.is_file():
                continue
            if (any(s.startswith(".") for s in rel.parts)
                    and rel.as_posix() != "desktop/defaults/etc/skel/.local/share/applications/org.kde.plasma-welcome.desktop"
                    and rel.as_posix() not in {
                        "desktop/defaults/etc/skel/.config/autostart/org.kde.discover.notifier.desktop",
                        "desktop/defaults/etc/skel/.config/autostart/org.kde.kdeconnect.daemon.desktop",
                        "desktop/defaults/etc/skel/.config/autostart/org.kde.xwaylandvideobridge.desktop",
                    }
                    or path.suffix.lower() in {".gpg", ".asc", ".key", ".pem", ".pfx", ".iso", ".vdi", ".qcow2", ".deb"}
                    or not re.fullmatch(r"[a-zA-Z0-9_./+@-]+", rel.as_posix())):
                raise ValueError(f"unexpected source: {rel}")
            data = path.read_bytes()
            if re.search(rb"(?m)^-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----", data):
                raise ValueError(f"private key in {rel}")
            if b"\0" not in data and path.suffix not in {".png", ".pf2"}:
                data = data.replace(b"\r\n", b"\n")
            yield rel.as_posix(), data


def bundle(root, out):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        target = Path(tmp) / ARCHIVE
        manifest = []
        with tarfile.open(target, "w") as archive:
            def add(name, data, mode):
                info = tarfile.TarInfo("DriftLark/" + name)
                info.mode, info.size = mode, len(data)
                archive.addfile(info, io.BytesIO(data))
            for name, data in inputs(root):
                manifest.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
                add(name, data, 0o755 if name.endswith(".sh") else 0o644)
            add("INPUT.sha256", "".join(manifest).encode(), 0o644)
        with tarfile.open(target) as archive:
            if len(archive.getmembers()) != len(manifest) + 1:
                raise ValueError("incomplete archive")
            for line in manifest:
                digest, name = line.rstrip().split("  ", 1)
                if hashlib.sha256(archive.extractfile("DriftLark/" + name).read()).hexdigest() != digest:
                    raise ValueError(name)
        checksum = hashlib.sha256(target.read_bytes()).hexdigest()
        sums = Path(tmp) / "SHA256SUMS"
        sums.write_text(f"{checksum}  {ARCHIVE}\n", encoding="ascii", newline="\n")
        target.replace(out / ARCHIVE)
        sums.replace(out / "SHA256SUMS")
    print(f"{len(manifest)} sources, SHA256 {checksum}")


def check_debs(directory):
    sys.path.insert(0, str(ROOT / "build"))
    import larkbuild
    expected = {"driftlark-" + n for n in larkbuild.ALL}
    profile = (ROOT / "installer/profile").read_text().strip()
    if profile not in ("native", "fallback"):
        raise ValueError("unknown installer profile")
    if profile == "fallback":
        expected.add("calamares")
    versions = set()
    for deb in directory.glob("*.deb"):
        fields = subprocess.check_output(["dpkg-deb", "--showformat=${Package}\\t${Version}\\t${Architecture}",
                                          "--show", str(deb)], text=True).strip().split("\t")
        name, version, arch = fields
        native = name in ("calamares", "driftlark-projects", "driftlark-fastfetch", "driftlark-desktop")
        if name not in expected or arch != ("amd64" if native else "all"):
            raise ValueError(f"unexpected or duplicate input {deb.name}")
        expected.remove(name)
        if name == "calamares":
            if version != "3.3.14-1+driftlark2":
                raise ValueError("unexpected Calamares version")
        else:
            versions.add(version)
    if expected or len(versions) != 1:
        raise ValueError(f"missing packages {sorted(expected)} or inconsistent versions {versions}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("pack")
    sub.add_parser("check-debs").add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "pack":
        bundle(ROOT, ROOT / "out/virtualbox")
    else:
        check_debs(args.directory)
