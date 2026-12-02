#!/usr/bin/env python3
"""Keep the Mac app launchable on macOS 12.3 and later.

pip on a new Mac installs the wheel tagged for that Mac. NumPy and SciPy
then require macOS 14, and PySide 6.12 requires macOS 26, so the app
dies on an older Mac before it draws a window. When the same version
also publishes an older-macOS wheel, this installs that wheel. The build
then refuses to ship a library that asks for anything newer than 12.3,
which is what Apple silicon SciPy 1.18 actually requires.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from importlib.metadata import distributions

# Apple silicon SciPy 1.18 is built for macOS 12.3. That is the floor.
MAX_MACOS = (12, 3)


def macos_version(platform: str) -> tuple[int, int] | None:
    if not platform.startswith("macosx_"):
        return None
    bits = platform.split("_")
    if len(bits) < 4 or not bits[1].isdigit() or not bits[2].isdigit():
        return None
    return int(bits[1]), int(bits[2])


def arch_ok(platform: str, arch: str) -> bool:
    if platform.endswith("_universal2") or platform.endswith("_universal"):
        return True
    return platform.endswith("_" + arch)


def python_ok(pytag: str, abi: str, py: tuple[int, int]) -> bool:
    if pytag in {f"py{py[0]}", "py3", "py2.py3"}:
        return True
    if not pytag.startswith("cp") or not pytag[2:].isdigit():
        return False
    wheel_py = (int(pytag[2]), int(pytag[3:]))
    if abi == "abi3":
        return wheel_py[0] == py[0] and wheel_py <= py
    return wheel_py == py


def wheel_parts(filename: str) -> tuple[str, str, str] | None:
    stem = filename[:-4] if filename.endswith(".whl") else filename
    parts = stem.split("-")
    if len(parts) < 5:
        return None
    return parts[-3], parts[-2], parts[-1]


def candidates(filenames: list[str], py: tuple[int, int], arch: str) -> list[tuple[tuple[int, int], str]]:
    found = []
    for filename in filenames:
        parsed = wheel_parts(filename)
        if parsed is None:
            continue
        pytag, abi, platform = parsed
        version = macos_version(platform)
        if version is None or not python_ok(pytag, abi, py) or not arch_ok(platform, arch):
            continue
        found.append((version, filename))
    return found


def oldest(filenames: list[str], py: tuple[int, int], arch: str) -> tuple[tuple[int, int], str] | None:
    found = candidates(filenames, py, arch)
    if not found:
        return None
    return min(found)


def installed_macos(wheel_text: str, arch: str) -> tuple[int, int] | None:
    found = []
    for line in wheel_text.splitlines():
        if not line.startswith("Tag:"):
            continue
        platform = line.split(":", 1)[1].strip().split("-")[-1]
        version = macos_version(platform)
        if version is not None and arch_ok(platform, arch):
            found.append(version)
    return max(found) if found else None


def needs_swap(installed: tuple[int, int] | None, chosen: tuple[int, int], choices: int) -> bool:
    if choices < 2:
        return False
    if installed is None:
        return True
    return installed > chosen


def _wheel_text(dist) -> str:
    if dist.files is None:
        return ""
    for path in dist.files:
        if path.name == "WHEEL" and ".dist-info" in str(path).replace("\\", "/"):
            return path.read_text(encoding="utf-8")
    return ""


def _has_native(dist) -> bool:
    if dist.files is None:
        return True
    return any(str(path).endswith((".so", ".dylib")) for path in dist.files)


def pypi_wheels(project: str, version: str) -> list[dict]:
    url = f"https://pypi.org/pypi/{project}/{version}/json"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return []
        raise
    return [
        item
        for item in data["urls"]
        if item.get("packagetype") == "bdist_wheel" and not item.get("yanked") and "macosx" in item["filename"]
    ]


def swap_wheels(dry_run: bool = False) -> int:
    py = (sys.version_info.major, sys.version_info.minor)
    arch = os.uname().machine
    swaps = []
    for dist in list(distributions()):
        if not _has_native(dist):
            continue
        name = dist.metadata["Name"]
        version = dist.version
        files = pypi_wheels(name, version)
        by_name = [item["filename"] for item in files]
        chosen = oldest(by_name, py, arch)
        if chosen is None:
            continue
        chosen_ver, filename = chosen
        installed = installed_macos(_wheel_text(dist), arch)
        if not needs_swap(installed, chosen_ver, len(candidates(by_name, py, arch))):
            continue
        url = next(item["url"] for item in files if item["filename"] == filename)
        installed_s = "unknown" if installed is None else ".".join(str(part) for part in installed)
        swaps.append((name, version, installed_s, filename, url))
    for name, version, installed_s, filename, url in swaps:
        print(f"{name} {version}: installed macOS {installed_s}, using {filename}")
        if not dry_run:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "--force-reinstall", "--no-deps", url])
    return 0


def _minos_versions(path: str) -> list[tuple[int, ...]]:
    out = subprocess.run(["vtool", "-show-build", path], capture_output=True, text=True)
    if out.returncode != 0:
        return []
    found = []
    block = ""
    for line in out.stdout.splitlines():
        stripped = line.strip()
        if stripped.startswith("cmd "):
            block = stripped
        version = None
        if stripped.startswith("minos "):
            version = stripped.split()[1]
        elif stripped.startswith("version ") and "LC_VERSION_MIN_MACOSX" in block:
            version = stripped.split()[1]
        if version is None:
            continue
        parts = version.split(".")
        if all(part.isdigit() for part in parts):
            found.append(tuple(int(part) for part in parts))
    return found


def check_tree(root: str) -> int:
    if shutil.which("vtool") is None:
        print("vtool is required to check the macOS deployment target", file=sys.stderr)
        return 1
    bad = []
    for dirpath, _, files in os.walk(root):
        for name in files:
            path = os.path.join(dirpath, name)
            for version in _minos_versions(path):
                width = max(len(version), len(MAX_MACOS))
                got = version + (0,) * (width - len(version))
                limit = MAX_MACOS + (0,) * (width - len(MAX_MACOS))
                if got > limit:
                    shown = ".".join(str(part) for part in version)
                    bad.append((shown, path))
    if bad:
        limit = ".".join(str(part) for part in MAX_MACOS)
        print(f"these libraries need a macOS newer than {limit}:", file=sys.stderr)
        for shown, path in bad:
            print(f"  {shown}  {path}", file=sys.stderr)
        return 1
    limit = ".".join(str(part) for part in MAX_MACOS)
    print(f"{root}: every library opens on macOS {limit} or later")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", metavar="PATH", help="fail if any library under PATH needs a newer macOS than 12.3")
    parser.add_argument("--dry-run", action="store_true", help="print the wheel swaps without installing them")
    args = parser.parse_args(argv)
    if args.check:
        return check_tree(args.check)
    return swap_wheels(dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
