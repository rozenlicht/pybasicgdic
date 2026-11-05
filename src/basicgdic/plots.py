"""matplotlib ports of lib_bgdic/plot*.m.

Every function takes the Session and a dict of axes keyed by the MATLAB
axes tags (axes1, axes2, axes2hist, axes3, axes4, axes41..44, axes7, axes8)
and redraws that figure panel from Session.D and the uicontrol values.
The uicontrol side effects of the MATLAB plot functions live in
Session.plot_state / Session.plotres.
"""

from __future__ import annotations

import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.patches import Polygon

from .imageops import image_erode, maskimage
from .mlcompat import mlinspace, mround

_COLORBARS = {}


def _cmap(s, key):
    return ListedColormap(np.asarray(s.D["gui"]["color"][key], float))


def _id(s, tag):
    try:
        return int(float(s.get(tag, "String")))
    except (TypeError, ValueError):
        return 1


def _colorbar(ax, mappable, fontsize=None):
    cb = _COLORBARS.pop(id(ax), None)
    if cb is not None:
        try:
            cb.remove()
        except (AttributeError, ValueError, KeyError):
            pass
    cb = ax.figure.colorbar(mappable, ax=ax, fraction=0.046, pad=0.02)
    if fontsize:
        cb.ax.tick_params(labelsize=fontsize)
    _COLORBARS[id(ax)] = cb
    return cb


def _clear(ax):
    cb = _COLORBARS.pop(id(ax), None)
    if cb is not None:
        try:
            cb.remove()
        except (AttributeError, ValueError, KeyError):
            pass
    ax.cla()


def _image(ax, x, y, A, cmap, clim=None, alpha=None):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    dx = (x[-1] - x[0]) / max(len(x) - 1, 1) if len(x) > 1 else 1.0
    dy = (y[-1] - y[0]) / max(len(y) - 1, 1) if len(y) > 1 else 1.0
    ext = [x[0] - dx / 2, x[-1] + dx / 2, y[-1] + dy / 2, y[0] - dy / 2]
    im = ax.imshow(A, extent=ext, cmap=cmap, interpolation="nearest", origin="upper", aspect="equal", alpha=alpha)
    if clim is not None:
        im.set_clim(*clim)
    return im


def _corner(ax, s, text, size=3, xy=(0.02, 0.02)):
    g = s.D["gui"]
    ax.text(*xy, text, transform=ax.transAxes, color=g["color"]["fg"], fontsize=g["fontsize"][size], fontweight="bold")


def _roi_patch(ax, s, roi, ls="-", color=None, lw=None):
    g = s.D["gui"]
    roi = np.asarray(roi, float).ravel()
    xy = np.array([[roi[0], roi[2]], [roi[1], roi[2]], [roi[1], roi[3]], [roi[0], roi[3]]])
    ax.add_patch(Polygon(xy, closed=True, fill=False, edgecolor=color or g["color"]["fg"], lw=lw or g["linewidth"], ls=ls))


def _limits(A):
    a = np.asarray(A, float)
    a = a[np.isfinite(a)]
    if a.size == 0:
        return (0.0, 1.0)
    lo, hi = float(a.min()), float(a.max())
    return (lo, hi) if lo < hi else (lo - 0.01, hi + 0.01)


def _mask_alpha(s, n, m, inside, border):
    Im = maskimage(s.D["mask"], n, m)
    Mb = Im & ~image_erode(Im, 1)
    al = np.ones((n, m))
    al[Im] = inside
    al[Mb] = border
    return al


# ------------------------------------------------------------------ panel 1
def plotimage(s, axes):
    D = s.D
    ax = axes["axes1"]
    _clear(ax)
    if "files" not in D:
        return
    idx = _id(s, "imageid")
    A = D["files"][idx - 1]["image"]
    n, m = A.shape
    _image(ax, np.arange(1, m + 1), np.arange(1, n + 1), A, _cmap(s, "cmap"), _limits(A))
    ax.set_title(f"image:{idx} name:{D['files'][idx - 1]['name']}")
    ax.set_xlabel("x [px]")
    ax.set_ylabel("y [px]")
    ax.set_xlim(1, m)
    ax.set_ylim(n, 1)
    _corner(ax, s, f"{idx}/{len(D['files'])}", 3)


