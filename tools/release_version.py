#!/usr/bin/env python3
"""Compute the next release version/tag for PyBasicGDIC.

Base version comes from pyproject.toml. The next tag is the larger of
(base, latest vX.Y.Z tag + one patch), so every push to main can be
tagged uniquely without manual bookkeeping.

usage:
  python tools/release_version.py            # prints e.g. 2.0.1
  python tools/release_version.py --tag      # prints e.g. v2.0.1
  python tools/release_version.py --stamp    # also rewrite pyproject/__init__ (CI workspace)
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _parse(v: str) -> tuple[int, int, int]:
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", v.strip())
    if not m:
        raise ValueError(f"not a release version: {v!r}")
    return tuple(int(x) for x in m.groups())


def base_version() -> tuple[int, int, int]:
    txt = (ROOT / "pyproject.toml").read_text()
    m = re.search(r'^version\s*=\s*"([^"]+)"', txt, flags=re.M)
    if not m:
        raise ValueError("no version in pyproject.toml")
    return _parse(m.group(1))


def latest_tag_version() -> tuple[int, int, int] | None:
    try:
        out = subprocess.check_output(
            ["git", "tag", "--list", "v*"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    vers = []
    for line in out.splitlines():
        try:
            vers.append(_parse(line))
        except ValueError:
            continue
    return max(vers) if vers else None


def next_version() -> tuple[int, int, int]:
    base = base_version()
    latest = latest_tag_version()
    if latest is None:
        return base
    bumped = (latest[0], latest[1], latest[2] + 1)
    return max(base, bumped)


def stamp(version: tuple[int, int, int]) -> None:
    v = ".".join(str(x) for x in version)
    py = ROOT / "pyproject.toml"
    py.write_text(re.sub(r'^version\s*=\s*"[^"]+"', f'version = "{v}"', py.read_text(), count=1, flags=re.M))
    init = ROOT / "src" / "basicgdic" / "__init__.py"
    if init.is_file():
        txt = init.read_text()
        if "__version__" in txt:
            txt = re.sub(r'__version__\s*=\s*"[^"]+"', f'__version__ = "{v}"', txt)
            init.write_text(txt)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tag", action="store_true", help="prefix the version with v")
    p.add_argument("--stamp", action="store_true", help="rewrite pyproject/__init__ to the computed version")
    args = p.parse_args(argv)
    v = next_version()
    if args.stamp:
        stamp(v)
    s = ".".join(str(x) for x in v)
    print(f"v{s}" if args.tag else s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
