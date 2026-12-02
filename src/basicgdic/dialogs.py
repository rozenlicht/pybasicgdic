"""Dialog interface. The GUI provides Qt implementations; scripts use queues.

Return conventions follow the MATLAB helpers (inputdlgjn, questdlgjn, ...):
* uigetfile -> (names, path) or None on cancel
* uiputfile -> (name, path) or None
* inputdlg  -> list of strings or None (cancel)
* questdlg  -> button string ('' when closed)
* listdlg   -> (selection list (1-based), ok)
* selectarea(B, kind, *args) -> (A, P): control points and evaluated curve
* ginput(n) -> array (n x 2 or n x 3 with button)
"""

from __future__ import annotations

from collections import defaultdict, deque

import numpy as np


class DialogQueueEmpty(RuntimeError):
    pass


class SelectionCancelled(Exception):
    """The user pressed Escape while positioning a selectarea shape."""


class ScriptedDialogs:
    def __init__(self):
        self.queue = defaultdict(deque)
        self.log = []

    def push(self, kind, value):
        self.queue[kind].append(value)

    def _pop(self, kind):
        if not self.queue[kind]:
            raise DialogQueueEmpty(f"no scripted answer for {kind}")
        return self.queue[kind].popleft()

    def msgdlg(self, lines):
        self.log.append(("msgdlgjn", lines))

    def questdlg(self, question, title, b1, b2=None, default=None):
        self.log.append(("questdlgjn", question))
        if self.queue["questdlgjn"]:
            return self._pop("questdlgjn")
        return b1

    def inputdlg(self, prompt, title, nlines, defans):
        a = self._pop("inputdlgjn")
        if isinstance(a, str) and a == "cancel":
            return None
        if a is None or (isinstance(a, (list, tuple)) and len(a) == 0):
            return [str(v) for v in defans]
        return [str(v) for v in a]

    def listdlg(self, liststring, **kw):
        sel = self._pop("listdlgjn")
        sel = list(np.atleast_1d(sel).astype(int)) if sel is not None else []
        return sel, bool(sel)

    def uigetfile(self, filters, title, basedir, multiselect=False):
        v = self._pop("uigetfile")
        if v is None:
            return None
        return v[0], v[1]

    def uiputfile(self, default, title):
        v = self._pop("uiputfile")
        if v is None:
            return None
        return v[0], v[1]

    def selectarea(self, B, kind="rect", *args):
        v = self._pop("selectarea")
        if isinstance(v, (list, tuple)) and len(v) == 2 and not np.isscalar(v[0]) and np.ndim(v[0]) == 2:
            return np.asarray(v[0], float), np.asarray(v[1], float)
        if isinstance(v, (list, tuple)) and len(v) == 1:
            A = np.asarray(v[0], float)
            return A, A
        A = np.asarray(v, float)
        return A, A

    def ginput(self, n=1):
        return np.atleast_2d(np.asarray(self._pop("ginputjn"), float))

    def set_hint(self, text, highlight=True):
        """Axes title prompt while selectarea/ginput runs (no-op when scripted)."""

    def clear_hint(self):
        """Clear the axes title set by set_hint (no-op when scripted)."""