# ------------------------------------------------------------------ panel 2
def plotpattern(s, axes):
    D = s.D
    ax, axh = axes["axes2"], axes.get("axes2hist")
    _clear(ax)
    if "files" not in D:
        return
    idx = _id(s, "patid")
    A = D["files"][idx - 1]["image"]
    n, m = A.shape
    _image(ax, np.arange(1, m + 1), np.arange(1, n + 1), A, _cmap(s, "cmap"), _limits(A))
    ax.set_xlabel("x [px]")
    ax.set_ylabel("y [px]")
    ax.set_title(f"image:{idx} name:{D['files'][idx - 1]['name']}")
    ax.set_xlim(1, m)
    ax.set_ylim(n, 1)
    _corner(ax, s, f"{idx}/{len(D['files'])}", 3)
    if axh is not None:
        axh.cla()
        axh.hist(np.asarray(A, float).ravel(), bins=256, color=(0, 0.447, 0.741))
    if "roi" in D:
        _roi_patch(ax, s, D["roi"])
    pe = D.get("pateval") or []
    if len(pe) < idx or not np.size(pe[idx - 1].get("acf", [])):
        return
    p = pe[idx - 1]
    sub, edge = p["subset"], p["subsetedge"]
    ex, ey = np.asarray(edge["X"], float).ravel(), np.asarray(edge["Y"], float).ravel()
    size = np.hypot(np.mean(np.diff(ex)), np.mean(np.diff(ey)))
    Z = np.vstack([sub["Z"], sub["Z"]])
    T = np.vstack([sub["T"], np.asarray(sub["T"]) + np.pi])
    X = np.asarray(sub["xc"]).ravel()[None, :] + Z * np.cos(T)
    Y = np.asarray(sub["yc"]).ravel()[None, :] + Z * np.sin(T)
    Y[:, np.max(np.abs(sub["Z"]), axis=0) > 0.4 * size] = np.nan
    ax.plot(X, Y, color=D["gui"]["color"]["fg"], lw=0.5)
    for xv in ex:
        ax.plot([xv, xv], [ey[0], ey[-1]], color=D["gui"]["color"]["fg"], lw=0.5)
    for yv in ey:
        ax.plot([ex[0], ex[-1]], [yv, yv], color=D["gui"]["color"]["fg"], lw=0.5)
    ax.set_title("Correlation radius per subset (averaged over all directions)")


def plotacf(s, axes):
    D = s.D
    ax = axes["axes2"]
    if "files" not in D:
        return
    idx = _id(s, "patid")
    pe = D.get("pateval") or []
    if len(pe) < idx or not np.size(pe[idx - 1].get("acf", [])):
        return
    _clear(ax)
    p = pe[idx - 1]
    im = _image(ax, p["ux"], p["uy"], p["acf"], _cmap(s, "cmap"))
    _colorbar(ax, im)
    ax.set_xlabel("ux [px]")
    ax.set_ylabel("uy [px]")
    lim = 3 * float(p["zetamean"])
    ax.set_xlim(-lim, lim)
    ax.set_ylim(lim, -lim)
    _corner(ax, s, f"{idx}/{len(D['files'])}", 3)
    zeta = np.asarray(p["zeta"], float).ravel()
    theta = np.asarray(p["theta"], float).ravel()
    # MATLAB stacks two row vectors: one line per direction through the origin
    zz = np.vstack([zeta, zeta])
    tt = np.vstack([theta, theta + np.pi])
    ax.plot(zz * np.cos(tt), zz * np.sin(tt), color=D["gui"]["color"]["fg"], lw=D["gui"]["linewidth"])
    ax.set_title("auto-correlation function with correlation contour")


