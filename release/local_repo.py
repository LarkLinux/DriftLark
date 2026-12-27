#!/usr/bin/python3
"""Local testing channel for the Debian builder. Never edit system APT sources."""
import argparse
import hashlib
import http.server
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
from urllib.parse import unquote, urlsplit

from verify_snapshot import verify, require
from channel_policy import inventory, check_dates
from datetime import datetime, timezone

SCRIPTS = Path(__file__).resolve().parent
HOME = Path.home() / "larkbuild"
LAB = HOME / "repo-test"
PUBLIC = LAB / "public"
KEY = LAB / "test-archive.gpg"
GNUPG = LAB / "signing"
CERT = LAB / "localhost.crt"
SECRET = LAB / "localhost.key"
HOST = "127.0.0.1"
PORT = 8443


def run(*args, **kw):
    subprocess.run(args, check=True, **kw)


def signing_key():
    listing = subprocess.check_output(["gpg", "--batch", "--with-colons", "--list-secret-keys"],
                                      text=True)
    keys = []
    primary = False
    for line in listing.splitlines():
        parts = line.split(":")
        if parts[0] == "sec":
            primary = True
        elif primary and parts[0] == "fpr":
            keys.append(parts[9])
            primary = False
    require(len(keys) <= 1, "unexpected signing key in the test keyring")
    return keys[0] if keys else None


def initialize():
    GNUPG.mkdir(mode=0o700, exist_ok=True)
    if not signing_key():
        require(not KEY.exists(), "signing key missing, refusing to replace the public key")
        run("gpg", "--quick-generate-key", "LarkRepo local testing <testing@driftlark.invalid>",
            "ed25519", "sign", "1y")
    fingerprint = signing_key()
    require(fingerprint and re.fullmatch("[A-F0-9]{40}", fingerprint), "missing test fingerprint")
    public = subprocess.check_output(["gpg", "--batch", "--export", fingerprint])
    require(public and (not KEY.exists() or KEY.read_bytes() == public), "unexpected test key")
    KEY.write_bytes(public)
    if not CERT.exists() and not SECRET.exists():
        run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
            "-noenc", "-sha256", "-days", "365", "-subj", "/CN=127.0.0.1",
            "-addext", "subjectAltName=IP:127.0.0.1", "-addext", "basicConstraints=critical,CA:TRUE",
            "-keyout", SECRET, "-out", CERT)
    require(CERT.is_file() and SECRET.is_file(), "incomplete TLS credentials")
    print("Local testing key", fingerprint)


def publish(source):
    fingerprint = signing_key()
    require(fingerprint and KEY.is_file(), "run init first")
    require(source.resolve().is_relative_to(HOME.resolve()), "expected a builder export")
    run("sha256sum", "--strict", "--quiet", "-c", "SHA256SUMS", cwd=source)
    pool = source / "pool" if (source / "pool").is_dir() else source
    sums = (source / "SHA256SUMS").read_text()
    for file in pool.glob("*.deb"):
        require(not file.is_symlink(), "unexpected package symlink")
        with file.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        require(f"{digest}  {file.relative_to(source).as_posix()}" in sums.splitlines(),
                "unlisted package " + file.name)
    PUBLIC.mkdir(exist_ok=True)
    snapshot = datetime.now(timezone.utc).strftime("testing-%Y%m%dT%H%M%S%fZ")
    run("bash", SCRIPTS / "publish.sh", pool, PUBLIC, "testing", snapshot, fingerprint, KEY)


def publish_combined(kernel_dir):
    """Join two verified exports without changing either one or building an ISO."""
    with tempfile.TemporaryDirectory(dir=LAB) as tmp:
        stage = Path(tmp)
        checksums = {}
        for source in (HOME / "out/latest-packages", kernel_dir):
            directory = source.resolve(strict=True)
            require(directory.is_relative_to(HOME.resolve()), "unexpected export directory")
            manifest = directory / "SHA256SUMS"
            require(manifest.is_file() and not manifest.is_symlink(), "invalid export manifest")
            lines = manifest.read_text().splitlines()
            require(lines, "empty export")
            for line in lines:
                match = re.fullmatch(r"([a-f0-9]{64})  ([a-z0-9][a-z0-9._+~-]*\.deb)", line)
                require(match and match[2] not in checksums, "unexpected or duplicate DEB")
                digest, name = match.groups()
                file = directory / name
                require(file.is_file() and not file.is_symlink(), "unexpected package path")
                shutil.copyfile(file, stage / name)
                with (stage / name).open("rb") as stream:
                    require(hashlib.file_digest(stream, "sha256").hexdigest() == digest,
                            "invalid export checksum " + name)
                checksums[name] = digest
        for prefix in ("linux-image-", "linux-headers-", "driftlark-kernel_", "driftlark-utils_"):
            require(sum(n.startswith(prefix) for n in checksums) == 1, "missing or duplicate " + prefix)
        (stage / "SHA256SUMS").write_text("".join(f"{v}  {k}\n" for k, v in checksums.items()))
        publish(stage)


