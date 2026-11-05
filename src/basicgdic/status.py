"""Status and info list helpers (appendstatus.m, appendinfo.m, headlessstatus.m)."""

from __future__ import annotations

import sys
import time

RULE = "============================================================="
SMALLRULE = "-----------------------------------"


def _expand(s):
    if s == "rule":
        return RULE
    if s == "smallrule":
        return SMALLRULE
    return s


def appendstatus(stat, s=None):
    """Prepend a time-stamped line (newest first), like appendstatus.m."""
    if s is None:
        stat, s = [""], stat
    line = f"{time.strftime('%H:%M:%S')}, {_expand(s)}"
    if len(stat) == 1 and stat[0] == "":
        return [line]
    return [line] + list(stat)


def headlessstatus(s, stream=None):
    stream = stream or sys.stdout
    if isinstance(s, (list, tuple)):
        for k in s:
            headlessstatus(k, stream)
        return
    stream.write(f"{time.strftime('%H:%M:%S')}, {_expand(s)}\n")
    stream.flush()


def appendinfo(info, new):
    """appendinfo.m: replace entries with the same label, else append."""
    info = list(info or [])
    for item in new:
        for k, old in enumerate(info):
            if old["str"] == item["str"]:
                info[k] = dict(item)
                break
        else:
            info.append(dict(item))
    return info


def strip_time(lines):
    """Remove the 'HH:MM:SS, ' prefix (for comparisons)."""
    out = []
    for s in lines:
        out.append(s[10:] if len(s) >= 10 and s[2] == ":" and s[5] == ":" else s)
    return out
