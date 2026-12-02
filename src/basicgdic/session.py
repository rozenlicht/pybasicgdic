"""Application state and callbacks of basicgdic.m (GUI-independent).

``Session.ui`` mirrors the uicontrols (tag -> properties) and ``Session.D``
mirrors the guidata structure. Callbacks are methods with the MATLAB
callback names; ``press(tag)`` dispatches like clicking the control.
"""

from __future__ import annotations

import copy
import json
import math
import os
import re
import sys
import time
from importlib import resources
from pathlib import Path

import numpy as np

from . import dialogs as dlg
from .basis import (
    BASIS_TYPES,
    boundratiovec,
    meshgen_Q4,
    meshgen_Q8,
    meshgen_T3a,
    meshgen_T3b,
    meshgen_T3toT6,
    phibuild,
)
from .correlate import Hooks
from .corsequence import corsequence
from .iguess import IguessMixin
from .imageops import image_blur, improcess_transform, maskimage, maskindex
from .mlcompat import colvec, gradient, inpolygon, interp2_linear, mlinspace, mround, num2str
from .results import rescompute_inc
from .sections import SectionsMixin
from .status import appendinfo, appendstatus, headlessstatus

VERSION = 2.0

COLOR = {
    "fg": [1.0, 0.4, 0.0],
    "fg2": [0.8, 0.0, 0.5],
    "bg": [0.8, 0.8, 0.8],
    "hl": [0.6, 0.7, 1.0],
    "on": [0.0, 0.7, 0.0],
    "init": [0.7, 0.7, 0.7],
    "off": [0.9, 0.7, 0.1],
    "axeshl": [0.0, 0.0, 0.7],
}


def gui_defaults(screensize=(1, 1, 1920, 1200), figsize=(1200, 700), pc=None):
    """D.gui.pos/color/fontsize/fixwidthfont/linewidth/markersize as built by basicgdic.m."""
    import json
    import sys

    if pc is None:
        pc = sys.platform.startswith("win")
    pos = {"h": 700, "w": 1200}
    pos["x"] = (screensize[2] - pos["w"]) / 2
    pos["y"] = (screensize[3] - pos["h"]) / 2
    fontsize = [9 - 2, 11 - 2, 13 - 2, 18 - 2] if pc else [9 - 1, 11 - 1, 13 - 1, 18 - 1]
    fixwidthfont = "FixedWidth" if pc else "Monospaced"
    color = {k: np.array(v) for k, v in COLOR.items()}
    color["axesfg"] = color["bg"]
    color["waitbar1"] = color["hl"]
    color["waitbar2"] = color["fg"]
    color["c"] = [np.array([0.8, 0, 0]), np.array([0.8, 0, 0]), np.array([0, 0, 0.8])]
    color["cmap"] = np.repeat(mlinspace(0, 1, 64)[:, None], 3, axis=1)
    color["cmapoverlay"] = np.array(json.loads(Path(_data_path("colormaps.json")).read_text(encoding="utf-8"))["parula64"])
    pos["w"], pos["h"] = figsize
    m = 10
    pan = {"margin": m, "width": 250}
    pan["width3"] = pos["w"] - (3 * m + pan["width"])
    pan["height1"] = 0.39 * (pos["h"] - 3 * m)
    pan["height2"] = 0.59 * (pos["h"] - 3 * m)
    pan["height3"] = pos["h"] - (2 * m)
    pan["height4"] = 0.02 * (pos["h"] - 3 * m)
    pos["pan"] = pan
    pos["pan1"] = np.array([m, 2 * m + pan["height2"] + pan["height4"], pan["width"], pan["height1"]])
    pos["pan2"] = np.array([m, m, pan["width"], pan["height2"]])
    pos["pan3"] = np.array([2 * m + pan["width"], m, pan["width3"], pan["height3"]])
    pos["pan4"] = np.array([m, 1.5 * m + pan["height2"], pan["width"], pan["height4"]])
    pos["but"] = {"x": 0.2, "y": mlinspace(0.90, 0.05, 9), "width": 0.7, "height": 0.08, "indx": 0.07, "indwidth": 0.1}
    sec1 = {"x1": 0.05, "x2": 0.5, "y": mlinspace(0.92, 0.02, 17), "w1": 0.3, "w2": 0.2, "w3": 0.45, "w4": 0.9, "h1": 0.048, "h2": 0.75}
    sec1["x3"] = sec1["x1"] + 0.2
    sec1["w5"] = 0.18
    sec1["w6"] = sec1["w4"] - 0.2
    sec1["wb"] = (sec1["w4"] / 3) - 0.01
    sec1["xb"] = np.array([sec1["x1"], sec1["x1"] + 1 * sec1["wb"] + 1 * 0.01, sec1["x1"] + 2 * sec1["wb"] + 2 * 0.01])
    pos["sec1"] = sec1
    pos["fig"] = {"x1": 0.05, "x2": 0.14, "x3": 0.89, "y1": 0.01, "y2": 0.1, "w1": 0.08, "w2": 0.84, "w4": 0.9, "h1": 0.03, "h2": 0.85}
    pos["cgx"] = mlinspace(10, pos["pan3"][2] - 10, 5)
    pos["cgy"] = 10
    pos["cgh"] = min(451, pos["pan3"][3])
    pos["cgw"] = np.diff(pos["cgx"][:2])[0] - 5
    pos["cg"] = np.array([[pos["cgx"][k], pos["cgy"], pos["cgw"], pos["cgh"]] for k in range(4)])
    pos["ipan"] = np.array([0, 0, 1, 1])
    x, y, w, h, h2 = [0.02, 0.4], 0.05, [0.37, 0.58], 0.92, 0.03
    pos["itable"] = np.array([[x[0], y, w[0], h], [x[1], y, w[1], h]])
    pos["itxt"] = np.array([[x[0], y + h, w[0], h2], [x[1], y + h, w[1], h2]])
    return {"pos": pos, "color": color, "fontsize": fontsize, "fixwidthfont": fixwidthfont, "linewidth": 1.6, "markersize": 12}


