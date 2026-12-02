"""The Mac build must pick the wheel that still opens on an older Mac."""

import importlib.util
from pathlib import Path

_path = Path(__file__).resolve().parents[1] / "packaging" / "macos_compat_wheels.py"
_spec = importlib.util.spec_from_file_location("macos_compat_wheels", _path)
macos_compat_wheels = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(macos_compat_wheels)

candidates = macos_compat_wheels.candidates
installed_macos = macos_compat_wheels.installed_macos
needs_swap = macos_compat_wheels.needs_swap
oldest = macos_compat_wheels.oldest

NUMPY = [
    "numpy-2.5.5-cp312-cp312-macosx_14_0_arm64.whl",
    "numpy-2.5.5-cp312-cp312-macosx_11_0_arm64.whl",
    "numpy-2.5.5-cp312-cp312-macosx_14_0_x86_64.whl",
    "numpy-2.5.5-cp312-cp312-macosx_10_13_x86_64.whl",
    "numpy-2.5.5-cp313-cp313-macosx_11_0_arm64.whl",
]
SCIPY = [
    "scipy-1.18.1-cp312-cp312-macosx_14_0_arm64.whl",
    "scipy-1.18.1-cp312-cp312-macosx_12_0_arm64.whl",
    "scipy-1.18.1-cp312-cp312-macosx_14_0_x86_64.whl",
    "scipy-1.18.1-cp312-cp312-macosx_10_15_x86_64.whl",
]


def test_apple_silicon_prefers_the_older_numpy_wheel():
    version, name = oldest(NUMPY, (3, 12), "arm64")
    assert version == (11, 0)
    assert name.endswith("macosx_11_0_arm64.whl")


def test_intel_prefers_the_older_scipy_wheel():
    version, name = oldest(SCIPY, (3, 12), "x86_64")
    assert version == (10, 15)
    assert name.endswith("macosx_10_15_x86_64.whl")


def test_a_newer_python_does_not_take_the_older_interpreter_wheel():
    version, name = oldest(NUMPY, (3, 13), "arm64")
    assert version == (11, 0)
    assert "cp313" in name


def test_one_wheel_is_not_swapped():
    only = ["pyside6_essentials-6.9.3-cp39-abi3-macosx_12_0_universal2.whl"]
    assert len(candidates(only, (3, 12), "arm64")) == 1
    assert needs_swap((12, 0), (12, 0), 1) is False


def test_swap_when_the_installed_wheel_is_the_new_mac_build():
    text = "Tag: cp312-cp312-macosx_14_0_arm64\n"
    assert installed_macos(text, "arm64") == (14, 0)
    assert needs_swap((14, 0), (11, 0), 2) is True
    assert needs_swap((11, 0), (11, 0), 2) is False