# ------------------------------------------------------------------ panel 3
def plotroimask(s, axes):
    D = s.D
    ax = axes["axes3"]
    _clear(ax)
    if "files" not in D:
        return
    idx = _id(s, "roiid")
    n, m = [int(v) for v in D["files"][0]["size"][:2]]
    A = D["files"][idx - 1]["image"]
    alpha = None
    if np.size(D.get("mask", [])):
        alpha = _mask_alpha(s, n, m, 0.6 if idx == 1 else 0.8, 0.3)
    ax.set_facecolor("white")
    _image(ax, np.arange(1, m + 1), np.arange(1, n + 1), A, _cmap(s, "cmap"), _limits(A), alpha)
    ax.set_title("ROI and Mask")
    ax.set_xlabel("x [px]")
    ax.set_ylabel("y [px]")
    ax.set_xlim(1, m)
    ax.set_ylim(n, 1)
    _corner(ax, s, f"{idx}/{len(D['files'])}", 3)
    if "roi" in D:
        _roi_patch(ax, s, D["roi"], "-" if idx == 1 else "-.")


# ------------------------------------------------------------------ panel 4
def plotiguess(s, axes):
    D = s.D
    keys = ["axes41", "axes42", "axes43", "axes44"]
    for k in keys:
        _clear(axes[k])
    if "files" not in D:
        return
    idx = _id(s, "iguessid")
    n, m = [int(v) for v in D["files"][0]["size"][:2]]
    files = D["files"]
    proc = any("imageproc" in f for f in files)
    imgs = [
        (files[0]["image"], f"image:1 original"),
        (files[idx - 1]["image"], f"image:{idx} original"),
        (files[0]["imageproc"] if proc else files[0]["image"], "image:1 processed"),
        (files[idx - 1]["imageproc"] if proc else files[idx - 1]["image"], f"image:{idx} processed"),
    ]
    g = D["gui"]
    for k, (ax, (A, title)) in enumerate(zip([axes[k] for k in keys], imgs)):
        alpha = _mask_alpha(s, n, m, 0.7, 0.5) if np.size(D.get("mask", [])) and k in (0, 2) else None
        ax.set_facecolor("white")
        _image(ax, np.arange(1, m + 1), np.arange(1, n + 1), A, _cmap(s, "cmap"), _limits(A), alpha)
        ax.set_title(title)
        ax.set_xlim(1, m)
        ax.set_ylim(n, 1)
        _corner(ax, s, f"{idx}/{len(files)}", 2, (0.01, 0.03))
    if "roi" in D:
        for k in (0, 2):
            _roi_patch(axes[keys[k]], s, D["roi"])
    ig = D.get("iguess")
    if ig is None or not np.size(ig.get("x", [])):
        return
    x = np.asarray(ig["x"], float).ravel()
    y = np.asarray(ig["y"], float).ravel()
    if isinstance(ig.get("subset"), dict):
        X, Y = np.asarray(ig["subset"]["X"], float), np.asarray(ig["subset"]["Y"], float)
        for k in (0, 2):
            for j in range(X.shape[1]):
                axes[keys[k]].add_patch(Polygon(np.c_[X[:, j], Y[:, j]], closed=True, fill=False, edgecolor=g["color"]["fg"], lw=g["linewidth"]))
    ms = 1.5 * g["markersize"] / 3
    for k in range(4):
        axes[keys[k]].plot(x, y, ".", color=g["color"]["fg"], ms=ms)
    ux = np.asarray(ig["ux"], float).reshape(x.size, -1)
    uy = np.asarray(ig["uy"], float).reshape(x.size, -1)
    for k in (1, 3):
        axes[keys[k]].plot(x + ux[:, idx - 1], y + uy[:, idx - 1], "o", color=g["color"]["fg"], ms=ms, mfc="none")


