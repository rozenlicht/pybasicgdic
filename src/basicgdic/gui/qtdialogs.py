"""Qt implementations of the BasicGDIC dialogs (msgdlgjn, questdlgjn,
inputdlgjn, listdlgjn, uigetfile, uiputfile, ginputjn, selectarea).

Return values follow basicgdic.dialogs.ScriptedDialogs.
"""

from __future__ import annotations

import os

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..dialogs import SelectionCancelled
from ..fdlibm import cos as mlcos, sin as mlsin
from ..mlcompat import mlinspace


def _push_cursor(cursor):
    """Show this cursor even while busy() has a wait cursor pushed underneath."""
    app = QtWidgets.QApplication.instance()
    if app is not None:
        app.setOverrideCursor(cursor)


def _pop_cursor():
    app = QtWidgets.QApplication.instance()
    if app is not None:
        app.restoreOverrideCursor()


def _use_cursor(cursor):
    app = QtWidgets.QApplication.instance()
    if app is not None and app.overrideCursor() is not None:
        app.changeOverrideCursor(cursor)


def _lines(v):
    if v is None:
        return []
    if isinstance(v, str):
        return v.split("\n")
    return [str(s) for s in v]


def _filters(filters):
    out = []
    for pat, desc in filters:
        pats = " ".join(pat.split(";"))
        out.append(f"{desc or pat} ({pats})")
    return ";;".join(out)


def _open_dialog(filters, basedir):
    """Where the open dialog starts, and which names it lists.

    A filter with no wildcard is a suggested file (basicgdic.mat), not the
    only name that may be opened. The list then shows every file of that type.
    """
    start = basedir or os.getcwd()
    names = [f[0] for f in filters]
    if len(names) == 1 and "*" not in names[0]:
        start = os.path.join(start, names[0])
        ext = os.path.splitext(names[0])[1]
        if ext:
            filt = f"{ext[1:].upper()} files (*{ext} *{ext.upper()});;All Files (*)"
        else:
            filt = "All Files (*)"
    else:
        filt = _filters(filters)
    return start, filt


class _ListDialog(QtWidgets.QDialog):
    def __init__(self, parent, items, multi, name="Select"):
        super().__init__(parent)
        self.setWindowTitle(name)
        lay = QtWidgets.QVBoxLayout(self)
        self.lst = QtWidgets.QListWidget()
        self.lst.addItems([str(s) for s in items])
        mode = QtWidgets.QAbstractItemView.ExtendedSelection if multi else QtWidgets.QAbstractItemView.SingleSelection
        self.lst.setSelectionMode(mode)
        if items:
            self.lst.setCurrentRow(0)
        self.lst.itemDoubleClicked.connect(self.accept)
        lay.addWidget(self.lst)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


class _InputDialog(QtWidgets.QDialog):
    def __init__(self, parent, prompt, title, nlines, defans):
        super().__init__(parent)
        self.setWindowTitle(title)
        lay = QtWidgets.QVBoxLayout(self)
        self.edits = []
        nl = np.atleast_1d(nlines).astype(int)
        for k, p in enumerate(prompt):
            lay.addWidget(QtWidgets.QLabel(str(p)))
            n = int(nl[min(k, nl.size - 1)])
            d = str(defans[k]) if k < len(defans) else ""
            if n > 1:
                e = QtWidgets.QPlainTextEdit(d)
                e.setFixedHeight(18 * n + 10)
            else:
                e = QtWidgets.QLineEdit(d)
            lay.addWidget(e)
            self.edits.append(e)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self):
        return [e.toPlainText() if isinstance(e, QtWidgets.QPlainTextEdit) else e.text() for e in self.edits]


