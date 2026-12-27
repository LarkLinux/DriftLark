"""Stage archived LarkCore DEBs without repacking them or creating signing keys."""
import gzip
import hashlib
import io
from pathlib import Path
import re
import tarfile
import tempfile
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
from channel_policy import policy
from verify_snapshot import INDEX, fields, require

NAME = "larkrepo-seed.tar"
EXPECTED = {"driftlark-" + n for n in ("base", "base-files", "branding", "core", "defaults",
                                       "firmware", "release", "security", "utils")}


def control(blob):
    require(blob.startswith(b"!<arch>\n"), "invalid Debian archive")
    offset = 8
    while offset + 60 <= len(blob):
        header = blob[offset:offset + 60]
        size = int(header[48:58])
        offset += 60
        require(header[58:] == b"\x60\n" and 0 < size <= len(blob) - offset, "invalid ar entry")
        if header[:16].strip().rstrip(b"/") in (b"control.tar.xz", b"control.tar.gz"):
            with tarfile.open(fileobj=io.BytesIO(blob[offset:offset + size])) as archive:
                member = archive.getmember("./control")
                require(member.isfile() and member.size <= 65536, "invalid control file")
                return archive.extractfile(member).read().decode().strip()
        offset += size + size % 2
    raise ValueError("missing control archive")


def stage(source, out):
    files, records, blocks = {}, {}, []
    for row in (source / "SHA256SUMS").read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (driftlark-[a-z-]+_[a-zA-Z0-9.~+-]+_all\.deb)", row)
        require(match, "invalid seed checksum line")
        digest, filename = match.groups()
        path = source / filename
        require(not path.is_symlink(), "unexpected symlink")
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == digest, f"checksum mismatch: {filename}")
        text = control(data)
        pkg = fields(text)
        name = pkg["package"]
        require(name in EXPECTED and name not in records and pkg["architecture"] == "all"
                and filename == f"{name}_{pkg['version']}_all.deb", "inconsistent package identity")
        records[name] = pkg
        files["pool/" + filename] = data
        blocks.append(f"{text}\nFilename: pool/{filename}\nSize: {len(data)}\nSHA256: {digest}\n\n")
    require(records.keys() == EXPECTED and len({r["version"] for r in records.values()}) == 1,
            "incomplete or mixed LarkCore seed")
    policy(records, {})
    index = "dists/testing/" + INDEX
    files[index] = "".join(blocks).encode()
    files[index + ".gz"] = gzip.compress(files[index], mtime=0)
    files["SHA256SUMS"] = "".join(f"{hashlib.sha256(data).hexdigest()}  {filename}\n"
                                  for filename, data in files.items()).encode()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        target = Path(tmp) / NAME
        with tarfile.open(target, "w") as archive:
            for filename, data in files.items():
                info = tarfile.TarInfo(filename)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        with tarfile.open(target) as archive:
            for name, data in files.items():
                require(archive.extractfile(name).read() == data, "seed verification failed")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        target.replace(out / NAME)
        sums = Path(tmp) / (NAME + ".sha256")
        sums.write_text(f"{digest}  {NAME}\n", encoding="ascii", newline="\n")
        sums.replace(out / sums.name)
    print(f"{len(records)} verified DEBs, unsigned testing seed, SHA256 {digest}")
    return digest


if __name__ == "__main__":
    stage(ROOT / "out/larkcore-build/system-debs", ROOT / "out/virtualbox")