# ------------------------------------------------------------------ panel 5
def plotbasis(s, axes):
    D = s.D
    ax = axes["axes4"]
    if "files" not in D or "roi" not in D:
        return
    k = int(s.get("basislist", "Value"))
    basis = D.get("basis") or []
    if not (len(basis) >= k and basis[k - 1].get("name") and basis[k - 1].get("plotphi") is not None and np.size(basis[k - 1]["plotphi"])):
        return
    b = basis[k - 1]
    _clear(ax)
    roi = np.asarray(D["roi"], float).ravel()
    soften = float(s.get("basissoftenslider", "Value"))
    alpha = float(s.get("basisalphaslider", "Value"))
    idx = _id(s, "phiid")
    n, m = [int(v) for v in D["files"][0]["size"][:2]]
    Img = np.asarray(D["files"][0]["image"], float)
    Img = 255 * (Img - Img.min()) / (Img.max() - Img.min())
    G = np.clip(np.round(soften * Img), 0, 255).astype(np.uint8)
    ax.imshow(np.dstack([G, G, G]), extent=[0.5, m + 0.5, n + 0.5, 0.5], interpolation="nearest")
    px, py = np.asarray(b["plotx"], float).ravel(), np.asarray(b["ploty"], float).ravel()
    P = np.asarray(b["plotphi"])[:, idx - 1].reshape(py.size, px.size, order="F").astype(float)
    fin = P[np.isfinite(P)]
    plim = [fin.min(), fin.max()] if fin.size else [0, 0]
    if plim[0] == plim[1]:
        if plim[0] == 0:
            plim = [-0.01, 0.01]
        elif plim[0] == 1:
            plim = [0, 1]
        else:
            plim = [plim[0] - 0.01 * plim[0], plim[0] + 0.01 * plim[0]]
    t = b.get("type")
    if t == "bspline":
        clim = [0, 1]
    elif t == "zernike":
        clim = plim
    elif t == "FEM-T":
        clim = [-2 / 8, 1] if int(b["order"]) == 2 else [0, 1]
    elif t == "FEM-Q":
        clim = [-2 / 8, 1] if int(b["order"]) == 2 else [0, 1]
    else:
        clim = [-1, 1]
    im = _image(ax, px, py, P, _cmap(s, "cmapoverlay"), clim, alpha)
    _colorbar(ax, im, D["gui"]["fontsize"][2])
    title = f"{b['name']}, {idx}/{int(b['Nphi'])}"
    if t == "bspline":
        X, Y = np.meshgrid(np.asarray(b["xknot"], float), np.asarray(b["yknot"], float))
        ax.plot(X, Y, "k.-", lw=0.5, ms=3)
        ax.plot(X.T, Y.T, "k-", lw=0.5)
    elif t == "zernike":
        w, h = roi[1] - roi[0], roi[3] - roi[2]
        R = 0.5 * np.hypot(w, h)
        tz = mlinspace(0, 2 * np.pi, 60)
        ax.plot(R * np.cos(tz) + roi[:2].mean(), R * np.sin(tz) + roi[2:].mean(), "k-", lw=0.5)
        Zp = idx - 1
        Zn = int(np.floor(np.sqrt(Zp)))
        title += f" -- n = {Zn}, m = {Zp - Zn**2 - Zn}"
    elif t in ("FEM-T", "FEM-Q"):
        V = np.asarray(b["coordinates"], float)
        F = np.atleast_2d(np.asarray(b["connectivity"], int)) - 1
        if int(b["order"]) == 2:
            F = F[:, [0, 3, 1, 4, 2, 5] if t == "FEM-T" else [0, 4, 1, 5, 2, 6, 3, 7]]
        for f in F:
            ax.add_patch(Polygon(V[f], closed=True, fill=False, edgecolor="k", lw=0.5))
        ax.plot(V[:, 0], V[:, 1], "ks", ms=3, mfc="none")
    _roi_patch(ax, s, roi, color="k", lw=0.5)
    _corner(ax, s, title, 3)
    ax.set_title(title)
    ax.set_xlabel("x [px]")
    ax.set_ylabel("y [px]")
    ax.set_xlim(1, m)
    ax.set_ylim(n, 1)


