"""Disk space: how much C: has free, how much of WSL's disk file is empty inside, and the scratch nobody has touched."""
import json
import shutil
import subprocess
import threading
import time
from math import inf
from pathlib import Path

WINDOWS = Path("/mnt/c")
WSL_FILES = "Users/*/AppData/Local/wsl/*/ext4.vhdx"
GB = 2**30
LEVELS, REARM, AWAY_EVERY = (50, 20, 5), 10, 60
HOMES, DAY = Path("/home"), 86400
OLD_DAYS, LISTED_GB = 14, 0.1


def free():
    return shutil.disk_usage(WINDOWS).free / GB


def returnable():
    """GB that compacting WSL's disk file would give back to C:, or None when it is not clear which file is this one."""
    files = list(WINDOWS.glob(WSL_FILES))
    return max(0, files[0].stat().st_size - shutil.disk_usage("/").used) / GB if len(files) == 1 else None


def warning(state, away):
    """The line to show when C: first falls below a level, else None. A level is told again only after C: has risen
    REARM GB above it. While `away()` it is held, asked at most every AWAY_EVERY seconds. Nothing off WSL."""
    if not WINDOWS.is_dir():
        return None
    now = free()
    below, told = min((level for level in LEVELS if now < level), default=inf), state.get("told", inf)
    if now >= told + REARM:
        state["told"] = below
        return None
    if below >= told:
        return None
    if time.time() < state.get("next", 0):
        return None
    if away():
        state["next"] = time.time() + AWAY_EVERY
        return None
    state["told"] = below
    back = returnable()
    return f"C: has {now:.0f} GB free." + (f" Compacting WSL would give back about {back:.0f} GB." if back else "")


def measure(out):
    """Write each item of every ~/scratch, and of the temp folder in it, with its size and the latest change to anything
    inside it. Takes minutes. The temp folder is always in use, so its items are measured one by one, and first: du
    counts a file once, under the first folder given."""
    roots = [str(p) for p in (*HOMES.glob("*/scratch/tmp"), *HOMES.glob("*/scratch"))]
    if not roots:
        return
    found = subprocess.run(["nice", "-n", "19", "du", "-axk0", "--max-depth=1", "--time", "--time-style=+%s", *roots],
                           capture_output=True, text=True, errors="surrogateescape").stdout
    rows = [line.split("\t", 2) for line in found.split("\0") if line]
    new = out.with_suffix(".new")
    new.write_text(json.dumps([{"path": path, "gb": int(kb) * 1024 / GB, "changed": int(at)}
                               for kb, at, path in rows if path not in roots]), encoding="utf-8")
    new.replace(out)


def measure_daily(out, state):
    """Start `measure` in the background when the last one is over a day old."""
    last = max(out.stat().st_mtime if out.is_file() else 0, state.get("measured", 0))
    if time.time() - last > DAY:
        state["measured"] = time.time()
        threading.Thread(target=measure, args=(out,), daemon=True).start()


def leftovers(out):
    """(the old items big enough to list, biggest first; the GB and the count of the smaller old ones)."""
    old = [row for row in json.loads(out.read_text(encoding="utf-8"))
           if time.time() - row["changed"] > OLD_DAYS * DAY and Path(row["path"]).exists()]
    small = [row["gb"] for row in old if row["gb"] < LISTED_GB]
    return sorted((row for row in old if row["gb"] >= LISTED_GB), key=lambda row: -row["gb"]), sum(small), len(small)
