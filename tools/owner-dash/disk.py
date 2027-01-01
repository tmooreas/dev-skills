"""Windows disk space as WSL sees it: how much C: has free, and how much of WSL's disk file is empty inside."""
import shutil
from math import inf
from pathlib import Path

WINDOWS = Path("/mnt/c")
WSL_FILES = "Users/*/AppData/Local/wsl/*/ext4.vhdx"
GB = 2**30
LEVELS, REARM = (50, 20), 10


def free():
    return shutil.disk_usage(WINDOWS).free / GB


def returnable():
    """GB that compacting WSL's disk file would give back to C:, or None when it is not clear which file is this one."""
    files = list(WINDOWS.glob(WSL_FILES))
    return max(0, files[0].stat().st_size - shutil.disk_usage("/").used) / GB if len(files) == 1 else None


def warning(state):
    """The line to show when C: first falls below a level, else None. A level is told again only after C: has risen
    REARM GB above it. Nothing off WSL."""
    if not WINDOWS.is_dir():
        return None
    now = free()
    below, told = min((level for level in LEVELS if now < level), default=inf), state.get("told", inf)
    if now >= told + REARM:
        state["told"] = below
        return None
    if below >= told:
        return None
    state["told"] = below
    back = returnable()
    return f"C: has {now:.0f} GB free." + (f" Compacting WSL would give back about {back:.0f} GB." if back else "")