# ------------------------------------------------------------------ panel 7
def plotcor(s, axes, inc=None):
    D = s.D
    ax = axes["axes7"]
    _clear(ax)
    if "files" not in D:
        return
    n, m = [int(v) for v in D["files"][0]["size"][:2]]
    Nim = len(D["files"])
    if inc is None:
        inc = _id(s, "corid")
    idx = inc + 1
    cor = D.get("cor") or []
    g = D["gui"]
    ax.set_facecolor("k")
    if 0 < inc <= len(cor) and np.size(cor[inc - 1].get("r", [])) and (cor[inc - 1].get("done") or 0) > 0:
        C = cor[inc - 1]
        r = np.asarray(C["r"], float) * 100
        rr = np.asarray(C["r"], float).ravel()
        clim = np.nanmean(rr) * 100 + np.array([-3, 3]) * np.nanstd(rr, ddof=1) * 100
        im = _image(ax, C["xroi"], C["yroi"], r, _cmap(s, "cmap"), clim)
        _colorbar(ax, im, g["fontsize"][2])
        ax.set_title(f"residual [%], inc {inc}")
        Nq = int(np.asarray(g["ini"]["cornquiver"]["value"]).ravel()[0])
        xroi, yroi = np.asarray(C["xroi"], float).ravel(), np.asarray(C["yroi"], float).ravel()
        nroi, mroi = yroi.size, xroi.size
        Iqn = mround(mlinspace(2, nroi - 1, Nq)).astype(int)
        Iqm = mround(mlinspace(2, mroi - 1, Nq)).astype(int)
        IQm, IQn = np.meshgrid(Iqm, Iqn)
        Iq = (IQn.ravel(order="F") - 1) + nroi * (IQm.ravel(order="F") - 1)
        Iq = np.intersect1d(Iq, np.asarray(C["Iunmask"], int).ravel() - 1)
        X, Y = np.meshgrid(xroi, yroi)
        U1 = np.asarray(C["U1"], float).ravel(order="F")
        U2 = np.asarray(C["U2"], float).ravel(order="F")
        ax.quiver(X.ravel(order="F")[Iq], Y.ravel(order="F")[Iq], U1[Iq], U2[Iq], color=g["color"]["fg"], angles="xy", scale_units="xy", scale=1)
    else:
        A = D["files"][idx - 1]["image"]
        im = _image(ax, np.arange(1, m + 1), np.arange(1, n + 1), A, _cmap(s, "cmap"), _limits(A))
        _colorbar(ax, im, g["fontsize"][2])
        ax.set_title(f"image {idx}")
    ax.set_xlim(1, m)
    ax.set_ylim(n, 1)
    ax.set_xlabel("x [px]")
    ax.set_ylabel("y [px]")
    _corner(ax, s, f"{idx}/{Nim - 1}", 2)


def plotliveview(s, axes, lview):
    """plotliveview in correlate.m (residual and arrows while iterating)."""
    ax = axes["axes7"]
    g = s.D["gui"]
    _clear(ax)
    r = np.asarray(lview["r"], float)
    rr = r.ravel()
    clim = np.mean(rr) + np.array([-3.0, 3.0]) * np.std(rr, ddof=1) if rr.size > 1 else np.array([0.0, 0.0])
    clim = clim * 100
    if clim[0] == clim[1]:
        clim = clim[0] + abs(clim[0]) * np.array([-0.01, 0.01])
    if clim[0] == clim[1]:
        clim = np.array([-1.0, 1.0])
    ax.set_facecolor("k")
    im = _image(ax, np.asarray(lview["xroi"], float).ravel(), np.asarray(lview["yroi"], float).ravel(), r * 100, _cmap(s, "cmap"), clim)
    _colorbar(ax, im, g["fontsize"][2])
    ax.quiver(
        np.ravel(lview["X"]), np.ravel(lview["Y"]), np.ravel(lview["U1"]), np.ravel(lview["U2"]),
        color=g["color"]["fg"], angles="xy", scale_units="xy", scale=1,
    )
    ax.set_title(f"residual [%], inc {lview['inc']}, cg {lview['icg']}, it {lview['it']}")
    ax.set_xlim(*np.ravel(lview["xlim"])[:2])
    ax.set_ylim(np.ravel(lview["ylim"])[1], np.ravel(lview["ylim"])[0])
    ax.set_aspect("equal")
    ax.set_xlabel("x [px]")
    ax.set_ylabel("y [px]")
    _corner(ax, s, f"{lview['inc']}/{lview['Ninc']}", 2)


