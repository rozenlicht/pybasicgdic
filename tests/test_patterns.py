"""Pattern evaluation must finish, including on the small example images."""

import os
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def _session(tmp_path, names, folder):
    from basicgdic.session import Session

    s = Session(cwd=str(tmp_path))
    s.dialogs.push("uigetfile", (list(names), str(folder) + os.sep))
    s.fileadd()
    return s


def test_affine_pattern_evaluation_finishes(tmp_path):
    s = _session(tmp_path, ["affine_00.png"], ROOT / "examples" / "data" / "affine")
    n, m = s.D["files"][0]["image"].shape
    rect = np.array([[0.1 * m, 0.1 * n], [0.9 * m, 0.9 * n]])
    s.dialogs.push("selectarea", rect)
    s.pateval()
    assert not any(kind == "msgdlgjn" for kind, _ in s.dialogs.log)
    pe = s.D["pateval"][0]
    assert np.isfinite(pe["zetamean"])
    assert np.isfinite(pe["subset"]["zeta"]).all()
    assert s.get("patid", "Enable") == "on"


def test_failed_pattern_evaluation_re_enables_the_window(tmp_path):
    Image.fromarray(np.full((64, 64), 128, np.uint8)).save(tmp_path / "flat.png")
    s = _session(tmp_path, ["flat.png"], tmp_path)
    s.dialogs.push("selectarea", np.array([[6.0, 6.0], [58.0, 58.0]]))
    s.pateval()
    assert s.dialogs.log[-1][0] == "msgdlgjn"
    assert "Pattern evaluation failed" in s.dialogs.log[-1][1]
    assert s.get("patid", "Enable") == "on"
    assert "pateval" not in s.D
    assert s._job is False


def test_escape_while_drawing_cancels_pattern_evaluation(tmp_path):
    from basicgdic.dialogs import SelectionCancelled

    s = _session(tmp_path, ["affine_00.png"], ROOT / "examples" / "data" / "affine")

    def cancel(*_a, **_k):
        raise SelectionCancelled()

    s.dialogs.selectarea = cancel
    s.pateval()
    assert not any(kind == "msgdlgjn" for kind, _ in s.dialogs.log)
    assert any("cancelled" in line for line in s.D["gui"]["stat"])
    assert s.get("patid", "Enable") == "on"
    assert "pateval" not in s.D
    assert s._job is False


def test_escape_during_evaluation_stops_it(tmp_path, monkeypatch):
    s = _session(tmp_path, ["affine_00.png"], ROOT / "examples" / "data" / "affine")
    n, m = s.D["files"][0]["image"].shape
    s.dialogs.push("selectarea", np.array([[0.2 * m, 0.2 * n], [0.8 * m, 0.8 * n]]))
    real = __import__("basicgdic.sections", fromlist=["correlationlength2d"]).correlationlength2d

    def stop_after_first(image, th=0.5):
        s._cancel = True
        return real(image, th)

    monkeypatch.setattr("basicgdic.sections.correlationlength2d", stop_after_first)
    s.pateval()
    assert s.dialogs.log[-1] == ("msgdlgjn", "Pattern evaluation stopped.")
    assert "pateval" not in s.D
    assert s.get("patid", "Enable") == "on"
    assert s._job is False
    assert s._cancel is False


def test_pattern_evaluation_stops_after_two_minutes(tmp_path, monkeypatch):
    s = _session(tmp_path, ["affine_00.png"], ROOT / "examples" / "data" / "affine")
    n, m = s.D["files"][0]["image"].shape
    s.dialogs.push("selectarea", np.array([[0.2 * m, 0.2 * n], [0.8 * m, 0.8 * n]]))
    calls = {"n": 0}

    def clock():
        calls["n"] += 1
        return 0.0 if calls["n"] == 1 else 121.0

    monkeypatch.setattr("basicgdic.sections.time.perf_counter", clock)
    s.pateval()
    assert s.dialogs.log[-1] == ("msgdlgjn", "Pattern evaluation stopped after 120 seconds.")
    assert "pateval" not in s.D
    assert s.get("patid", "Enable") == "on"
    assert s._job is False


def test_escape_outside_a_job_unlocks_the_window():
    from basicgdic.session import Session

    s = Session(cwd=".")
    s.busy(True)
    assert s.get("patid", "Enable") == "off"
    s.keypress("escape")
    assert s.get("patid", "Enable") == "on"


def test_guess_span_note_is_hidden_from_the_matlab_status_compare():
    from basicgdic.compare import _clean_stat, _ui_strings
    from basicgdic.corsequence import IGUESS_SPAN_NOTE

    lines = _clean_stat(
        [
            "12:00:00, " + IGUESS_SPAN_NOTE,
            "12:00:00, iguess: too few initial guess points, interpolating (Ux,Uy) with a 4th order polynomial",
        ]
    )
    assert lines == ["iguess: too few initial guess points, interpolating (Ux,Uy) with a 4th order polynomial"]
    assert _ui_strings(
        "corstatus",
        ["correlating", IGUESS_SPAN_NOTE, "iguess: too few initial guess points, interpolating (Ux,Uy) with a 4th order polynomial"],
    ) == ["correlating"]


def test_escape_during_a_job_does_not_unlock_early():
    from basicgdic.session import Session

    s = Session(cwd=".")
    s._job = True
    s.busy(True)
    s.keypress("escape")
    assert s._cancel is True
    assert s.get("patid", "Enable") == "off"
