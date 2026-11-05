"""Initial guess transfer: pprev.m and piguess.m."""

from __future__ import annotations

import numpy as np

from .basis import phibuild
from .mlcompat import colvec, interp2_linear, matrank, mldivide


def _phi_on(phi_cols, cg, xq, yq, grid):
    n, m = cg["n"], cg["m"]
    out = []
    for i in range(phi_cols.shape[1]):
        P = phi_cols[:, i].reshape((n, m), order="F")
        if grid:
            XQ, YQ = np.meshgrid(xq, yq)
            V = interp2_linear(cg["x"], cg["y"], P, XQ, YQ, np.nan)
            out.append(colvec(V))
        else:
            out.append(interp2_linear(cg["x"], cg["y"], P, xq, yq, np.nan).ravel())
    if not out:
        npts = (len(xq) * len(yq)) if grid else len(xq)
        return np.zeros((npts, 0))
    return np.column_stack(out)


def _support(phi, Iunmask, cordofsupport):
    Ntot = np.sum(phi != 0, axis=0)
    Nsup = np.sum(phi[Iunmask, :] != 0, axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.nonzero(Nsup / Ntot > cordofsupport)[0]


def pprev(cor, cg, phi12, phi34, cordofsupport):
    """Fit the current basis on the displacement fields of ``cor``."""
    xroi = np.asarray(cor["xroi"], float).ravel()
    yroi = np.asarray(cor["yroi"], float).ravel()
    Iunmask = np.asarray(cor["Iunmask"], dtype=np.int64).ravel() - 1
    Nphi = [int(v) for v in cg["Nphi"]]
    phi = _phi_on(phi12, cg, xroi, yroi, grid=True)
    Isup = _support(phi, Iunmask, cordofsupport)
    p1 = np.zeros(Nphi[0])
    p2 = np.zeros(Nphi[0])
    A = phi[np.ix_(Iunmask, Isup)]
    p1[Isup] = mldivide(A, colvec(cor["U1"])[Iunmask])
    p2[Isup] = mldivide(A, colvec(cor["U2"])[Iunmask])
    parts = [p1, p2]
    Ndims = int(cg["Ndims"])
    if Ndims >= 3:
        phi = _phi_on(phi34, cg, xroi, yroi, grid=True)
        Isup = _support(phi, Iunmask, cordofsupport)
        A = phi[np.ix_(Iunmask, Isup)]
        for k in range(3, Ndims + 1):
            key = f"U{k}"
            pk = np.zeros(Nphi[k - 1])
            if cor.get(key) is not None and np.size(cor[key]) > 0:
                U = np.asarray(cor[key], float)
                if k == 3 and cg["dimensions"] == 3:
                    U = -U
                pk[Isup] = mldivide(A, colvec(U)[Iunmask])
            parts.append(pk)
    return np.concatenate(parts)


def _polybasis(Nu):
    if Nu <= 3:
        return 0, "0"
    if Nu <= 6:
        return 1, "1st"
    if Nu <= 10:
        return 2, "2nd"
    if Nu <= 15:
        return 3, "3rd"
    return 4, "4th"


def piguess(D, cg, phi12, phi34):
    """Dof from the initial-guess points. Returns (p, polystr)."""
    polystr = ["", ""]
    Nphi = [int(v) for v in cg["Nphi"]]
    ig = D.get("iguess")
    if ig is None or np.size(ig.get("x", [])) == 0:
        return np.zeros(sum(Nphi)), polystr
    inc = cg["inc"]
    x = np.asarray(ig["x"], float).ravel()
    y = np.asarray(ig["y"], float).ravel()
    ux = np.asarray(ig["ux"], float).reshape(x.size, -1, order="F")[:, inc]
    uy = np.asarray(ig["uy"], float).reshape(x.size, -1, order="F")[:, inc]
    Nu = x.size

    phi = _phi_on(phi12, cg, x, y, grid=False)
    if matrank(phi) == Nphi[0]:
        p1 = mldivide(phi, ux)
        p2 = mldivide(phi, uy)
    else:
        order, polystr[0] = _polybasis(Nu)
        phitmp = phibuild(cg["x"], cg["y"], D["roi"], {"type": "polynomial", "order": order})
        phi = _phi_on(phitmp, cg, x, y, grid=False)
        Ux = phitmp @ mldivide(phi, ux)
        Uy = phitmp @ mldivide(phi, uy)
        p1 = mldivide(np.asarray(phi12, float), Ux)
        p2 = mldivide(np.asarray(phi12, float), Uy)
    parts = [p1, p2]
    Ndims = int(cg["Ndims"])
    if Ndims >= 3:
        f = interp2_linear(cg["x"], cg["y"], cg["f"], x, y, np.nan).ravel()
        g = interp2_linear(cg["x"], cg["y"], cg["g"], x + ux, y + uy, np.nan).ravel()
        uz = g - f
        phi = _phi_on(phi34, cg, x, y, grid=False)
        if matrank(phi) == Nphi[2]:
            p3 = mldivide(phi, uz)
        else:
            order, polystr[1] = _polybasis(Nu)
            phitmp = phibuild(cg["x"], cg["y"], D["roi"], {"type": "polynomial", "order": order})
            phi = _phi_on(phitmp, cg, x, y, grid=False)
            Uz = phitmp @ mldivide(phi, uz)
            p3 = mldivide(np.asarray(phi34, float), Uz)
        parts.append(p3)
    for k in range(4, Ndims + 1):
        parts.append(np.zeros(Nphi[k - 1]))
    return np.concatenate(parts), polystr
