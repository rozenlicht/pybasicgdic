"""Remaining basicgdic.m callbacks: file management, id/slider controls,
save/load of every section, pattern evaluation, the info section and the
GUI state functions (iniset, fileset, sliderupdate, secbutton, ...)."""

from __future__ import annotations

import copy
import os
import time

import numpy as np

from . import matio
from .basis import phibuild
from .dialogs import SelectionCancelled
from .mlcompat import mlinspace, mround, num2str
from .patterns import correlationlength2d, fourier
from .status import appendinfo, appendstatus

NEEDS_FILES = ["This action requires loaded images,", "load images in section 1"]
PATTERN_TIMEOUT_S = 120


class JobStopped(Exception):
    """Pattern evaluation was cancelled or ran past its time limit."""

WAITHANDLES = [
    "secbut8",
    "resslider",
    "resid",
    "resclim2",
    "resclim1",
    "resclimauto",
    "corslider",
    "corid",
    "phislider",
    "phiid",
    "iguessslider",
    "iguessid",
    "roislider",
    "roiid",
    "patslider",
    "patid",
    "imageslider",
    "imageid",
    "infoload",
    "infosave",
    "inforeset",
    "rescrosssection",
    "ressave",
    "resstraindef",
    "resunit",
    "respixelsize",
    "resarrowscaleslider",
    "resarrowscale",
    "resarrows",
    "resalphaslider",
    "resalpha",
    "resoverlay",
    "ressofteningslider",
    "ressoftening",
    "resunderlay",
    "corliveview",
    "cor2iguess",
    "corclear",
    "corclearinc",
    "correstart",
    "correstartinc",
    "dicload",
    "dicsave",
    "dicusegpu",
    "dicprecision",
    "dicmemsave",
    "dicautosave",
    "diclagrangeslider",
    "diclagrange",
    "dicinciguess",
    "dicmaxdiv",
    "dicbestit",
    "dicconvparam",
    "dicrelbasis",
    "dicrelaxation",
    "dicdimensions",
    "basisload",
    "basissave",
    "basisalphaslider",
    "basisalpha",
    "basissoftenslider",
    "basissoften",
    "basisorder",
    "basiscols",
    "basisrows",
    "basisboundary",
    "basisname",
    "basistype",
    "basisduplicate",
    "basisdel",
    "basisnew",
    "basislist",
    "basisdefine",
    "iguessload",
    "iguesssave",
    "iguessdelall",
    "iguessdelbox",
    "iguessdelone",
    "iguesszoomsize",
    "iguesszoomselect",
    "iguessaddmanual",
    "iguessaddauto",
    "iguessimprocesstype",
    "iguessblur",
    "iguessimprocess",
    "maskload",
    "masksave",
    "maskclear",
    "maskinvert",
    "maskintersect",
    "maskdel",
    "maskadd",
    "masktool",
    "roiset",
    "patshowACF",
    "patshowpat",
    "patarea",
    "filelist",
    "filedown",
    "fileup",
    "filedel",
    "fileadd",
    "finaltikhsteps",
    "finaltikhpar2",
    "finaltikhpar1",
    "finalgradient",
    "finalmaxit",
    "finalconvcrit",
    "finalbasis",
    "finalimprocess",
    "finallevel",
    "finalblur",
    "prepAtikhsteps",
    "prepAtikhpar2",
    "prepAtikhpar1",
    "prepAgradient",
    "prepAmaxit",
    "prepAconvcrit",
    "prepAbasis",
    "prepAimprocess",
    "prepAlevel",
    "prepAblur",
    "prepBtikhsteps",
    "prepBtikhpar2",
    "prepBtikhpar1",
    "prepBgradient",
    "prepBmaxit",
    "prepBconvcrit",
    "prepBbasis",
    "prepBimprocess",
    "prepBlevel",
    "prepBblur",
    "prepCtikhsteps",
    "prepCtikhpar2",
    "prepCtikhpar1",
    "prepCgradient",
    "prepCmaxit",
    "prepCconvcrit",
    "prepCbasis",
    "prepCimprocess",
    "prepClevel",
    "prepCblur",
]

AXES = ["axes1", "axes2", "axes2hist", "axes3", "axes4", "axes41", "axes42", "axes43", "axes44", "axes7", "axes8"]


class MatlabError(RuntimeError):
    """An error that basicgdic.m raises in the same situation (the GUI
    reports it and stays usable)."""


def check_index(idx, N, position=None):
    """MATLAB indexing errors for A(idx) (struct array) or A(:,idx)."""
    if not (np.isfinite(idx) and idx == int(idx) and idx >= 1):
        raise MatlabError("Array indices must be positive integers or logical values.")
    if idx > N:
        if position is None:
            raise MatlabError(f"Index exceeds the number of array elements. Index must not exceed {N}.")
        raise MatlabError(f"Index in position {position} exceeds array bounds. Index must not exceed {N}.")
    return int(idx)


def str2double(s):
    try:
        return float(str(s).strip())
    except (TypeError, ValueError):
        return float("nan")


def clamp_id(v, lo, hi):
    """round, then max([id lo]) and min([id hi]) (max/min ignore NaN)."""
    v = float(mround(v)) if np.isfinite(v) else v
    v = lo if np.isnan(v) else max(v, lo)
    if hi is not None:
        v = min(v, hi)
    return int(v)


def _sel(v):
    return [int(k) for k in np.atleast_1d(np.asarray(v, dtype=float)).ravel()]


def _abspath(f):
    return f[:1] == "/" or f[1:2] == ":"


