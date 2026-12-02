"""Qt GUI: layout, control defaults, dialogs and a scripted session (offscreen)."""

import os
import sys
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


@pytest.fixture(scope="module")
def app():
    from basicgdic.gui.app import create_app

    return create_app([])


@pytest.fixture
def window(app, tmp_path):
    from basicgdic.gui.app import MainWindow
    from basicgdic.session import Session

    w = MainWindow(Session(cwd=str(tmp_path)))
    w.show()
    yield w
    w.close()


def test_every_layout_control_has_a_widget(window):
    L = window.s.layout
    tagged = [o for o in L["objects"] if o["type"] == "uicontrol" and o.get("tag")]
    for o in tagged:
        assert o["tag"] in window.widgets, o["tag"]
    assert window.size().width() == 1200 and window.size().height() == 700
    for k in range(1, 10):
        assert f"figpan{k}" in window.panels and f"secpan{k}" in window.panels


def test_ini_controls_show_defaults(window):
    s = window.s
    for name, item in s.D["gui"]["ini"].items():
        if name not in window.widgets:
            continue
        w = window.widgets[name][0]
        if item["type"].lower() == "string":
            if isinstance(w, QtWidgets.QLineEdit):
                assert w.text() == str(s.get(name, "String")), name
        elif isinstance(w, QtWidgets.QComboBox):
            assert w.currentIndex() + 1 == int(s.get(name, "Value")), name


def test_section_buttons_switch_panels(window):
    for k in range(1, 10):
        window.widgets[f"secbut{k}"][0].click()
        assert window.s.D["gui"]["activepanel"] == k
        assert window.panels[f"figpan{k}"].isVisible()
        assert window.panels[f"secpan{k}"].isVisible()
        others = [j for j in range(1, 10) if j != k]
        assert not any(window.panels[f"figpan{j}"].isVisible() for j in others)


def test_open_dialog_lists_every_mat_file():
    from basicgdic.gui.qtdialogs import _open_dialog

    start, filt = _open_dialog([("basicgdic.mat", "")], "/data/run")
    assert start == os.path.join("/data/run", "basicgdic.mat")
    assert filt.startswith("MAT files (*.mat *.MAT)")
    assert "All Files (*)" in filt
    assert "basicgdic.mat (" not in filt

    _, images = _open_dialog([("*.bmp;*.jpg", "All Image Files")], "/data")
    assert images == "All Image Files (*.bmp *.jpg)"


def test_a_click_uses_a_crosshair_instead_of_the_wait_cursor(window):
    from PySide6 import QtCore

    from basicgdic.gui.qtdialogs import SelectArea, _Picker

    app = QtWidgets.QApplication.instance()
    app.setOverrideCursor(QtCore.Qt.WaitCursor)
    ax = window.axes["axes3"]
    ax.set_xlim(0, 100)
    ax.set_ylim(100, 0)
    try:
        picker = _Picker(window, ax, 1)
        seen = {}

        def grab_picker():
            seen["picker"] = app.overrideCursor().shape()
            picker.loop.quit()

        QtCore.QTimer.singleShot(0, grab_picker)
        picker.run()
        assert seen["picker"] == QtCore.Qt.CursorShape.CrossCursor
        assert app.overrideCursor().shape() == QtCore.Qt.CursorShape.WaitCursor

        sel = SelectArea(window, ax, np.array([[10.0, 20.0], [30.0, 60.0]]), "rect")

        def grab_area():
            seen["area"] = app.overrideCursor().shape()
            # The centre handle of the rectangle is a point you can drag.
            sel._move(type("E", (), {"inaxes": ax, "xdata": float(sel.B[0, 0]), "ydata": float(sel.B[0, 1])})())
            seen["handle"] = app.overrideCursor().shape()
            sel.loop.quit()

        QtCore.QTimer.singleShot(0, grab_area)
        sel.run()
        assert seen["area"] == QtCore.Qt.CursorShape.CrossCursor
        assert seen["handle"] == QtCore.Qt.CursorShape.SizeAllCursor
        assert app.overrideCursor().shape() == QtCore.Qt.CursorShape.WaitCursor
    finally:
        while app.overrideCursor() is not None:
            app.restoreOverrideCursor()


