"""Qt main window: the basicgdic.m figure rebuilt from data/gui_layout.json.

Every uicontrol is a widget bound to its Session control (same tag, same
String/Value/Enable/BackgroundColor). User actions write the control
state and run the same Session callback that the MATLAB uicontrol runs;
Session.set() pushes state changes back into the widgets.
"""

from __future__ import annotations

import os
import sys
import traceback
from importlib import resources
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6 import QtCore, QtGui, QtWidgets

from .. import plots
from .. import __version__
from ..icons import apply_app_icon
from ..session import Session
from .qtdialogs import QtDialogs

# Primary papers listed under Help → References in the original MATLAB BasicGDIC.
CITATION_DOI_EM = "10.1007/s11340-013-9832-4"
CITATION_DOI_IJNME = "10.1002/nme.4971"

SLIDER_RES = 100000
# Plot sliders pick an integer frame, pattern, or basis function. A continuous
# track lets the thumb travel without changing that integer.
INDEX_SLIDERS = {"imageslider", "patslider", "phislider", "corslider", "resslider", "roislider", "iguessslider"}
BASIS_SLIDER_LABELS = {
    "basissoftenslider": ("Soften", "Soften the pattern, from 0 to 1"),
    "basisalphaslider": ("Alpha", "Overlay transparency, from 0 to 1"),
}
_CG_FIELDS = {"blur", "level", "improcess", "basis", "convcrit", "maxit", "gradient", "tikhpar1", "tikhpar2", "tikhsteps"}
PLOT_EVENTS = {
    "files": "files",
    "pattern": "pattern",
    "acf": "acf",
    "roimask": "roimask",
    "iguess": "iguess",
    "basis": "basis",
    "cor": "cor",
    "res": "res",
}
PANEL_AXES = {
    "figpan1": ["axes1"],
    "figpan2": ["axes2"],
    "figpan3": ["axes3"],
    "figpan4": ["axes41", "axes42", "axes43", "axes44"],
    "figpan5": ["axes4"],
    "figpan7": ["axes7"],
    "figpan8": ["axes8"],
    "secpan2": ["axes2hist"],
}
NOTIFY_AXES = {
    "files": ["axes1"],
    "pattern": ["axes2", "axes2hist"],
    "acf": ["axes2", "axes2hist"],
    "roimask": ["axes3"],
    "iguess": ["axes41", "axes42", "axes43", "axes44"],
    "basis": ["axes4"],
    "cor": ["axes7"],
    "res": ["axes8"],
}
INFOTABLES = {
    "infogeneral": [290, 44, 339, 600],
    "infocorrelation": [638, 44, 531, 600],
}


def _qcolor(rgb):
    r, g, b = [int(round(255 * float(v))) for v in list(rgb)[:3]]
    return QtGui.QColor(r, g, b)


def _css(rgb):
    c = _qcolor(rgb)
    return f"rgb({c.red()},{c.green()},{c.blue()})"


def _lines(v):
    if v is None:
        return []
    if isinstance(v, str):
        return v.split("\n") if v else [""]
    if isinstance(v, np.ndarray):
        return [str(x) for x in v.ravel()]
    return ["" if x is None else str(x) for x in v]


class WaitBar(QtWidgets.QWidget):
    def __init__(self, parent, colors):
        super().__init__(parent)
        self.frac = None
        self.msg = ""
        self.c1 = _qcolor(colors["waitbar1"])
        self.c2 = _qcolor(colors["waitbar2"])

    def update_bar(self, frac, msg):
        self.frac = frac
        if msg is not None:
            self.msg = msg
        if frac is None:
            self.msg = ""
        self.update()

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        r = self.rect()
        p.fillRect(r, self.c1)
        if self.frac is not None:
            w = int(r.width() * max(0.0, min(1.0, float(self.frac))))
            p.fillRect(QtCore.QRect(0, 0, w, r.height()), self.c2)
        if self.msg:
            f = p.font()
            f.setPixelSize(max(8, r.height() - 3))
            p.setFont(f)
            p.drawText(r, QtCore.Qt.AlignCenter, self.msg)
        p.end()


