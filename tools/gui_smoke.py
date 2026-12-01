"""Drive the Qt GUI through its widgets and compare the result with the
MATLAB reference result for the same scenario.

usage: python tools/gui_smoke.py [scenario] [--shots DIR]

The scenario's actions are replayed by clicking buttons, typing into
edit boxes and choosing popup entries in the real MainWindow (offscreen).
Only file, area and point pickers are answered from the scenario, the
same way the MATLAB scripts answer them.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6 import QtWidgets  # noqa: E402

from basicgdic.compare import compare  # noqa: E402
from basicgdic.dialogs import ScriptedDialogs  # noqa: E402
from basicgdic.gui.app import MainWindow, create_app  # noqa: E402
from basicgdic.scenario import _resolve  # noqa: E402
from basicgdic.session import Session  # noqa: E402


class GuiDriver:
    def __init__(self, w: MainWindow):
        self.w = w
        self.s = w.s
        self.q = ScriptedDialogs()
        self.s.dialogs = self.q

    def widget(self, tag, fn=None):
        ws = self.w.widgets[tag]
        if fn is None:
            return ws[0]
        for k, c in enumerate(self.s.ui[tag]):
            if c["Callback"] == fn:
                return ws[k]
        raise KeyError(fn)

    def section(self, k):
        self.widget(f"secbut{k}").click()

    def click(self, tag, fn=None):
        w = self.widget(tag, fn)
        if not w.isEnabled():
            # the MATLAB replay script invokes callbacks of disabled controls too
            # (e.g. after an error left the GUI busy); a user would press Esc
            print(f"[gui] {tag} is disabled; invoking its callback directly")
            k = self.w.widgets[tag].index(w)
            self.w._run(self.s.press, tag, k)
            return
        w.click()

    def type(self, tag, text):
        w = self.widget(tag)
        w.setText(str(text))
        w.editingFinished.emit()

    def choose(self, tag, label=None, value=None):
        w = self.widget(tag)
        i = (value - 1) if value is not None else [w.itemText(k) for k in range(w.count())].index(label)
        w.setCurrentIndex(i)
        w.activated.emit(i)

    def check(self, tag, on):
        w = self.widget(tag)
        if w.isChecked() != bool(on):
            w.click()

    def set(self, tag, a):
        st = self.s.ui[tag][0]["Style"]
        if st == "popupmenu":
            if "choice" in a:
                self.choose(tag, label=a["choice"])
            else:
                self.choose(tag, value=int(a["value"]))
        elif st in ("checkbox", "togglebutton"):
            self.check(tag, a["value"])
        elif st == "edit":
            if "value" in a:
                self.s.set(tag, "Value", a["value"])
            self.type(tag, a["string"])
        elif st == "slider":
            # exact MATLAB slider values; a QSlider position is quantised
            self.s.set(tag, "Value", float(a["value"]))
            self.w._run(self.s.press, tag, 0)
        elif st == "listbox":
            w = self.widget(tag)
            w.blockSignals(True)
            w.clearSelection()
            for v in np.atleast_1d(a["value"]):
                w.item(int(v) - 1).setSelected(True)
            w.blockSignals(False)
            w.itemSelectionChanged.emit()
        else:
            raise ValueError(f"cannot drive {tag} ({st})")

    def act(self, a):
        op = a["op"]
        q = self.q
        if op == "fileadd":
            q.push("uigetfile", (list(a["files"]), _resolve(a["dir"]) + os.sep))
            self.click("fileadd")
        elif op == "roi":
            q.push("selectarea", np.asarray(a["rect"], float).reshape(2, 2))
            self.click("roiset")
        elif op == "basis":
            lst = self.s.get("basislist", "String")
            while len(lst) < a["id"]:
                self.click("basisnew")
                lst = self.s.get("basislist", "String")
            lw = self.widget("basislist")
            lw.setCurrentRow(a["id"] - 1)
            self.choose("basistype", label=a["type"])
            for tag in ("basisname", "basisboundary", "basisrows", "basiscols", "basisorder"):
                self.type(tag, a[tag[5:]])
            self.click("basisdefine")
        elif op == "set":
            tag = a["tag"]
            if not a.get("callback"):
                if "string" in a:
                    self.s.set(tag, "String", a["string"])
                if "value" in a:
                    self.s.set(tag, "Value", a["value"])
                if "choice" in a:
                    self.s.set(tag, "Value", self.s.get(tag, "String").index(a["choice"]) + 1)
            else:
                self.set(tag, a)
        elif op == "fn":
            for w, o in self.w.untagged:
                if o.get("callback") == a["fn"]:
                    w.click()
                    break
            else:
                raise KeyError(a["fn"])
        elif op == "press":
            if "answers" in a:
                q.push("inputdlgjn", list(a["answers"]))
            tag = a["tag"]
            self.click(tag)
        elif op == "rescompute":
            # the MATLAB replay script calls rescompute() directly; the popup's own callback is plotres
            strs = self.s.get("resstraindef", "String")
            self.s.set("resstraindef", "Value", strs.index(a["straindef"]) + 1)
            self.w._run(self.s.rescompute)
        elif op == "mask":
            self.choose("masktool", label=a["tool"])
            if a["tool"].startswith("spot"):
                q.push("ginputjn", np.asarray(a["point"], float).ravel())
            elif "curve" in a:
                q.push("selectarea", (np.asarray(a["points"], float), np.asarray(a["curve"], float)))
            else:
                q.push("selectarea", (np.asarray(a["points"], float),))
            self.click("mask" + a["mode"])
        elif op == "iguessaddauto":
            q.push("inputdlgjn", list(a["answers"]))
            q.push("selectarea", np.asarray(a["rect"], float).reshape(2, 2))
            self.click("iguessaddauto")
        elif op == "iguessframe":
            self.type("iguessid", str(a["frame"]))
            fn, tag = {
                "zero": ("iguessframezero", "iguessdelone"),
                "auto": ("iguessframeauto", "iguessdelbox"),
                "interpolate": ("iguessframeint", "iguessdelall"),
            }[a["kind"]]
            if "answers" in a:
                q.push("inputdlgjn", list(a["answers"]))
            self.click(tag, fn)
        elif op == "cor2iguess":
            q.push("inputdlgjn", list(a["answers"]))
            self.click("cor2iguess")
        elif op == "callback":
            self.click(a["tag"], a["fn"])
        elif op == "queue":
            v = a["value"]
            if a["kind"] in ("ginputjn", "selectarea") and not isinstance(v, str):
                v = np.asarray(v, float)
            q.push(a["kind"], v)
        else:
            raise ValueError(f"op {op} not supported by the GUI driver")
        QtWidgets.QApplication.processEvents()


def main(argv):
    name = "affine_poly"
    shots = None
    args = list(argv)
    if "--shots" in args:
        i = args.index("--shots")
        shots = Path(args[i + 1]).resolve()
        del args[i : i + 2]
    if args:
        name = args[0]
    app = create_app([])
    work = tempfile.mkdtemp(prefix="bgdic_gui_")
    old = os.getcwd()
    os.chdir(work)
    try:
        w = MainWindow(Session(cwd=work), simple_dic=False)
        w.show()
        drv = GuiDriver(w)
        sc = json.loads((ROOT / "examples" / "scenarios" / f"{name}.json").read_text())
        if "freemem" in sc:
            w.s.freemem_fn = lambda v=float(sc["freemem"]): v
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            for a in sc["actions"]:
                n0 = len(drv.q.log)
                drv.act(a)
                if a.get("error") and not any(k == "error" for k, _ in drv.q.log[n0:]):
                    drv.q.log.append(("error", ""))
        sd = [a["straindef"] for a in sc["actions"] if a["op"] == "rescompute"]
        reference = ROOT / "matlab_reference" / "results" / f"{name}.mat"
        rep = compare(w.s.D, str(reference), straindef=sd[-1] if sd else None, ui=w.s.ui, log=drv.q.log)
        print(f"===== {name} (driven through the Qt widgets)")
        print(rep.summary())
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            for k in range(1, 10):
                drv.section(k)
                app.processEvents()
                for c in w.canvases.values():
                    if c.isVisible():
                        c.draw()
                w.grab().save(str(shots / f"{name}_section{k}.png"))
        return 0 if not rep.failures else 1
    finally:
        os.chdir(old)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