class QtDialogs:
    """Dialog provider for the GUI. ``axes_for`` returns the matplotlib axes
    that is MATLAB's current axes when an interactive selection starts."""

    def __init__(self, window, axes_for):
        self.window = window
        self.axes_for = axes_for
        self.log = []

    # ---------------------------------------------------------------- messages
    def msgdlg(self, lines):
        self.log.append(("msgdlgjn", lines))
        QtWidgets.QMessageBox.information(self.window, "", "\n".join(_lines(lines)))

    def questdlg(self, question, title, b1, b2=None, default=None):
        self.log.append(("questdlgjn", question))
        box = QtWidgets.QMessageBox(self.window)
        box.setWindowTitle(title or "")
        box.setText("\n".join(_lines(question)))
        btns = {}
        for b in (b1, b2):
            if b:
                btns[box.addButton(b, QtWidgets.QMessageBox.AcceptRole)] = b
        for btn, name in btns.items():
            if name == default:
                box.setDefaultButton(btn)
        box.exec()
        return btns.get(box.clickedButton(), "")

    def inputdlg(self, prompt, title, nlines, defans):
        dlg = _InputDialog(self.window, list(prompt), title, nlines, list(defans))
        if dlg.exec() != QtWidgets.QDialog.Accepted:
            return None
        return dlg.values()

    def listdlg(self, liststring, selectionmode="single", name="Select", **kw):
        items = liststring if isinstance(liststring, list) else [liststring]
        dlg = _ListDialog(self.window, items, selectionmode == "multiple", name)
        if dlg.exec() != QtWidgets.QDialog.Accepted:
            return [], False
        sel = sorted(dlg.lst.row(i) + 1 for i in dlg.lst.selectedItems())
        return sel, bool(sel)

    # ---------------------------------------------------------------- files
    def uigetfile(self, filters, title, basedir, multiselect=False):
        start, filt = _open_dialog(filters, basedir)
        if multiselect:
            files, _ = QtWidgets.QFileDialog.getOpenFileNames(self.window, title, start, filt)
            if not files:
                return None
            path = os.path.dirname(files[0]) + os.sep
            names = [os.path.basename(f) for f in files]
            return (names if len(names) > 1 else names[0]), path
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self.window, title, start, filt)
        if not f:
            return None
        return os.path.basename(f), os.path.dirname(f) + os.sep

    def uiputfile(self, default, title):
        f, _ = QtWidgets.QFileDialog.getSaveFileName(self.window, title, default)
        if not f:
            return None
        return os.path.basename(f), os.path.dirname(f) + os.sep

    # ---------------------------------------------------------------- picking
    def ginput(self, n=1):
        picker = _Picker(self.window, self.axes_for("ginput"), n)
        pts = picker.run()
        if not pts:
            raise RuntimeError("Interrupted by user")
        return np.array(pts, float)

    def selectarea(self, B, kind="rect", *args):
        ax = self.axes_for("selectarea")
        sel = SelectArea(self.window, ax, np.asarray(B, float), kind, *args)
        out = sel.run()
        if sel.cancelled:
            raise SelectionCancelled()
        return out

    def set_hint(self, text, highlight=True):
        """Match MATLAB title(...); color axeshl when highlight is True."""
        ax = self.axes_for("hint")
        if ax is None:
            return
        self._hint_ax = ax
        lines = text if isinstance(text, (list, tuple)) else [text]
        t = ax.set_title("\n".join(str(s) for s in lines))
        if highlight:
            rgb = self.window.s.D["gui"]["color"].get("axeshl", [0, 0, 0.7])
            t.set_color(tuple(float(c) for c in list(rgb)[:3]))
        else:
            t.set_color("k")
        ax.figure.canvas.draw_idle()
        QtWidgets.QApplication.processEvents()

    def clear_hint(self):
        ax = getattr(self, "_hint_ax", None) or self.axes_for("hint")
        self._hint_ax = None
        if ax is None:
            return
        ax.set_title("")
        ax.figure.canvas.draw_idle()
        QtWidgets.QApplication.processEvents()