class MainWindow(QtWidgets.QWidget):
    def __init__(self, session: Session | None = None, *, simple_dic: bool = True):
        super().__init__()
        self.s = session or Session()
        L = self.s.layout
        fig = L["figure"]
        self.W, self.H = int(fig["position"][2]), int(fig["position"][3])
        self._fitting = False
        self.setWindowTitle(f"PyBasicGDIC {__version__}")
        self.setWindowFlag(QtCore.Qt.WindowMinMaxButtonsHint, True)
        self.setWindowFlag(QtCore.Qt.WindowCloseButtonHint, True)
        self.setWindowFlag(QtCore.Qt.WindowFullscreenButtonHint, True)
        self.setMinimumSize(720, 420)
        self.resize(self.W, self.H)
        apply_app_icon(QtWidgets.QApplication.instance(), self)
        self.colors = L["color"]
        self.setAutoFillBackground(True)
        pal = self.palette()
        pal.setColor(QtGui.QPalette.Window, _qcolor(self.colors["bg"]))
        self.setPalette(pal)

        self.objects = {o["tag"]: o for o in L["objects"] if o["type"] != "uicontrol" and o.get("tag")}
        self.parent_of = {o["tag"]: o["parent"] for o in L["objects"] if o.get("tag")}
        self.panel_visible = {o["tag"]: o["visible"] == "on" for o in L["objects"] if o["type"] == "uipanel"}
        self.panels = {}
        self.canvases = {}
        self.axes = {}
        self.axes_home = {}
        self.widgets = {}
        self.untagged = []
        self._busy_depth = 0
        self._dirty = False
        self._slider_pending = None
        self._slider_timer = QtCore.QTimer(self)
        self._slider_timer.setSingleShot(True)
        self._slider_timer.setInterval(40)
        self._slider_timer.timeout.connect(self._flush_slider)

        self._build_panels(L)
        self._build_canvases(L)
        self._build_controls(L)
        self._build_tables()
        self.waitbar = WaitBar(self, self.colors)
        wb = self.objects.get("waitbar")
        if wb:
            self._place(self.waitbar, wb["pixel"])
        self._refresh_visibility()

        self.s.dialogs = QtDialogs(self, self._axes_for)
        self.s.listeners.append(self._on_session)
        self.s.waitbar_cb = self._on_waitbar
        self.s.liveview_cb = self._on_liveview
        self.s.idle_cb = QtWidgets.QApplication.processEvents

        for k in range(1, 10):
            sc = QtGui.QShortcut(QtGui.QKeySequence(f"Ctrl+{k}"), self)
            sc.activated.connect(lambda k=k: self._run(self.s.keypress, str(k), "control"))
        QtGui.QShortcut(QtGui.QKeySequence.FullScreen, self).activated.connect(self._toggle_full_screen)
        # Steps 1 and 2 start off so the DIC page opens on the final step only.
        # Scenario replays pass simple_dic=False and keep the MATLAB defaults.
        if simple_dic:
            self.s.cgoff(1)
            self.s.cgoff(2)
        self._apply_all()
        self._fit_layout()

    # ---------------------------------------------------------------- geometry
    def _rect(self, pixel):
        x, y, w, h = [float(v) for v in pixel]
        return QtCore.QRect(int(round(x)), int(round(self.H - y - h)), max(1, int(round(w))), max(1, int(round(h))))

    def _place(self, widget, pixel):
        self._place_rect(widget, self._rect(pixel))

    def _place_rect(self, widget, rect):
        widget.setProperty("home_rect", QtCore.QRect(rect))
        widget.setGeometry(rect)

    def _style_panel(self, box, scale):
        pt = float(box.property("home_title_pt") or 10)
        bg = box.property("home_bg_css") or _css(self.colors["bg"])
        box.setStyleSheet(
            f"QGroupBox {{ background: {bg}; border: 1px solid #999; margin-top: {max(7, int(round(7 * scale)))}px; font-size: {max(6, pt):.1f}pt; }}"
            "QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 3px; }"
        )

    def _build_panels(self, L):
        for o in reversed([o for o in L["objects"] if o["type"] == "uipanel"]):
            box = QtWidgets.QGroupBox(o.get("title") or "", self)
            box.setProperty("home_title_pt", float(o.get("fontsize") or 10))
            box.setProperty("home_bg_css", _css(o.get("bg", self.colors["bg"])))
            self._style_panel(box, 1.0)
            self._place(box, o["pixel"])
            self.panels[o["tag"]] = box

    def _build_canvases(self, L):
        for pan, tags in PANEL_AXES.items():
            po = self.objects[pan]
            px, py, pw, ph = [float(v) for v in po["pixel"]]
            fig = Figure(figsize=(pw / 100, ph / 100), dpi=100)
            fig.set_facecolor(np.asarray(po.get("bg", self.colors["bg"]), float))
            canvas = FigureCanvasQTAgg(fig)
            canvas.setParent(self)
            self._place(canvas, po["pixel"])
            canvas.setFocusPolicy(QtCore.Qt.ClickFocus)
            canvas.installEventFilter(self)
            self.canvases[pan] = canvas
            for t in tags:
                ao = self.objects[t]
                x, y, w, h = [float(v) for v in ao["pixel"]]
                rect = [(x - px) / pw, (y - py) / ph, w / pw, h / ph]
                ax = fig.add_axes(rect)
                ax.set_label(t)
                self.axes[t] = ax
                self.axes_home[t] = rect
                ax.tick_params(labelsize=8)

    def _build_controls(self, L):
        counters = {}
        for o in L["objects"]:
            if o["type"] != "uicontrol":
                continue
            w = self._make_widget(o)
            if w is None:
                continue
            self._place(w, o["pixel"])
            tag = o.get("tag")
            if tag:
                k = counters.get(tag, 0)
                counters[tag] = k + 1
                w.setProperty("bg_k", k)
                w.setProperty("bg_tag", tag)
                self.widgets.setdefault(tag, []).append(w)
                self._label_basis_slider(tag, o, w)
            else:
                self.untagged.append((w, o))
            w.setProperty("bg_parent", o["parent"])
            w.raise_()

    def _label_basis_slider(self, tag, o, slider):
        spec = BASIS_SLIDER_LABELS.get(tag)
        if spec is None:
            return
        text, tip = spec
        rect = self._rect(o["pixel"])
        label_w = 58
        lab = QtWidgets.QLabel(text, self)
        lab.setFont(self._font(o))
        lab.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        lab.setToolTip(tip)
        self._place_rect(lab, QtCore.QRect(rect.x(), rect.y(), label_w, rect.height()))
        gap = 4
        self._place_rect(slider, QtCore.QRect(rect.x() + label_w + gap, rect.y(), max(40, rect.width() - label_w - gap), rect.height()))
        lab.setProperty("bg_parent", o["parent"])
        lab.raise_()
        self.untagged.append((lab, o))

    def _font(self, o):
        f = QtGui.QFont(o.get("fontname") or "Helvetica")
        f.setPointSizeF(float(o.get("fontsize") or 8))
        if o.get("fontweight") == "bold":
            f.setBold(True)
        return f

    def _make_widget(self, o):
        st = o.get("style")
        tag = o.get("tag") or ""
        multi = (float(o.get("max") or 0) - float(o.get("min") or 0)) > 1
        if st == "pushbutton":
            w = QtWidgets.QPushButton(self)
            if tag:
                w.clicked.connect(lambda _=False, t=tag, ww=w: self._press(t, ww))
            elif o.get("callback"):
                fn, args = o["callback"], list(o.get("callback_args") or [])
                w.clicked.connect(lambda _=False, f=fn, a=args: self._run(getattr(self.s, f), *a))
        elif st == "togglebutton":
            w = QtWidgets.QPushButton(self)
            w.setCheckable(True)
            w.clicked.connect(lambda checked, t=tag, ww=w: self._toggle(t, ww, checked))
        elif st == "checkbox":
            w = QtWidgets.QCheckBox(self)
            w.clicked.connect(lambda checked, t=tag, ww=w: self._toggle(t, ww, checked))
        elif st == "edit" and multi:
            w = QtWidgets.QPlainTextEdit(self)
            w.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        elif st == "edit":
            w = QtWidgets.QLineEdit(self)
            w.editingFinished.connect(lambda t=tag, ww=w: self._edit(t, ww))
        elif st == "text":
            w = QtWidgets.QLabel(self)
            w.setWordWrap(True)
        elif st == "popupmenu":
            w = QtWidgets.QComboBox(self)
            w.activated.connect(lambda i, t=tag, ww=w: self._popup(t, ww, i))
        elif st == "listbox":
            w = QtWidgets.QListWidget(self)
            w.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection if multi else QtWidgets.QAbstractItemView.SingleSelection)
            w.itemSelectionChanged.connect(lambda t=tag, ww=w: self._listbox(t, ww))
        elif st == "slider":
            w = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
            if tag in INDEX_SLIDERS:
                w.setProperty("index_slider", True)
                w.setRange(0, 1)
                w.valueChanged.connect(lambda _v, t=tag, ww=w: self._slider(t, ww))
            else:
                w.setRange(0, SLIDER_RES)
                w.valueChanged.connect(lambda _v, t=tag, ww=w: self._queue_slider(t, ww))
                w.sliderReleased.connect(self._flush_slider)
        else:
            return None
        w.setFont(self._font(o))
        tip = o.get("tooltip") or ""
        if tag in BASIS_SLIDER_LABELS:
            tip = BASIS_SLIDER_LABELS[tag][1]
        elif tag in ("basissoften", "basisalpha"):
            tip = BASIS_SLIDER_LABELS["basissoftenslider" if tag == "basissoften" else "basisalphaslider"][1]
        if tip:
            w.setToolTip(tip)
        w.setProperty("style_name", st)
        w.setProperty("halign", o.get("halign") or "center")
        w.setProperty("fg", list(o.get("fg") or [0, 0, 0]))
        if not o.get("tag"):
            self._apply_widget(w, "String", o.get("string"))
            self._apply_widget(w, "BackgroundColor", o.get("bg"))
        return w

    def _build_tables(self):
        self.tables = {}
        for tag, pixel in INFOTABLES.items():
            t = QtWidgets.QTableWidget(self)
            t.setFont(QtGui.QFont("Helvetica", 8))
            t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            self._place(t, pixel)
            t.setProperty("bg_parent", "infopan1")
            t.raise_()
            self.tables[tag] = t

    # ---------------------------------------------------------------- model -> widgets
    def _apply_all(self):
        for tag, ws in self.widgets.items():
            ctrls = self.s.ui.get(tag, [])
            for k, w in enumerate(ws):
                c = ctrls[min(k, len(ctrls) - 1)] if ctrls else None
                if c is None:
                    continue
                for prop in ("Min", "Max", "String", "Value", "Enable", "BackgroundColor", "Visible", "SliderStep"):
                    self._apply_widget(w, prop, c.get(prop), c)
        self._refresh_visibility()

    def _apply_widget(self, w, prop, value, c=None):
        st = w.property("style_name")
        w.blockSignals(True)
        try:
            if prop == "String":
                lines = _lines(value)
                if st in ("pushbutton", "togglebutton", "checkbox"):
                    w.setText(lines[0] if lines else "")
                elif st == "text":
                    w.setText("\n".join(lines))
                    al = {"left": QtCore.Qt.AlignLeft, "right": QtCore.Qt.AlignRight}.get(w.property("halign"), QtCore.Qt.AlignHCenter)
                    w.setAlignment(al | QtCore.Qt.AlignVCenter)
                elif isinstance(w, QtWidgets.QPlainTextEdit):
                    w.setPlainText("\n".join(lines))
                elif isinstance(w, QtWidgets.QLineEdit):
                    w.setText(lines[0] if len(lines) == 1 else " ".join(lines))
                    w.setCursorPosition(0)
                elif st == "popupmenu":
                    w.clear()
                    w.addItems(lines)
                    if c is not None:
                        self._apply_widget(w, "Value", c.get("Value"), c)
                elif st == "listbox":
                    w.clear()
                    w.addItems([s for s in lines] if lines != [""] else [])
                    if c is not None:
                        self._apply_widget(w, "Value", c.get("Value"), c)
            elif prop == "Value":
                if st == "popupmenu":
                    try:
                        w.setCurrentIndex(int(np.ravel(value)[0]) - 1)
                    except (TypeError, ValueError, IndexError):
                        pass
                elif st == "listbox":
                    w.clearSelection()
                    for v in np.atleast_1d(np.asarray(value if value is not None else [], float)).ravel():
                        if np.isfinite(v) and 1 <= int(v) <= w.count():
                            w.item(int(v) - 1).setSelected(True)
                            w.setCurrentRow(int(v) - 1, QtCore.QItemSelectionModel.NoUpdate)
                elif st in ("togglebutton", "checkbox"):
                    mx = float(c.get("Max", 1)) if c else 1.0
                    w.setChecked(bool(np.ravel(value)[0] == mx) if value is not None and np.size(value) else False)
                elif st == "slider" and c is not None:
                    self._show_slider_value(w, c, value)
            elif prop in ("Min", "Max") and st == "listbox" and c is not None:
                multi = float(c.get("Max") or 0) - float(c.get("Min") or 0) > 1
                w.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection if multi else QtWidgets.QAbstractItemView.SingleSelection)
            elif prop in ("Min", "Max", "SliderStep") and st == "slider" and c is not None:
                self._show_slider_range(w, c)
                self._apply_widget(w, "Value", c.get("Value"), c)
            elif prop == "Enable":
                en = str(value or "on").lower()
                if self._cg_step_off(w.property("bg_tag") or ""):
                    en = "off"
                if isinstance(w, (QtWidgets.QLineEdit, QtWidgets.QPlainTextEdit)):
                    w.setEnabled(en != "off")
                    w.setReadOnly(en == "inactive")
                else:
                    w.setEnabled(en == "on" or (en == "inactive" and st == "text"))
                self._sync_disabled_look(w, en)
            elif prop == "BackgroundColor" and value is not None:
                fg = _css(w.property("fg") or [0, 0, 0])
                bg = _css(value)
                if st == "text":
                    w.setStyleSheet(f"QLabel {{ background: {bg}; color: {fg}; }}")
                    w.setAutoFillBackground(True)
                elif st in ("pushbutton", "togglebutton"):
                    w.setStyleSheet(
                        f"QPushButton {{ background: {bg}; color: {fg}; border: 1px solid #888; padding: 0px; }}"
                        "QPushButton:checked { border: 2px inset #555; }"
                        "QPushButton:disabled { color: #888; }"
                    )
            elif prop == "Visible":
                w.setProperty("own_visible", str(value or "on").lower() == "on")
                self._update_visible(w)
        finally:
            w.blockSignals(False)

    def _chain_visible(self, parent):
        while parent and parent in self.panel_visible:
            if not self.panel_visible[parent]:
                return False
            parent = self.parent_of.get(parent)
        return True

    def _update_visible(self, w):
        own = w.property("own_visible")
        own = True if own is None else bool(own)
        w.setVisible(own and self._chain_visible(w.property("bg_parent")))

    def _refresh_visibility(self):
        for tag, box in self.panels.items():
            box.setVisible(self._chain_visible(tag))
        for pan, canvas in self.canvases.items():
            canvas.setVisible(self._chain_visible(pan))
        for ws in self.widgets.values():
            for w in ws:
                self._update_visible(w)
        for w, _ in self.untagged:
            self._update_visible(w)
        for t in self.tables.values():
            self._update_visible(t)

    # ---------------------------------------------------------------- widgets -> model
    def _store(self, tag, w, prop, value):
        """Write a user change into the control model (all duplicates share state
        in MATLAB only per handle; the first handle is the one callbacks read)."""
        ctrls = self.s.ui.get(tag, [])
        k = int(w.property("bg_k") or 0)
        if ctrls:
            ctrls[min(k, len(ctrls) - 1)][prop] = value
            if k == 0:
                for c in ctrls[1:]:
                    c[prop] = value
        return k

    def _press(self, tag, w):
        if not tag:
            return
        k = int(w.property("bg_k") or 0)
        self._run(self.s.press, tag, k)

    def _toggle(self, tag, w, checked):
        c = self.s.ui[tag][int(w.property("bg_k") or 0)]
        k = self._store(tag, w, "Value", float(c.get("Max", 1)) if checked else float(c.get("Min", 0)))
        self._run(self.s.press, tag, k)

    def _edit(self, tag, w):
        c = self.s.ui[tag][int(w.property("bg_k") or 0)]
        old = c.get("String")
        new = w.text()
        if _lines(old) == [new] or (old == new):
            return
        k = self._store(tag, w, "String", new)
        self._run(self.s.press, tag, k)

    def _popup(self, tag, w, i):
        k = self._store(tag, w, "Value", i + 1)
        self._run(self.s.press, tag, k)

    def _listbox(self, tag, w):
        sel = sorted(w.row(it) + 1 for it in w.selectedItems())
        k = self._store(tag, w, "Value", sel[0] if len(sel) == 1 else sel)
        self._run(self.s.press, tag, k)

    def _slider_limits(self, c):
        mn = float(c.get("Min") or 0)
        mx = c.get("Max")
        mx = float(mx) if mx is not None else 1.0
        return mn, mx

    def _show_slider_range(self, w, c):
        mn, mx = self._slider_limits(c)
        if w.property("index_slider"):
            lo, hi = int(round(mn)), int(round(mx))
            if hi < lo:
                hi = lo
            w.setRange(lo, hi)
            w.setSingleStep(1)
            w.setPageStep(max(1, (hi - lo) // 10))
        else:
            w.setRange(0, SLIDER_RES)
            ss = np.ravel(c.get("SliderStep") or [0.01, 0.1])
            w.setSingleStep(max(1, int(round(float(ss[0]) * SLIDER_RES))))
            w.setPageStep(max(1, int(round(float(ss[1]) * SLIDER_RES))))

    def _show_slider_value(self, w, c, value):
        mn, mx = self._slider_limits(c)
        v = float(np.ravel(value)[0]) if value is not None and np.size(value) else mn
        if w.property("index_slider"):
            if w.maximum() < w.minimum():
                self._show_slider_range(w, c)
            w.setValue(int(min(w.maximum(), max(w.minimum(), round(v)))))
        elif mx <= mn:
            w.setValue(0)
        else:
            v = min(mx, max(mn, v))
            w.setValue(int(round((v - mn) / (mx - mn) * SLIDER_RES)))

    def _sync_disabled_look(self, w, en):
        """macOS Qt leaves a disabled line edit or combo white, so paint those gray."""
        if isinstance(w, QtWidgets.QLineEdit):
            kind = "QLineEdit"
        elif isinstance(w, QtWidgets.QPlainTextEdit):
            kind = "QPlainTextEdit"
        elif isinstance(w, QtWidgets.QComboBox):
            kind = "QComboBox"
        else:
            return
        if en == "off":
            w.setStyleSheet(
                f"{kind}:disabled {{ background-color: #d5d5d5; color: #666666; }}"
                + (f"{kind}::drop-down:disabled {{ background-color: #d5d5d5; }}" if kind == "QComboBox" else "")
            )
        elif not w.styleSheet():
            return
        else:
            w.setStyleSheet("")

    def _cg_step_off(self, tag):
        """A coarse-grain field stays gray while its step's On button is off."""
        for prefix in ("prepA", "prepB", "prepC"):
            if tag.startswith(prefix) and tag[len(prefix):] in _CG_FIELDS:
                try:
                    return float(np.ravel(self.s.get(prefix + "on", "Value"))[0]) != 1.0
                except (TypeError, ValueError):
                    return False
        return False

    def _slider_value(self, tag, w):
        c = self.s.ui[tag][int(w.property("bg_k") or 0)]
        if w.property("index_slider"):
            return float(w.value())
        mn, mx = self._slider_limits(c)
        if mx <= mn:
            return mn
        return mn + (mx - mn) * w.value() / SLIDER_RES

    def _queue_slider(self, tag, w):
        self._slider_pending = (tag, w)
        self._slider_timer.start()

    def _flush_slider(self):
        self._slider_timer.stop()
        pending = self._slider_pending
        self._slider_pending = None
        if pending:
            self._slider(*pending)

    def _slider(self, tag, w):
        k = self._store(tag, w, "Value", self._slider_value(tag, w))
        self._run(self.s.press, tag, k)

    def _run(self, fn, *args):
        try:
            fn(*args)
        except Exception as err:  # noqa: BLE001 - MATLAB prints callback errors and keeps the GUI alive
            traceback.print_exc()
            print(f"Error while evaluating callback: {err}", file=sys.stderr)
            log = getattr(self.s.dialogs, "log", None)
            if log is not None:
                log.append(("error", str(err)))
        finally:
            self._draw_dirty()

    # ---------------------------------------------------------------- session events
    def _on_session(self, what, prop, value):
        if prop is not None:
            tag = what
            ctrls = self.s.ui.get(tag, [])
            for k, w in enumerate(self.widgets.get(tag, [])):
                c = ctrls[min(k, len(ctrls) - 1)] if ctrls else None
                self._apply_widget(w, prop, value, c)
                if prop in ("Min", "Max"):
                    self._apply_widget(w, "SliderStep", None, c)
            return
        key = what[0] if isinstance(what, tuple) else what
        if key == "iguess_manual":
            key = "iguess"
        if key in PLOT_EVENTS:
            self._plot(key)
        elif key == "cla8":
            self._clear(["axes8"])
        elif key == "cla":
            self._clear(list(self.axes))
        elif key == "panel":
            p = int(self.s.D["gui"]["activepanel"])
            for k in range(1, 10):
                self.panel_visible[f"figpan{k}"] = k == p
                self.panel_visible[f"secpan{k}"] = k == p
            self._refresh_visibility()
        elif key == "infopanel":
            p = int(self.s.D["gui"]["activeinfopanel"])
            for k in range(1, 4):
                self.panel_visible[f"infopan{k}"] = k == p
            self._refresh_visibility()
        elif key == "info":
            self._fill_tables()
        elif key == "busy":
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            self._busy_depth += 1
        elif key == "idle":
            while self._busy_depth > 0:
                QtWidgets.QApplication.restoreOverrideCursor()
                self._busy_depth -= 1
        QtWidgets.QApplication.processEvents()

    def _home(self, tags):
        for t in tags:
            self.axes[t].set_position(self.axes_home[t])

    def _clear(self, tags):
        for t in tags:
            plots._clear(self.axes[t])
        self._home(tags)
        self._dirty = True
        self._draw_dirty()

    def _plot(self, key):
        tags = NOTIFY_AXES[key]
        self._home(tags)
        try:
            plots.PLOTTERS[key](self.s, self.axes)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        self._dirty = True
        self._draw_dirty()

    def _draw_dirty(self):
        if getattr(self, "_dirty", False):
            for c in self.canvases.values():
                if c.isVisible():
                    c.draw_idle()
            self._dirty = False

    def _on_waitbar(self, frac, msg):
        self.waitbar.update_bar(frac, msg)
        QtWidgets.QApplication.processEvents()

    def _on_liveview(self, lview):
        self._home(["axes7"])
        try:
            plots.plotliveview(self.s, self.axes, lview)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        self.canvases["figpan7"].draw()
        QtWidgets.QApplication.processEvents()

    def _fill_tables(self):
        g = self.s.tables.get("infogeneral")
        t = self.tables["infogeneral"]
        if g:
            t.setColumnCount(1)
            t.setRowCount(len(g["Data"]))
            t.setVerticalHeaderLabels([str(r) for r in g["RowName"]])
            t.setHorizontalHeaderLabels(["value"])
            for i, v in enumerate(g["Data"]):
                t.setItem(i, 0, QtWidgets.QTableWidgetItem(_fmt(v)))
            t.horizontalHeader().setStretchLastSection(True)
        c = self.s.tables.get("infocorrelation")
        t = self.tables["infocorrelation"]
        if c:
            data = np.atleast_2d(np.asarray(c["Data"], float))
            t.setColumnCount(len(c["ColumnName"]))
            t.setHorizontalHeaderLabels(c["ColumnName"])
            t.setRowCount(data.shape[0] if data.size else 0)
            for i in range(t.rowCount()):
                for j in range(data.shape[1]):
                    t.setItem(i, j, QtWidgets.QTableWidgetItem(_fmt(data[i, j])))
            t.resizeColumnsToContents()

    def _axes_for(self, kind):
        p = int(self.s.D["gui"]["activepanel"])
        return self.axes.get({2: "axes2", 3: "axes3", 4: "axes41", 5: "axes4", 7: "axes7", 8: "axes8"}.get(p, "axes1"))

    # ---------------------------------------------------------------- figure events
    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.KeyPress and ev.key() == QtCore.Qt.Key_Escape and obj in self.canvases.values():
            self._run(self.s.keypress, "escape", None)
            return False
        if ev.type() == QtCore.QEvent.Wheel and obj in self.canvases.values():
            dy = ev.angleDelta().y()
            if dy:
                self._run(self.s.scroll, -1 if dy > 0 else 1)
            return True
        return super().eventFilter(obj, ev)

    def keyPressEvent(self, ev):
        keymap = {
            QtCore.Qt.Key_Left: "leftarrow",
            QtCore.Qt.Key_Right: "rightarrow",
            QtCore.Qt.Key_Up: "uparrow",
            QtCore.Qt.Key_Down: "downarrow",
            QtCore.Qt.Key_Escape: "escape",
        }
        key = keymap.get(ev.key(), ev.text())
        mod = "control" if ev.modifiers() & (QtCore.Qt.ControlModifier | QtCore.Qt.MetaModifier) else None
        if key:
            self._run(self.s.keypress, key, mod)
        else:
            super().keyPressEvent(ev)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit_layout()

    def _toggle_full_screen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _fit_layout(self):
        if self._fitting or not hasattr(self, "panels") or self.W <= 0 or self.H <= 0 or self.width() <= 0 or self.height() <= 0:
            return
        self._fitting = True
        try:
            scale = min(self.width() / self.W, self.height() / self.H)
            if scale <= 0:
                return
            ox = (self.width() - self.W * scale) / 2
            oy = (self.height() - self.H * scale) / 2
            for w in self.findChildren(QtWidgets.QWidget):
                home = w.property("home_rect")
                if not isinstance(home, QtCore.QRect):
                    continue
                w.setGeometry(
                    int(round(ox + home.x() * scale)),
                    int(round(oy + home.y() * scale)),
                    max(1, int(round(home.width() * scale))),
                    max(1, int(round(home.height() * scale))),
                )
            for box in self.panels.values():
                self._style_panel(box, scale)
            for canvas in self.canvases.values():
                canvas.draw_idle()
        finally:
            self._fitting = False

    def closeEvent(self, ev):
        while self._busy_depth > 0:
            QtWidgets.QApplication.restoreOverrideCursor()
            self._busy_depth -= 1
        super().closeEvent(ev)


def _fmt(v):
    if isinstance(v, str):
        return v
    a = np.asarray(v)
    if a.size == 1:
        x = a.ravel()[0]
        if isinstance(x, (np.floating, float)):
            return f"{x:.5g}"
        return str(x)
    return str(v)


def force_light_mode(app: QtWidgets.QApplication) -> None:
    """Ignore the OS dark theme so controls match MATLAB's light grey UI."""
    try:
        app.styleHints().setColorScheme(QtCore.Qt.ColorScheme.Light)
    except (AttributeError, TypeError):
        pass
    app.setStyle("Fusion")
    pal = QtGui.QPalette()
    window = QtGui.QColor(240, 240, 240)
    base = QtGui.QColor(255, 255, 255)
    text = QtGui.QColor(0, 0, 0)
    disabled = QtGui.QColor(120, 120, 120)
    highlight = QtGui.QColor(48, 140, 198)
    button = QtGui.QColor(225, 225, 225)
    roles = [
        (QtGui.QPalette.Window, window),
        (QtGui.QPalette.WindowText, text),
        (QtGui.QPalette.Base, base),
        (QtGui.QPalette.AlternateBase, QtGui.QColor(233, 233, 233)),
        (QtGui.QPalette.Text, text),
        (QtGui.QPalette.Button, button),
        (QtGui.QPalette.ButtonText, text),
        (QtGui.QPalette.BrightText, QtGui.QColor(255, 255, 255)),
        (QtGui.QPalette.Highlight, highlight),
        (QtGui.QPalette.HighlightedText, QtGui.QColor(255, 255, 255)),
        (QtGui.QPalette.ToolTipBase, base),
        (QtGui.QPalette.ToolTipText, text),
        (QtGui.QPalette.Light, QtGui.QColor(255, 255, 255)),
        (QtGui.QPalette.Midlight, QtGui.QColor(245, 245, 245)),
        (QtGui.QPalette.Dark, QtGui.QColor(160, 160, 160)),
        (QtGui.QPalette.Mid, QtGui.QColor(180, 180, 180)),
        (QtGui.QPalette.Shadow, QtGui.QColor(105, 105, 105)),
        (QtGui.QPalette.Link, highlight),
        (QtGui.QPalette.LinkVisited, QtGui.QColor(100, 60, 140)),
    ]
    if hasattr(QtGui.QPalette, "PlaceholderText"):
        roles.append((QtGui.QPalette.PlaceholderText, QtGui.QColor(128, 128, 128)))
    for role, color in roles:
        pal.setColor(QtGui.QPalette.Active, role, color)
        pal.setColor(QtGui.QPalette.Inactive, role, color)
    for role in (QtGui.QPalette.WindowText, QtGui.QPalette.Text, QtGui.QPalette.ButtonText):
        pal.setColor(QtGui.QPalette.Disabled, role, disabled)
    pal.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.Base, QtGui.QColor(245, 245, 245))
    pal.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.Button, QtGui.QColor(235, 235, 235))
    pal.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.Highlight, QtGui.QColor(190, 190, 190))
    app.setPalette(pal)


