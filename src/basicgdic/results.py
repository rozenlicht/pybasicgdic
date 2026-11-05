"""Post processing: rescompute.m and eig2d.m."""

from __future__ import annotations

import numpy as np

from .mlcompat import EPS, colvec, gradient

STRAINDEFS = [
    "small strain",
    "logarithmic strain",
    "Green-Lagrange strain",
    "Euler-Almansi strain",
    "membrane strain",
    "none",
]


def eig2d(A11, A12, A21, A22):
    """Returns ((V11, V12, V21, V22), (D1, D2)) like eig2d.m."""
    shape = A11.shape
    V11 = np.zeros(shape)
    V12 = np.zeros(shape)
    V21 = np.zeros(shape)
    V22 = np.zeros(shape)
    b = -A11 - A22
    c = A11 * A22 - A12 * A21
    d = b ** 2 - 4 * c
    d = np.where((d < 0) & (d > -EPS), 0.0, d)
    with np.errstate(invalid="ignore"):
        d = np.sqrt(d)
    D1 = (-b + d) / 2
    D2 = (-b - d) / 2
    I1 = (A12 == 0) & (A21 == 0)
    V11[I1] = 1
    V12[I1] = 0
    V21[I1] = 0
    V22[I1] = 1
    I2 = (A12 != 0) & ~I1
    V11[I2] = A12[I2]
    V12[I2] = D1[I2] - A11[I2]
    V21[I2] = A12[I2]
    V22[I2] = D2[I2] - A11[I2]
    I3 = (A21 != 0) & ~I2 & ~I1
    V11[I3] = D1[I3] - A22[I3]
    V12[I3] = A21[I3]
    V21[I3] = D2[I3] - A22[I3]
    V22[I3] = A21[I3]
    with np.errstate(invalid="ignore", divide="ignore"):
        N1 = np.sqrt(V11 ** 2 + V12 ** 2)
        N2 = np.sqrt(V21 ** 2 + V22 ** 2)
        V11 = V11 / N1
        V12 = V12 / N1
        V21 = V21 / N2
        V22 = V22 / N2
    I = D1 > D2
    D1[I], D2[I] = D2[I].copy(), D1[I].copy()
    V11[I], V21[I] = V21[I].copy(), V11[I].copy()
    V12[I], V22[I] = V22[I].copy(), V12[I].copy()
    return (V11, V12, V21, V22), (D1, D2)


def _setmask(A, Imask):
    A = np.array(A, dtype=float)
    c = colvec(A).copy()
    c[Imask] = np.nan
    return c.reshape(A.shape, order="F")


def rescompute_inc(C, straindef):
    dx = np.mean(np.diff(np.asarray(C["xroi"], float).ravel()))
    dy = np.mean(np.diff(np.asarray(C["yroi"], float).ravel()))
    Imask = np.asarray(C["Imask"], dtype=np.int64).ravel() - 1
    U1 = _setmask(C["U1"], Imask)
    U2 = _setmask(C["U2"], Imask)
    with np.errstate(invalid="ignore"):
        Fxx, Fxy = gradient(U1, dx, dy)
        Fyx, Fyy = gradient(U2, dx, dy)
    Fxx = Fxx + 1
    Fyy = Fyy + 1
    n, m = Fxx.shape
    ZERO = np.zeros((n, m), dtype=np.int8)
    Cxx = Fxx * Fxx + Fyx * Fyx
    Cxy = Fxx * Fxy + Fyx * Fyy
    Cyx = Fyy * Fyx + Fxy * Fxx
    Cyy = Fyy * Fyy + Fxy * Fxy
    Bxx = Fxx * Fxx + Fxy * Fxy
    Bxy = Fxx * Fyx + Fxy * Fyy
    Byx = Fyx * Fxx + Fyy * Fxy
    Byy = Fyx * Fyx + Fyy * Fyy
    with np.errstate(invalid="ignore", divide="ignore"):
        if straindef == "none":
            Exx = Eyy = Exy = Eyx = ZERO
        elif straindef == "membrane strain":
            X, Y = np.meshgrid(np.asarray(C["xroi"], float).ravel(), np.asarray(C["yroi"], float).ravel())
            Z = np.zeros(X.shape)
            U3 = Z if C.get("U3") is None or np.size(C.get("U3")) == 0 else np.asarray(C["U3"], float)
            U3 = _setmask(U3, Imask)
            dXx, dXy = gradient(X + U1, dx, dy)
            dYx, dYy = gradient(Y + U2, dx, dy)
            dZx, dZy = gradient(Z + U3, dx, dy)
            Exx = np.hypot(dXx, dZx) - 1
            Eyy = np.hypot(dYy, dZy) - 1
            Exy = np.hypot(dXy, dZx)
            Eyx = np.hypot(dYx, dZy)
        elif straindef == "small strain":
            Exx = Fxx - 1
            Eyy = Fyy - 1
            Exy = 0.5 * (Fxy + Fyx)
            Eyx = 0.5 * (Fxy + Fyx)
        elif straindef == "logarithmic strain":
            (v11, v12, v21, v22), (d1, d2) = eig2d(Cxx, Cxy, Cyx, Cyy)
            l1 = np.log(np.sqrt(d1))
            l2 = np.log(np.sqrt(d2))
            Exx = l1 * v11 * v11 + l2 * v21 * v21
            Exy = l1 * v11 * v12 + l2 * v21 * v22
            Eyx = l1 * v12 * v11 + l2 * v22 * v21
            Eyy = l1 * v12 * v12 + l2 * v22 * v22
        elif straindef == "Green-Lagrange strain":
            Exx = 0.5 * (Cxx - 1)
            Exy = 0.5 * Cxy
            Eyx = 0.5 * Cyx
            Eyy = 0.5 * (Cyy - 1)
        elif straindef == "Euler-Almansi strain":
            (v11, v12, v21, v22), (d1, d2) = eig2d(Bxx, Bxy, Byx, Byy)
            Exx = (1 / d1) * v11 * v11 + (1 / d2) * v21 * v21
            Exy = (1 / d1) * v11 * v12 + (1 / d2) * v21 * v22
            Eyx = (1 / d1) * v12 * v11 + (1 / d2) * v22 * v21
            Eyy = (1 / d1) * v12 * v12 + (1 / d2) * v22 * v22
            Exx = 0.5 * (1 - Exx)
            Exy = 0.5 * (0 - Exy)
            Eyx = 0.5 * (0 - Eyx)
            Eyy = 0.5 * (1 - Eyy)
        else:
            raise ValueError(straindef)
        if straindef != "none":
            (Q11, Q12, Q21, Q22), (Emin, Emaj) = eig2d(
                np.asarray(Exx, float), np.asarray(Exy, float), np.asarray(Eyx, float), np.asarray(Eyy, float)
            )
            Eeq = np.sqrt(Emin ** 2 + Emaj ** 2)
        else:
            Emaj = Emin = Eeq = Q11 = Q12 = Q21 = Q22 = ZERO
    res = {}
    for name, A in (("Exx", Exx), ("Eyy", Eyy), ("Exy", Exy), ("Eyx", Eyx), ("Emaj", Emaj), ("Emin", Emin), ("Eeq", Eeq)):
        if A is ZERO or (isinstance(A, np.ndarray) and A.dtype == np.int8):
            # NaN assigned into int8 becomes 0 in MATLAB
            res[name] = np.zeros((n, m), dtype=np.int8)
        else:
            res[name] = _setmask(A, Imask)
    res.update(Q11=Q11, Q12=Q12, Q21=Q21, Q22=Q22)
    return res