def _data_path(name):
    return resources.files("basicgdic").joinpath("data", name)


def load_layout():
    # Windows opens text in the system code page (cp950, cp936, …). The layout
    # is UTF-8, and those bytes are not legal in every code page.
    with _data_path("gui_layout.json").open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _user_settings_dir() -> Path:
    """Writable home for basicgdic_defaults.ini when the working directory is not."""
    if sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / "PyBasicGDIC"
    elif os.name == "nt":
        path = Path(os.environ.get("APPDATA") or Path.home()) / "PyBasicGDIC"
    else:
        path = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")) / "pybasicgdic"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _directory_writable(directory: Path) -> bool:
    probe = directory / f".pybasicgdic-write-{os.getpid()}"
    try:
        probe.write_text("")
        probe.unlink()
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ ini
def iniread(filename="basicgdic_defaults.ini", cwd=None):
    cwd = cwd or os.getcwd()
    work = Path(cwd)
    writable = _directory_writable(work)
    path = work / filename
    if not path.exists():
        # basicgdic_defaults writes the default file when it is missing.
        # Finder launches the app with cwd "/", which macOS keeps read-only.
        if not writable:
            path = _user_settings_dir() / filename
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(_data_path("basicgdic_defaults.ini").read_text(encoding="utf-8"), encoding="utf-8")
    ini = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        if re.match(r"^[%#\[]", raw):
            continue
        mm = re.search(r"\s*[%#\[]", raw)
        line = raw[: mm.start()] if mm else raw
        line = line.strip()
        tok = re.match(r"^\s*(.*?)\s*:\s*(.*?)\s*=\s*(.*?)\s*$", line, flags=re.I)
        if not tok:
            break
        name, typ, value = tok.groups()
        if typ.lower() != "string":
            value = _eval_num(value)
        if name.lower() == "basedir":
            value = value.replace("\\", "/")
            if not value:
                value = cwd if writable else str(Path.home())
            elif not (value[0] == "/" or value[1:2] == ":"):
                value = os.path.join(cwd, value)
        ini[name] = {"type": typ, "value": value}
    return ini


_EVAL_NS = {"pi": math.pi, "sqrt": math.sqrt, "exp": math.exp, "log": math.log, "log10": math.log10, "true": 1, "false": 0, "Inf": math.inf, "inf": math.inf, "NaN": math.nan}


def _eval_num(s):
    """eval() of a MATLAB numeric expression (scalars and simple vectors)."""
    s = str(s).strip()
    if not s:
        return np.zeros(0)
    if s.startswith("[") and s.endswith("]"):
        parts = [p for p in re.split(r"[\s,;]+", s[1:-1]) if p]
        return np.array([_eval_num(p) for p in parts], dtype=float)
    expr = s.replace("^", "**")
    return float(eval(expr, {"__builtins__": {}}, _EVAL_NS))


def iniwrite(filename, ini):
    with open(filename, "w", encoding="utf-8") as fh:
        fh.write(f"% settings file written by basicgdic on {time.strftime('%d-%b-%Y %H:%M:%S')} \n")
        fh.write("% ================================================== \n")
        for name, item in ini.items():
            value = item["value"]
            if item["type"].lower() != "string":
                value = num2str(value) if np.isscalar(value) else " ".join(num2str(v) for v in np.ravel(value))
            fh.write(f"{name}:{item['type']} = {value}\n")
        fh.write("% ================================================== \n")


# ------------------------------------------------------------------ controls
class Control(dict):
    """A uicontrol as a property dict (String, Value, Enable, ...)."""


def _controls_from_layout(layout):
    ui = {}
    for o in layout["objects"]:
        if o["type"] != "uicontrol" or not o.get("tag"):
            continue
        c = Control(
            Style=o["style"],
            String=copy.deepcopy(o.get("string")),
            Value=o.get("value"),
            Min=o.get("min"),
            Max=o.get("max"),
            Enable=o.get("enable"),
            Visible=o.get("visible"),
            BackgroundColor=o.get("bg"),
            Callback=o.get("callback"),
            CallbackArgs=o.get("callback_args") or [],
            SliderStep=o.get("sliderstep"),
            Tooltip=o.get("tooltip"),
        )
        ui.setdefault(o["tag"], []).append(c)
    return ui


