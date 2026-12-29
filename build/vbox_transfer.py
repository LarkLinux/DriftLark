"""Transfer a checked source kit or fetch a verified export from a local builder."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from vbox_kit import ARCHIVE, ROOT, bundle

OUT = ROOT / "out/virtualbox"
DEST = "larkbuild@127.0.0.1"
GUEST = "larkbuild"


def transfer(tool, *args):
    port = "-p" if tool == "ssh" else "-P"
    key = Path.home() / ".ssh" / "driftlark_build"
    identity = ["-i", str(key), "-o", "IdentitiesOnly=yes"] if key.is_file() else []
    subprocess.run([tool, *identity, port, "42223", "-o", "StrictHostKeyChecking=ask", "-o",
                    "HostKeyAlgorithms=ssh-ed25519", "-o", "ConnectTimeout=10", *args],
                   cwd=OUT, check=True)


def send():
    bundle(ROOT, OUT)
    digest = hashlib.sha256((OUT / ARCHIVE).read_bytes()).hexdigest()
    folder = f"{GUEST}/sources/{digest}"
    transfer("ssh", DEST, f"umask 077; mkdir -p {folder}")
    transfer("scp", ARCHIVE, "SHA256SUMS", f"{DEST}:{folder}/")
    transfer("ssh", DEST, f"""set -eu
cd {folder}
echo '{digest}  {ARCHIVE}' | sha256sum -c -
if ! test -e DriftLark; then
    tmp=$(mktemp -d)
    tar -xf {ARCHIVE} -C "$tmp"
    mv -T "$tmp/DriftLark" DriftLark
    rmdir "$tmp"
fi
(cd DriftLark && sha256sum -c --strict --quiet INPUT.sha256)
cd ../..
test ! -e current || test -L current
ln -s "sources/{digest}/DriftLark" "current-$$"
mv -Tf "current-$$" current""")
    print("Guest sources verified in ~/larkbuild/current")


def send_seed():
    from vbox_seed import NAME, stage
    digest = stage(ROOT / "out/larkcore-build/system-debs", OUT)
    folder = f"{GUEST}/seeds/{digest}"
    transfer("ssh", DEST, f"umask 077; mkdir -p {folder}")
    transfer("scp", NAME, f"{DEST}:{folder}/")
    transfer("ssh", DEST, f"""set -eu
cd {folder}
echo '{digest}  {NAME}' | sha256sum -c -
if ! test -e input; then
    tmp=$(mktemp -d)
    tar -xf {NAME} -C "$tmp"
    mv -T "$tmp" input
fi
(cd input && sha256sum -c --strict --quiet SHA256SUMS)
cd ../..
test ! -e seed || test -L seed
ln -s "seeds/{digest}/input" "seed-$$"
mv -Tf "seed-$$" seed""")
    print("Verified test packages in ~/larkbuild/seed")


def manifest(text, stage):
    files = {}
    seen = set()
    for line in text.splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9][A-Za-z0-9._+~-]*\.(?:deb|iso))", line)
        if not match or match[2].lower() in seen:
            raise ValueError("invalid or duplicate artifact")
        seen.add(match[2].lower())
        files[match[2]] = match[1]
    from larkbuild import ALL
    size = len(ALL) + int((ROOT / "installer/profile").read_text().strip() == "fallback")
    counts = {"full": (size+3, 1), "kernel": (3, 0), "packages": (size, 0), "iso": (size+3, 1)}
    if tuple(sum(p.endswith(ext) for p in files) for ext in (".deb", ".iso")) != counts[stage]:
        raise ValueError("incomplete export")
    return files


def fetch(stage):
    OUT.mkdir(parents=True, exist_ok=True)
    source = f"{DEST}:{GUEST}/out/latest-{stage}/"
    with tempfile.TemporaryDirectory(dir=OUT) as folder:
        temp = Path(folder)
        local = temp / "verified"
        local.mkdir()
        sums = local / "SHA256SUMS"
        transfer("scp", source + "SHA256SUMS", sums.relative_to(OUT))
        names = manifest(sums.read_text(encoding="ascii"), stage)
        transfer("scp", *(source + n for n in names), local.relative_to(OUT))
        for name, expected in names.items():
            with (local / name).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("checksum mismatch: " + name)
        dest = OUT / (stage + "-" + hashlib.sha256(sums.read_bytes()).hexdigest()[:16])
        if dest.exists():
            raise FileExistsError(dest)
        local.rename(dest)
        print("Verified", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("send")
    actions.add_parser("seed")
    actions.add_parser("fetch").add_argument("stage", choices=["full", "iso", "kernel", "packages"])
    args = parser.parse_args()
    if args.action == "send":
        send()
    elif args.action == "seed":
        send_seed()
    else:
        fetch(args.stage)
