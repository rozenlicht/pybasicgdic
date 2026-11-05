"""Application icon pack (window / taskbar / desktop shortcuts).

Assets live in ``basicgdic/data/icons/``:

* ``icon.png`` — 256×256 canonical PNG (Qt)
* ``icon_{16,24,32,48,64,128,256,512,1024}.png`` — size pack
  (≤48 px: surface plot only; larger: full Basic GDIC mark)
* ``icon.ico`` — multi-size Windows ICO
* ``icon.icns`` — macOS ICNS
"""

from __future__ import annotations

from pathlib import Path

_PKG_ICONS = Path(__file__).resolve().parent / "data" / "icons"


def icons_dir() -> Path | None:
    if _PKG_ICONS.is_dir() and (_PKG_ICONS / "icon.png").is_file():
        return _PKG_ICONS
    try:
        from importlib import resources

        base = resources.files("basicgdic") / "data" / "icons"
        with resources.as_file(base) as path:
            p = Path(path)
            if (p / "icon.png").is_file():
                return p
    except (FileNotFoundError, TypeError, ModuleNotFoundError, OSError, AttributeError):
        pass
    return None


def icon_path(*names: str) -> Path | None:
    d = icons_dir()
    if d is None:
        return None
    for name in names:
        p = d / name
        if p.is_file():
            return p
    return None


def load_app_icon():
    """Build a multi-resolution ``QIcon`` for the running platform."""
    from PySide6 import QtGui

    icon = QtGui.QIcon()
    d = icons_dir()
    if d is None:
        return icon

    import sys

    if sys.platform == "win32":
        ico = d / "icon.ico"
        if ico.is_file():
            icon.addFile(str(ico))
    elif sys.platform == "darwin":
        icns = d / "icon.icns"
        if icns.is_file():
            icon.addFile(str(icns))

    for name in (
        "icon_16.png",
        "icon_24.png",
        "icon_32.png",
        "icon_48.png",
        "icon_64.png",
        "icon_128.png",
        "icon_256.png",
        "icon_512.png",
        "icon.png",
    ):
        p = d / name
        if p.is_file():
            icon.addFile(str(p))
    return icon


def apply_app_icon(app, window=None) -> None:
    """Set the process / window icon (alt-tab, taskbar, window chrome)."""
    icon = load_app_icon()
    if icon.isNull():
        return
    app.setWindowIcon(icon)
    if window is not None:
        window.setWindowIcon(icon)
    _apply_macos_dock_icon()


def _apply_macos_dock_icon() -> None:
    """When launched outside a .app bundle, set the Dock icon explicitly."""
    import sys

    if sys.platform != "darwin":
        return
    path = icon_path("icon_1024.png", "icon_512.png", "icon.png")
    if path is None:
        return
    try:
        from AppKit import NSApplication, NSImage  # type: ignore
    except ImportError:
        return
    try:
        img = NSImage.alloc().initWithContentsOfFile_(str(path))
        if img is not None:
            NSApplication.sharedApplication().setApplicationIconImage_(img)
    except Exception:
        return
