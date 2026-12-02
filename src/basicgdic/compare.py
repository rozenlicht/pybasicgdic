"""Compare a Python Session.D with the MATLAB reference result (guidata D
saved by matlab_reference/scripts/run_scenario.m).

Discrete quantities (sizes, iteration counts, convergence flags, index
vectors, strings) must be identical. Floating point quantities are
reported with their maximum absolute and relative difference.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import scipy.io as sio

from .status import strip_time


def loadmat(path):
    return sio.loadmat(path, squeeze_me=True, struct_as_record=False, chars_as_strings=True)


def _py(obj):
    """Convert scipy mat_struct trees to dict/list/ndarray."""
    if isinstance(obj, sio.matlab.mat_struct):
        return {k: _py(getattr(obj, k)) for k in obj._fieldnames}
    if isinstance(obj, np.ndarray) and obj.dtype == object:
        return [_py(v) for v in obj.ravel(order="F")]
    return obj


def _as_list(v):
    if v is None:
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, dict):
        return [v]
    return [v]


@dataclass
class Report:
    rows: list = field(default_factory=list)
    failures: list = field(default_factory=list)

    def add(self, path, kind, ok, detail=""):
        self.rows.append((path, kind, ok, detail))
        if not ok:
            self.failures.append((path, kind, detail))

    def summary(self, show_ok=False):
        lines = []
        for path, kind, ok, detail in self.rows:
            if ok and not show_ok:
                continue
            lines.append(f"{'OK  ' if ok else 'FAIL'} {kind:6s} {path:45s} {detail}")
        lines.append(f"{len(self.rows) - len(self.failures)}/{len(self.rows)} checks passed")
        return "\n".join(lines)


def _num(a):
    a = np.asarray(a)
    if a.dtype == bool:
        return a.astype(float)
    return a.astype(float) if a.dtype != object else a


def cmp_exact(rep, path, a, b):
    a = np.atleast_1d(np.asarray(a))
    b = np.atleast_1d(np.asarray(b))
    if a.size == 0 and b.size == 0:
        rep.add(path, "exact", True, "empty")
        return
    ok = a.size == b.size and np.array_equal(a.ravel(order="F").astype(float), b.ravel(order="F").astype(float), equal_nan=True)
    detail = f"size {a.shape} vs {b.shape}" if a.size != b.size else ("" if ok else f"{int(np.sum(a.ravel(order='F') != b.ravel(order='F')))} differ")
    rep.add(path, "exact", ok, detail)


def cmp_float(rep, path, a, b, rtol, atol=0.0):
    a = np.asarray(_num(a), float)
    b = np.asarray(_num(b), float)
    if a.size == 0 and b.size == 0:
        rep.add(path, "float", True, "empty")
        return
    if a.size != b.size:
        rep.add(path, "float", False, f"size {a.shape} vs {b.shape}")
        return
    a = a.ravel(order="F")
    b = b.ravel(order="F")
    nan_ok = np.array_equal(np.isnan(a), np.isnan(b))
    m = ~np.isnan(a) & ~np.isnan(b)
    inf_ok = np.array_equal(a[np.isinf(a) & m], b[np.isinf(a) & m]) and np.array_equal(np.isinf(a), np.isinf(b))
    m &= ~np.isinf(a) & ~np.isinf(b)
    diff = np.abs(a[m] - b[m])
    scale = np.max(np.abs(b[m])) if m.any() else 0.0
    dmax = float(diff.max()) if diff.size else 0.0
    rel = dmax / scale if scale > 0 else dmax
    ok = nan_ok and inf_ok and (dmax <= atol or rel <= rtol)
    rep.add(path, "float", ok, f"max|d|={dmax:.3e} rel={rel:.3e}" + ("" if nan_ok else " NaN-pattern differs") + ("" if inf_ok else " Inf differs"))


def compare(D_py: dict, matfile: str, rtol=1e-8, verbose=False, straindef=None, ui=None, log=None) -> Report:
    M = _py(loadmat(matfile)["D"])
    rep = Report()

    # files
    fm = _as_list(M.get("files"))
    fp = D_py.get("files", [])
    rep.add("files.N", "exact", len(fm) == len(fp), f"{len(fp)} vs {len(fm)}")
    for k, (a, b) in enumerate(zip(fp, fm), start=1):
        rep.add(f"files({k}).name", "exact", a["name"] == b["name"])
        rep.add(f"files({k}).ext", "exact", a["ext"] == b["ext"], f"{a['ext']!r} vs {b['ext']!r}")
        rep.add(f"files({k}).class", "exact", a["class"] == b["class"], f"{a['class']} vs {b['class']}")
        cmp_exact(rep, f"files({k}).size", a["size"], b["size"])
        cmp_exact(rep, f"files({k}).range", a["range"], b["range"])
        cmp_float(rep, f"files({k}).image", a["image"], b["image"], 0, 1e-12)
        if _nonempty(b.get("imageproc")) or _nonempty(a.get("imageproc")):
            cmp_float(rep, f"files({k}).imageproc", a.get("imageproc", []), b.get("imageproc", []), 1e-12, 1e-12)

    for key in ("roi",):
        if key in M:
            cmp_exact(rep, key, D_py.get(key, []), M[key])
    cmp_exact(rep, "mask", D_py.get("mask", []), M.get("mask", []))

    if "iguess" in M or "iguess" in D_py:
        im = M.get("iguess", {})
        ip = D_py.get("iguess", {})
        for key in ("x", "y", "ux", "uy"):
            cmp_float(rep, f"iguess.{key}", ip.get(key, []), im.get(key, []), rtol, 1e-9)
        if _nonempty(im.get("cc")) or _nonempty(ip.get("cc")):
            cmp_float(rep, "iguess.cc", ip.get("cc", []), im.get("cc", []), 1e-10, 1e-12)
        for key in ("box",):
            if key in im:
                cmp_float(rep, f"iguess.{key}", ip.get(key, []), im.get(key, []), 0, 1e-12)
        if isinstance(im.get("subset"), dict):
            for key in ("X", "Y"):
                cmp_float(rep, f"iguess.subset.{key}", ip.get("subset", {}).get(key, []), im["subset"].get(key, []), 0, 1e-12)

    # basis
    bm = _as_list(M.get("basis"))
    bp = D_py.get("basis", [])
    rep.add("basis.N", "exact", len(bm) == len(bp), f"{len(bp)} vs {len(bm)}")
    for k, (a, b) in enumerate(zip(bp, bm), start=1):
        if not isinstance(b, dict) or not _nonempty(b.get("type")):
            rep.add(f"basis({k}).type", "exact", not a.get("type"), "both undefined" if not a.get("type") else "python defined")
            continue
        rep.add(f"basis({k}).type", "exact", a.get("type") == b.get("type"), f"{a.get('type')} vs {b.get('type')}")
        rep.add(f"basis({k}).name", "exact", a.get("name") == b.get("name"), f"{a.get('name')} vs {b.get('name')}")
        for key in ("typeval", "Nrows", "Ncols", "order", "Nphi"):
            cmp_exact(rep, f"basis({k}).{key}", a.get(key), b.get(key))
        cmp_float(rep, f"basis({k}).boundratio", a.get("boundratio"), b.get("boundratio"), 0, 0)
        for key in ("xknot", "yknot", "plotx", "ploty", "coordinates"):
            if _nonempty(b.get(key)):
                cmp_float(rep, f"basis({k}).{key}", a.get(key), b.get(key), 1e-14, 1e-12)
        if _nonempty(b.get("connectivity")):
            cmp_exact(rep, f"basis({k}).connectivity", a.get("connectivity"), b.get("connectivity"))
        if _nonempty(b.get("plotphi")):
            cmp_float(rep, f"basis({k}).plotphi", a.get("plotphi"), b.get("plotphi"), 1e-6, 1e-6)

    # correlation
    cm = _as_list(M.get("cor"))
    cp = D_py.get("cor", [])
    single = bool(cm) and isinstance(cm[0], dict) and np.asarray(cm[0].get("U1", np.zeros(0))).dtype == np.float32
    if single:
        # MATLAB's single BLAS/spline kernels round differently: compare at
        # float32 resolution (a few ulps)
        e32 = float(np.finfo(np.float32).eps)
        rtol_f, rtol_it = 64 * e32, 1e-3
    else:
        rtol_f, rtol_it = rtol, 1e-4
    rep.add("cor.N", "exact", len(cm) == len(cp), f"{len(cp)} vs {len(cm)}")
    for inc, (a, b) in enumerate(zip(cp, cm), start=1):
        cmp_exact(rep, f"cor({inc}).done", a.get("done"), b.get("done"))
        cmp_exact(rep, f"cor({inc}).converged", a.get("converged", []), b.get("converged", []))
        cgm = _as_list(b.get("cg"))
        cgp = a.get("cg", [])
        for icg in range(max(len(cgm), len(cgp))):
            gm = cgm[icg] if icg < len(cgm) else {}
            gp = cgp[icg] if icg < len(cgp) else {}
            tm = np.atleast_2d(np.asarray(gm.get("itable", np.zeros((0, 13))), float)) if _nonempty(gm.get("itable")) else np.zeros((0, 13))
            tp = np.asarray(gp.get("itable", np.zeros((0, 13))), float) if gp else np.zeros((0, 13))
            pre = f"cor({inc}).cg({icg + 1})"
            if tm.size == 0 and tp.size == 0:
                continue
            rep.add(pre + ".Nit", "exact", tm.shape[0] == tp.shape[0], f"{tp.shape[0]} vs {tm.shape[0]}")
            if tm.shape == tp.shape:
                cmp_exact(rep, pre + ".itable[inc,icg,it,Ndof,Npx,conv]", tp[:, [0, 1, 2, 3, 4, 12]], tm[:, [0, 1, 2, 3, 4, 12]])
                cmp_exact(rep, pre + ".itable[div]", tp[:, 11], tm[:, 11])
                # single precision storage: compare with float32 tolerance
                cmp_float(rep, pre + ".itable[mr]", tp[:, 5], tm[:, 5], 2e-6)
                for j, nm in zip(range(6, 10), ("du", "b", "dp", "dr")):
                    rows = slice(1, None) if nm == "du" else slice(None)
                    col = tm[rows, j]
                    fin = col[np.isfinite(col)]
                    # float32 sums with cancellation over all pixels: MATLAB's BLAS
                    # summation order cannot be reproduced, only its magnitude
                    at = 1e-2 * float(np.max(np.abs(fin))) if (single and fin.size) else 1e-12
                    cmp_float(rep, pre + f".itable[{nm}]", tp[rows, j], col, 1e-2 if single else rtol_it, at)
                cmp_float(rep, pre + ".itable[tikh]", tp[:, 10], tm[:, 10], 1e-5)
            cmp_float(rep, pre + ".p", gp.get("p", []), gm.get("p", []), rtol_f, 1e-10)
            cmp_float(rep, pre + ".ip", gp.get("ip", []), gm.get("ip", []), rtol_f, 1e-10)
        for key in ("In", "Im", "Imask", "Iunmask"):
            if _nonempty(b.get(key)) or _nonempty(a.get(key)):
                cmp_exact(rep, f"cor({inc}).{key}", a.get(key, []), b.get(key, []))
        for key in ("x", "y", "xroi", "yroi", "meanf", "drange", "froi"):
            if key in b:
                cmp_float(rep, f"cor({inc}).{key}", a.get(key, []), b.get(key, []), 1e-13, 1e-13)
        for key in ("U1", "U2", "U3", "U4", "U5", "U6", "r"):
            if _nonempty(b.get(key)) or _nonempty(a.get(key)):
                atol = 1e-9
                if single and key == "r":
                    atol = 64 * e32 * float(np.nanmax(np.abs(np.asarray(b.get("froi"), float))))
                cmp_float(rep, f"cor({inc}).{key}", a.get(key, []), b.get(key, []), rtol_f, atol)

    rm = _as_list(M.get("res"))
    rp = D_py.get("res", [])
    if rm or rp:
        rep.add("res.N", "exact", len(rm) == len(rp), f"{len(rp)} vs {len(rm)}")
        for inc, (a, b) in enumerate(zip(rp, rm), start=1):
            stage = None
            if straindef in ("logarithmic strain", "Euler-Almansi strain") and inc <= len(cm):
                # eigen decomposition of a nearly isotropic tensor amplifies
                # 1e-15 differences in U; verify this stage on MATLAB's input
                from .results import rescompute_inc

                stage = rescompute_inc(cm[inc - 1], straindef)
            for key in ("Exx", "Eyy", "Exy", "Eyx", "Emaj", "Emin", "Eeq", "Q11", "Q12", "Q21", "Q22"):
                if not (_nonempty(b.get(key)) or _nonempty(a.get(key))):
                    continue
                if stage is None:
                    rt = (1e-2 if key.startswith("Q") else 1e-3) if single else 1e-6
                    cmp_float(rep, f"res({inc}).{key}", a.get(key, []), b.get(key, []), rt, 1e-9)
                else:
                    cmp_float(rep, f"res({inc}).{key}[stage]", stage[key], b.get(key, []), 1e-12, 1e-15)
                    cmp_float(rep, f"res({inc}).{key}[e2e]", a.get(key, []), b.get(key, []), 1e-2, 1e-5)

    # pattern evaluation
    pm = _as_list(M.get("pateval"))
    pp = D_py.get("pateval", [])
    if pm or pp:
        rep.add("pateval.N", "exact", len(pm) == len(pp), f"{len(pp)} vs {len(pm)}")
        for k, (a, b) in enumerate(zip(pp, pm), start=1):
            for key in ("box", "xlim", "ylim", "position"):
                cmp_float(rep, f"pateval({k}).{key}", a.get(key, []), b.get(key, []), 0, 1e-12)
            for key in ("imrms", "imstd", "imrange", "immean", "zetamean", "zeta", "theta", "zetalim", "acf", "ux", "uy"):
                cmp_float(rep, f"pateval({k}).{key}", a.get(key, []), b.get(key, []), 1e-10, 1e-12)
            for grp in ("subset", "subsetedge"):
                ga, gb = a.get(grp), b.get(grp)
                if isinstance(gb, dict) or isinstance(ga, dict):
                    for key in sorted(set((gb or {}).keys()) | set((ga or {}).keys())):
                        cmp_float(rep, f"pateval({k}).{grp}.{key}", (ga or {}).get(key, []), (gb or {}).get(key, []), 1e-10, 1e-12)

    for key in ("activepanel", "activeinfopanel", "activepatview"):
        if key in M["gui"]:
            cmp_exact(rep, f"gui.{key}", D_py["gui"].get(key), M["gui"][key])

    # info list (date and time entries excluded)
    skip = ("date", "time", "mem free (Mb)")
    im_ = [i for i in _as_list(M["gui"].get("info")) if isinstance(i, dict) and i.get("str") not in skip]
    ip_ = [i for i in D_py["gui"].get("info", []) if i.get("str") not in skip]
    rep.add("gui.info.str", "exact", [i["str"] for i in ip_] == [i["str"] for i in im_], f"{[i['str'] for i in ip_]} vs {[i['str'] for i in im_]}")
    for a, b in zip(ip_, im_):
        va, vb = a.get("val"), b.get("val")
        if isinstance(vb, str) or isinstance(va, str):
            rep.add(f"gui.info[{b['str']}]", "exact", str(va) == str(vb), f"{va!r} vs {vb!r}")
        else:
            cmp_float(rep, f"gui.info[{b['str']}]", np.asarray(va if va is not None else [], float), np.asarray(vb, float), 1e-10, 1e-12)

    # status log (time stamps and memory numbers removed)
    sm = _clean_stat(_as_list(M["gui"]["stat"]))
    sp = _clean_stat(D_py["gui"]["stat"])
    ok = sm == sp
    detail = ""
    if not ok:
        for i, (x, y) in enumerate(zip(sp, sm)):
            if x != y:
                detail = f"line {i}: {x!r} vs {y!r}"
                break
        else:
            detail = f"length {len(sp)} vs {len(sm)}"
    rep.add("gui.stat", "exact", ok, detail)

    # MATLAB-side run details (UI state, dialog messages). The variable is
    # still named "oracle" inside the .mat file so older result files load.
    run_info = _py(loadmat(matfile).get("oracle"))
    if isinstance(run_info, dict) and ui is not None and isinstance(run_info.get("ui"), dict):
        compare_ui(rep, ui, run_info["ui"])
    if isinstance(run_info, dict) and log is not None:
        compare_messages(rep, log, _as_list(run_info.get("messages")))
    return rep


def _strlist(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    if isinstance(v, np.ndarray):
        if v.dtype.kind in "US":
            return [str(x) for x in v.ravel()]
        if v.size == 0:
            return []
        return [str(x) for x in v.ravel()]
    if isinstance(v, (list, tuple)):
        out = []
        for x in v:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, np.ndarray) and x.size == 0:
                out.append("")
            else:
                out += _strlist(x)
        return out
    return [str(v)]


def _canon_memsave_label(s: str) -> str:
    """Map Python-friendly L-memory labels back to MATLAB 0/1/2 so the UI state compares equal."""
    t = str(s).strip().lower()
    if t in {"0", "1", "2"}:
        return t
    if t[:1] in "012" and (len(t) == 1 or t[1] in ": -"):
        return t[0]
    if "full" in t:
        return "0"
    if "dimension" in t:
        return "1"
    if "dof" in t:
        return "2"
    return str(s).rstrip()


def _ui_strings(tag, v):
    out = _strlist(v)
    if out == [""]:
        out = []
    if tag == "status":
        out = _clean_stat(out)
    if tag == "dicmemsave":
        out = [_canon_memsave_label(x) for x in out]
    out = [x.rstrip() for x in out if "does not span this basis" not in x]
    if tag == "corstatus":
        # The iguess sentence is a status-log line in MATLAB. The correlate
        # monitor repeats it, with the explanation, so a student sees it
        # while the run is going.
        out = [x for x in out if not x.startswith("iguess: too few")]
    return out


def compare_ui(rep, ui, mu):
    """uicontrol properties: String, Value, Min, Max, SliderStep, Enable, colour."""
    for tag in sorted(mu):
        b = mu[tag]
        if tag not in ui:
            rep.add(f"ui.{tag}", "exact", False, "missing in python")
            continue
        # duplicated tags: MATLAB reports one of the handles, accept any match
        sb = _ui_strings(tag, b.get("String"))
        cands = ui[tag]
        a = next((c for c in cands if _ui_strings(tag, c.get("String")) == sb), cands[0])
        sa = _ui_strings(tag, a.get("String"))
        ok = sa == sb
        detail = ""
        if not ok:
            i = next((i for i, (x, y) in enumerate(zip(sa, sb)) if x != y), min(len(sa), len(sb)))
            detail = f"line {i}: {sa[i:i + 2]!r} vs {sb[i:i + 2]!r} (len {len(sa)} vs {len(sb)})"
        rep.add(f"ui.{tag}.String", "exact", ok, detail)
        for prop in ("Value", "Min", "Max", "SliderStep", "BackgroundColor"):
            va, vb = a.get(prop), b.get(prop)
            va = np.asarray([] if va is None else va, float).ravel()
            vb = np.asarray([] if vb is None else vb, float).ravel()
            ok = va.shape == vb.shape and np.allclose(va, vb, rtol=1e-12, atol=1e-12)
            rep.add(f"ui.{tag}.{prop}", "exact", ok, "" if ok else f"{va.tolist()} vs {vb.tolist()}")
        ea, eb = str(a.get("Enable") or "on").lower(), str(b.get("Enable")).lower()
        rep.add(f"ui.{tag}.Enable", "exact", ea == eb, f"{ea} vs {eb}")


def compare_messages(rep, log, mm):
    def norm(kind, value):
        lines = [re.sub(r"free memory: \d+ Mb", "free memory: XX Mb", s) for s in _strlist(value)]
        return (kind, tuple(s for s in lines if s != ""))

    want = [norm(m["kind"], m.get("value")) for m in mm if isinstance(m, dict)]
    got = [norm(k, v) for k, v in log if k in ("msgdlgjn", "questdlgjn", "error")]
    ok = got == want
    detail = ""
    if not ok:
        for i, (x, y) in enumerate(zip(got, want)):
            if x != y:
                detail = f"#{i}: {x!r} vs {y!r}"
                break
        else:
            detail = f"length {len(got)} vs {len(want)}"
    rep.add("messages", "exact", ok, detail)


_NUMLINE = re.compile(r"^\s*(\d+),\s*(\S+),\s*(\S+),\s*(\S+),\s*(\S+),\s*(\S+),\s*(\d+)$")


def _clean_stat(lines):
    out = []
    for s in strip_time([str(v) for v in lines]):
        s = re.sub(r"free memory:? \d+ Mb", "free memory XX Mb", s)
        s = re.sub(r"Current free memory \d+ Mb", "Current free memory XX Mb", s)
        s = re.sub(r"Basic gdic tool started: .*", "Basic gdic tool started", s)
        if "does not span this basis" in s:
            continue
        mm = _NUMLINE.match(s)
        if mm:
            # iteration lines carry 4 significant digits of float values;
            # they are compared numerically through itable instead
            s = f"it {mm.group(1)} div {mm.group(6)} sp {mm.group(7)}"
        out.append(s)
    return out


def _nonempty(v):
    if v is None:
        return False
    if isinstance(v, str):
        return len(v) > 0
    try:
        return np.size(v) > 0
    except Exception:
        return True