def test_selectarea_shapes_follow_selectarea_m(window):
    from basicgdic.gui.qtdialogs import SelectArea

    ax = window.axes["axes3"]
    ax.set_xlim(0, 100)
    ax.set_ylim(100, 0)
    B = np.array([[10.0, 20.0], [30.0, 60.0]])
    sel = SelectArea(window, ax, B, "rect")
    x, y, Bn = sel._shape(sel.B)
    assert np.allclose(Bn[0], [20, 40])
    assert np.allclose(x, [10, 30, 30, 10, 10]) and np.allclose(y, [20, 20, 60, 60, 20])
    E = np.array([[50.0, 50.0], [70.0, 50.0], [50.0, 60.0]])
    sel = SelectArea(window, ax, E, "ellipse")
    x, y, _ = sel._shape(sel.B)
    assert x.size == 64 and np.isclose(x.max(), 70) and abs(y.max() - 60) < 0.01
    P = np.array([[10.0, 10], [40, 10], [40, 40], [10, 40], [10, 10]])
    sel = SelectArea(window, ax, P, "polyline")
    assert sel.closed and sel.B.shape == (5, 2)
    sel = SelectArea(window, ax, P, "bspline", 3)
    assert sel.closed and sel.phi.shape == (49, 4)


def test_window_can_grow_and_go_full_screen(window):
    assert window.minimumWidth() < 1200
    assert window.maximumWidth() > 1200
    assert window.size().width() == 1200 and window.size().height() == 700
    button = window.widgets["secbut1"][0]
    home = button.property("home_rect")
    window.resize(1500, 900)
    QtWidgets.QApplication.processEvents()
    assert button.geometry().width() > home.width()
    window.showFullScreen()
    assert window.isFullScreen()
    window.showNormal()
    assert not window.isFullScreen()


def test_index_slider_changes_the_frame(window):
    slider = window.widgets["imageslider"][0]
    assert slider.property("index_slider")
    assert slider.maximum() > slider.minimum()
    slider.setValue(slider.maximum())
    QtWidgets.QApplication.processEvents()
    assert window.s.get("imageslider", "Value") == slider.maximum()


def test_basis_sliders_are_labelled(window):
    window.widgets["secbut5"][0].click()
    QtWidgets.QApplication.processEvents()
    labels = [w for w in window.findChildren(QtWidgets.QLabel) if w.text() in ("Soften", "Alpha")]
    assert {w.text() for w in labels} == {"Soften", "Alpha"}
    assert all(w.isVisible() for w in labels)
    assert "Soften" in window.widgets["basissoftenslider"][0].toolTip()
    assert "transparency" in window.widgets["basisalphaslider"][0].toolTip()
    slider = window.widgets["basisalphaslider"][0]
    slider.setValue(slider.maximum() // 2)
    window._flush_slider()
    assert window.s.get("basisalpha", "String") == "0.5"


def test_dic_steps_one_and_two_start_off_and_stay_off(window):
    s = window.s
    assert s.get("prepAon", "Value") == 0
    assert s.get("prepBon", "Value") == 0
    assert s.get("prepCon", "Value") == 1
    assert not window.widgets["prepAblur"][0].isEnabled()
    assert not window.widgets["prepBlevel"][0].isEnabled()
    assert window.widgets["prepCblur"][0].isEnabled()
    assert window.widgets["finalblur"][0].isEnabled()
    s.busy(True)
    s.busy(False)
    assert s.get("prepAon", "Value") == 0
    assert not window.widgets["prepAblur"][0].isEnabled()
    assert "background-color" in window.widgets["prepAblur"][0].styleSheet()
    assert not window.widgets["prepBblur"][0].isEnabled()
    assert window.widgets["prepCblur"][0].isEnabled()
    assert window.widgets["prepCblur"][0].styleSheet() == ""


@pytest.mark.slow
@pytest.mark.parametrize("name", ["affine_poly", "gui_files", "gui_saveload", "trans_iguess_tools"])
def test_widget_driven_session_matches_matlab(app, name):
    import gui_smoke

    assert gui_smoke.main([name]) == 0
