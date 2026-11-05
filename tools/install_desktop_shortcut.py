#!/usr/bin/env python3
"""Install a desktop / Dock shortcut that launches PyBasicGDIC with its icon.

usage:
  .venv/bin/python tools/install_desktop_shortcut.py
  .venv/bin/python tools/install_desktop_shortcut.py --exe /path/to/basicgdic

macOS: writes ~/Applications/PyBasicGDIC.app (Dock / Launchpad / desktop alias)
Linux: writes ~/.local/share/applications/basicgdic.desktop (+ icons)
Windows: writes a .lnk on the Desktop (requires pywin32 if available; else .bat)
"""

from __future__ import annotations

import argparse
import os
import shutil
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from basicgdic.icons import icon_path, icons_dir  # noqa: E402


def _exe(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    which = shutil.which("basicgdic")
    if which:
        return Path(which).resolve()
    # fall back to venv script next to this checkout
    cand = ROOT / ".venv" / "bin" / "basicgdic"
    if cand.is_file():
        return cand.resolve()
    cand = ROOT / ".venv" / "Scripts" / "basicgdic.exe"
    if cand.is_file():
        return cand.resolve()
    raise SystemExit("basicgdic executable not found; pass --exe")


def install_macos(exe: Path) -> Path:
    apps = Path.home() / "Applications"
    apps.mkdir(parents=True, exist_ok=True)
    app = apps / "PyBasicGDIC.app"
    if app.exists():
        shutil.rmtree(app)
    contents = app / "Contents"
    macos = contents / "MacOS"
    res = contents / "Resources"
    macos.mkdir(parents=True)
    res.mkdir(parents=True)

    icns = icon_path("icon.icns")
    if icns:
        shutil.copy2(icns, res / "AppIcon.icns")

    (contents / "Info.plist").write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>PyBasicGDIC</string>
  <key>CFBundleDisplayName</key><string>PyBasicGDIC</string>
  <key>CFBundleIdentifier</key><string>org.pybasicgdic.app</string>
  <key>CFBundleVersion</key><string>2.0.0</string>
  <key>CFBundleShortVersionString</key><string>2.0.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>BasicGDIC</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
"""
    )
    launcher = macos / "BasicGDIC"
    launcher.write_text(
        f"""#!/bin/bash
exec "{exe}" "$@"
"""
    )
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    desktop = Path.home() / "Desktop" / "PyBasicGDIC"
    if desktop.exists() or desktop.is_symlink():
        desktop.unlink()
    try:
        desktop.symlink_to(app)
    except OSError:
        pass
    return app


def install_linux(exe: Path) -> Path:
    share = Path.home() / ".local" / "share"
    apps = share / "applications"
    icons = share / "icons" / "hicolor"
    apps.mkdir(parents=True, exist_ok=True)

    d = icons_dir()
    if d:
        for size in (16, 24, 32, 48, 64, 128, 256, 512):
            src = d / f"icon_{size}.png"
            if not src.is_file():
                continue
            dest_dir = icons / f"{size}x{size}" / "apps"
            dest_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest_dir / "pybasicgdic.png")

    desktop = apps / "basicgdic.desktop"
    desktop.write_text(
        f"""[Desktop Entry]
Type=Application
Version=1.0
Name=PyBasicGDIC
GenericName=Global Digital Image Correlation
Comment=Global digital image correlation (BasicGDIC)
Exec={exe}
Icon=basicgdic
Terminal=false
Categories=Science;Education;Graphics;
StartupWMClass=basicgdic
Keywords=DIC;GDIC;correlation;strain;
"""
    )
    desktop.chmod(desktop.stat().st_mode | stat.S_IXUSR)
    # best-effort desktop copy
    desk = Path.home() / "Desktop" / "basicgdic.desktop"
    try:
        shutil.copy2(desktop, desk)
        desk.chmod(desk.stat().st_mode | stat.S_IXUSR)
    except OSError:
        pass
    return desktop


def install_windows(exe: Path) -> Path:
    desktop = Path.home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    ico = icon_path("icon.ico")
    lnk = desktop / "PyBasicGDIC.lnk"
    try:
        import win32com.client  # type: ignore

        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(str(lnk))
        shortcut.Targetpath = str(exe)
        shortcut.WorkingDirectory = str(exe.parent)
        if ico:
            shortcut.IconLocation = str(ico)
        shortcut.Description = "PyBasicGDIC"
        shortcut.save()
        return lnk
    except Exception:
        bat = desktop / "PyBasicGDIC.bat"
        bat.write_text(f'@echo off\r\nstart "" "{exe}"\r\n')
        return bat


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--exe", help="path to the basicgdic launcher")
    args = p.parse_args(argv)
    exe = _exe(args.exe)
    if sys.platform == "darwin":
        path = install_macos(exe)
    elif sys.platform.startswith("linux"):
        path = install_linux(exe)
    elif sys.platform == "win32":
        path = install_windows(exe)
    else:
        raise SystemExit(f"unsupported platform {sys.platform}")
    print(f"installed shortcut: {path}")
    print(f"launches: {exe}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