def verified_files(snapshot, scratch):
    index = snapshot / "dists/testing"
    plain = scratch / "verified"
    run("bash", SCRIPTS / "verify-release.sh", index, KEY, plain)
    verify(snapshot, "testing", plain)
    check_dates(plain, datetime.now(timezone.utc))
    records = inventory(index)
    files = {path.relative_to(snapshot).as_posix(): path for path in
             [index / name for name in ("InRelease", "Release", "Release.gpg",
                                        "main/binary-amd64/Packages", "main/binary-amd64/Packages.gz")]}
    for record in records.values():
        files[record["filename"]] = snapshot / record["filename"]
    return files, records


def handler(files):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 30

        def finish(self):
            super().finish()
            # Send TLS close_notify before socketserver shuts down the socket.
            if isinstance(self.connection, ssl.SSLSocket):
                self.connection.settimeout(2)
                try:
                    self.connection.unwrap().close()
                except OSError:
                    pass

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            file = files.get(path.removeprefix("/channels/testing/"))
            if not path.startswith("/channels/testing/") or file is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(file.stat().st_size))
            self.end_headers()
            if self.command == "GET":
                with file.open("rb") as stream:
                    shutil.copyfileobj(stream, self.wfile)

        do_HEAD = do_GET
    return Handler


def apt_check(scratch, records):
    source = scratch / "testing.sources"
    source.write_text(f"Types: deb\nURIs: https://{HOST}:{PORT}/channels/testing\nSuites: testing\n"
                      f"Components: main\nArchitectures: amd64\nSigned-By: {KEY}\nCheck-Valid-Until: yes\n")
    (scratch / "lists/partial").mkdir(parents=True)
    (scratch / "archives/partial").mkdir(parents=True)
    (scratch / "status").touch()
    config = scratch / "apt.conf"
    empty = scratch / "empty"
    empty.mkdir()
    config.write_text(f'Dir::Etc::Parts "{empty}/";\nDir::Etc::main "/dev/null";\n')
    env = {**os.environ, "APT_CONFIG": str(config)}
    opts = ["Dir::Etc::sourcelist=" + str(source), f"Dir::Etc::sourceparts={empty}/",
            f"Dir::State::lists={scratch}/lists/", f"Dir::State::status={scratch}/status",
            f"Dir::Cache::archives={scratch}/archives/", "Dir::Cache::pkgcache=", "Dir::Cache::srcpkgcache=",
            "Dir::Etc::preferences=/dev/null", f"Dir::Etc::preferencesparts={empty}/",
            "Acquire::https::Proxy=DIRECT", "Acquire::https::CAInfo=" + str(CERT),
            "Acquire::https::Verify-Peer=true", "Acquire::https::Verify-Host=true",
            "Acquire::AllowInsecureRepositories=false", "APT::Update::Error-Mode=any"]
    apt = ["apt-get"] + [item for opt in opts for item in ("-o", opt)]
    run(*apt, "update", env=env, cwd=scratch)
    pkg = records["driftlark-utils"]
    run(*apt, "download", "driftlark-utils=" + pkg["version"], env=env, cwd=scratch)
    package, = scratch.glob("*.deb")
    require(hashlib.sha256(package.read_bytes()).hexdigest() == pkg["sha256"], "download hash mismatch")
    print("APT verified driftlark-utils", pkg["version"], "without installing it")


def serve(check):
    snapshot = (PUBLIC / "channels/testing").resolve(strict=True)
    require(snapshot.parent == PUBLIC / "snapshots", "unexpected testing target")
    with tempfile.TemporaryDirectory(dir=LAB) as tmp:
        scratch = Path(tmp)
        files, records = verified_files(snapshot, scratch)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(CERT, SECRET)
        with http.server.ThreadingHTTPServer((HOST, PORT), handler(files)) as server:
            server.socket = tls.wrap_socket(server.socket, server_side=True)
            print(f"Serving {snapshot.name} at https://{HOST}:{PORT}/channels/testing", flush=True)
            if not check:
                server.serve_forever()
                return
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                apt_check(scratch, records)
            finally:
                server.shutdown()
                thread.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "publish", "check", "serve"))
    parser.add_argument("--from-build", choices=("packages", "iso", "full", "combined", "signed"))
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or os.geteuid() == 0:
        parser.error("run as the Debian builder user")
    os.umask(0o077)
    LAB.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not LAB.is_symlink() and LAB.stat().st_uid == os.getuid() and not LAB.stat().st_mode & 0o077,
            "use a private test directory")
    os.environ["GNUPGHOME"] = str(GNUPG)
    os.environ.pop("SOURCE_DATE_EPOCH", None)
    if args.action == "init":
        initialize()
    elif args.action == "publish" and args.from_build in ("combined", "signed"):
        publish_combined(HOME / "out" / ("latest-signed" if args.from_build == "signed" else "latest-kernel"))
    elif args.action == "publish":
        publish(HOME / "out" / ("latest-" + args.from_build) if args.from_build else HOME / "seed")
    else:
        serve(args.action == "check")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"LarkRepo: {exc}")