class Session(SectionsMixin, IguessMixin):
    def __init__(self, cwd=None, dialogs=None, headless_stream=None):
        self.cwd = cwd or os.getcwd()
        self.layout = load_layout()
        self.ui = _controls_from_layout(self.layout)
        self.dialogs = dialogs or dlg.ScriptedDialogs()
        self.listeners = []
        self.headless_stream = headless_stream
        self._stop = False
        self._continue = False
        self._cancel = False
        self._job = False
        self.liveview_cb = None
        self.waitbar_cb = None
        self.idle_cb = None
        self.freemem_fn = freemem
        self.workspace = {}
        self.tables = {}
        ini = iniread(cwd=self.cwd)
        self.D = {
            "version": VERSION,
            "gui": {
                "activepanel": 9,
                "activeinfopanel": 3,
                "activepatview": 1,
                "ini": ini,
                "info": [
                    {"str": "date", "val": time.strftime("%Y-%m-%d")},
                    {"str": "time", "val": time.strftime("%H:%M:%S")},
                ],
                "stat": None,
            },
            "mask": np.zeros((0, 0)),
            "basis": [{"name": None} for _ in range(4)],
        }
        g = gui_defaults()
        self.D["gui"].update(g)
        st = appendstatus([""], "Basic gdic tool started: " + time.strftime("%Y-%m-%d"))
        self.D["gui"]["stat"] = appendstatus(st, "rule")
        self.basisset()

    # -------------------------------------------------------------- control access
    def ctrl(self, tag, k=0):
        return self.ui[tag][k]

    def get(self, tag, prop):
        prop = {"string": "String", "value": "Value", "enable": "Enable"}.get(prop.lower(), prop)
        return self.ui[tag][0][prop]

    def set(self, tag, prop, value):
        prop = {"string": "String", "value": "Value", "enable": "Enable"}.get(prop.lower(), prop)
        if prop == "String" and isinstance(value, list) and self.ui[tag][0]["Style"] == "edit":
            # multi-line edit boxes store one line per cell
            value = [ln for v in value for ln in (v.split("\n") if isinstance(v, str) else [v])]
        for c in self.ui[tag]:
            c[prop] = value
        for fn in self.listeners:
            fn(tag, prop, value)

    def popup_string(self, tag):
        s = self.get(tag, "String")
        v = int(self.get(tag, "Value"))
        return s[v - 1] if isinstance(s, list) else s

    def press(self, tag, k=None):
        """Invoke the callback of the control ``tag`` (k selects duplicates)."""
        ctrls = self.ui[tag] if k is None else [self.ui[tag][k]]
        c = ctrls[0]
        name = c["Callback"]
        if not name:
            return None
        return getattr(self, name)(*c["CallbackArgs"])

    def notify(self, what):
        self.plot_state(what)
        for fn in self.listeners:
            fn(what, None, None)

    # -------------------------------------------------------------- hooks
    def is_headless(self):
        return "outputfile" in self.D

    def headless(self, s):
        """headlessstatus(s) (called by corsequence)."""
        self.headless_print(s)

    def headless_print(self, s):
        headlessstatus(s, self.headless_stream)

    def msgdlg(self, lines):
        self.dialogs.msgdlg(lines)

    def waitbar(self, frac, msg):
        if self.waitbar_cb:
            self.waitbar_cb(frac, msg)

    def stopped(self):
        return bool(self.get("corstop", "Value"))

    # -------------------------------------------------------------- startup helpers
    def basisset(self):
        D = self.D
        if not D.get("basis"):
            self.set("basislist", "String", ["basis 1", "basis 2", "basis 3", "basis 4"])
            self.set("basislist", "Value", 1)
            return
        lst = []
        done = 0
        for i, b in enumerate(D["basis"], start=1):
            if b.get("name"):
                done += 1
                lst.append(b["name"])
            else:
                lst.append(f"basis {i}")
        self.set("basislist", "String", lst)
        self.set("basislist", "Value", 1)
        self.basistype()
        for k, tag in enumerate(["prepAbasis", "prepBbasis", "prepCbasis", "finalbasis", "dicrelbasis"]):
            if k == 4:
                lst = ["same as U"] + lst
            self.set(tag, "Value", 1)
            self.set(tag, "String", list(lst))
        if done == len(D["basis"]):
            self.set("secind5", "BackgroundColor", COLOR["on"])

    def iniget(self):
        ini = copy.deepcopy(self.D["gui"]["ini"])
        for name, item in ini.items():
            if name in self.ui:
                prop = "String" if item["type"].lower() == "string" else "Value"
                item["value"] = copy.deepcopy(self.get(name, prop))
        return ini

    # ============================================================== section 1
    def fileadd(self):
        D = self.D
        filelist = self.get("filelist", "String")
        filelist = list(filelist) if isinstance(filelist, list) else [filelist]
        if D.get("files"):
            files = D["files"]
            Nfiles = len(files)
            val = self.get("filelist", "Value")
            val = np.atleast_1d(val)
            basedir = files[int(val[-1]) - 1]["path"] if val.size else files[-1]["path"]
        else:
            files = []
            Nfiles = 0
            basedir = D["gui"]["ini"]["basedir"]["value"] or self.cwd
        if D.get("files"):
            nref, mref = D["files"][0]["size"][:2]
        res = self.dialogs.uigetfile(
            [("*.bmp;*.jpg;*.tif;*.png;*.gif;*.plu;*.BMP;*.JPG;*.TIF;*.PNG;*.GIF;*.PLU", "All Image Files"), ("*.*", "All Files")],
            "add files",
            basedir,
            multiselect=True,
        )
        if not res:
            return
        fname, pathname = res
        if isinstance(fname, str):
            fname = [fname]
        colorimage = False
        n = m = None
        cls = None
        for isel, name in enumerate(fname, start=1):
            fid = Nfiles + isel
            self.waitbar(isel / len(fname), f"loading files ({isel}/{len(fname)})")
            ext = re.search(r"\..*$", name).group(0)[1:]
            entry = {"name": name, "path": pathname, "ext": ext}
            while len(filelist) < fid:
                filelist.append("")
            filelist[fid - 1] = name
            filename = os.path.join(pathname, name)
            last = filename.split(".")[-1]
            if last == "plu":
                raise NotImplementedError("plu (confocal) files are not supported yet")
            A, cls = imread(filename)
            A = A.astype(float)
            if A.ndim == 3 and A.shape[2] == 3:
                colorimage = True
                A = 0.2989 * A[:, :, 0] + 0.5870 * A[:, :, 1] + 0.1140 * A[:, :, 2]
            n, m = A.shape[:2]
            if fid == 1:
                nref, mref = n, m
            elif n != nref or m != mref:
                self.msgdlg([f"Incompatible image size of {name} ({n},{m}), expected ({nref},{mref})", "Add file procedure stopped"])
                return
            entry["size"] = np.array(A.shape, dtype=float)
            entry["range"] = np.array([A.min(), A.max()])
            entry["class"] = cls
            entry["image"] = A
            if "iguess" in D:
                for key in ("ux", "uy"):
                    U = np.asarray(D["iguess"][key], float)
                    U = U.reshape(U.shape[0], -1) if U.ndim else U.reshape(0, 0)
                    if U.shape[1] < fid:
                        U = np.hstack([U, np.zeros((U.shape[0], fid - U.shape[1]))])
                    U[:, fid - 1] = 0
                    D["iguess"][key] = U
            if any("imageproc" in f for f in files):
                entry["imageproc"] = self._iguess_imageproc(A)
            while len(files) < fid:
                files.append({})
            files[fid - 1] = entry
            if "cor" in D:
                while len(D["cor"]) < fid - 1:
                    D["cor"].append({})
                D["cor"][fid - 2]["inc"] = fid - 1
            if "res" in D:
                while len(D["res"]) < fid - 1:
                    D["res"].append({})
                D["res"][fid - 2]["inc"] = fid - 1
        self.waitbar(None, None)
        if colorimage:
            self.msgdlg(
                [
                    "Color images detected and converted to grayscale.",
                    "The blur radii of the coarse grain steps are set to 2 pixels",
                    "to reduce demosaicing artifacts",
                ]
            )
            for tag in ("prepAblur", "prepBblur", "prepCblur", "finalblur"):
                self.set(tag, "String", "2")
        Nfiles = len(files)
        self.set("filelist", "String", filelist)
        self.set("filelist", "Max", Nfiles)
        D["files"] = files
        D["gui"]["info"] = appendinfo(
            D["gui"]["info"],
            [
                {"str": "Nfiles", "val": Nfiles},
                {"str": "n", "val": n},
                {"str": "m", "val": m},
                {"str": "Npx", "val": n * m},
                {"str": "class", "val": cls},
            ],
        )
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[1] {len(fname)} files added")
        self.sliderupdate()
        self.set("secind1", "BackgroundColor", COLOR["on"])
        self.notify("files")

    def _iguess_imageproc(self, A):
        Rblur = _str2double(self.get("iguessblur", "String"))
        gradtype = self.popup_string("iguessimprocesstype")
        Im = None
        if Rblur > 0.3:
            Im = image_blur(A, Rblur)
        if Im is None:
            # MATLAB: Im is undefined here and the call errors
            raise RuntimeError("Undefined function or variable 'Im'.")
        return improcess_transform(Im, gradtype)

    # ============================================================== section 3
    def roiset(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        if "cor" in D:
            button = self.dialogs.questdlg(
                ["Warning: Changing the ROI will reset all results", "Continue?"], "Change the ROI", "Yes", "No", "Yes"
            )
            if not button or button.lower() == "no":
                return
            del D["cor"]
        D.pop("res", None)
        self.busy(True)
        n, m = [int(v) for v in D["files"][0]["size"][:2]]
        if "roi" in D:
            r = np.maximum([1, 2, 1, 2], D["roi"])
            r = np.minimum([m - 1, m, n - 1, n], r)
            D["roi"] = r
            rect = np.array([[r[0], r[2]], [r[1], r[3]]], float)
        else:
            rect = np.array([[0.1 * m, 0.1 * n], [0.9 * m, 0.9 * n]])
        self.dialogs.set_hint("position the rectangle, confirm with a doubleclick")
        try:
            position, _ = self.dialogs.selectarea(rect, "rect")
        finally:
            self.dialogs.clear_hint()
        position = np.asarray(position, float)
        roi = np.array([position[:, 0].min(), position[:, 0].max(), position[:, 1].min(), position[:, 1].max()])
        D["roi"] = roi
        D["gui"]["info"] = appendinfo(
            D["gui"]["info"],
            [
                {"str": "roi1 (x1)", "val": roi[0]},
                {"str": "roi2 (x2)", "val": roi[1]},
                {"str": "roi3 (y1)", "val": roi[2]},
                {"str": "roi4 (y2)", "val": roi[3]},
            ],
        )
        self.set("secind3", "BackgroundColor", COLOR["on"])
        self.busy(False)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[3] Mask saved to file")
        self.notify("roimask")

    def maskset(self, modtype):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        self.busy(True)
        mask = np.asarray(D.get("mask", []), dtype=np.int64).ravel()
        n, m = [int(v) for v in D["files"][0]["size"][:2]]
        X, Y = np.meshgrid(np.arange(1, m + 1, dtype=float), np.arange(1, n + 1, dtype=float))
        tool = self.popup_string("masktool")
        Xc = colvec(X)
        Yc = colvec(Y)
        if tool.lower() == "rect":
            B = np.array([[0.4 * m, 0.4 * n], [0.2 * m, 0.2 * n]])
            self.dialogs.set_hint("position the rectangle, confirm with a doubleclick", highlight=False)
            try:
                A, _ = self.dialogs.selectarea(B, "rect")
            finally:
                self.dialogs.clear_hint()
            A = np.asarray(A, float)
            xl = (A[:, 0].min(), A[:, 0].max())
            yl = (A[:, 1].min(), A[:, 1].max())
            I = np.nonzero((Xc > xl[0]) & (Xc < xl[1]) & (Yc > yl[0]) & (Yc < yl[1]))[0] + 1
        elif tool.lower() == "ellipse":
            B = np.array([[0.3 * m, 0.3 * n], [0.3 * m, 0.1 * n], [0.25 * m, 0.3 * n]])
            self.dialogs.set_hint("position the ellipse, confirm with a doubleclick", highlight=False)
            try:
                A, P = self.dialogs.selectarea(B, "ellipse")
            finally:
                self.dialogs.clear_hint()
            I = np.nonzero(inpolygon(Xc, Yc, P[:, 0], P[:, 1])[0])[0] + 1
        elif tool.lower() == "polygon":
            B = np.array([[0.2 * m, 0.2 * n], [0.4 * m, 0.2 * n], [0.4 * m, 0.4 * n], [0.2 * m, 0.4 * n], [0.2 * m, 0.2 * n]])
            self.dialogs.set_hint(
                ["draw the polygon, confirm with a doubleclick", "(right-click to add contol points)"],
                highlight=False,
            )
            try:
                A, _ = self.dialogs.selectarea(B, "Polyline")
            finally:
                self.dialogs.clear_hint()
            A = np.asarray(A, float)
            I = np.nonzero(inpolygon(Xc, Yc, A[:, 0], A[:, 1])[0])[0] + 1
        elif tool.lower() == "bspline":
            B = np.array([[0.2 * m, 0.2 * n], [0.4 * m, 0.2 * n], [0.4 * m, 0.4 * n], [0.2 * m, 0.4 * n], [0.2 * m, 0.2 * n]])
            self.dialogs.set_hint(
                ["draw the bspline, confirm with a doubleclick", "(right-click to add contol points)"],
                highlight=False,
            )
            try:
                A, P = self.dialogs.selectarea(B, "BSpline", 3)
            finally:
                self.dialogs.clear_hint()
            I = np.nonzero(inpolygon(Xc, Yc, P[:, 0], P[:, 1])[0])[0] + 1
        elif tool.lower().startswith("spot"):
            self.dialogs.set_hint("select a spot", highlight=False)
            try:
                B = np.atleast_2d(np.asarray(self.dialogs.ginput(1), float))
            finally:
                self.dialogs.clear_hint()
            R = {"spot 5px": 5, "spot 10px": 10, "spot 50px": 50}[tool.lower()]
            I = np.nonzero((Xc - B[0, 0]) ** 2 + (Yc - B[0, 1]) ** 2 < R ** 2)[0] + 1
        else:
            return
        if modtype == "add":
            mask = np.union1d(mask, I)
        elif modtype == "del":
            mask = np.setdiff1d(mask, I)
        elif modtype == "intersect":
            mask = np.intersect1d(mask, I)
        D["mask"] = mask.astype(np.int64)
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "mask Npx", "val": mask.size}])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[3] Mask modified ({modtype})")
        self.busy(False)
        self.notify("roimask")

    def maskinvert(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        n, m = [int(v) for v in D["files"][0]["size"][:2]]
        Im = ~maskimage(D.get("mask", []), n, m)
        D["mask"] = maskindex(Im)
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "mask Npx", "val": D["mask"].size}])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[3] Mask modified (invert)")
        self.notify("roimask")

    def maskclear(self):
        D = self.D
        if not D.get("files"):
            return
        D["mask"] = np.zeros(0, dtype=np.int64)
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "mask Npx", "val": 0}])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[3] Mask cleared")
        self.notify("roimask")

    # ============================================================== section 5
    def _ini(self, name):
        return self.D["gui"]["ini"][name]["value"]

    def basislist(self):
        D = self.D
        id_ = int(self.get("basislist", "Value"))
        basis = D.get("basis") or []
        if len(basis) < id_ or not basis[id_ - 1].get("name"):
            self.set("basistype", "Value", self._ini("basistype"))
            self.set("basisname", "String", f"basis {id_}")
            self.set("basisboundary", "String", self._ini("basisboundary"))
            self.set("basisrows", "String", self._ini("basisrows"))
            self.set("basiscols", "String", self._ini("basiscols"))
            self.set("basisorder", "String", self._ini("basisorder"))
            self.basistype()
            return
        b = basis[id_ - 1]
        self.set("basistype", "Value", b["typeval"])
        self.set("basisname", "String", b["name"])
        self.set("basisboundary", "String", _as_uistr(b["boundratio"]))
        self.set("basisrows", "String", _as_uistr(b["Nrows"]))
        self.set("basiscols", "String", _as_uistr(b["Ncols"]))
        self.set("basisorder", "String", _as_uistr(b["order"]))
        self.basistype()
        phiid = _str2double(self.get("phiid", "String"))
        Nphi = 1 if b.get("plotphi") is None or np.size(b.get("plotphi")) == 0 else np.shape(b["plotphi"])[1]
        phiid = min(phiid, Nphi)
        smax = max(Nphi, 2)
        self.set("phiid", "String", num2str(phiid))
        self.set("phislider", "Max", smax)
        self.set("phislider", "SliderStep", [1 / (smax - 1), 10 / (smax - 1)])
        self.set("phislider", "Value", phiid)
        self.notify("basis")

    def basisnew(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        lst = list(self.get("basislist", "String"))
        Nb = len(lst)
        lst.append(f"basis {Nb + 1}")
        self.set("basislist", "String", lst)
        self.set("basislist", "Value", Nb + 1)
        basis = D.setdefault("basis", [])
        while len(basis) < Nb + 1:
            basis.append({"name": None})
        basis[Nb]["name"] = None
        self.set("basistype", "Value", self._ini("basistype"))
        self.set("basisname", "String", f"basis {Nb + 1}")
        self.set("basisboundary", "String", self._ini("basisboundary"))
        self.set("basisrows", "String", self._ini("basisrows"))
        self.set("basiscols", "String", self._ini("basiscols"))
        self.set("basisorder", "String", self._ini("basisorder"))
        self.basistype()

    def basisdel(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        lst = list(self.get("basislist", "String"))
        id_ = int(self.get("basislist", "Value"))
        Nb = len(lst)
        keep = [i for i in range(1, Nb + 1) if i != id_]
        lst = [lst[i - 1] for i in keep]
        D["basis"] = [D["basis"][i - 1] for i in keep if i - 1 < len(D["basis"])]
        self.set("basislist", "String", lst)
        self.set("basislist", "Value", id_ if id_ == 1 else id_ - 1)
        if not D["basis"]:
            lst = ["basis 1"]
            self.set("basislist", "String", lst)
            self.set("basislist", "Value", 1)
            D["basis"] = [{"name": None}]
            self.set("basistype", "Value", self._ini("basistype"))
            self.set("basisname", "String", f"basis {id_}")
            self.set("basisboundary", "String", self._ini("basisboundary"))
            self.set("basisrows", "String", self._ini("basisrows"))
            self.set("basiscols", "String", self._ini("basiscols"))
            self.set("basisorder", "String", self._ini("basisorder"))
        lst = list(self.get("basislist", "String"))
        Nb = len(lst)
        for k, tag in enumerate(["prepAbasis", "prepBbasis", "prepCbasis", "finalbasis", "dicrelbasis"]):
            strs = self.get(tag, "String")
            val = int(self.get(tag, "Value"))
            val = max(min(val, len(strs)), 1)
            s = strs[val - 1]
            if k == 4:
                lst = ["same as U"] + lst
                Nb += 1
            hits = [i for i, v in enumerate(lst, start=1) if v == s]
            val = hits[0] if hits else max(min(val, Nb), 1)
            self.set(tag, "Value", val)
            self.set(tag, "String", list(lst))
        self.basislist()

    def basisduplicate(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        lst = list(self.get("basislist", "String"))
        id_ = int(self.get("basislist", "Value"))
        Nb = len(lst)
        lst.append(lst[id_ - 1])
        D["basis"] = list(D["basis"]) + [copy.deepcopy(D["basis"][id_ - 1])]
        self.set("basislist", "String", lst)
        self.set("basislist", "Value", Nb + 1)
        self.basislist()

    def basistype(self):
        t = self.popup_string("basistype")
        on = t not in ("Polynomial", "Harmonic", "Zernike")
        for tag in ("basisboundary", "basisrows", "basiscols"):
            self.set(tag, "Enable", "on" if on else "off")
        self.set("basisorder", "Enable", "on")

    def basisbuild(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        n, m = [int(v) for v in D["files"][0]["size"][:2]]
        if "roi" not in D:
            self.msgdlg(["This action requires a defined ROI,", "set the ROI in section 3"])
            return
        self.busy(True)
        roi = np.asarray(D["roi"], float)
        basis = D.get("basis") or [{"type": None}]
        lst = list(self.get("basislist", "String"))
        id_ = int(self.get("basislist", "Value"))
        while len(basis) < id_:
            basis.append({"name": None})
        b = basis[id_ - 1]
        typelist = self.get("basistype", "String")
        typeval = int(self.get("basistype", "Value"))
        typ = typelist[typeval - 1]
        b["type"] = typ
        b["typeval"] = typeval
        boundratio = _eval_num(self.get("basisboundary", "String"))
        Nrows = mround(_eval_num(self.get("basisrows", "String")))
        Ncols = mround(_eval_num(self.get("basiscols", "String")))
        order = mround(_eval_num(self.get("basisorder", "String")))
        boundratio = max(boundratio, 0.1)
        Nrows = int(max(Nrows, 2))
        Ncols = int(max(Ncols, 2))
        order = int(max(order, 0))
        self.set("basisboundary", "String", num2str(boundratio))
        self.set("basisrows", "String", num2str(Nrows))
        self.set("basiscols", "String", num2str(Ncols))
        self.set("basisorder", "String", num2str(order))
        b["boundratio"] = boundratio
        b["Nrows"] = Nrows
        b["Ncols"] = Ncols
        b["order"] = order
        if typ == "Polynomial":
            b["type"] = "polynomial"
        elif typ == "Harmonic":
            b["type"] = "harmonic"
        elif typ == "Zernike":
            b["type"] = "zernike"
        elif typ == "B-Spline":
            b["type"] = "bspline"
            b["xknot"] = boundratiovec(roi[0], roi[1], Ncols, boundratio)
            b["yknot"] = boundratiovec(roi[2], roi[3], Nrows, boundratio)
        elif typ in ("FEM Triangle (a)", "FEM Triangle (b)", "FEM Quad"):
            b["type"] = "FEM-Q" if typ == "FEM Quad" else "FEM-T"
            order = int(mround(min(max(order, 1), 2)))
            self.set("basisorder", "String", num2str(order))
            b["order"] = order
            if typ == "FEM Triangle (a)":
                nodes, conn = meshgen_T3a(Nrows, Ncols, boundratio, roi)
                if order == 2:
                    nodes, conn = meshgen_T3toT6(nodes, conn, boundratio, roi)
            elif typ == "FEM Triangle (b)":
                nodes, conn = meshgen_T3b(Nrows, Ncols, boundratio, roi)
                if order == 2:
                    nodes, conn = meshgen_T3toT6(nodes, conn, boundratio, roi)
            else:
                nodes, conn = (meshgen_Q4 if order == 1 else meshgen_Q8)(Nrows, Ncols, boundratio, roi)
            b["coordinates"] = nodes
            b["connectivity"] = conn
        if "plotphi" in b:
            b["plotphi"] = None
        Nplot = self._ini("basisplotcol")
        b["plotx"] = mlinspace(1, m, Nplot)
        b["ploty"] = mlinspace(1, n, mround(n * Nplot / m))
        b["plotphi"] = phibuild(b["plotx"], b["ploty"], roi, b, "single")
        b["Nphi"] = b["plotphi"].shape[1]
        name = self.get("basisname", "String")
        while len(lst) < id_:
            lst.append(f"basis {len(lst) + 1}")
        lst[id_ - 1] = f"{name} ({b['Nphi']})"
        self.set("basislist", "String", lst)
        b["name"] = name
        for k, tag in enumerate(["prepAbasis", "prepBbasis", "prepCbasis", "finalbasis", "dicrelbasis"]):
            if k == 4:
                lst = ["same as U"] + lst
            self.set(tag, "String", list(lst))
        Nphi = max(b["Nphi"], 2)
        self.set("phislider", "Value", 1)
        self.set("phiid", "String", "1")
        self.set("phislider", "Max", Nphi)
        self.set("phislider", "SliderStep", [1 / Nphi, 10 / Nphi])
        self.set("secind5", "BackgroundColor", COLOR["on"])
        D["gui"]["info"] = appendinfo(
            D["gui"]["info"],
            [
                {"str": f"basis {id_} name", "val": b["name"]},
                {"str": f"basis {id_} type", "val": b["type"]},
                {"str": f"basis {id_} Nphi", "val": b["Nphi"]},
            ],
        )
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[5] Basis {id_} generated")
        D["basis"] = basis
        self.busy(False)
        self.notify("basis")

    # ============================================================== section 6
    def diclagrangeslider(self):
        val = self.get("diclagrangeslider", "Value")
        val = mround(val * 100) / 100
        self.set("diclagrangeslider", "Value", val)
        self.set("diclagrange", "String", num2str(val))

    def dicdimensions(self):
        if self.get("dicdimensions", "Value") == 1:
            self.set("dicrelaxation", "Enable", "on")
            self.set("dicrelbasis", "Enable", "off" if self.get("dicrelaxation", "Value") == 1 else "on")
        else:
            self.set("dicrelaxation", "Enable", "off")
            self.set("dicrelbasis", "Enable", "off")
            self.set("resstraindef", "Value", 5)

    def dicrelaxation(self):
        self.set("dicrelbasis", "Enable", "off" if self.get("dicrelaxation", "Value") == 1 else "on")

    _CGSTR = ["prepA", "prepB", "prepC", "final"]
    _CGFIELDS = ["blur", "level", "improcess", "basis", "convcrit", "maxit", "gradient", "tikhpar1", "tikhpar2", "tikhsteps"]

    def cgon(self, id_):
        id_ = int(id_)
        s = self._CGSTR[id_ - 1]
        if id_ <= 3:
            self.set(s + "on", "BackgroundColor", COLOR["hl"])
            self.set(s + "off", "BackgroundColor", COLOR["bg"])
            self.set(s + "on", "Value", 1)
            self.set(s + "off", "Value", 0)
        for fld in self._CGFIELDS:
            self.set(s + fld, "Enable", "on")

    def cgoff(self, id_):
        id_ = int(id_)
        s = self._CGSTR[id_ - 1]
        if id_ <= 3:
            self.set(s + "off", "BackgroundColor", COLOR["hl"])
            self.set(s + "on", "BackgroundColor", COLOR["bg"])
            self.set(s + "off", "Value", 1)
            self.set(s + "on", "Value", 0)
        for fld in self._CGFIELDS:
            self.set(s + fld, "Enable", "off")

    # ============================================================== section 7
    def corgo(self):
        D = self.D
        D.pop("res", None)
        self.set("corgo", "BackgroundColor", COLOR["hl"])
        self.set("corstop", "BackgroundColor", COLOR["bg"])
        self.set("corgo", "Value", 1)
        self.set("corstop", "Value", 0)
        self.busy(True)
        self.set("corstop", "Enable", "on")
        self.set("corcontinue", "Enable", "on")
        self.set("secind7", "BackgroundColor", COLOR["off"])
        self.set("corcontinue", "Value", 0)
        D["gui"]["ini"] = self.iniget()
        corsequence(self)
        self.busy(False)
        self.set("secind7", "BackgroundColor", COLOR["on"])
        self.corstop()
        self.notify("cor")

    def corstop(self):
        self.set("corgo", "BackgroundColor", COLOR["bg"])
        self.set("corstop", "BackgroundColor", COLOR["hl"])
        self.set("corgo", "Value", 0)
        self.set("corstop", "Value", 1)

    def _clear_inc_fields(self, C):
        C["done"] = 0
        for k in ("U1", "U2", "U3", "U4", "U5", "U6"):
            C[k] = None

    def corclear(self):
        D = self.D
        for C in D.get("cor", []):
            self._clear_inc_fields(C)
        self.set("corstatus", "String", [""])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[7] Correlation results cleared for all increments")
        D.pop("res", None)
        self.notify("cor")

    def corclearinc(self):
        D = self.D
        inc = int(_str2double(self.get("corid", "String")))
        if inc == 0:
            return
        if "cor" in D:
            while len(D["cor"]) < inc:
                D["cor"].append({})
            self._clear_inc_fields(D["cor"][inc - 1])
        st = self.get("corstatus", "String")
        self.set("corstatus", "String", [f"increment ({inc}) cleared"] + list(st))
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[7] Correlation results cleared for increment {inc}")
        D.pop("res", None)
        self.notify("cor")

    def correstart(self):
        D = self.D
        if "cor" not in D:
            return
        for C in D["cor"]:
            C["done"] = 0
        self.set("corstatus", "String", ["(Init. option changed to reuse)", "restarting all"])
        self.set("dicinciguess", "Value", 5)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[7] Restart set for all increments")
        D.pop("res", None)
        self.notify("cor")

    def correstartinc(self):
        D = self.D
        inc = int(_str2double(self.get("corid", "String")))
        if inc == 0:
            return
        if "cor" in D:
            D["cor"][inc - 1]["done"] = 0
        st = self.get("corstatus", "String")
        self.set("corstatus", "String", ["(Init. option changed to reuse)", f"restarting increment ({inc})"] + list(st))
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[7] Restart set for increment {inc}")
        D.pop("res", None)
        self.notify("cor")

    def cor2iguess(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        if "cor" not in D:
            self.msgdlg(["This action requires a succesfull correlation,", "perform a correlation in section 7"])
            return
        ans = self.dialogs.inputdlg(
            ["number of points in x direction:", "number of points in y direction:"],
            "Select initial guess grid size",
            1,
            [self._ini("cor2iguesscols"), self._ini("cor2iguessrows")],
        )
        if not ans:
            return
        if "iguess" in D:
            ig = D["iguess"]
            Nig = np.size(ig["x"])
            ig = {k: np.asarray(v, float) for k, v in ig.items()}
        else:
            ig = {"x": np.zeros(0), "y": np.zeros(0), "ux": np.zeros((0, 0)), "uy": np.zeros((0, 0))}
            Nig = 0
        Nx = int(max(1, mround(_str2double(ans[0]))))
        Ny = int(max(1, mround(_str2double(ans[1]))))
        N = Nx * Ny
        C1 = D["cor"][0]
        xr = np.asarray(C1["xroi"], float).ravel()
        yr = np.asarray(C1["yroi"], float).ravel()
        x = mlinspace(xr[2], xr[-3], Nx)
        y = mlinspace(yr[2], yr[-3], Ny)
        X, Y = np.meshgrid(x, y)
        masked = np.zeros(N)
        nU, mU = np.shape(C1["U1"])
        maskimg = maskimage(C1["Imask"], nU, mU).astype(float)
        Ninc = len(D["cor"])
        xs = ig["x"].ravel()
        ys = ig["y"].ravel()
        ux = ig["ux"].reshape(Nig, -1) if Nig else np.zeros((0, 0))
        uy = ig["uy"].reshape(Nig, -1) if Nig else np.zeros((0, 0))

        def grow(U, rows, cols):
            out = np.zeros((max(U.shape[0], rows), max(U.shape[1] if U.ndim == 2 else 0, cols)))
            if U.size:
                out[: U.shape[0], : U.shape[1]] = U
            return out

        xs = np.concatenate([xs, colvec(X)])
        ys = np.concatenate([ys, colvec(Y)])
        for inc in range(0, Ninc + 1):
            ux = grow(ux, Nig + N, inc + 1)
            uy = grow(uy, Nig + N, inc + 1)
            Ci = D["cor"][inc - 1] if inc > 0 else None
            if inc == 0 or Ci.get("done") is None or np.size(Ci.get("done")) == 0 or Ci["done"] != 4:
                ux[Nig : Nig + N, inc] = 0
                uy[Nig : Nig + N, inc] = 0
            else:
                u1 = interp2_linear(xr, yr, np.asarray(Ci["U1"], float), X, Y, 0.0)
                u2 = interp2_linear(xr, yr, np.asarray(Ci["U2"], float), X, Y, 0.0)
                ux[Nig : Nig + N, inc] = colvec(u1)
                uy[Nig : Nig + N, inc] = colvec(u2)
                msk = interp2_linear(xr, yr, maskimg, X, Y, 1.0)
                masked = masked + colvec(msk)
        I = np.nonzero(masked != 0)[0]
        keep = np.setdiff1d(np.arange(xs.size), Nig + I)
        ig.update(x=xs[keep], y=ys[keep], ux=ux[keep], uy=uy[keep])
        D["iguess"] = ig
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "Niguess", "val": ig["x"].size}])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[7] Correlation results copied to initial guess")
        self.notify("iguess")

    # ============================================================== section 8
    def rescompute(self):
        D = self.D
        if not D.get("files") or "cor" not in D:
            return
        straindef = self.popup_string("resstraindef")
        res = []
        Ninc = len(D["cor"])
        for inc in range(1, Ninc + 1):
            C = D["cor"][inc - 1]
            while len(res) < inc:
                res.append({})
            if C.get("done") != 4:
                continue
            res[inc - 1] = rescompute_inc(C, straindef)
            D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[8] Results recomputed for increment {inc}")
            self.waitbar(inc / Ninc, f"computing strain ({inc}/{Ninc})")
        D["res"] = res
        self.waitbar(None, None)

    # ============================================================== corsequence ctx
    def freemem(self):
        return self.freemem_fn()

    def uiputfile(self, default, title):
        return self.dialogs.uiputfile(default, title)

    def questdlg(self, q, title, b1, b2, default):
        return self.dialogs.questdlg(q, title, b1, b2, default)

    def autosave_init(self, filename):
        from .matio import autosave_init

        autosave_init(filename, self.D)

    def autosave_inc(self, filename, inc, cor):
        from .matio import autosave_inc

        autosave_inc(filename, inc, cor, self.D["gui"])

    def correlate_started(self, cg):
        pass

    def _poll_stop(self):
        if self.idle_cb:
            self.idle_cb()
        return bool(self.get("corstop", "Value"))

    @property
    def hooks(self):
        return Hooks(
            stop=self._poll_stop,
            cont=lambda: bool(self.get("corcontinue", "Value")),
            clear_continue=lambda: self.set("corcontinue", "Value", 0),
            corstatus=lambda st: self.set("corstatus", "String", st),
            liveview=self.liveview_cb,
            headless=self.headless_print,
            freemem=self.freemem_fn,
        )


def _str2double(s):
    try:
        return float(str(s).strip())
    except ValueError:
        return float("nan")


def _as_uistr(v):
    if isinstance(v, str):
        return v
    return num2str(v)


def imread(filename):
    """imread equivalent returning (array, MATLAB class name)."""
    from PIL import Image

    im = Image.open(filename)
    if im.mode == "P":
        A = np.array(im)  # indexed images: MATLAB returns the index array
    elif im.mode in ("L", "RGB"):
        A = np.array(im)
    elif im.mode == "RGBA":
        A = np.array(im.convert("RGB"))
    elif im.mode in ("I;16", "I;16B", "I;16L"):
        A = np.array(im).astype(np.uint16)
    elif im.mode == "I":
        A = np.array(im)
    elif im.mode == "F":
        A = np.array(im)
    elif im.mode == "1":
        A = np.array(im).astype(bool)
    else:
        A = np.array(im.convert("L"))
    cls = {
        np.dtype(np.uint8): "uint8",
        np.dtype(np.uint16): "uint16",
        np.dtype(np.int32): "int32",
        np.dtype(np.float32): "single",
        np.dtype(np.float64): "double",
        np.dtype(bool): "logical",
    }.get(A.dtype, str(A.dtype))
    return A, cls


def freemem():
    """Free memory in bytes (same definition per OS as memfree.m)."""
    import platform
    import subprocess
    import sys

    try:
        if sys.platform == "darwin":
            out = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout.splitlines()

            def pages(prefix):
                for ln in out:
                    if ln.startswith(prefix):
                        return float(re.findall(r"[0-9]+", ln)[0])
                return 0.0

            # memfree.m multiplies by 4096 regardless of the actual page size
            return (pages("Pages free") + pages("Pages inactive")) * 4096
        if sys.platform.startswith("win"):
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return float(st.ullAvailPhys)
        out = subprocess.run(["free"], capture_output=True, text=True).stdout
        for ln in out.splitlines():
            if ln.startswith("Mem"):
                v = [float(t) for t in re.findall(r"[0-9]+", ln)]
                return (v[2] + v[-1]) * 1e3
    except Exception:
        pass
    del platform
    return 8e9