class _Picker(QtCore.QObject):
    """ginputjn: wait for n clicks inside any axes; returns [x, y, button]."""

    def __init__(self, window, axes, n):
        super().__init__()
        self.window = window
        self.axes = axes
        self.n = n
        self.pts = []
        self.loop = QtCore.QEventLoop()

    def run(self):
        canvas = self.axes.figure.canvas
        cid = canvas.mpl_connect("button_press_event", self._click)
        kid = canvas.mpl_connect("key_press_event", self._key)
        old = canvas.cursor()
        canvas.setCursor(QtCore.Qt.CrossCursor)
        _push_cursor(QtCore.Qt.CrossCursor)
        try:
            self.loop.exec()
        finally:
            _pop_cursor()
            canvas.setCursor(old)
        canvas.mpl_disconnect(cid)
        canvas.mpl_disconnect(kid)
        return self.pts

    def _click(self, ev):
        if ev.inaxes is None or ev.xdata is None:
            return
        self.pts.append([ev.xdata, ev.ydata, {1: 1, 2: 2, 3: 3}.get(int(ev.button), 1)])
        if len(self.pts) >= self.n:
            self.loop.quit()

    def _key(self, ev):
        if ev.key in ("enter", "escape"):
            self.loop.quit()


def bsplines_1d(x, knots, Np):
    """The local bsplines() of selectarea.m (its own end-interval rule)."""
    x = np.asarray(x, float).ravel()
    knots = np.asarray(knots, float).ravel()
    n, Ni = x.size, knots.size
    Nn = Ni - 1
    phi = np.zeros((n, Nn))
    for i in range(1, Nn + 1):
        a, b = knots[i - 1], knots[i]
        if i == Nn - Np:
            I = (x >= a) & (x <= b)
        elif i > Nn - Np:
            I = (x > a) & (x <= b)
        else:
            I = (x >= a) & (x < b)
        phi[I, i - 1] = 1
    for p in range(1, Np + 1):
        Nn = Ni - (p + 1)
        phi1 = phi
        phi = np.zeros((n, Nn))
        for i in range(1, Nn + 1):
            k = lambda j: knots[j - 1]  # noqa: E731
            if k(i + p) == k(i):
                phi[:, i - 1] = phi1[:, i] * (k(i + p + 1) - x) / (k(i + p + 1) - k(i + 1))
            elif k(i + p + 1) == k(i + 1):
                phi[:, i - 1] = phi1[:, i - 1] * (x - k(i)) / (k(i + p) - k(i))
            else:
                phi[:, i - 1] = phi1[:, i - 1] * (x - k(i)) / (k(i + p) - k(i)) + phi1[:, i] * (k(i + p + 1) - x) / (k(i + p + 1) - k(i + 1))
    return phi


def _bspline_phi(Nb, p, closed):
    t = mlinspace(0, 1, 10 * Nb - 1)
    if closed:
        knots = mlinspace(0, 1, Nb)
        dk = knots[1] - knots[0]
        ext = dk * np.arange(1, p + 1)
        knots = np.concatenate([-ext[::-1], knots, 1 + ext])
        phi = bsplines_1d(t, knots, p)
        for k in range(p):
            phi[:, k] = phi[:, k] + phi[:, phi.shape[1] - (p - k)]
        return phi[:, : Nb - 1]
    Nk = Nb - p + 1
    knots = np.concatenate([np.zeros(p), mlinspace(0, 1, Nk), np.ones(p)])
    return bsplines_1d(t, knots, p)


