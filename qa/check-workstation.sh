#!/bin/bash
# Explicit, non-root smoke test. This never installs packages or updates the system.
set -euo pipefail
[[ $EUID != 0 && $(uname -s) == Linux ]]
for tool in git bwrap systemd-run python3; do command -v "$tool" >/dev/null; done
repo=$(cd -- "$(dirname "$0")/.." && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp/home" GIT_CONFIG_NOSYSTEM=1 PYTHONDONTWRITEBYTECODE=1
mkdir "$HOME" "$tmp/repo"
ln -s "$repo/system/updates.py" "$tmp/lark"
lark() { python3 -B "$tmp/lark" "$@"; }
lark perf | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["totalMiB"] > 0 and "pressure10" in d'
cd "$tmp/repo"
git init -q
echo original > example.txt
echo dummy > .env
cat > agent.py <<'PY'
import os
from pathlib import Path
import socket
assert Path.cwd() == Path("/work")
assert not Path(".env").exists() and not Path(".git").exists()
assert "LARK_TEST_SECRET" not in os.environ
assert not Path("/etc/passwd").exists()
assert not Path("/run/user").exists()
assert all(name == "lo" for _,name in socket.if_nameindex())
assert Path("example.txt").read_text().strip() == "original"
Path("example.txt").write_text("changed\n")
PY
printf '%s\n' '[tasks]' 'test = ["grep", "-qx", "changed", "example.txt"]' > .lark.toml
git add -f example.txt .env agent.py .lark.toml
git -c user.name=Test -c user.email=test@localhost commit -qm fixture
export LARK_TEST_SECRET=dummy
lark dev run -- /usr/bin/python3 -c '
from pathlib import Path
path = next(row[3:] for row in Path("/proc/self/cgroup").read_text().splitlines() if row.startswith("0::"))
group = Path("/sys/fs/cgroup") / path.lstrip("/")
for name in ("memory.max", "memory.high", "cpu.max", "pids.max"):
    assert (group / name).read_text().split()[0] != "max", name
'
lark agent start smoke
lark agent run smoke -- /usr/bin/python3 agent.py
grep -qx original example.txt
lark agent stat smoke
lark agent test smoke
lark agent status smoke
lark agent apply smoke --require-tested
grep -qx original example.txt
lark agent apply smoke --require-tested --confirm
grep -qx changed example.txt
lark agent drop smoke --confirm
echo "Workstation smoke test passed."