def conform_D(D):
    """Restore the array shapes the Python callbacks use after a MAT load
    (loadmat squeezes vectors and 1x1 struct arrays)."""
    matio.normalize_D(D)
    if "mask" in D:
        D["mask"] = np.asarray(D["mask"], dtype=float).ravel().astype(np.int64)
    if "roi" in D:
        D["roi"] = np.asarray(D["roi"], float).ravel()
    for f in D.get("files", []):
        for k in ("size", "range"):
            if k in f:
                f[k] = np.asarray(f[k], float).ravel()
    if isinstance(D.get("iguess"), dict):
        ig = D["iguess"]
        N = int(np.size(ig.get("x", [])))
        for k in ("x", "y"):
            if k in ig:
                ig[k] = np.asarray(ig[k], float).reshape(-1, 1) if np.size(ig[k]) else np.zeros((0, 1))
        for k in ("ux", "uy", "cc"):
            if k in ig:
                v = np.asarray(ig[k], float)
                ig[k] = v.reshape(N, -1, order="F") if v.size and N else np.zeros((0, 0))
        if "box" in ig:
            ig["box"] = np.asarray(ig["box"], float).ravel()
        if isinstance(ig.get("subset"), dict):
            for k in ("X", "Y"):
                v = np.asarray(ig["subset"][k], float)
                ig["subset"][k] = v.reshape(-1, N, order="F") if v.size and N else v
    for b in D.get("basis", []):
        if not isinstance(b, dict):
            continue
        for k in ("coordinates", "connectivity"):
            if k in b and np.size(b[k]):
                v = np.asarray(b[k], float)
                if v.ndim == 1:
                    v = v.reshape(1, -1) if k == "connectivity" else v.reshape(1, -1)
                b[k] = v.astype(np.int64) if k == "connectivity" else v
        if np.size(b.get("plotphi", [])) and b.get("Nphi") is not None:
            v = np.asarray(b["plotphi"])
            b["plotphi"] = v.reshape(-1, int(np.asarray(b["Nphi"]).ravel()[0]), order="F") if v.ndim == 1 else v
        for k in ("name", "type"):
            if k in b and isinstance(b[k], np.ndarray) and b[k].size == 0:
                b[k] = None
    return D


