"""Sample Linux idle metrics. Run as the desktop user, with stdout redirected."""
import json
import os
from pathlib import Path
from statistics import median
import time


def cpu():
    values = [int(n) for n in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]
    return sum(values), values[3] + values[4]


def sample():
    mem = {line.split(':')[0]: int(line.split()[1])
           for line in Path('/proc/meminfo').read_text().splitlines()}
    pids = list(Path('/proc').glob('[0-9]*'))
    glass = 0
    for pid in pids:
        try:
            if b'/driftlark/glass/main.py' in (pid/'cmdline').read_bytes():
                for line in (pid/'smaps_rollup').read_text().splitlines():
                    if line.startswith('Pss:'):
                        glass += int(line.split()[1])
        except OSError:
            continue
    return dict(used_mib=(mem['MemTotal']-mem['MemAvailable'])/1024,
                swap_mib=(mem['SwapTotal']-mem['SwapFree'])/1024,
                processes=len(pids), glass_pss_mib=glass/1024)


if __name__ == '__main__':
    time.sleep(25)
    start, idle = cpu()
    rows = []
    for _ in range(15):
        time.sleep(2)
        rows.append(sample())
    end, rest = cpu()
    print(json.dumps(dict(cpu_percent=round(100*(1-(rest-idle)/(end-start)),3),
                          cpus=os.cpu_count(), median={key:median(r[key] for r in rows)
                          for key in rows[0]}, samples=rows), indent=2))