# ------------------------------------------------------------------ panel 8
def _popup(s, tag):
    return s.popup_string(tag)


def _res_overlay_field(s, overlay, inc):
    """Overlay array B and colorbar title for one increment (1-based).

    Returns (B, cstr) or (None, "") if that increment is not plottable.
    Mask pixels are NaN. Units match plotres.m (displacements × pixelsize, …).
    """
    D = s.D
    cor, res = D.get("cor"), D.get("res")
    if not cor or not res or inc < 1 or inc > len(cor) or inc > len(res):
        return None, ""
    C, R = cor[inc - 1], res[inc - 1]
    if C.get("done") != 4 or not np.size(R.get("Exx", [])):
        return None, ""
    xroi = np.asarray(C["xroi"], float).ravel()
    yroi = np.asarray(C["yroi"], float).ravel()
    nroi, mroi = yroi.size, xroi.size
    pixelsize = float(s.get("respixelsize", "String"))
    unit = _popup(s, "resunit")
    dimensions = int(s.get("dicdimensions", "Value")) + 1

    def field(k):
        v = C.get(k)
        return np.asarray(v, float) if v is not None and np.size(v) else np.zeros((nroi, mroi))

    U1, U2 = pixelsize * field("U1"), pixelsize * field("U2")
    U3, U4, U5, U6 = field("U3"), field("U4"), field("U5"), field("U6")
    froi = np.asarray(C.get("froi", 0), float)
    rr = np.asarray(C.get("r", 0), float)
    cmap = {
        "U1 (x)": (U1, f"U1 [{unit}]"),
        "U2 (y)": (U2, f"U2 [{unit}]"),
        "U3 (z or Constant)": (U3, f"U3 [{unit}]") if dimensions == 3 else (U3 * 100, "U3 (constant relaxation) [%]"),
        "U4 (Linear)": (U4 * 100, "U4 (linear relaxation) [%]"),
        "U5 (Quadratic)": (U5 * 100, "U5 (quadratic relaxation) [%]"),
        "U6 (Cubic)": (U6 * 100, "U6 (cubic relaxation) [%]"),
        "strain xx": (R["Exx"], r"$\epsilon_{xx}$ [-]"),
        "strain yy": (R["Eyy"], r"$\epsilon_{yy}$ [-]"),
        "strain xy": (R["Exy"], r"$\epsilon_{xy}$ [-]"),
        "strain yx": (R["Eyx"], r"$\epsilon_{yx}$ [-]"),
        "strain maj": (R["Emaj"], r"$\epsilon_{maj.}$ [-]"),
        "strain min": (R["Emin"], r"$\epsilon_{min.}$ [-]"),
        "strain eq.": (R["Eeq"], r"$\epsilon_{eq.}$ [-]"),
        "r": (rr * 100, "r (residual) [%]"),
        "q": ((U3 + (froi - rr) * U4 + (froi - rr) ** 2 * U5 + (froi - rr) ** 3 * U6) * 100, "q (combined brightness correction) [%]"),
        "none": (np.full((nroi, mroi), np.nan), ""),
    }
    B, cstr = cmap.get(overlay, (np.full((nroi, mroi), np.nan), ""))
    if B is None or not np.size(B):
        B = np.full((nroi, mroi), np.nan)
    else:
        B = np.asarray(B, float).reshape(nroi, mroi)
    Bf = B.ravel(order="F")
    mask = np.asarray(C.get("Imask", []), int).ravel()
    if mask.size:
        Bf[mask - 1] = np.nan
    return Bf.reshape(nroi, mroi, order="F"), cstr