class SelectArea(QtCore.QObject):
    """Interactive port of lib_bgdic/selectarea.m.

    Handles are dragged with the left button; dragging the centre handle
    moves the shape; arrow keys move it (ctrl: fine, shift: coarse); a
    double click or the context menu confirms. Polylines and B-splines get
    add/delete control point and open/close from the context menu.
    """

    N = 64

    def __init__(self, window, ax, B, shape, p=3):
        super().__init__()
        self.window = window
        self.ax = ax
        self.shape = shape.lower()
        self.p = p
        self.closed = False
        self.loop = QtCore.QEventLoop()
        xl = sorted(ax.get_xlim())
        yl = sorted(ax.get_ylim())
        self.lim = np.array([xl, yl])
        rng = np.array([xl[1] - xl[0], yl[1] - yl[0]])
        self.rsel = 0.02 * rng.mean()
        tol = rng.mean() * 1e-6
        if self.shape == "square":
            B = B[:2]
        elif self.shape == "circle":
            B = B[:2]
        elif self.shape == "ellipse":
            B = B[:3]
        elif self.shape == "polyline":
            if np.hypot(*(B[-1] - B[0])) < tol:
                self.closed = True
                B = B[:-1]
            B = np.vstack([B.mean(0), B])
        elif self.shape == "bspline":
            Nb = B.shape[0]
            if Nb < p + 1:
                raise ValueError(f"Too few control points ({Nb}) for p={p} order b-spline")
            if np.hypot(*(B[-1] - B[0])) < tol:
                self.closed = True
                self.phi = _bspline_phi(Nb, p, True)
                B = B[:-1]
            else:
                self.phi = _bspline_phi(Nb, p, False)
            B = np.vstack([B.mean(0), B])
        elif self.shape == "point":
            pass
        else:
            self.shape = "rectangle"
            B = B[:2]
            B = np.vstack([B.mean(0), B])
        self.B = B
        self.current = None
        self.color = "y"
        self.cancelled = False

    # -- shapes (same as the MATLAB sub functions)
    def _shape(self, B):
        s = self.shape
        if s == "square":
            R = np.hypot(B[1, 1] - B[0, 1], B[1, 0] - B[0, 0])
            a = np.arctan2(B[1, 1] - B[0, 1], B[1, 0] - B[0, 0])
            Ix = np.array([-1, 1, 1, -1, -1.0])
            Iy = np.array([-1, -1, 1, 1, -1.0])
            x = B[0, 0] + R * Ix * mlcos(a) - R * Iy * mlsin(a)
            y = B[0, 1] + R * Ix * mlsin(a) + R * Iy * mlcos(a)
            B = B.copy()
            B[1] = [B[0, 0] + R * mlcos(a), B[0, 1] + R * mlsin(a)]
            return x, y, B
        if s == "rectangle":
            x = B[[1, 2, 2, 1, 1], 0]
            y = B[[1, 1, 2, 2, 1], 1]
            B = B.copy()
            B[0] = B[1:3].mean(0)
            return x, y, B
        if s == "circle":
            a = mlinspace(0, 2 * np.pi, self.N)
            R = np.hypot(B[0, 0] - B[1, 0], B[0, 1] - B[1, 1])
            return B[0, 0] + R * mlcos(a), B[0, 1] + R * mlsin(a), B
        if s == "ellipse":
            a = np.hypot(B[1, 0] - B[0, 0], B[1, 1] - B[0, 1])
            b = np.hypot(B[2, 0] - B[0, 0], B[2, 1] - B[0, 1])
            phi = np.arctan2(B[1, 1] - B[0, 1], B[1, 0] - B[0, 0])
            t = mlinspace(0, 2 * np.pi, self.N)
            x = B[0, 0] + a * mlcos(t) * mlcos(phi) - b * mlsin(t) * mlsin(phi)
            y = B[0, 1] + a * mlcos(t) * mlsin(phi) + b * mlsin(t) * mlcos(phi)
            B = B.copy()
            B[1] = [B[0, 0] + a * mlcos(phi), B[0, 1] + a * mlsin(phi)]
            B[2] = [B[0, 0] + b * mlcos(phi + 0.5 * np.pi), B[0, 1] + b * mlsin(phi + 0.5 * np.pi)]
            return x, y, B
        if s == "polyline":
            idx = list(range(1, B.shape[0])) + ([1] if self.closed else [])
            B = B.copy()
            B[0] = B[1:].mean(0)
            return B[idx, 0], B[idx, 1], B
        if s == "bspline":
            x = self.phi @ B[1:, 0]
            y = self.phi @ B[1:, 1]
            B = B.copy()
            B[0] = B[1:].mean(0)
            return x, y, B
        return np.array([B[0, 0]]), np.array([B[0, 1]]), B

    def _draw(self):
        x, y, self.B = self._shape(self.B)
        fg2 = "k" if self.color in "wygc" else "w"
        self.h1.set_data(x, y)
        self.h2.set_data(x, y)
        self.h1.set_color(self.color)
        self.h2.set_color(fg2)
        hb = self.B[1:] if self.shape != "point" else self.B[:0]
        if self.closed and hb.shape[0]:
            hb = np.vstack([hb, hb[:1]])
        self.h3.set_data(hb[:, 0], hb[:, 1])
        self.h3.set_color(self.color)
        self.h3.set_markerfacecolor(fg2)
        self.h4.set_data([self.B[0, 0]], [self.B[0, 1]])
        self.h4.set_color(self.color)
        self.h4.set_markerfacecolor(fg2)
        self.ax.figure.canvas.draw_idle()

    def run(self):
        ax = self.ax
        xl, yl = ax.get_xlim(), ax.get_ylim()
        (self.h1,) = ax.plot([], [], "-", lw=2, clip_on=False)
        (self.h2,) = ax.plot([], [], "-", lw=0.5, clip_on=False)
        (self.h3,) = ax.plot([], [], "s", ms=8, clip_on=False, ls="--" if self.shape == "bspline" else "none")
        (self.h4,) = ax.plot([], [], "o", ms=8, clip_on=False)
        ax.set_xlim(xl)
        ax.set_ylim(yl)
        self._draw()
        canvas = ax.figure.canvas
        cids = [
            canvas.mpl_connect("button_press_event", self._press),
            canvas.mpl_connect("button_release_event", self._release),
            canvas.mpl_connect("motion_notify_event", self._move),
            canvas.mpl_connect("key_press_event", self._key),
        ]
        canvas.setFocus()
        old = canvas.cursor()
        canvas.setCursor(QtCore.Qt.CrossCursor)
        _push_cursor(QtCore.Qt.CrossCursor)
        try:
            self.loop.exec()
        finally:
            _pop_cursor()
            canvas.setCursor(old)
        for c in cids:
            canvas.mpl_disconnect(c)
        for h in (self.h1, self.h2, self.h3, self.h4):
            h.remove()
        canvas.draw_idle()
        x, y, B = self._shape(self.B)
        if self.shape in ("rectangle",):
            A = B[1:3]
        elif self.shape in ("polyline", "bspline"):
            A = B[1:]
        else:
            A = B
        return A.copy(), np.column_stack([np.ravel(x), np.ravel(y)])

    # -- events
    def _hit(self, ev):
        if ev.inaxes is not self.ax or ev.xdata is None:
            return None
        D = np.hypot(self.B[:, 0] - ev.xdata, self.B[:, 1] - ev.ydata)
        I = np.nonzero(D <= self.rsel)[0]
        return int(I[0]) if I.size else None

    def _press(self, ev):
        if ev.inaxes is not self.ax:
            return
        if ev.dblclick:
            self.loop.quit()
            return
        if ev.button == 3:
            self._menu(ev)
            return
        self.current = self._hit(ev)

    def _release(self, ev):
        self.current = None

    def _move(self, ev):
        canvas = self.ax.figure.canvas
        if self.current is None:
            cursor = QtCore.Qt.SizeAllCursor if self._hit(ev) is not None else QtCore.Qt.CrossCursor
            canvas.setCursor(cursor)
            _use_cursor(cursor)
            return
        if ev.inaxes is not self.ax or ev.xdata is None:
            return
        p = np.array([ev.xdata, ev.ydata])
        B = self.B.copy()
        if self.current == 0:
            B = B + (p - B[0])
        else:
            B[self.current] = p
        self.B = B
        self._draw()

    def _key(self, ev):
        key = ev.key or ""
        if key in ("enter", "return"):
            self.loop.quit()
            return
        if key == "escape":
            self.cancelled = True
            self.loop.quit()
            return
        stride = 0.05
        if key.startswith("ctrl+"):
            stride = 0.01
            key = key[5:]
        elif key.startswith("shift+"):
            stride = 0.1
            key = key[6:]
        dx = stride * np.diff(self.lim[0])[0]
        dy = stride * np.diff(self.lim[1])[0]
        U = {"up": (0, dy), "down": (0, -dy), "left": (-dx, 0), "right": (dx, 0)}.get(key)
        if U is None:
            return
        U = np.array(U, float)
        y0, y1 = self.ax.get_ylim()
        if y0 > y1:
            U[1] = -U[1]
        x0, x1 = self.ax.get_xlim()
        if x0 > x1:
            U[0] = -U[0]
        self.B = self.B + U
        self._draw()

    def _menu(self, ev):
        menu = QtWidgets.QMenu(self.window)
        menu.addAction("Confirm Selection", self.loop.quit)
        cm = menu.addMenu("Line Color")
        for code, name in (("r", "Red"), ("g", "Green"), ("b", "Blue"), ("c", "Cyan"), ("m", "Magenta"), ("y", "Yellow"), ("k", "Black"), ("w", "White")):
            cm.addAction(name, lambda c=code: self._setcolor(c))
        if self.shape in ("polyline", "bspline"):
            p = np.array([ev.xdata, ev.ydata])
            menu.addAction("Add Control Point", lambda: self._add(p))
            menu.addAction("Del Control Point", lambda: self._del(p))
            menu.addAction("Open/Close Curve", self._openclose)
        from PySide6.QtGui import QCursor

        menu.exec(QCursor.pos())

    def _setcolor(self, c):
        self.color = c
        self._draw()

    def _refit(self, B):
        if self.shape == "bspline":
            Nb = B.shape[0]
            self.phi = _bspline_phi(Nb, self.p, self.closed)
            if self.closed:
                B = B[:-1]
        self.B = np.vstack([B.mean(0), B])
        self._draw()

    def _openclose(self):
        B = self.B[1:]
        if self.closed:
            self.closed = False
            if self.shape == "bspline":
                B = np.vstack([B, B[:1]])
        else:
            self.closed = True
        self._refit(B)

    @staticmethod
    def _lpd(L, P):
        L2 = (L[1, 0] - L[0, 0]) ** 2 + (L[1, 1] - L[0, 1]) ** 2
        if L2 == 0:
            return np.hypot(L[0, 0] - P[0], L[0, 1] - P[1])
        t = ((P[0] - L[0, 0]) * (L[1, 0] - L[0, 0]) + (P[1] - L[0, 1]) * (L[1, 1] - L[0, 1])) / L2
        if t < 0:
            return np.hypot(L[0, 0] - P[0], L[0, 1] - P[1])
        if t > 1:
            return np.hypot(L[1, 0] - P[0], L[1, 1] - P[1])
        d = abs((L[1, 1] - L[0, 1]) * P[0] - (L[1, 0] - L[0, 0]) * P[1] + L[1, 0] * L[0, 1] - L[0, 0] * L[1, 1])
        return d / np.sqrt(L2)

    def _add(self, p):
        B = self.B[1:]
        N = B.shape[0]
        I = int(np.argsort(np.hypot(B[:, 0] - p[0], B[:, 1] - p[1]), kind="stable")[0]) + 1
        ins = lambda k: np.vstack([B[:k], p, B[k:]])  # noqa: E731
        if self.closed:
            if I == 1:
                d1 = self._lpd(B[[0, N - 1]], p)
                d2 = self._lpd(B[[0, 1]], p)
                B = np.vstack([B, p]) if d1 < d2 else ins(1)
            elif I == N:
                d1 = self._lpd(B[[N - 1, N - 2]], p)
                d2 = self._lpd(B[[N - 1, 0]], p)
                B = ins(N - 1) if d1 < d2 else np.vstack([B, p])
            else:
                d1 = self._lpd(B[[I - 1, I - 2]], p)
                d2 = self._lpd(B[[I - 1, I]], p)
                B = ins(I - 1) if d1 < d2 else ins(I)
            if self.shape == "bspline":
                B = np.vstack([B, B[:1]])
        else:
            if I == 1:
                B = ins(1)
            elif I == N:
                B = ins(N - 1)
            else:
                d1 = self._lpd(B[[I - 1, I - 2]], p)
                d2 = self._lpd(B[[I - 1, I]], p)
                B = ins(I - 1) if d1 < d2 else ins(I)
        self._refit(B)

    def _del(self, p):
        B = self.B[1:]
        D = np.hypot(B[:, 0] - p[0], B[:, 1] - p[1])
        if not np.any(D <= self.rsel):
            return
        I = int(np.argmin(np.abs(D - self.rsel)))
        N = 1
        if self.closed:
            if I + 1 in (1, N):
                B = B[1:].copy()
                B[-1] = B[0]
            else:
                B = np.delete(B, I, axis=0)
            if self.shape == "bspline":
                B = np.vstack([B, B[:1]])
        else:
            B = np.delete(B, I, axis=0)
        self._refit(B)