class SectionsMixin:
    # -------------------------------------------------------------- helpers
    def busy(self, flag):
        """set(D.gui.waithandles,'Enable','off'/'on')."""
        for tag in WAITHANDLES:
            if tag in self.ui:
                self.set(tag, "Enable", "off" if flag else "on")
        self.notify("busy" if flag else "idle")

    def _basedir(self):
        return self.D["gui"]["ini"]["basedir"]["value"] or ""

    def _set_basedir(self, pathname):
        self.D["gui"].setdefault("ini", {}).setdefault("basedir", {"type": "String"})["value"] = pathname

    def _nfiles(self):
        return len(self.D.get("files") or [])

    # ============================================================== plot state
    def plot_state(self, what):
        """The uicontrol side effects of the plot functions (plotbasis rounds
        its sliders, plotroimask/plotiguess switch indicators on)."""
        D = self.D
        if "outputfile" in D or "files" not in D:
            return
        c = D["gui"]["color"]
        Nf = len(D["files"])
        if what == "files":
            check_index(str2double(self.get("imageid", "String")), Nf)
        elif what == "pattern":
            check_index(str2double(self.get("patid", "String")), Nf)
        elif what == "acf":
            idx = str2double(self.get("patid", "String"))
            pe = D.get("pateval")
            if pe is not None and not len(pe) < idx:
                check_index(idx, len(pe))
        elif what == "basis":
            if "roi" not in D:
                return
            k = int(self.get("basislist", "Value"))
            basis = D.get("basis") or []
            if not (len(basis) >= k and basis[k - 1].get("name") and any("plotphi" in b for b in basis) and np.size(basis[k - 1].get("plotphi", [])) and basis[k - 1].get("plotphi") is not None):
                return
            for sl, tag in (("basissoftenslider", "basissoften"), ("basisalphaslider", "basisalpha")):
                v = float(mround(float(self.get(sl, "Value")) * 100)) / 100
                self.set(sl, "Value", v)
                self.set(tag, "String", num2str(v))
            check_index(str2double(self.get("phiid", "String")), np.shape(basis[k - 1]["plotphi"])[1], position=2)
        elif what == "roimask":
            check_index(str2double(self.get("roiid", "String")), Nf)
            if "roi" in D:
                self.set("secind3", "BackgroundColor", c["on"])
        elif what == "iguess":
            check_index(str2double(self.get("iguessid", "String")), Nf)
            if "iguess" in D and np.size(D["iguess"].get("x", [])):
                self.set("secind4", "BackgroundColor", c["on"])
        elif what == "cor":
            inc = str2double(self.get("corid", "String"))
            cor = D.get("cor")
            if cor is not None and inc <= len(cor) and inc > 0 and any(isinstance(C, dict) and "r" in C for C in cor):
                check_index(inc, len(cor))
                C = cor[int(inc) - 1]
                if np.size(C.get("r", [])) and C.get("r") is not None and np.size(C.get("done", [])) and C.get("done") > 0:
                    return
            check_index(inc + 1, Nf)

    def plotres(self, *args):
        """State part of plotres.m; the figure is drawn by the listeners."""
        D = self.D
        if "outputfile" in D or "files" not in D or "cor" not in D:
            return
        if not any(isinstance(C, dict) and "converged" in C for C in D["cor"]):
            self.notify("cla8")
            return
        if args:
            self.rescompute()
        if not D.get("res"):
            sel, ok = self.dialogs.listdlg(self.get("resstraindef", "String"))
            if ok:
                self.set("resstraindef", "Value", sel[0] if len(sel) == 1 else sel)
                self.rescompute()
            else:
                return
        for sl, tag in (("ressofteningslider", "ressoftening"), ("resalphaslider", "resalpha"), ("resarrowscaleslider", "resarrowscale")):
            v = float(mround(float(self.get(sl, "Value")) * 100)) / 100
            self.set(sl, "Value", v)
            self.set(tag, "String", num2str(v))
        inc = str2double(self.get("resid", "String"))
        Ninc = len(D["cor"])
        if inc == 0:
            inc = 1
            self.set("resid", "String", "1")
            self.set("resslider", "Value", 1)
        if inc > Ninc:
            self.notify("cla8")
            return
        r = D["res"][check_index(inc, len(D["res"])) - 1]
        if not np.size(r.get("Exx", [])) or r.get("Exx") is None:
            self.notify("cla8")
            return
        if D["cor"][int(inc) - 1].get("done") != 4:
            self.notify("cla8")
            return
        self.set("secind8", "BackgroundColor", D["gui"]["color"]["on"])
        self.notify("res")

    # ============================================================== GUI state
    def sliderupdate(self):
        D = self.D
        Nfiles = len(D["files"]) if D.get("files") else 1
        mx = max(Nfiles, 2)
        step = [1 / (mx - 1), 10 / (mx - 1)]
        for idt, sl in (("imageid", "imageslider"), ("patid", "patslider"), ("roiid", "roislider"), ("iguessid", "iguessslider")):
            self.set(idt, "String", "1")
            self.set(sl, "Value", 1)
            self.set(sl, "Min", 1)
            self.set(sl, "Max", mx)
            self.set(sl, "SliderStep", list(step))
        self.set("corid", "String", "0")
        self.set("resid", "String", "1")
        for sl in ("corslider", "resslider"):
            self.set(sl, "Value", 0)
            self.set(sl, "Min", 0)
            self.set(sl, "Max", mx - 1)
            self.set(sl, "SliderStep", list(step))
        k = int(self.get("basislist", "Value"))
        basis = D.get("basis") or []
        Nphi = 1
        if basis and any(isinstance(b, dict) and "plotphi" in b for b in basis):
            Nphi = basis[k - 1].get("Nphi") if k <= len(basis) else None
        Nphi = None if Nphi is None or np.size(Nphi) == 0 else int(np.asarray(Nphi).ravel()[0])
        mx = max(Nphi, 2) if Nphi is not None else 2
        if Nphi is not None and Nphi > 2:
            step = [1 / (mx - 2), 10 / (mx - 2)]
        else:
            step = [1 / (mx - 1), 10 / (mx - 1)]
        self.set("phiid", "String", "1")
        self.set("phislider", "Value", 1)
        self.set("phislider", "Max", mx)
        self.set("phislider", "SliderStep", step)

    def fileset(self):
        D = self.D
        if "files" not in D:
            self.set("filelist", "String", [""])
            self.set("filelist", "Max", 2)
            return
        filelist = [f["name"] for f in D["files"]]
        self.set("filelist", "String", filelist)
        self.set("filelist", "Max", len(filelist))
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "Nfiles", "val": len(filelist)}])

    def iniset(self):
        D = self.D
        self.fileset()
        self.basisset()
        ini = D["gui"]["ini"]
        for name, item in ini.items():
            if name in self.ui:
                prop = "String" if str(item["type"]).lower() == "string" else "Value"
                self.set(name, prop, copy.deepcopy(item["value"]))
        Nbasis = len(self.get("basislist", "String"))
        for tag in ("prepAbasis", "prepBbasis", "prepCbasis", "finalbasis"):
            self.set(tag, "Value", min(Nbasis, int(self.get(tag, "Value"))))
        self.set("dicrelbasis", "Value", min(Nbasis + 1, int(self.get("dicrelbasis", "Value"))))
        self.basistype()
        cg = ["prepA", "prepB", "prepC", "final"]
        enable = "off"
        for k in range(3):
            on = float(np.asarray(ini[cg[k] + "on"]["value"]).ravel()[0]) == 1
            self.set(cg[k] + "on", "BackgroundColor", D["gui"]["color"]["hl" if on else "bg"])
            self.set(cg[k] + "off", "BackgroundColor", D["gui"]["color"]["bg" if on else "hl"])
            self.set(cg[k] + "on", "Value", 1 if on else 0)
            self.set(cg[k] + "off", "Value", 0 if on else 1)
            enable = "on" if on else "off"
        # MATLAB applies the enable state of the last step (prepC) to all four.
        # The window ignores that for a step whose On button is off.
        for k in range(4):
            for f in ("blur", "level", "improcess", "basis", "convcrit", "maxit", "gradient", "tikhpar1", "tikhpar2", "tikhsteps"):
                self.set(cg[k] + f, "Enable", enable)
        if self.get("dicdimensions", "Value") == 1:
            self.set("dicrelaxation", "Enable", "on")
            self.set("dicrelbasis", "Enable", "off" if self.get("dicrelaxation", "Value") == 1 else "on")
        elif self.get("dicdimensions", "Value") == 2:
            self.set("dicrelaxation", "Enable", "off")
            self.set("dicrelbasis", "Enable", "off")
            self.set("resstraindef", "Value", 5)
        self.set("dicrelbasis", "Enable", "off" if self.get("dicrelaxation", "Value") == 1 else "on")
        for sl, name in (
            ("basissoftenslider", "basissoften"),
            ("basisalphaslider", "basisalpha"),
            ("diclagrangeslider", "diclagrange"),
            ("ressofteningslider", "ressoftening"),
            ("resalphaslider", "resalpha"),
            ("resarrowscaleslider", "resarrowscale"),
        ):
            self.set(sl, "Value", str2double(ini[name]["value"]))
        self.sliderupdate()
        c = D["gui"]["color"]
        self.set("secind1", "BackgroundColor", c["on"] if "files" in D else c["off"])
        self.set("secind2", "BackgroundColor", c["on"] if "pateval" in D else c["init"])
        self.set("secind3", "BackgroundColor", c["on"] if "roi" in D else c["off"])
        self.set("secind4", "BackgroundColor", c["on"] if "iguess" in D else c["init"])
        self.set("secind5", "BackgroundColor", c["on"] if "basis" in D else c["off"])
        self.set("secind6", "BackgroundColor", c["on"] if "cor" in D else c["init"])
        self.set("secind7", "BackgroundColor", c["on"] if "cor" in D else c["off"])
        self.set("secind8", "BackgroundColor", c["on"] if "res" in D else c["off"])

    def secbutton(self, but):
        D = self.D
        but = int(but)
        D["gui"]["activepanel"] = but
        for k in range(1, 10):
            self.set(f"secbut{k}", "BackgroundColor", D["gui"]["color"]["hl" if k == but else "bg"])
        self.notify("panel")
        self.notify("colormap")
        if but == 6:
            self.set("secind6", "BackgroundColor", D["gui"]["color"]["on"])
        elif but == 9:
            self.set("secind9", "BackgroundColor", D["gui"]["color"]["on"])
        if but == 1:
            self.notify("files")
        elif but == 2:
            self.notify("pattern" if D["gui"]["activepatview"] == 1 else "acf")
        elif but == 3:
            self.notify("roimask")
        elif but == 4:
            self.notify("iguess")
        elif but == 5:
            self.notify("basis")
        elif but == 6:
            basislst = list(self.get("basislist", "String"))
            for k, tag in enumerate(["prepAbasis", "prepBbasis", "prepCbasis", "finalbasis", "dicrelbasis"]):
                strs = self.get(tag, "String")
                strs = strs if isinstance(strs, list) else [strs]
                val = max(min(int(self.get(tag, "Value")), len(strs)), 1)
                s = strs[val - 1]
                if k == 4:
                    basislst = ["same as U"] + basislst
                if s in basislst:
                    val = basislst.index(s) + 1
                else:
                    # basicgdic.m uses the undefined variable Nb here
                    raise MatlabError("Unrecognized function or variable 'Nb'.")
                self.set(tag, "Value", val)
                self.set(tag, "String", list(basislst))
        elif but == 7:
            self.notify("cor")
        elif but == 8:
            self.plotres()
        elif but == 9:
            self.updateinfo()

    def infobutton(self, but):
        D = self.D
        but = int(but)
        D["gui"]["activeinfopanel"] = but
        for k in range(1, 4):
            self.set(f"infobut{k}", "BackgroundColor", D["gui"]["color"]["hl" if k == but else "bg"])
        self.notify("infopanel")

    def scroll(self, count):
        """WindowScrollWheelFcn (count < 0: wheel up)."""
        D = self.D
        if "files" not in D:
            return
        Nim = len(D["files"])
        p = D["gui"]["activepanel"]
        tags = {1: "imageid", 2: "patid", 3: "roiid", 4: "iguessid", 5: "phiid", 7: "corid", 8: "resid"}
        if p not in tags:
            return
        idv = str2double(self.get(tags[p], "String"))
        idv = float(mround(idv)) if np.isfinite(idv) else idv
        if p == 5:
            k = int(self.get("basislist", "Value"))
            b = (D.get("basis") or [{}])[k - 1]
            if "Nphi" not in b:
                return
            Nim = max(int(b["Nphi"]), 2) if np.size(b["Nphi"]) else 2
        if count < 0:
            idv -= 1
        elif count > 0:
            idv += 1
        lo, hi = (0, Nim - 1) if p in (7, 8) else (1, Nim)
        idv = lo if np.isnan(idv) else max(idv, lo)
        idv = int(min(idv, hi))
        sl = {1: "imageslider", 2: "patslider", 3: "roislider", 4: "iguessslider", 5: "phislider", 7: "corslider", 8: "resslider"}[p]
        self.set(sl, "Value", idv)
        self.set(tags[p], "String", str(idv))
        if p == 8:
            self.plotres()
            return
        self.notify({1: "files", 2: "pattern" if D["gui"]["activepatview"] == 1 else "acf", 3: "roimask", 4: "iguess", 5: "basis", 7: "cor"}[p])

    def keypress(self, key, modifier=None):
        if key == "escape":
            self._cancel = True
            if not self._job:
                print("unlocking")
                self.busy(False)
        if modifier == "control" and key in "123456789" and len(key) == 1:
            self.secbutton(int(key))
        if key in ("leftarrow", "downarrow"):
            self.scroll(-1)
        elif key in ("rightarrow", "uparrow"):
            self.scroll(1)

    # ============================================================== section 1
    def filedel(self):
        D = self.D
        if "files" not in D:
            return
        files = D["files"]
        Nfiles = len(files)
        filelist = list(self.get("filelist", "String"))
        selected = _sel(self.get("filelist", "Value"))
        Nsel = len(selected)
        filestr = "file" if Nsel == 1 else "files"
        if 1 in selected:
            q = [
                "Warning: Removing the reference image (first file) will reset all results",
                f"Delete {Nsel} {filestr} from the list?",
            ]
        else:
            q = [f"Delete {Nsel} {filestr} from the list?"]
        button = self.dialogs.questdlg(q, "deleting files", "Yes", "No", "Yes")
        if not button or button.lower() == "no":
            return
        c = D["gui"]["color"]
        if 1 in selected:
            for k, col in enumerate(["off", "init", "off", "init", "off", "init", "off", "init", "init"], start=1):
                self.set(f"secind{k}", "BackgroundColor", c[col])
        if Nsel == Nfiles:
            for key in ("files", "iguess", "cor", "res", "roi", "pateval"):
                D.pop(key, None)
            Nfiles = 2
            filelist = []
        else:
            I = [i for i in range(1, Nfiles + 1) if i not in selected]
            Inc = [i for i in range(1, Nfiles) if i not in [s - 1 for s in selected]]
            filelist = [filelist[i - 1] for i in I]
            D["files"] = [files[i - 1] for i in I]
            Nfiles = len(D["files"])
            self._reindex(I, Inc, 1 in selected)
        self.set("filelist", "Value", 1)
        self.set("filelist", "Max", Nfiles)
        self.set("filelist", "String", filelist)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[1] {Nsel} files deleted")
        self.sliderupdate()
        self.notify("files")

    def _reindex(self, I, Inc, reset):
        D = self.D
        cols = [i - 1 for i in I]
        if "iguess" in D:
            if reset:
                del D["iguess"]
            else:
                for k in ("ux", "uy"):
                    D["iguess"][k] = np.asarray(D["iguess"][k], float)[:, cols]
        for key in ("cor", "res"):
            if key in D:
                if reset:
                    del D[key]
                else:
                    D[key] = [D[key][i - 1] for i in Inc]

    def _filemove(self, up):
        D = self.D
        if "files" not in D:
            return
        files = D["files"]
        Nfiles = len(files)
        filelist = list(self.get("filelist", "String"))
        sel = _sel(self.get("filelist", "Value"))
        if up:
            nb = [max(s - 1, 1) for s in sel]
            order = range(len(sel))
        else:
            nb = [min(s + 1, Nfiles) for s in sel]
            order = range(len(sel) - 1, -1, -1)
        I = list(range(1, Nfiles + 1))
        Inc = [i - 1 for i in I]
        for k in order:
            a, b = sel[k] - 1, nb[k] - 1
            I[a], I[b] = I[b], I[a]
            Inc[a], Inc[b] = Inc[b], Inc[a]
        Inc = Inc[1:]
        filestr = "file" if len(sel) == 1 else "files"
        reset = I[0] != 1
        if reset:
            q = ["Warning: Changing the reference image (first file) will reset all results", f"Move {len(sel)} {filestr} in list?"]
            button = self.dialogs.questdlg(q, "move files", "Yes", "No", "Yes")
            if not button or button.lower() == "no":
                return
        filelist = [filelist[i - 1] for i in I]
        D["files"] = [files[i - 1] for i in I]
        self.set("filelist", "Value", nb if len(nb) > 1 else nb[0])
        self.set("filelist", "String", filelist)
        self._reindex(I, Inc, reset)
        word = "up" if up else "down"
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[1] {len(sel)} files moved {word} in the list")
        self.notify("files")

    def fileup(self):
        self._filemove(True)

    def filedown(self):
        self._filemove(False)

    def _id_edit(self, idtag, slider, lo_zero=False, plot="files"):
        if "files" not in self.D:
            return
        Nim = len(self.D["files"])
        lo, hi = (0, Nim - 1) if lo_zero else (1, Nim)
        v = clamp_id(str2double(self.get(idtag, "String")), lo, hi)
        self.set(slider, "Value", v)
        self.plotres() if plot == "res" else self.notify(plot)

    def _id_slider(self, idtag, slider, lo_zero=False, plot="files"):
        if "files" not in self.D:
            return
        Nim = len(self.D["files"])
        lo, hi = (0, Nim - 1) if lo_zero else (1, Nim)
        v = clamp_id(float(self.get(slider, "Value")), lo, hi)
        self.set(slider, "Value", float(v))
        self.set(idtag, "String", str(v))
        self.plotres() if plot == "res" else self.notify(plot)

    def imageid(self):
        self._id_edit("imageid", "imageslider")

    def imageslider(self):
        self._id_slider("imageid", "imageslider")

    def fileselect(self):
        if "files" not in self.D:
            return
        v = clamp_id(float(_sel(self.get("filelist", "Value"))[0]), 1, len(self.D["files"]))
        self.set("imageid", "String", str(v))
        self.set("imageslider", "Value", v)
        self.notify("files")

    # ============================================================== section 2
    def patid(self):
        self._id_edit("patid", "patslider", plot="pattern")

    def patslider(self):
        self._id_slider("patid", "patslider", plot="pattern")

    def patshowpat(self):
        c = self.D["gui"]["color"]
        self.set("patshowpat", "BackgroundColor", c["hl"])
        self.set("patshowACF", "BackgroundColor", c["bg"])
        self.notify("pattern")
        self.D["gui"]["activepatview"] = 1

    def patshowACF(self):
        c = self.D["gui"]["color"]
        self.set("patshowpat", "BackgroundColor", c["bg"])
        self.set("patshowACF", "BackgroundColor", c["hl"])
        self.notify("acf")
        self.D["gui"]["activepatview"] = 2

    def pateval(self):
        if "files" not in self.D:
            self.msgdlg(NEEDS_FILES)
            return
        self._cancel = False
        self._job = True
        self.busy(True)
        try:
            self._pateval_work()
        except SelectionCancelled:
            self.D["gui"]["stat"] = appendstatus(self.D["gui"]["stat"], "[2] Pattern evaluation cancelled")
        except JobStopped as err:
            self.D["gui"]["stat"] = appendstatus(self.D["gui"]["stat"], f"[2] {err}")
            self.msgdlg(str(err))
        except Exception as err:
            self.msgdlg(["Pattern evaluation failed", str(err)])
        finally:
            # The packaged app has no console. An error after busy(True)
            # used to leave the wait cursor and the controls disabled.
            self._job = False
            self._cancel = False
            self.busy(False)
            self.waitbar(None, None)

    def _pattern_pace(self, started, done, total):
        """Paint the waitbar and stop when Escape or the time limit asks us to.

        Checks run between facets. The facet already in progress finishes first.
        """
        if total:
            self.waitbar(done / total, f"Evaluating pattern {done}/{total} - Esc to stop")
        else:
            self.waitbar(0.0, "Evaluating pattern - Esc to stop")
        if self._cancel:
            raise JobStopped("Pattern evaluation stopped.")
        limit = float(getattr(self, "pattern_timeout", PATTERN_TIMEOUT_S))
        if time.perf_counter() - started > limit:
            shown = int(limit) if limit >= 1 else PATTERN_TIMEOUT_S
            raise JobStopped(f"Pattern evaluation stopped after {shown} seconds.")

    def _pateval_work(self):
        D = self.D
        pateval = D.get("pateval", [])
        pateval = [dict(p) for p in matio.as_struct_list(pateval)]
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[2] Pattern evaluation started")
        id_ = check_index(str2double(self.get("patid", "String")), len(D["files"]))
        A = np.asarray(D["files"][id_ - 1]["image"], float)
        n, m = A.shape
        X, Y = np.meshgrid(np.arange(1, m + 1, dtype=float), np.arange(1, n + 1, dtype=float))
        c = D["gui"]["color"]
        if D["gui"]["activepatview"] != 1:
            self.set("patshowpat", "BackgroundColor", c["hl"])
            self.set("patshowACF", "BackgroundColor", c["bg"])
            self.notify("pattern")
            D["gui"]["activepatview"] = 1
        self.set("patshowpat", "BackgroundColor", c["hl"])
        self.set("patshowACF", "BackgroundColor", c["bg"])
        if pateval and np.size(pateval[0].get("box", [])):
            box = np.asarray(pateval[0]["box"], float).ravel()
            rect = np.array([[box[0], box[2]], [box[1], box[3]]])
        elif "roi" in D:
            r = np.asarray(D["roi"], float).ravel()
            rect = np.array([[r[0], r[2]], [r[1], r[3]]])
        else:
            rect = np.array([[0.1 * m, 0.1 * n], [0.9 * m, 0.9 * n]])
        self.dialogs.set_hint("position the rectangle, confirm with a doubleclick, Esc cancels")
        try:
            position, _ = self.dialogs.selectarea(rect, "rect")
        finally:
            self.dialogs.clear_hint()
        position = np.asarray(position, float)
        box = np.array([position[:, 0].min(), position[:, 0].max(), position[:, 1].min(), position[:, 1].max()])
        if not pateval:
            pateval = [{"box": box}]
        else:
            pateval[0]["box"] = box
        xlim = np.array([np.ceil(box[0]), np.floor(box[1])])
        ylim = np.array([np.ceil(box[2]), np.floor(box[3])])
        ys = slice(int(ylim[0]) - 1, int(ylim[1]))
        xs = slice(int(xlim[0]) - 1, int(xlim[1]))
        A, X, Y = A[ys, xs], X[ys, xs], Y[ys, xs]
        n, m = A.shape
        a = A.ravel(order="F")
        imrms = np.sqrt(np.mean(a**2))
        imstd = np.std(a, ddof=1)
        imrange = a.max() - a.min()
        immean = np.mean(a)
        th = 0.5
        started = time.perf_counter()
        self._pattern_pace(started, 0, 0)
        zeta, theta, acf = correlationlength2d(A, th)
        order = 10
        _, zeta = fourier(theta, zeta, order)
        i0, i1 = int(np.argmin(zeta)), int(np.argmax(zeta))
        zetalim = np.array([[zeta[i0], zeta[i1]], [theta[i0], theta[i1]]])
        Nsub = int(np.asarray(D["gui"]["ini"]["patnumfacet"]["value"]).ravel()[0])
        In = mround(mlinspace(1, n, Nsub + 1)).astype(int)
        Im = mround(mlinspace(1, m, Nsub + 1)).astype(int)
        subsetedge = {"X": X[0, Im - 1], "Y": Y[In - 1, 0]}
        Z = np.zeros((60, Nsub * Nsub))
        T = np.zeros((60, Nsub * Nsub))
        sub = {k: np.zeros(Nsub * Nsub) for k in ("xc", "yc", "zeta", "std", "mean")}
        cnt = 0
        nsub2 = Nsub * Nsub
        for kn in range(Nsub):
            for km in range(Nsub):
                self._pattern_pace(started, cnt, nsub2)
                r = slice(In[kn] - 1, In[kn + 1])
                q = slice(Im[km] - 1, Im[km + 1])
                Asub, Xsub, Ysub = A[r, q], X[r, q], Y[r, q]
                Z[:, cnt], T[:, cnt], _ = correlationlength2d(Asub, th)
                _, Z[:, cnt] = fourier(T[:, cnt], Z[:, cnt], order)
                sub["xc"][cnt] = np.mean(Xsub[0, :])
                sub["yc"][cnt] = np.mean(Ysub[:, 0])
                sub["zeta"][cnt] = np.mean(Z[:, cnt])
                sub["std"][cnt] = np.std(Asub.ravel(order="F"), ddof=1)
                sub["mean"][cnt] = np.mean(Asub.ravel(order="F"))
                cnt += 1
        sub["Z"] = Z
        sub["T"] = T
        entry = {
            "acf": acf["A"],
            "ux": acf["x"],
            "uy": acf["x"],
            "xlim": xlim,
            "ylim": ylim,
            "position": position,
            "imrms": imrms,
            "imstd": imstd,
            "imrange": imrange,
            "immean": immean,
            "zeta": zeta,
            "theta": theta,
            "zetamean": np.mean(zeta),
            "zetalim": zetalim,
            "subset": sub,
            "subsetedge": subsetedge,
        }
        fields = list(dict.fromkeys(list(pateval[0].keys()) + list(entry.keys())))
        while len(pateval) < id_:
            pateval.append({})
        pateval[id_ - 1].update(entry)
        pateval = [{f: p.get(f, np.zeros((0, 0))) for f in fields} for p in pateval]
        D["pateval"] = pateval
        D["gui"]["info"] = appendinfo(
            D["gui"]["info"],
            [
                {"str": "image rms", "val": imrms},
                {"str": "image std", "val": imstd},
                {"str": "image mean", "val": immean},
                {"str": "image range", "val": imrange},
                {"str": "avg. zeta", "val": np.mean(zeta)},
                {"str": "min. zeta", "val": zetalim[0, 0]},
                {"str": "max. zeta", "val": zetalim[0, 1]},
            ],
        )
        self.set("secind2", "BackgroundColor", c["on"])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[2] Pattern evaluation done")
        self.notify("pattern")

    # ============================================================== save/load
    def _save_section(self, default, title, savetype, payload, status):
        D = self.D
        self.busy(True)
        res = self.dialogs.uiputfile(os.path.join(self._basedir(), default), title)
        if not res:
            self.busy(False)
            return False
        filename, pathname = res
        self._set_basedir(pathname)
        bgdic = dict(payload())
        bgdic["version"] = D["version"]
        bgdic["savetype"] = savetype
        matio.savemat73(os.path.join(pathname, filename), {"bgdic": bgdic})
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], status)
        self.busy(False)
        return True

    def _load_section(self, default, title, savetype):
        self.busy(True)
        res = self.dialogs.uigetfile([(default, "")], title, self._basedir())
        if not res:
            self.busy(False)
            return None
        filename, pathname = res
        self._set_basedir(pathname)
        M = matio.loadmat(os.path.join(pathname, filename))
        bgdic = M.get("bgdic")
        if not isinstance(bgdic, dict) or "savetype" not in bgdic:
            self.msgdlg("incompatible save file")
            self.busy(False)
            return None
        if bgdic["savetype"] != savetype:
            self.msgdlg(f"incorrect save type ({bgdic['savetype']}), try loading it in another section")
            self.busy(False)
            return None
        return bgdic

    def masksave(self):
        D = self.D
        if "files" not in D:
            self.msgdlg(NEEDS_FILES)
            return
        self._save_section("mask.mat", "save the mask", "mask", lambda: {"mask": D["mask"], "roi": D["roi"]}, "[3] Mask saved to file")

    def maskload(self):
        D = self.D
        bgdic = self._load_section("mask.mat", "load the mask", "mask")
        if bgdic is None:
            return
        D["mask"] = np.asarray(bgdic["mask"], dtype=float).ravel().astype(np.int64)
        D["roi"] = np.asarray(bgdic["roi"], float).ravel()
        D.pop("savetype", None)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[3] Mask loaded from file")
        self.busy(False)
        self.notify("roimask")

    def roiid(self):
        self._id_edit("roiid", "roislider", plot="roimask")

    def roislider(self):
        self._id_slider("roiid", "roislider", plot="roimask")

    def iguesssave(self):
        D = self.D
        if "files" not in D:
            self.msgdlg(NEEDS_FILES)
            return
        if "iguess" not in D:
            self.msgdlg(["This action requires an initial guess,", "create an initial guess in section 4"])
            return
        self._save_section("iguess.mat", "save the initial guess", "iguess", lambda: {"iguess": D["iguess"]}, "[4] Initial guess saved to file")

    def iguessload(self):
        D = self.D
        bgdic = self._load_section("iguess.mat", "save the initial guess", "iguess")
        if bgdic is None:
            return
        D["iguess"] = bgdic["iguess"]
        conform_D({"iguess": D["iguess"]})
        D.pop("savetype", None)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[4] Initial guess loaded from file")
        self.busy(False)
        self.notify("iguess")

    def iguessid(self):
        self._id_edit("iguessid", "iguessslider", plot="iguess")

    def iguessslider(self):
        self._id_slider("iguessid", "iguessslider", plot="iguess")

    def basissave(self):
        D = self.D
        self._save_section("basis.mat", "save the basis", "basis", lambda: {"basis": D["basis"]}, "[5] Basis saved to file")

    def basisload(self):
        D = self.D
        bgdic = self._load_section("basis.mat", "load a basis", "basis")
        if bgdic is None:
            return
        basis = conform_D({"basis": matio.as_struct_list(bgdic["basis"])})["basis"]
        if "files" in D and "roi" in D:
            n, m = np.asarray(D["files"][0]["image"]).shape[:2]
            Nplot = 300
            plotx = mlinspace(1, m, Nplot)
            ploty = mlinspace(1, n, mround(n * Nplot / m))
            for b in basis:
                if not b.get("type"):
                    raise RuntimeError("Output argument \"phi\" (and possibly others) not assigned a value in the execution with \"phibuild\" function.")
                b["plotx"] = plotx
                b["ploty"] = ploty
                b["plotphi"] = phibuild(plotx, ploty, D["roi"], b, "single")
                b["Nphi"] = b["plotphi"].shape[1]
        D["basis"] = basis
        D.pop("savetype", None)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[5] Basis loaded from file")
        self.basisset()
        self.busy(False)
        self.notify("basis")

    def plotbasis(self, *args):
        for sl, name in (("basissoftenslider", "basissoften"), ("basisalphaslider", "basisalpha")):
            v = float(mround(float(self.get(sl, "Value")) * 100)) / 100
            self.set(sl, "Value", v)
            self.set(name, "String", num2str(v))
        self.notify("basis")

    def phiid(self):
        D = self.D
        if "basis" not in D:
            return
        k = int(self.get("basislist", "Value"))
        Nphi = D["basis"][k - 1].get("Nphi")
        v = clamp_id(str2double(self.get("phiid", "String")), 1, None if Nphi is None else int(Nphi))
        self.set("phislider", "Value", v)
        self.notify("basis")

    def phislider(self):
        D = self.D
        if "basis" not in D:
            return
        k = int(self.get("basislist", "Value"))
        Nphi = D["basis"][k - 1].get("Nphi")
        v = clamp_id(float(self.get("phislider", "Value")), 1, None if Nphi is None else int(Nphi))
        self.set("phislider", "Value", float(v))
        self.set("phiid", "String", str(v))
        self.notify("basis")

    # ============================================================== section 6
    def dicsave(self):
        from .session import iniwrite

        D = self.D
        self.busy(True)
        res = self.dialogs.uiputfile(os.path.join(self._basedir(), "dicoptions.ini"), "save the dic options")
        if not res:
            self.busy(False)
            return
        filename, pathname = res
        self._set_basedir(pathname)
        ini = self.iniget()
        iniwrite(os.path.join(pathname, filename), ini)
        self.busy(False)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[6] DIC options saved to file")

    def dicload(self):
        # basicgdic.m never reads the selected file: it re-applies D.gui.ini
        D = self.D
        self.busy(True)
        res = self.dialogs.uigetfile([("dicoptions.ini", "")], "load the dic options", self._basedir())
        if not res:
            self.busy(False)
            return
        filename, pathname = res
        self._set_basedir(pathname)
        self.set("secind6", "BackgroundColor", D["gui"]["color"]["on"])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[6] DIC options saved to file")
        self.iniset()
        self.busy(False)

    # ============================================================== section 7/8
    def corid(self):
        self._id_edit("corid", "corslider", lo_zero=True, plot="cor")

    def corslider(self):
        self._id_slider("corid", "corslider", lo_zero=True, plot="cor")

    def resid(self):
        self._id_edit("resid", "resslider", lo_zero=True, plot="res")

    def resslider(self):
        self._id_slider("resid", "resslider", lo_zero=True, plot="res")

    def resclimauto(self):
        """Fill resclim1/2 with ±max(|overlay|) over all finished frames, then replot."""
        from .plots import res_overlay_clim

        if "files" not in self.D or not self.D.get("res") or "cor" not in self.D:
            return
        lo, hi = res_overlay_clim(self)
        self.set("resclim1", "String", num2str(lo))
        self.set("resclim2", "String", num2str(hi))
        self.plotres()

    def resrenderer(self):
        self.notify("renderer")

    def ressave(self):
        D = self.D
        if "files" not in D:
            self.msgdlg(NEEDS_FILES)
            return
        self.busy(True)
        res = self.dialogs.uiputfile(os.path.join(self._basedir(), "basicgdic_result.png"), "Save current result figure as")
        if not res:
            self.busy(False)
            return
        filename, pathname = res
        self._set_basedir(pathname)
        if filename.lower().endswith(".png"):
            filename = filename[:-4]
        filename = filename + ".png"
        saver = getattr(self, "figure_saver", None)
        if saver is None:
            from .plots import save_result_figure

            saver = save_result_figure
        saver(self, os.path.join(pathname, filename))
        self.busy(False)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[8] Results figure saved ({filename})")

    def rescrosssection(self):
        if "files" not in self.D:
            self.msgdlg(NEEDS_FILES)

    # ============================================================== section 9
    def inforeset(self):
        from .session import iniread

        D = self.D
        for key in ("files", "roi", "iguess", "basis", "cor", "res"):
            D.pop(key, None)
        st = appendstatus([""], "Basic gdic tool started: " + time.strftime("%Y-%m-%d"))
        D["gui"]["stat"] = appendstatus(st, "rule")
        D["gui"]["info"] = [
            {"str": "date", "val": time.strftime("%Y-%m-%d")},
            {"str": "time", "val": time.strftime("%H:%M:%S")},
        ]
        D["gui"]["ini"] = iniread(cwd=self.cwd)
        self.iniset()
        self.updateinfo()
        self.notify("cla")

    def infoguidataput(self):
        D = self.D
        D["gui"]["ini"] = self.iniget()
        self.workspace["D"] = copy.deepcopy(D)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[9] guidata stored to D")
        self.updateinfo()

    def infoguidataget(self):
        from .session import iniread

        if "D" not in self.workspace:
            raise MatlabError("Unrecognized function or variable 'D'.")
        self.D = D = copy.deepcopy(self.workspace["D"])
        c = D["gui"]["color"]
        if "files" in D:
            self.set("secind1", "BackgroundColor", c["on"])
            Nfiles = len(D["files"])
            self.set("filelist", "String", [f["name"] for f in D["files"]])
            self.set("filelist", "Max", Nfiles)
        else:
            self.set("secind1", "BackgroundColor", c["init"])
            Nfiles = 2
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "Nfiles", "val": Nfiles}])
        if "ini" not in D["gui"]:
            D["gui"]["ini"] = iniread(cwd=self.cwd)
        self.iniset()
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[9] D loaded to guidata")
        self.updateinfo()

    def infosave(self, filename=None):
        D = self.D
        self.busy(True)
        basedir = self._basedir()
        interactive = filename is None
        if not interactive:
            pathname = "" if _abspath(filename) else basedir
        else:
            res = self.dialogs.uiputfile(os.path.join(basedir, "basicgdic.mat"), "save the GUI state")
            if not res:
                self.busy(False)
                return
            filename, pathname = res
        self._set_basedir(pathname)
        D["gui"]["ini"] = self.iniget()
        full = os.path.join(pathname, filename) if pathname else filename
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[9] basicgdic data saved to {full}")
        if interactive:
            self.waitbar(0.5, "saving basicgdic data")
        bgdic = {k: v for k, v in D.items() if k != "res"}
        bgdic["savetype"] = "info"
        matio.savemat73(full, {"bgdic": bgdic})
        self.waitbar(None, None)
        self.busy(False)

    def infoload(self, filename=None):
        from .session import iniread

        D = self.D
        self.busy(True)
        basedir = self._basedir()
        interactive = filename is None
        if not interactive:
            pathname = "" if _abspath(filename) else basedir
        else:
            res = self.dialogs.uigetfile([("basicgdic.mat", "")], "load GUI state", basedir)
            if not res:
                self.busy(False)
                return
            filename, pathname = res
        full = os.path.join(pathname, filename) if pathname else filename
        if not os.path.isfile(full):
            self.msgdlg("save file not found")
            self.busy(False)
            return
        if interactive:
            self.waitbar(0.5, "loading basicgdic data")
        M = matio.loadmat(full)
        bgdic = M["bgdic"] if "bgdic" in M else M
        if not isinstance(bgdic, dict) or "savetype" not in bgdic:
            self.msgdlg("incompatible save file")
            self.busy(False)
            return
        if bgdic["savetype"] not in ("info", "autosave"):
            self.msgdlg(f"incorrect save type ({bgdic['savetype']}), try loading it in another section")
            self.busy(False)
            return
        self.D = D = conform_D(bgdic)
        self._set_basedir(pathname)
        D.pop("savetype", None)
        if "ini" not in D["gui"]:
            D["gui"]["ini"] = iniread(cwd=self.cwd)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[9] basicgdic data loaded from {full}")
        self.iniset()
        self.waitbar(None, None)
        self.busy(False)

    def updateinfo(self):
        D = self.D
        info = appendinfo(
            D["gui"]["info"],
            [{"str": "date", "val": time.strftime("%Y-%m-%d")}, {"str": "time", "val": time.strftime("%H:%M:%S")}],
        )
        self.tables["infogeneral"] = {"RowName": [i["str"] for i in info], "Data": [i["val"] for i in info]}
        D["gui"]["info"] = info
        if "cor" in D:
            rows = []
            for c in D["cor"]:
                for g in (c.get("cg") or []) if isinstance(c, dict) else []:
                    if isinstance(g, dict) and "itable" in g:
                        t = np.asarray(g["itable"], float)
                        if t.size:
                            rows.append(t.reshape(-1, 13))
                        rows.append(np.zeros((1, 13)))
            self.tables["infocorrelation"] = {
                "Data": np.vstack(rows) if rows else np.zeros((0, 13)),
                "ColumnName": ["inc", "cg", "it", "Nphi", "Npx", "r [%]", "du [px]", "b", "dp", "dr [%]", "tikh", "div", "state"],
            }
        self.set("status", "String", list(D["gui"]["stat"]))
        self.notify("info")
