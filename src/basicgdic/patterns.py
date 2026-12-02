"""Pattern evaluation: ports of lib_bgdic/correlationlength2d.m and fourier.m."""

from __future__ import annotations

import numpy as np
from scipy import ndimage
from scipy.interpolate import CubicSpline

from .fdlibm import cos as mlcos, sin as mlsin
from .mlcompat import SplineInterp2, mlinspace


def mlspline_extrap(x, y, xi):
    """interp1(x, y, xi, 'spline', 'extrap') (not-a-knot, as MATLAB's spline)."""
    x = np.asarray(x, dtype=float).ravel()
    y = np.asarray(y, dtype=float).ravel()
    xi = np.asarray(xi, dtype=float)
    if x.size >= 2 and x[0] > x[-1]:
        x = x[::-1]
        y = y[::-1]
    if np.any(np.diff(x) <= 0):
        raise ValueError("The sample points must be finite and distinct.")
    if x.size < 2:
        raise ValueError("The grid vectors must contain at least 2 points.")
    if x.size == 2:
        return y[0] + (xi - x[0]) * (y[1] - y[0]) / (x[1] - x[0])
    if x.size == 3:
        c = np.polyfit(x, y, 2)
        return np.polyval(c, xi)
    return CubicSpline(x, y, bc_type="not-a-knot", extrapolate=True)(xi)


def correlationlength2d(f, th=1 / np.exp(1)):
    """[zeta, theta, A] = correlationlength2d(f, th)."""
    f = np.asarray(f)
    if f.ndim == 3:
        f = 0.2989 * f[:, :, 0].astype(float) + 0.5870 * f[:, :, 1].astype(float) + 0.1140 * f[:, :, 2].astype(float)
    else:
        f = f.astype(float)
    f = np.block([[f, np.fliplr(f)], [np.flipud(f), np.rot90(f, 2)]])
    n, m = f.shape
    f = f - f.mean()
    sigma = f.std(ddof=1)
    F = np.fft.fft2(f)
    acf = np.real(np.fft.ifft2(np.conj(F) * F)) / (n * m * sigma**2)
    acfs = np.fft.fftshift(acf)
    ax = np.arange(1, m + 1, dtype=float)
    ay = np.arange(1, n + 1, dtype=float)
    ax = ax - ax[m // 2]
    ay = ay - ay[n // 2]
    Ax, Ay = np.meshgrid(ax, ay)

    cutoff = 0.9 * th
    B, _ = ndimage.label(acfs >= cutoff, structure=np.ones((3, 3)))
    mnx = int(np.floor(m / 2 + 0.5))
    mny = int(np.floor(n / 2 + 0.5))
    B = B == B[mny - 1, mnx - 1]
    I = np.nonzero(B.ravel(order="F"))[0]
    x = Ax.ravel(order="F")[I]
    y = Ay.ravel(order="F")[I]
    rmax = np.max(np.sqrt(x**2 + y**2))

    Ntheta = 60
    Nr = int(min(10, 3 * np.ceil(rmax)))
    r = mlinspace(0, rmax, Nr)
    theta = mlinspace(0, 2 * np.pi, 2 * Ntheta)
    T, R = np.meshgrid(theta, r)
    X = R * mlcos(T)
    Y = R * mlsin(T)
    # interp2(..., 'spline') with no extrapval extrapolates. NaN off the
    # grid makes the radial sample points non-finite and aborts evaluation.
    Z = SplineInterp2(ax, ay, acfs)(X, Y, None)
    Z = 0.5 * (Z[:, :Ntheta] + Z[:, Ntheta : 2 * Ntheta])
    R = R[:, :Ntheta]
    theta = theta[:Ntheta]

    zeta = np.zeros(Ntheta)
    for k in range(Ntheta):
        d = np.nonzero(np.diff(Z[:, k]) > 0)[0]
        Ik = d[0] + 1 if d.size else Nr
        zeta[k] = mlspline_extrap(Z[:Ik, k], R[:Ik, k], th)
    return zeta, theta, {"A": acfs, "x": ax, "y": ay}


def fourier(x, y, n):
    """[f, yfit] = fourier(x, y, n)."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    y0 = y[0]
    y = y - y0
    dx = np.mean(np.diff(x))
    a0 = (1 / np.pi) * np.sum(y) * dx
    a = np.zeros(n)
    b = np.zeros(n)
    for k in range(1, n + 1):
        a[k - 1] = (1 / np.pi) * np.sum(y * mlcos(k * x)) * dx
        b[k - 1] = (1 / np.pi) * np.sum(y * mlsin(k * x)) * dx
    yfit = (a0 / 2) + y0
    for k in range(1, n + 1):
        yfit = yfit + a[k - 1] * mlcos(k * x) + b[k - 1] * mlsin(k * x)
    return {"y0": y0, "a0": a0, "a": a, "b": b}, yfit
