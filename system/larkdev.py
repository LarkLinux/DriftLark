"""Development commands. Nothing in the repository is executed during discovery."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from larkresources import task_budget

STACKS = (("CMakeLists.txt", "cmake", ["ctest", "--test-dir", "build"]),
          ("Cargo.toml", "cargo", ["cargo", "test"]),
          ("pyproject.toml", "python3", ["python3", "-m", "unittest", "discover"]),
          ("package.json", "npm", ["npm", "test"]),
          ("go.mod", "go", ["go", "test", "./..."]),
          ("Makefile", "make", ["make", "test"]))
STORE = Path.home() / ".local/state/driftlark/agents"
GIT = "/usr/bin/git"
LIMIT = 256 * 1024**2


def discover(root):
    return [{"manifest": marker, "tool": tool, "available": bool(shutil.which(tool)),
             "test": test} for marker, tool, test in STACKS if (root / marker).is_file()]


TOOL_PACKAGES = {"cmake": ["cmake", "build-essential"], "make": ["build-essential"],
                 "cargo": ["cargo", "rustc"], "go": ["golang-go"],
                 "python3": ["python3", "python3-venv"], "npm": ["nodejs", "npm"]}


def tasks(root):
    path = root / ".lark.toml"
    if path.is_symlink():
        raise ValueError("refusing linked task file")
    if not path.exists():
        return {}
    if not path.is_file() or path.stat().st_size > 32768:
        raise ValueError("invalid task file")
    import tomllib
    config = tomllib.loads(path.read_text(encoding="utf-8"))
    commands = config.get("tasks")
    if set(config) != {"tasks"} or not isinstance(commands, dict) or not 1 <= len(commands) <= 32:
        raise ValueError("expected a [tasks] table with 1 to 32 commands")
    for key, cmd in commands.items():
        if (not re.fullmatch("[a-z][a-z0-9_-]{0,31}", key)
                or not isinstance(cmd, list) or not 1 <= len(cmd) <= 64
                or not all(isinstance(a, str) and a.isprintable() for a in cmd)
                or not cmd[0] or cmd[0].startswith("-")):
            raise ValueError("tasks must be named argument arrays")
    return commands


def test_command(root, tool=None):
    if not tool:
        default = tasks(root).get("test")
        if default:
            return default
    selected = [s for s in discover(root) if not tool or s["tool"] == tool]
    if len(selected) != 1:
        raise ValueError("select one manifest with --tool or define tasks.test in .lark.toml")
    return selected[0]["test"]


def init_tasks(root, tool):
    if tool:
        if tool not in TOOL_PACKAGES:
            raise ValueError("choose a supported tool: " + ", ".join(TOOL_PACKAGES))
        cmd = next(command for _, name, command in STACKS if tool == name)
    else:
        cmd = test_command(root)
    with (root / ".lark.toml").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("[tasks]\ntest = " + json.dumps(cmd) + "\n")
    return {"created": ".lark.toml", "test": cmd}


def excluded(path):
    return any(part.lower() in (".git", ".ssh", ".gnupg", ".aws", ".npmrc", ".netrc",
                                "id_rsa", "id_ed25519", "id_ecdsa", "credentials.json")
               or part.lower().startswith(".env")
               or part.lower().endswith((".key", ".pem", ".p12", ".pfx"))
               for part in path.parts)


def location(name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}", name):
        raise ValueError("use a short session name with letters, numbers, - or _")
    path = STORE / name
    if STORE.is_symlink() or path.is_symlink() or any((path / p).is_symlink() for p in ("work", "base")):
        raise ValueError("unexpected workspace link")
    return path


def export_tree(archive, base):
    size = count = skipped = 0
    for member in archive:
        path = Path(member.name)
        if path.is_absolute() or ".." in path.parts or "\\" in member.name:
            raise ValueError("invalid archive path")
        if member.isdir():
            continue
        if not member.isfile() or not path.parts or excluded(path):
            skipped += 1
            continue
        size += member.size
        count += 1
        if size > LIMIT or count > 30000:
            raise ValueError("agent input exceeds 256 MiB or 30000 files")
        target = base / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.extractfile(member) as src, target.open("xb") as out:
            shutil.copyfileobj(src, out)
        target.chmod(0o755 if member.mode & 0o111 else 0o644)
    return dict(bytes=size, files=count, skipped=skipped)


def start(name):
    import tarfile
    dest = location(name)
    if dest.exists():
        raise ValueError("session already exists")
    commit = subprocess.check_output([GIT, "rev-parse", "--verify", "HEAD^{commit}"], text=True).strip()
    if not re.fullmatch("[a-f0-9]{40,64}", commit):
        raise ValueError("invalid Git commit")
    root = subprocess.check_output([GIT, "rev-parse", "--show-toplevel"], text=True).strip()
    STORE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        stage = Path(tmp)
        base = stage / "base"
        base.mkdir()
        with subprocess.Popen([GIT, "-C", root, "-c", "core.autocrlf=false", "archive", "--format=tar", commit],
                              stdout=subprocess.PIPE) as proc:
            with proc.stdout as stream, tarfile.open(fileobj=stream, mode="r|") as archive:
                stats = export_tree(archive, base)
            if proc.wait():
                raise ValueError("Git export failed")
        if shutil.disk_usage(stage).free < stats["bytes"] + 128 * 1024**2:
            raise ValueError("insufficient disk space for session")
        shutil.copytree(base, stage / "work")
        info = dict(name=name, commit=commit, source=root, **stats)
        (stage / "session.json").write_text(json.dumps(info))
        stage.rename(dest)
    return dict(info, path=str(dest / "work"))


def limits(budget):
    if not budget["ready"]:
        raise ValueError("not enough available RAM; retry after closing other tasks")
    jobs, cap = budget["jobs"], budget["memoryMiB"]
    return ["/usr/bin/systemd-run", "--user", "--scope", "--slice=driftlark.slice", "--quiet", "--collect", "--expand-environment=no",
            "-p", f"MemoryHigh={cap * 4 // 5}M", "-p", f"MemoryMax={cap}M",
            "-p", f"CPUQuota={jobs * 100}%", "-p", "TasksMax=256", "--"]


def variables(jobs):
    return {"CMAKE_BUILD_PARALLEL_LEVEL": str(jobs), "CARGO_BUILD_JOBS": str(jobs),
            "GOMAXPROCS": str(jobs), "OMP_NUM_THREADS": str(jobs),
            "OPENBLAS_NUM_THREADS": str(jobs), "MAKEFLAGS": f"-j{jobs}"}


def sandbox(work, command, jobs):
    args = ["/usr/bin/bwrap", "--die-with-parent", "--new-session", "--unshare-all", "--unshare-user",
            "--disable-userns", "--cap-drop", "ALL", "--clearenv", "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--dir", "/home/agent", "--bind", str(work), "/work",
            "--chdir", "/work"]
    for key, val in dict(variables(jobs), PATH="/usr/bin:/bin", HOME="/home/agent", LANG="C.UTF-8",
                         PYTHONDONTWRITEBYTECODE="1", CARGO_TARGET_DIR="/tmp/target").items():
        args.extend(["--setenv", key, val])
    return args + ["--", *command]


def execute(command, work=None):
    if command[:1] == ["--"]:
        command = command[1:]
    if not command or command[0].startswith("-"):
        raise ValueError("supply a command after --")
    if os.geteuid() == 0:
        raise PermissionError("run as an ordinary user")
    budget = task_budget()
    scope = limits(budget)
    if work is None:
        return subprocess.run(scope + command, env={**os.environ, **variables(budget["jobs"])}).returncode
    if not work.is_dir() or work.is_symlink():
        raise ValueError("missing working copy")
    if not Path("/usr/bin/bwrap").is_file():
        raise ValueError("bubblewrap is required for offline agent sessions")
    return subprocess.run(scope + sandbox(work, command, budget["jobs"]),
                          stdin=subprocess.DEVNULL).returncode


def patch_command(stat=False):
    return [GIT, "diff", "--no-index", "--no-ext-diff", "--no-textconv", "--no-color",
            "--stat" if stat else "--binary", "--", "base", "work"]


def git_env(path):
    env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CEILING_DIRECTORIES": str(path.parent)}
    if os.name == "nt":
        env.update(SystemRoot=os.environ["SystemRoot"], PATH=os.environ["PATH"])
    return env


def changes(path):
    import hashlib

    def index(folder):
        result = {}
        for entry in folder.rglob("*"):
            if entry.is_file():
                with entry.open("rb") as handle:
                    result[entry.relative_to(folder).as_posix()] = (
                        entry.stat().st_mode & 0o111, hashlib.file_digest(handle, "sha256").digest())
        return result

    validate_tree(path)
    base, work = index(path / "base"), index(path / "work")
    return {name: work.get(name) for name in base.keys() | work.keys()
            if base.get(name) != work.get(name)}


def compare(left, right):
    if left == right:
        raise ValueError("select two different sessions")
    first, second = [json.loads((path / "session.json").read_text()) for path in (left, right)]
    if (first["source"], first["commit"]) != (second["source"], second["commit"]):
        raise ValueError("sessions must start at the same commit in the same project")
    a, b = changes(left), changes(right)
    both = a.keys() & b.keys()
    return {"commit": first["commit"], "left": left.name, "right": right.name,
            "leftOnly": sorted(a.keys() - b.keys()), "rightOnly": sorted(b.keys() - a.keys()),
            "sameChange": sorted(key for key in both if a[key] == b[key]),
            "reviewTogether": sorted(key for key in both if a[key] != b[key])}


def validate_tree(path):
    # Reject special files, links, embedded repositories and oversized changes before diffing.
    for name in ("base", "work"):
        folder = path / name
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError("missing session")
        size = 0
        for index, item in enumerate(folder.rglob("*")):
            if (item.is_symlink() or excluded(Path(item.name)) or
                    not (item.is_file() or item.is_dir())):
                raise ValueError("unsupported file in session")
            size += item.stat().st_size if item.is_file() else 0
            if size > LIMIT or index >= 60000:
                raise ValueError("session too large to review")


def patch_id(path):
    import hashlib
    with tempfile.TemporaryFile() as fp:
        code = subprocess.run(patch_command(), cwd=path, env=git_env(path), stdout=fp).returncode
        if code not in (0, 1):
            raise ValueError("cannot fingerprint session")
        fp.seek(0)
        return hashlib.file_digest(fp, "sha256").hexdigest()


def test_session(path, tool=None):
    # Use the committed task definition. Build products never enter the reviewed patch.
    validate_tree(path)
    cmd = test_command(path / "base", tool)
    before = patch_id(path)
    needed = sum(f.stat().st_size for f in (path / "work").rglob("*") if f.is_file())
    if shutil.disk_usage(path).free < needed + 128 * 1024**2:
        raise ValueError("insufficient disk space for a disposable test copy")
    record = path / "test.json"
    record.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=path) as tmp:
        folder = Path(tmp) / "work"
        shutil.copytree(path / "work", folder)
        rc = execute(cmd, folder)
    validate_tree(path)
    if patch_id(path) != before:
        raise ValueError("workspace changed during testing")
    result = {"command": cmd, "exitCode": rc, "patch": before}
    with record.open("x", encoding="utf-8") as stream:
        json.dump(result, stream)
    print(json.dumps(result))
    return rc if rc >= 0 else 128 - rc


def test_report(path):
    file = path / "test.json"
    if not file.is_file() or file.is_symlink():
        return None
    data = json.loads(file.read_text(encoding="utf-8"))
    return dict(data, current=data["patch"] == patch_id(path))


def review(path, action, confirm=False, require_tested=False):
    validate_tree(path)
    env = git_env(path)
    if action != "apply":
        rc = subprocess.run(patch_command(action == "stat"), cwd=path, env=env).returncode
        return 0 if rc == 1 else rc
    info = json.loads((path / "session.json").read_text())
    root = Path.cwd().resolve()
    if root != Path(info["source"]).resolve():
        raise ValueError("run apply in the original project root")
    def git(*args):
        return subprocess.check_output([GIT, *args], cwd=root, env=env)
    if git("rev-parse", "HEAD").decode().strip() != info["commit"] or git("status", "--porcelain"):
        raise ValueError("original project changed; review the patch manually")
    with tempfile.TemporaryFile() as fp:
        code = subprocess.run(patch_command(), cwd=path, env=env, stdout=fp).returncode
        if not code:
            return 0
        if code != 1:
            raise ValueError("cannot read workspace changes")
        if require_tested:
            import hashlib
            record = path / "test.json"
            if not record.is_file() or record.is_symlink():
                raise ValueError("run lark agent test first")
            result = json.loads(record.read_text(encoding="utf-8"))
            fp.seek(0)
            if result["exitCode"] != 0 or result["patch"] != hashlib.file_digest(fp, "sha256").hexdigest():
                raise ValueError("current patch has no passing test; rerun lark agent test")
        for mode in (["--check", "--apply"] if confirm else ["--check"]):
            fp.seek(0)
            subprocess.run([GIT, "apply", "-p2", mode, "-"], cwd=root, env=env, stdin=fp, check=True)
    print("Applied to working tree" if confirm else "Patch applies cleanly. Use --confirm after review.")
    return 0


def cli(tool, argv):
    parser = argparse.ArgumentParser(prog="lark " + tool, allow_abbrev=False)
    ops = parser.add_subparsers(dest="action", required=tool == "agent")
    run = ops.add_parser("run")
    if tool == "agent":
        ops.add_parser("list")
        ops.add_parser("models")
        for mode in ("ask", "edit"):
            change = ops.add_parser(mode, allow_abbrev=False)
            change.add_argument("name")
            change.add_argument("--model", required=True)
            change.add_argument("--file", required=True, help="one session file, up to 16 KiB")
            change.add_argument("--prompt", required=True, help="task text or - to read from stdin")
        check = ops.add_parser("test", allow_abbrev=False)
        check.add_argument("name")
        check.add_argument("--tool")
        ops.add_parser("status").add_argument("name")
        ops.add_parser("compare").add_argument("names", nargs=2)
        for action in ("start", "stat", "diff", "apply", "drop"):
            cmd = ops.add_parser(action, allow_abbrev=False)
            cmd.add_argument("name")
            if action == "apply":
                cmd.add_argument("--require-tested", action="store_true")
                cmd.add_argument("--confirm", action="store_true")
            if action == "drop":
                cmd.add_argument("--confirm", action="store_true", required=True)
        run.add_argument("name")
    else:
        ops.add_parser("doctor")
        ops.add_parser("init").add_argument("--tool")
        ops.add_parser("task").add_argument("name")
        ops.add_parser("test").add_argument("--tool")
    run.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if tool == "dev":
        if args.action == "run":
            return execute(args.command)
        root = Path.cwd()
        if args.action == "test":
            return execute(test_command(root, args.tool))
        if args.action == "task":
            command = tasks(root).get(args.name)
            if not command:
                raise ValueError("unknown task; run lark dev to list tasks")
            return execute(command)
        if args.action == "init":
            data = init_tasks(root, args.tool)
        else:
            stacks = discover(root)
            missing = {p for s in stacks if not s["available"] for p in TOOL_PACKAGES[s["tool"]]}
            data = {"projects": stacks, "tasks": tasks(root), "budget": task_budget(),
                    "suggestedPackages": sorted(missing),
                    "tools": {p: bool(shutil.which(p)) for p in ("git", "systemd-run", "bwrap", "ollama")}}
    elif os.geteuid() == 0:
        raise PermissionError("use a personal account for agent sessions")
    elif args.action == "models":
        import larkagent
        data = larkagent.models()
    elif args.action == "compare":
        import contextlib
        import fcntl
        with contextlib.ExitStack() as stack:
            left, right = map(location, args.names)
            for session in (left, right):
                handle = stack.enter_context((session / "session.json").open())
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
            data = compare(left, right)
    elif args.action == "list":
        data = [json.loads(p.read_text()) for p in sorted(STORE.glob("*/session.json"))
                if not p.parent.is_symlink() and not p.is_symlink()]
    elif args.action == "start":
        data = start(args.name)
    else:
        import fcntl
        path = location(args.name)
        if not (path / "session.json").is_file() or (path / "session.json").is_symlink():
            raise ValueError("unknown session")
        with (path / "session.json").open() as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.action == "run":
                return execute(args.command, path / "work")
            if args.action == "drop":
                if json.load(handle)["name"] != args.name:
                    raise ValueError("session mismatch")
                shutil.rmtree(path)
                return 0
            if args.action == "test":
                return test_session(path, args.tool)
            if args.action == "status":
                changed = sorted(changes(path))
                data = {"session": json.load(handle), "test": test_report(path), "changed": changed}
            elif args.action in ("ask", "edit"):
                import larkagent
                validate_tree(path)
                if excluded(Path(args.file)):
                    raise ValueError("excluded session file")
                prompt = sys.stdin.read(4097) if args.prompt == "-" else args.prompt
                operation = larkagent.edit if args.action == "edit" else larkagent.ask
                data = operation(path / "work", args.file, args.model, prompt)
            else:
                return review(path, args.action, getattr(args, "confirm", False),
                              getattr(args, "require_tested", False))
    print(json.dumps(data, indent=2))
    return 0