def create_app(argv=None) -> QtWidgets.QApplication:
    os.environ.setdefault("QT_MAC_WANTS_LAYER", "1")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("PyBasicGDIC")
    app.setOrganizationName("PyBasicGDIC")
    force_light_mode(app)
    apply_app_icon(app)
    return app


def _splash_pixmap() -> QtGui.QPixmap:
    try:
        data = (resources.files("basicgdic") / "data" / "splash.png").read_bytes()
        pix = QtGui.QPixmap()
        if pix.loadFromData(data):
            return pix
    except (FileNotFoundError, OSError, TypeError, ModuleNotFoundError, AttributeError):
        pass
    fallback = Path(__file__).resolve().parent.parent / "data" / "splash.png"
    if fallback.is_file():
        return QtGui.QPixmap(str(fallback))
    return QtGui.QPixmap()


def _want_startup_homage() -> bool:
    if os.environ.get("BASICGDIC_NO_SPLASH", "").strip().lower() in {"1", "true", "yes"}:
        return False
    if os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen":
        return False
    return True


def show_startup_homage(parent=None) -> None:
    """Startup homage to Jan Neggers with citation DOIs from BasicGDIC Help."""
    if not _want_startup_homage():
        return

    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("PyBasicGDIC")
    dlg.setModal(True)
    dlg.setWindowFlags(dlg.windowFlags() & ~QtCore.Qt.WindowContextHelpButtonHint)

    lay = QtWidgets.QVBoxLayout(dlg)
    lay.setSpacing(12)
    lay.setContentsMargins(20, 20, 20, 16)

    pix = _splash_pixmap()
    if not pix.isNull():
        label = QtWidgets.QLabel()
        label.setAlignment(QtCore.Qt.AlignCenter)
        label.setPixmap(pix.scaled(280, 280, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
        lay.addWidget(label)

    title = QtWidgets.QLabel(f"PyBasicGDIC {__version__}")
    title.setAlignment(QtCore.Qt.AlignCenter)
    tf = title.font()
    tf.setPointSize(16)
    tf.setBold(True)
    title.setFont(tf)
    lay.addWidget(title)

    homage = QtWidgets.QLabel(
        "Original code in MATLAB by Jan Neggers (© 2017).\n"
        "Ported to Python by Bart Verhaegh."
    )
    homage.setAlignment(QtCore.Qt.AlignCenter)
    homage.setWordWrap(True)
    lay.addWidget(homage)

    cite = QtWidgets.QLabel(
        "Please cite BasicGDIC / the underlying methods:<br>"
        "Neggers et al., <i>Exp. Mech.</i> 54:717–727 (2014)<br>"
        f'<a href="https://doi.org/{CITATION_DOI_EM}">https://doi.org/{CITATION_DOI_EM}</a><br><br>'
        "Neggers et al., <i>Int. J. Numer. Meth. Engng</i> (2015)<br>"
        f'<a href="https://doi.org/{CITATION_DOI_IJNME}">https://doi.org/{CITATION_DOI_IJNME}</a>'
    )
    cite.setAlignment(QtCore.Qt.AlignCenter)
    cite.setWordWrap(True)
    cite.setOpenExternalLinks(True)
    cite.setTextInteractionFlags(QtCore.Qt.TextBrowserInteraction)
    lay.addWidget(cite)

    bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok)
    bb.accepted.connect(dlg.accept)
    lay.addWidget(bb)

    dlg.resize(420, dlg.sizeHint().height())
    dlg.exec()


def main(argv=None):
    app = create_app(argv)
    w = MainWindow()
    w.show()
    show_startup_homage(w)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
