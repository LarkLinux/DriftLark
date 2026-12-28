"""On-demand resource budgets, CPU preferences and driver inventory."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

import repository

SYS = Path("/sys")
PROC = Path("/proc")
ZRAM = Path("/etc/systemd/zram-generator.conf.d/90-larkmemory.conf")
HEADER = "# Managed by LarkMemory\n"
PROFILES = {"eco": ("power", "balance_power"), "balanced": ("balance_performance", "balance_power"),
            "performance": ("performance",)}
ENV = {"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}


def value(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def battery():
    supplies = list((SYS / "class/power_supply").glob("*"))
    return (any(value(p / "status") == "Discharging" for p in supplies)
            and not any(value(p / "online") == "1" for p in supplies))


def budget(cpus, available, on_battery, pressure):
    # Reserve capacity for the editor and the rest of the desktop.
    reserve = max(384, min(2048, available // 3))
    memory = max(0, available - reserve)
    jobs = max(1, min(cpus - 1, memory // 768))
    if on_battery:
        jobs = min(jobs, max(1, cpus // 2))
    if pressure >= 5:
        jobs = 1
        memory = memory // 2
    return dict(jobs=jobs, memoryMiB=memory, ready=memory >= 256,
                onBattery=on_battery, pressure10=pressure)


def meminfo():
    return {k: int(n) // 1024 for k, n in re.findall(
        r"^(\w+):\s+(\d+) kB", (PROC / "meminfo").read_text(), re.M)}


def pressure10(kind):
    match = re.search(r"^some avg10=(\d+(?:\.\d+)?)", value(PROC / "pressure" / kind), re.M)
    return float(match[1]) if match else None


def memory_load():
    return meminfo()["MemAvailable"], pressure10("memory") or 0


def effective_limits(cpus, available):
    """Respect nested cgroup v2 quotas as well as process affinity."""
    root = SYS / "fs/cgroup"
    for line in value(PROC / "self/cgroup").splitlines():
        if not line.startswith("0::/"):
            continue
        rel = Path(line[4:])
        if rel.anchor or ".." in rel.parts:
            break
        group = root
        for part in rel.parts:
            group = group / part
            quota = value(group / "cpu.max").split()
            if len(quota) == 2 and all(n.isdecimal() for n in quota) and int(quota[1]):
                cpus = min(cpus, max(1, int(quota[0]) // int(quota[1])))
            limits = [v for name in ("memory.max", "memory.high")
                      if (v := value(group / name)).isdecimal()]
            if limits:
                used = value(group / "memory.current")
                if used.isdecimal():
                    room = max(0, min(map(int, limits)) - int(used))
                    available = min(available, room // 2**20)
        break
    return cpus, available


def task_budget(load=None):
    available, pressure = memory_load() if load is None else load
    cpus, room = effective_limits(len(os.sched_getaffinity(0)), available)
    return dict(budget(cpus, room, battery(), pressure), usableMiB=room, cpuCount=cpus)


def memory():
    fields = meminfo()
    available = fields["MemAvailable"]
    capacity = original = allocated = 0
    measured = False
    for device in (SYS / "block").glob("zram[0-9]*"):
        capacity += int(value(device / "disksize") or 0)
        stats = value(device / "mm_stat").split()
        if len(stats) >= 3 and stats[0].isdecimal() and stats[2].isdecimal():
            original += int(stats[0])
            allocated += int(stats[2])
            measured = True
    return dict(totalMiB=fields["MemTotal"], availableMiB=available,
                swapUsedMiB=fields.get("SwapTotal", 0) - fields.get("SwapFree", 0),
                zramMiB=capacity // 2**20,
                zramAllocatedMiB=allocated // 2**20 if measured else None,
                zramDataMiB=original // 2**20 if measured else None,
                nextBoot=value(ZRAM) or "distribution default",
                budget=task_budget((available, pressure10("memory") or 0)))


def performance():
    """One local snapshot. Never start a sampler or enumerate user processes."""
    data = memory()
    data["pressure10"] = {k: pressure10(k) for k in ("cpu", "memory", "io")}
    data["slicesMiB"] = {}
    for name in ("system.slice", "user.slice"):
        size = value(SYS / "fs/cgroup" / name / "memory.current")
        data["slicesMiB"][name] = int(size) // 2**20 if size.isdecimal() else None
    data["userspaceBootMs"] = None
    try:
        result = subprocess.run(["/usr/bin/systemctl", "show",
                                 "--property=UserspaceTimestampMonotonic,FinishTimestampMonotonic"],
                                text=True, capture_output=True, timeout=3, env=ENV)
        times = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        start = int(times["UserspaceTimestampMonotonic"])
        end = int(times["FinishTimestampMonotonic"])
        if not result.returncode and 0 < start < end:
            data["userspaceBootMs"] = (end - start) // 1000
    except (OSError, subprocess.TimeoutExpired, KeyError, ValueError):
        pass
    return data


def configure_memory(profile):
    # Only change the next boot. Never force swapoff on a running workstation.
    if ZRAM.is_symlink() or (ZRAM.exists() and not ZRAM.read_text().startswith(HEADER)):
        raise ValueError("unmanaged ZRAM settings")
    sizes = {"compact": "min(ram / 4, 2048)", "adaptive": "min(ram / 2, 4096)",
             "development": "min(ram * 3 / 4, 8192)"}
    if profile == "default":
        ZRAM.unlink(missing_ok=True)
    else:
        ZRAM.parent.mkdir(mode=0o755, exist_ok=True)
        repository.replace(ZRAM, HEADER + "[zram0]\nzram-size = " + sizes[profile] + "\n")
    return {"nextBoot": profile, "rebooted": False}


def power(profile=None):
    policies = sorted((SYS / "devices/system/cpu/cpufreq").glob("policy[0-9]*"))
    changes, report = [], {}
    for folder in policies:
        path = folder / "energy_performance_preference"
        old = value(path)
        choices = value(folder / "energy_performance_available_preferences").split()
        report[folder.name] = dict(driver=value(folder / "scaling_driver"),
                                   preference=old, choices=choices)
        if profile:
            target = next((v for v in PROFILES[profile] if v in choices), None)
            if not target or not old:
                raise ValueError("requested CPU preference unavailable on " + folder.name)
            changes.append((path, old, target))
    if profile and not changes:
        raise ValueError("CPU preferences are unavailable on this machine")
    written = []
    try:
        for path, old, target in changes:
            if old != target:
                path.write_text(target + "\n")
                written.append((path, old))
                if value(path) != target:
                    raise ValueError("CPU preference was not applied")
    except (ValueError, OSError):
        failed = []
        for path, old in reversed(written):
            try:
                path.write_text(old + "\n")
            except OSError:
                failed.append(str(path))
        if failed:
            raise ValueError("could not restore " + ", ".join(failed))
        raise
    return power() if profile else {"onBattery": battery(), "policies": report}


FIRMWARE = {"amdgpu": "firmware-amd-graphics", "radeon": "firmware-amd-graphics",
            "i915": "firmware-intel-graphics", "xe": "firmware-intel-graphics",
            "iwlwifi": "firmware-iwlwifi", "r8169": "firmware-realtek",
            "rtw": "firmware-realtek", "rtl": "firmware-realtek",
            "ath": "firmware-atheros", "mt7": "firmware-mediatek",
            "btintel": "firmware-iwlwifi", "btrtl": "firmware-realtek"}


def drivers(release):
    if not re.fullmatch(r"[0-9][a-zA-Z0-9.+~-]*", release) or not (Path("/lib/modules") / release).is_dir():
        raise ValueError("select an installed kernel")
    devices, packages = [], set()
    for bus in ("pci", "usb"):
        for device in sorted((SYS / "bus" / bus / "devices").glob("*")):
            kind = value(device / "class")[:4] if bus == "pci" else value(device / "bInterfaceClass")
            if kind not in ("0x02", "0x03", "0x04", "0x0d", "e0", "02", "ff"):
                continue
            alias = value(device / "modalias")
            if not alias:
                continue
            driver = (device / "driver").resolve().name if (device / "driver").exists() else None
            result = subprocess.run(["/usr/sbin/modprobe", "--set-version", release, "--resolve-alias", alias],
                                    env=ENV, capture_output=True, timeout=5, text=True)
            modules = result.stdout.split() if result.returncode == 0 else []
            vendor = value(device / "vendor") if bus == "pci" else value(device.resolve().parent / "idVendor")
            hints = {pkg for mod in modules + ([driver] if driver else [])
                     for prefix, pkg in FIRMWARE.items() if mod.startswith(prefix)}
            if bus == "usb" and kind == "e0":
                bluetooth = {"8087": "firmware-iwlwifi", "0bda": "firmware-realtek",
                             "0e8d": "firmware-mediatek", "0cf3": "firmware-atheros"}
                if vendor in bluetooth:
                    hints.add(bluetooth[vendor])
            brand = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel",
                     "0x10ec": "Realtek", "0x14c3": "MediaTek"}.get(vendor)
            packages.update(hints)
            devices.append(dict(bus=bus, address=device.name, vendor=vendor, brand=brand,
                                boundNow=driver, candidates=modules, firmwareHints=sorted(hints),
                                needsReview=not modules, queryFailed=result.returncode != 0))
    cpu = value(Path("/proc/cpuinfo"))
    for vendor, pkg in (("GenuineIntel", "intel-microcode"), ("AuthenticAMD", "amd64-microcode")):
        if vendor in cpu:
            packages.add(pkg)
    status = {}
    for pkg in sorted(packages):
        result = subprocess.run(["/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status}", pkg],
                                capture_output=True, text=True, env=ENV, timeout=5)
        status[pkg] = result.returncode == 0 and result.stdout == "installed"
    return {"kernel": release, "devices": devices, "installed": status}


def cli(tool, argv, api):
    parser = argparse.ArgumentParser(prog="lark " + tool, allow_abbrev=False)
    if tool == "perf":
        parser.parse_args(argv)
        result = performance()
    elif tool == "drivers":
        parser.add_argument("--kernel", default=os.uname().release)
        result = drivers(parser.parse_args(argv).kernel)
    else:
        choices = list(PROFILES) if tool == "power" else ["compact", "adaptive", "development", "default"]
        parser.add_argument("profile", nargs="?", choices=choices)
        parser.add_argument("--confirm", action="store_true")
        args = parser.parse_args(argv)
        if not args.profile:
            result = memory() if tool == "memory" else power()
        elif not args.confirm or os.geteuid() != 0:
            raise ValueError("profile changes require sudo and --confirm")
        else:
            with api.lock():
                result = configure_memory(args.profile) if tool == "memory" else power(args.profile)
    print(json.dumps(result, indent=2))
    return 0
