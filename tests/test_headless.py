import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


@pytest.mark.slow
def test_headless_mode_matches_matlab():
    if not (ROOT / "matlab_reference" / "results" / "headless_affine.mat").exists():
        pytest.skip("no MATLAB reference result for headless mode")
    import compare_headless_with_matlab

    assert compare_headless_with_matlab.main("affine") == 0


def test_missing_inputfile_reports_like_matlab(tmp_path):
    from basicgdic.cli import headless

    s, code = headless(str(tmp_path / "nope.mat"), str(tmp_path / "out.mat"), cwd=str(tmp_path))
    assert code == 1
    assert s.dialogs.log[-1] == ("msgdlgjn", f"The input file ({tmp_path / 'nope.mat'}) was not found, nothing loaded")
