# PyInstaller spec for PyBasicGDIC (macOS .app for the host arch / Windows .exe).
# Build from the repository root:
#   pyinstaller packaging/PyBasicGDIC.spec --noconfirm
# Artefacts land in dist/PyBasicGDIC/ (+ dist/PyBasicGDIC.app on macOS).
import os
import sys
from pathlib import Path

VERSION = os.environ.get("PYBASICGDIC_VERSION", "2.2.0")

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 - provided by PyInstaller
SRC = ROOT / "src" / "basicgdic"

datas = []
for pattern, dest in [
    ("data/gui_layout.json", "basicgdic/data"),
    ("data/colormaps.json", "basicgdic/data"),
    ("data/basicgdic_defaults.ini", "basicgdic/data"),
    ("data/basicgdic.desktop", "basicgdic/data"),
    ("data/splash.png", "basicgdic/data"),
    ("data/icons", "basicgdic/data/icons"),
]:
    src = SRC / pattern
    if src.is_dir():
        datas.append((str(src), dest))
    elif src.is_file():
        datas.append((str(src), dest))

hiddenimports = [
    "mpmath",  # imported lazily in basicgdic.fdlibm for huge arguments
    "matplotlib.backends.backend_qtagg",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
]

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "pybasicgdic.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

if sys.platform == "darwin":
    exe = EXE(  # noqa: F821
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="PyBasicGDIC",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        icon=str(SRC / "data" / "icons" / "icon.icns"),
    )
    coll = COLLECT(  # noqa: F821
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="PyBasicGDIC",
    )
    app = BUNDLE(  # noqa: F821
        coll,
        name="PyBasicGDIC.app",
        icon=str(SRC / "data" / "icons" / "icon.icns"),
        bundle_identifier="org.pybasicgdic.app",
        info_plist={
            "CFBundleName": "PyBasicGDIC",
            "CFBundleDisplayName": "PyBasicGDIC",
            "CFBundleShortVersionString": VERSION,
            "NSHighResolutionCapable": True,
        },
    )
else:
    exe = EXE(  # noqa: F821
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="PyBasicGDIC",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        icon=str(SRC / "data" / "icons" / "icon.ico"),
    )
    coll = COLLECT(  # noqa: F821
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="PyBasicGDIC",
    )