def res_overlay_clim(s, overlay=None):
    """Symmetric color limits from ±max(|B|) over all finished increments.

    Used when resclim1/resclim2 are both 0 (auto), and by the Autoscale button.
    """
    D = s.D
    if overlay is None:
        overlay = _popup(s, "resoverlay")
    mx = 0.0
    for i in range(1, len(D.get("cor") or []) + 1):
        B, _ = _res_overlay_field(s, overlay, i)
        if B is None:
            continue
        fin = np.abs(B[np.isfinite(B)])
        if fin.size:
            mx = max(mx, float(fin.max()))
    if mx == 0.0:
        mx = 1.0
    return [-mx, mx]


def plotres(s, axes):
    D = s.D
    ax = axes["axes8"]
    _clear(ax)
    if "files" not in D or not D.get("res") or "cor" not in D:
        return
    g = D["gui"]
    soften = float(s.get("ressofteningslider", "Value"))
    alpha = float(s.get("resalphaslider", "Value"))
    ascale = float(s.get("resarrowscaleslider", "Value"))
    underlay, overlay, arrows = _popup(s, "resunderlay"), _popup(s, "resoverlay"), _popup(s, "resarrows")
    pixelsize = float(s.get("respixelsize", "String"))
    unit = _popup(s, "resunit")
    n, m = [int(v) for v in D["files"][0]["size"][:2]]
    inc = _id(s, "resid")
    cor, res = D["cor"], D["res"]
    if inc < 1 or inc > len(cor) or not np.size(res[inc - 1].get("Exx", [])) or cor[inc - 1].get("done") != 4:
        ax.set_facecolor("none")
        return
    C, R = cor[inc - 1], res[inc - 1]
    xroi, yroi = np.asarray(C["xroi"], float).ravel(), np.asarray(C["yroi"], float).ravel()
    nroi, mroi = yroi.size, xroi.size

    def norm255(A):
        A = np.asarray(A, float)
        return 255 * (A - np.nanmin(A)) / (np.nanmax(A) - np.nanmin(A))

    if underlay == "f":
        A, x, y = norm255(D["files"][0]["image"]), np.arange(1, m + 1), np.arange(1, n + 1)
    elif underlay == "g":
        A, x, y = norm255(D["files"][inc]["image"]), np.arange(1, m + 1), np.arange(1, n + 1)
    elif underlay == "gtilde":
        A, x, y = norm255(np.asarray(C["froi"], float) - np.asarray(C["r"], float)), xroi, yroi
    elif underlay == "r":
        A, x, y = norm255(C["r"]), xroi, yroi
    else:
        A, x, y = None, np.arange(1, m + 1), np.arange(1, n + 1)
    x = x * pixelsize
    y = y * pixelsize
    ax.set_xlabel(f"x [{unit}]")
    ax.set_ylabel(f"y [{unit}]")
    if A is not None:
        G = np.clip(np.round(soften * A), 0, 255).astype(np.uint8)
        _image(ax, x, y, np.dstack([G, G, G]), None)
    Xr, Yr = np.meshgrid(xroi * pixelsize, yroi * pixelsize)

    def field(k):
        v = C.get(k)
        return np.asarray(v, float) if v is not None and np.size(v) else np.zeros((nroi, mroi))

    U1, U2 = pixelsize * field("U1"), pixelsize * field("U2")
    B, cstr = _res_overlay_field(s, overlay, inc)
    if B is None:
        ax.set_facecolor("none")
        return
    c1, c2 = float(s.get("resclim1", "String")), float(s.get("resclim2", "String"))
    if c1 == 0 and c2 == 0:
        # Auto: ±max over all finished frames (stable when scrubbing the slider).
        clim = res_overlay_clim(s, overlay)
    else:
        clim = sorted([c1, c2])
    if clim[0] == clim[1]:
        clim = [clim[0] - 0.1, clim[0] + 0.1]
    if underlay == "g":
        Xs, Ys = Xr + U1, Yr + U2
    else:
        Xs, Ys = Xr, Yr
    pm = ax.pcolormesh(Xs, Ys, B[:-1, :-1] if B.shape[0] > 1 and B.shape[1] > 1 else B, cmap=_cmap(s, "cmapoverlay"), alpha=alpha, shading="flat" if B.shape[0] > 1 and B.shape[1] > 1 else "nearest", vmin=clim[0], vmax=clim[1])
    _colorbar(ax, pm, g["fontsize"][2])
    ax.set_title(cstr, fontsize=g["fontsize"][3])
    _corner(ax, s, f"{inc}/{len(cor)}", 3)
    Nq = 15
    Iqn = mround(mlinspace(2, nroi - 1, Nq)).astype(int)
    Iqm = mround(mlinspace(2, mroi - 1, Nq)).astype(int)
    IQm, IQn = np.meshgrid(Iqm, Iqn)
    Iq = np.intersect1d((IQn.ravel(order="F") - 1) + nroi * (IQm.ravel(order="F") - 1), np.asarray(C["Iunmask"], int).ravel() - 1)
    F = lambda a: np.asarray(a, float).ravel(order="F")[Iq]  # noqa: E731
    Xq, Yq = F(Xr), F(Yr)
    U1q, U2q = F(U1), F(U2)
    if arrows != "none":
        if arrows == "U (x,y)":
            C11, C12, C21, C22 = ascale * U1q, ascale * U2q, None, None
        elif arrows == "strain (xx,yy)":
            C11, C12 = ascale * 100 * F(R["Exx"]), np.zeros(Iq.size)
            C21, C22 = np.zeros(Iq.size), ascale * 100 * F(R["Eyy"])
        else:
            C11 = ascale * 100 * F(R["Emin"]) * F(R["Q11"])
            C12 = ascale * 100 * F(R["Emin"]) * F(R["Q12"])
            C21 = ascale * 100 * F(R["Emaj"]) * F(R["Q21"])
            C22 = ascale * 100 * F(R["Emaj"]) * F(R["Q22"])
        if arrows != "U (x,y)" and underlay == "g":
            Xq, Yq = Xq + U1q, Yq + U2q
        ax.quiver(Xq, Yq, C11, C12, color=g["color"]["fg"], angles="xy", scale_units="xy", scale=1, width=0.002)
        if C21 is not None:
            ax.quiver(Xq, Yq, C21, C22, color=g["color"]["fg2"], angles="xy", scale_units="xy", scale=1, width=0.002)
    ax.set_xlim(pixelsize * 1, pixelsize * m)
    ax.set_ylim(pixelsize * n, pixelsize * 1)
    ax.set_aspect("equal")


def save_result_figure(s, path):
    """ressave: the result panel in a 'basic gdic figure' window, -r200 PNG."""
    from matplotlib.figure import Figure

    pos = s.D["gui"]["pos"]
    fig = Figure(figsize=(pos["w"] / 100, pos["h"] / 100), dpi=100)
    ax = fig.add_axes([0.07, 0.08, 0.84, 0.85])
    plotres(s, {"axes8": ax})
    fig.savefig(path, dpi=200)


PLOTTERS = {
    "files": plotimage,
    "pattern": plotpattern,
    "acf": plotacf,
    "roimask": plotroimask,
    "iguess": plotiguess,
    "basis": plotbasis,
    "cor": plotcor,
    "res": plotres,
}
