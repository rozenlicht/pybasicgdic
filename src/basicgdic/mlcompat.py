"""MATLAB semantics needed for a faithful port.

Conventions used throughout the package:
* images are numpy arrays of shape (n, m) (rows = y, columns = x);
* "A(:)" corresponds to ``A.ravel(order="F")`` (column-major), so basis
  matrices have one row per pixel in column-major pixel order;
* index vectors are 0-based in Python and converted to 1-based only for
  storage/comparison with MATLAB data.
"""

from __future__ import annotations

import numpy as np
import scipy.linalg as sla
from scipy.interpolate import RectBivariateSpline, RegularGridInterpolator

EPS = np.finfo(float).eps


def colvec(A):
    return np.asarray(A).ravel(order="F")


def fmat(v, n, m):
    return np.asarray(v).reshape((n, m), order="F")


def mround(x):
    """MATLAB round: half away from zero."""
    x = np.asarray(x, dtype=float)
    return np.sign(x) * np.floor(np.abs(x) + 0.5)


def mlinspace(d1, d2, n):
    """MATLAB linspace (port of R2025b elmat/linspace.m)."""
    n = int(np.floor(n))
    d1 = float(d1)
    d2 = float(d2)
    n1 = n - 1
    if n < 1:
        return np.zeros(0)
    if d1 == -d2 and n > 2:
        y = np.arange(-n1, n1 + 1, 2, dtype=float) * (d2 / n1)
        y[0] = d1
        y[-1] = d2
        if n1 % 2 == 0:
            y[n1 // 2] = 0.0
        return y
    if n == 1:
        return np.array([d2])
    y = d1 + (np.arange(n1 + 1, dtype=float) * (d2 - d1)) / n1
    if d1 == d2:
        y[:] = d1
    else:
        y[0] = d1
        y[-1] = d2
    return y


def mlogspace(a, b, n):
    n = int(n)
    return 10.0 ** mlinspace(a, b, n)


def gradient(F, dx=1.0, dy=1.0):
    """MATLAB [FX, FY] = gradient(F, dx, dy) for a 2D array.

    For single input the (double) spacing differences are converted to
    single before the division, as in MATLAB mixed arithmetic.
    """
    F = np.asarray(F)
    n, m = F.shape
    fx = np.zeros_like(F)
    fy = np.zeros_like(F)
    hx = dx * np.arange(1, m + 1, dtype=float)
    hy = dy * np.arange(1, n + 1, dtype=float)
    dt = F.dtype if F.dtype == np.float32 else np.float64

    def h(v):
        return np.asarray(v, dtype=float).astype(dt)

    if m > 1:
        fx[:, 0] = (F[:, 1] - F[:, 0]) / h(hx[1] - hx[0])
        fx[:, -1] = (F[:, -1] - F[:, -2]) / h(hx[-1] - hx[-2])
    if m > 2:
        fx[:, 1:-1] = (F[:, 2:] - F[:, :-2]) / h(hx[2:] - hx[:-2])
    if n > 1:
        fy[0, :] = (F[1, :] - F[0, :]) / h(hy[1] - hy[0])
        fy[-1, :] = (F[-1, :] - F[-2, :]) / h(hy[-1] - hy[-2])
    if n > 2:
        fy[1:-1, :] = (F[2:, :] - F[:-2, :]) / h(hy[2:, None] - hy[:-2, None])
    return fx, fy


class SplineInterp2:
    """interp2(x, y, V, XI, YI, 'spline', extrapval) with a reusable fit.

    Pass extrapval=None to keep values outside the grid (MATLAB omits
    extrapval for the spline method, and then extrapolates).

    MATLAB's 'spline' is a tensor product not-a-knot cubic spline; the
    FITPACK interpolating spline (s=0) has knots at the interior data
    points except the second and penultimate, i.e. the same not-a-knot
    interpolant.
    """

    def __init__(self, x, y, V):
        self.x = np.asarray(x, dtype=float).ravel()
        self.y = np.asarray(y, dtype=float).ravel()
        V = np.asarray(V)
        self.dtype = np.float32 if V.dtype == np.float32 else np.float64
        self.spl = RectBivariateSpline(self.y, self.x, V.astype(float), kx=3, ky=3, s=0)

    def __call__(self, XI, YI, extrapval=0.0):
        XI = np.asarray(XI, dtype=float)
        YI = np.asarray(YI, dtype=float)
        out = self.spl.ev(YI.ravel(), XI.ravel()).reshape(XI.shape)
        # None keeps the spline extrapolation. MATLAB's interp2 'spline'
        # does that when extrapval is omitted; any other value is written
        # onto queries outside the grid (and onto non-finite queries).
        if extrapval is None:
            return out.astype(self.dtype, copy=False)
        bad = ~((XI >= self.x[0]) & (XI <= self.x[-1]) & (YI >= self.y[0]) & (YI <= self.y[-1]))
        bad |= np.isnan(XI) | np.isnan(YI)
        if bad.any():
            out[bad] = extrapval
        return out.astype(self.dtype, copy=False)


def interp2_spline(x, y, V, XI, YI, extrapval=0.0):
    return SplineInterp2(x, y, V)(XI, YI, extrapval)


def interp2_linear(x, y, V, XI, YI, extrapval=np.nan):
    """interp2(x, y, V, XI, YI, 'linear', extrapval) on a monotonic grid."""
    x = np.asarray(x, dtype=float).ravel()
    y = np.asarray(y, dtype=float).ravel()
    V = np.asarray(V, dtype=float)
    XI = np.asarray(XI, dtype=float)
    YI = np.asarray(YI, dtype=float)
    shape = np.broadcast(XI, YI).shape
    XI = np.broadcast_to(XI, shape).ravel()
    YI = np.broadcast_to(YI, shape).ravel()
    out = np.full(XI.shape, float(extrapval))
    ok = (XI >= x[0]) & (XI <= x[-1]) & (YI >= y[0]) & (YI <= y[-1])
    if ok.any():
        xi = XI[ok]
        yi = YI[ok]
        ix = np.clip(np.searchsorted(x, xi, side="right") - 1, 0, max(len(x) - 2, 0))
        iy = np.clip(np.searchsorted(y, yi, side="right") - 1, 0, max(len(y) - 2, 0))
        if len(x) == 1:
            tx = np.zeros_like(xi)
            ix1 = ix
        else:
            tx = (xi - x[ix]) / (x[ix + 1] - x[ix])
            ix1 = ix + 1
        if len(y) == 1:
            ty = np.zeros_like(yi)
            iy1 = iy
        else:
            ty = (yi - y[iy]) / (y[iy + 1] - y[iy])
            iy1 = iy + 1
        v00 = V[iy, ix]
        v01 = V[iy, ix1]
        v10 = V[iy1, ix]
        v11 = V[iy1, ix1]
        a = v00 + tx * (v01 - v00)
        b = v10 + tx * (v11 - v10)
        res = a + ty * (b - a)
        # exact node hits keep node values (avoids 0*Inf/NaN neighbours)
        res = np.where(tx == 0, np.where(ty == 0, v00, v00 + ty * (v10 - v00)), res)
        out[ok] = res
    return out.reshape(shape)


def interp1_linear_extrap(x, v, xi):
    """interp1(x, v, xi, 'linear', 'extrap') for columns of v."""
    x = np.asarray(x, dtype=float).ravel()
    v = np.asarray(v, dtype=float)
    xi = np.asarray(xi, dtype=float).ravel()
    one_d = v.ndim == 1
    if one_d:
        v = v[:, None]
    if len(x) == 1:
        out = np.repeat(v[0:1, :], len(xi), axis=0)
    else:
        idx = np.clip(np.searchsorted(x, xi, side="right") - 1, 0, len(x) - 2)
        t = (xi - x[idx]) / (x[idx + 1] - x[idx])
        out = v[idx, :] + t[:, None] * (v[idx + 1, :] - v[idx, :])
    return out[:, 0] if one_d else out


def matrank(A):
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    if not np.all(np.isfinite(A)):
        raise ValueError("rank: input must not contain NaN or Inf")
    s = np.linalg.svd(A, compute_uv=False)
    if s.size == 0:
        return 0
    tol = max(A.shape) * np.spacing(np.max(s))
    return int(np.sum(s > tol))


class SingularWarning(UserWarning):
    pass


def mldivide(A, b):
    """MATLAB A\\b for dense real A (square or rectangular).

    Single if either operand is single (MATLAB class rules).
    """
    A = np.asarray(A)
    b = np.asarray(b)
    dt = np.float32 if (A.dtype == np.float32 or b.dtype == np.float32) else np.float64
    A = A.astype(dt, copy=False)
    b = b.astype(dt, copy=False)
    vec = b.ndim == 1
    B = b[:, None] if vec else b
    n, m = A.shape
    if n == 0 or m == 0:
        out = np.zeros((m, B.shape[1]), dtype=dt)
        return out[:, 0] if vec else out
    if n == m:
        out = _square_solve(A, B)
    else:
        out = _qr_solve(A, B)
    return out[:, 0] if vec else out


def _square_solve(A, B):
    if np.array_equal(A, np.triu(A)):
        return sla.solve_triangular(A, B, lower=False, check_finite=False)
    if np.array_equal(A, np.tril(A)):
        return sla.solve_triangular(A, B, lower=True, check_finite=False)
    if np.array_equal(A, A.T) and np.all(np.diag(A) > 0):
        try:
            c = sla.cho_factor(A, lower=False, check_finite=False)
            return sla.cho_solve(c, B, check_finite=False)
        except np.linalg.LinAlgError:
            pass
        try:
            lu, d, perm = sla.ldl(A, lower=True, check_finite=False)
            return sla.solve(A, B, assume_a="sym", check_finite=False)
        except Exception:
            pass
    lu, piv = sla.lu_factor(A, check_finite=False)
    return sla.lu_solve((lu, piv), B, check_finite=False)


def _qr_solve(A, B):
    n, m = A.shape
    Q, R, P = sla.qr(A, mode="economic", pivoting=True, check_finite=False)
    if R.size == 0:
        return np.zeros((m, B.shape[1]))
    tol = max(n, m) * np.spacing(abs(R[0, 0]))
    r = int(np.sum(np.abs(np.diag(R)) > tol))
    out = np.zeros((m, B.shape[1]))
    if r == 0:
        return out
    QtB = Q[:, :r].T @ B
    z = sla.solve_triangular(R[:r, :r], QtB, lower=False, check_finite=False)
    out[P[:r], :] = z
    return out


def maxeig(M):
    M = np.asarray(M)
    if M.dtype != np.float32:
        M = M.astype(float)
    if M.size == 0:
        return np.nan
    if np.array_equal(M, M.T):
        return np.max(np.linalg.eigvalsh(M))
    ev = np.linalg.eigvals(M)
    # MATLAB max on complex compares magnitude then angle
    if np.iscomplexobj(ev) and np.any(ev.imag != 0):
        return ev[np.argmax(np.abs(ev))]
    return float(np.max(ev.real))


def num2str(v):
    """MATLAB num2str for a real scalar (R2025b strfun/num2str.m)."""
    v = float(v) + 0.0
    if np.isnan(v):
        return "NaN"
    if np.isinf(v):
        return "Inf" if v > 0 else "-Inf"
    xmax = abs(v)
    if v == np.fix(v) and np.spacing(xmax) <= 1:
        return str(int(mround(v)))
    d = min(12, max(1, int(np.floor(np.log10(xmax))) + 1)) + 4
    return _cfmt(v, d)


def _cfmt(v, d):
    s = f"{v:.{d}g}"
    # C printf prints exponents with at least two digits, as Python does
    return s.strip()


def inpolygon(xq, yq, xv, yv):
    """MATLAB [in, on] = inpolygon(xq, yq, xv, yv) for a simple (NaN-free) loop.

    Port of the quadrant-change algorithm in R2025b inpolygon.m, including
    its scaled-eps boundary tolerance.
    """
    xq = np.asarray(xq, dtype=float)
    yq = np.asarray(yq, dtype=float)
    shape = xq.shape
    xq = xq.ravel(order="F")
    yq = yq.ravel(order="F")
    xv = np.asarray(xv, dtype=float).ravel()
    yv = np.asarray(yv, dtype=float).ravel()
    inside = np.zeros(xq.shape, dtype=bool)
    on = np.zeros(xq.shape, dtype=bool)
    if xv.size == 0:
        return inside.reshape(shape, order="F"), on.reshape(shape, order="F")
    mask = (xq >= xv.min()) & (xq <= xv.max()) & (yq >= yv.min()) & (yq <= yv.max())
    if not mask.any():
        return inside.reshape(shape, order="F"), on.reshape(shape, order="F")
    if xv.size == 1:
        xv = np.r_[xv, xv]
        yv = np.r_[yv, yv]
    if xv[0] != xv[-1] or yv[0] != yv[-1]:
        xv = np.r_[xv, xv[0]]
        yv = np.r_[yv, yv[0]]
    idx = np.nonzero(mask)[0]
    avx = np.abs(0.5 * (xv[:-1] + xv[1:]))
    avy = np.abs(0.5 * (yv[:-1] + yv[1:]))
    scale = np.maximum(np.maximum(avx, avy), avx * avy)
    scaled_eps = scale * EPS * 3
    block = max(1, int(np.ceil(1e6 / xv.size)))
    for s in range(0, idx.size, block):
        ii = idx[s : s + block]
        X = xv[:, None] - xq[ii][None, :]
        Y = yv[:, None] - yq[ii][None, :]
        posX = X > 0
        posY = Y > 0
        negX = ~posX
        negY = ~posY
        quad = (negX & posY) * 1 + 2 * (negX & negY) + 3 * (posX & negY)
        cross = X[:-1] * Y[1:] - X[1:] * Y[:-1]
        sgn = np.sign(cross)
        sgn[np.abs(cross) < scaled_eps[:, None]] = 0
        dot = X[:-1] * X[1:] + Y[:-1] * Y[1:]
        dq = np.diff(quad, axis=0).astype(float)
        a3 = np.abs(dq) == 3
        dq[a3] = -dq[a3] / 3
        a2 = np.abs(dq) == 2
        dq[a2] = 2 * sgn[a2]
        inn = dq.sum(axis=0) != 0
        onn = np.any((sgn == 0) & (dot <= 0), axis=0)
        inside[ii] = inn | onn
        on[ii] = onn
    return inside.reshape(shape, order="F"), on.reshape(shape, order="F")


def griddata_cubic(x, y, values, xq, yq):
    """MATLAB griddata(x, y, v, xq, yq, 'cubic') for each array in ``values``.

    Port of R2025b polyfun::cubic: CGAL Delaunay triangulation, vertex
    gradients from area-weighted triangle normals (getNormal), and per
    triangle the 9-dof Hermite cubic plus rational edge terms that make the
    normal derivative at each edge midpoint the mean of the two vertex
    gradients (getNormalDerivative/interpolate). Points outside the convex
    hull give NaN. Like mergepoints2D (mergesimpts on [y x v]), the data
    points are sorted by y then x before triangulation; near-duplicate
    merging is not reproduced.
    """
    from .basis import delaunay

    x = np.asarray(x, dtype=float).ravel(order="F")
    y = np.asarray(y, dtype=float).ravel(order="F")
    srt = np.lexsort((x, y))
    x = x[srt]
    y = y[srt]
    xq = np.asarray(xq, dtype=float).ravel(order="F")
    yq = np.asarray(yq, dtype=float).ravel(order="F")
    tri = delaunay(x, y) - 1
    t = point_location(x, y, tri, xq, yq)
    inside = t >= 0
    tq = tri[t[inside]]
    qx = xq[inside]
    qy = yq[inside]

    X = x[tri]
    Y = y[tri]
    area = 0.5 * ((X[:, 1] - X[:, 0]) * (Y[:, 2] - Y[:, 0]) - (Y[:, 1] - Y[:, 0]) * (X[:, 2] - X[:, 0]))
    elen = [np.hypot(X[:, 2] - X[:, 1], Y[:, 2] - Y[:, 1]), np.hypot(X[:, 2] - X[:, 0], Y[:, 2] - Y[:, 0]), np.hypot(X[:, 0] - X[:, 1], Y[:, 0] - Y[:, 1])]
    sgn = np.where(area >= 0, 0.5, -0.5)

    out = []
    for v in values:
        v = np.asarray(v, dtype=float).ravel(order="F")[srt]
        Z = v[tri]
        nx = sgn * ((Y[:, 1] - Y[:, 0]) * (Z[:, 2] - Z[:, 0]) - (Z[:, 1] - Z[:, 0]) * (Y[:, 2] - Y[:, 0]))
        ny = sgn * ((Z[:, 1] - Z[:, 0]) * (X[:, 2] - X[:, 0]) - (X[:, 1] - X[:, 0]) * (Z[:, 2] - Z[:, 0]))
        acc = np.zeros((3, x.size))
        flat = tri.ravel()
        np.add.at(acc[0], flat, np.repeat(nx, 3))
        np.add.at(acc[1], flat, np.repeat(ny, 3))
        np.add.at(acc[2], flat, np.repeat(np.abs(area), 3))
        den = -(acc[2] - (acc[2] == 0))
        gx = acc[0] / den
        gy = acc[1] / den

        # target minus Hermite normal derivative at each edge midpoint
        F = []
        for k, (j, l) in enumerate(((1, 2), (2, 0), (0, 1))):
            ex = X[:, l] - X[:, j]
            ey = Y[:, l] - Y[:, j]
            L = elen[k]
            nrx = -ey / L
            nry = ex / L
            mx = (X[:, j] + X[:, l]) / 2
            my = (Y[:, j] + Y[:, l]) / 2
            tgt = nrx * (gx[tri[:, j]] + gx[tri[:, l]]) / 2 + nry * (gy[tri[:, j]] + gy[tri[:, l]]) / 2
            hs = 1e-30
            db = _hermite9(X, Y, Z, gx[tri], gy[tri], area, mx + 1j * hs * nrx, my + 1j * hs * nry).imag / hs
            F.append(tgt - db)
        F = np.array(F)

        vq = np.full(xq.size, np.nan)
        ti = t[inside]
        vb, (a, b, c) = _hermite9(X[ti], Y[ti], Z[ti], gx[tq], gy[tq], area[ti], qx, qy, weights=True)
        A8 = area[ti] * 8
        w = (a, b, c)
        for k in range(3):
            wi, wj, wk = w[k], w[(k + 1) % 3], w[(k + 2) % 3]
            sj = (wi + wj) + (wi == -wj)
            sk = (wi + wk) + (wi == -wk)
            vb = vb + A8 * wi * wj * wj * wk * wk / (elen[k][ti] * sj * sk) * F[k, ti]
        vq[inside] = vb
        out.append(vq)
    return out


def _hermite9(X, Y, Z, GX, GY, area, xq, yq, weights=False):
    d16 = X[:, 0] - xq
    d7 = Y[:, 0] - yq
    d20 = X[:, 1] - xq
    d18 = Y[:, 1] - yq
    d23 = X[:, 2] - xq
    d28 = Y[:, 2] - yq
    a = (d20 * d28 - d18 * d23) * 0.5 / area
    b = (d7 * d23 - d16 * d28) * 0.5 / area
    c = (d16 * d18 - d7 * d20) * 0.5 / area
    h = c * (b * (a * 0.5))
    N1 = a * (c * (a - c) + (b * (a - b) + 1))
    N2 = b * (a * (b - a) + (c * (b - c) + 1))
    N3 = c * (b * (c - b) + (a * (c - a) + 1))
    u1, u2 = b * (a * a) + h, c * (a * a) + h
    v1, v2 = c * (b * b) + h, a * (b * b) + h
    s1, s2 = a * (c * c) + h, b * (c * c) + h
    val = (
        Z[:, 0] * N1 + GX[:, 0] * ((d20 - d16) * u1 + (d23 - d16) * u2) + GY[:, 0] * ((d18 - d7) * u1 + (d28 - d7) * u2)
        + Z[:, 1] * N2 + GX[:, 1] * ((d23 - d20) * v1 + (d16 - d20) * v2) + GY[:, 1] * ((d28 - d18) * v1 + (d7 - d18) * v2)
        + Z[:, 2] * N3 + GX[:, 2] * ((d16 - d23) * s1 + (d20 - d23) * s2) + GY[:, 2] * ((d7 - d28) * s1 + (d18 - d28) * s2)
    )
    if weights:
        return val, (a, b, c)
    return val


def point_location(x, y, tri, xq, yq):
    """Index of a triangle (0-based rows of ``tri``) containing each query, -1 outside.

    Grid-bucketed barycentric search; among candidate triangles the one with
    the largest minimum barycentric coordinate wins, so points on shared
    edges get one of the adjacent triangles (the interpolants agree there).
    """
    X = x[tri]
    Y = y[tri]
    nt = len(tri)
    out = np.full(xq.size, -1, dtype=np.int64)
    if nt == 0 or xq.size == 0:
        return out
    x0, y0 = x.min(), y.min()
    h = max(np.ptp(x), np.ptp(y), 1e-300) / max(1.0, np.sqrt(nt / 2))
    nx = int(np.ptp(x) / h) + 1
    ny = int(np.ptp(y) / h) + 1
    i0 = np.clip(((X.min(1) - x0) / h).astype(np.int64), 0, nx - 1)
    i1 = np.clip(((X.max(1) - x0) / h).astype(np.int64), 0, nx - 1)
    j0 = np.clip(((Y.min(1) - y0) / h).astype(np.int64), 0, ny - 1)
    j1 = np.clip(((Y.max(1) - y0) / h).astype(np.int64), 0, ny - 1)
    span = (i1 - i0 + 1) * (j1 - j0 + 1)
    tid = np.repeat(np.arange(nt), span)
    off = np.arange(span.sum()) - np.repeat(np.cumsum(span) - span, span)
    w = np.repeat(i1 - i0 + 1, span)
    ci = np.repeat(i0, span) + off % w
    cj = np.repeat(j0, span) + off // w
    cell = ci * ny + cj
    order = np.argsort(cell, kind="stable")
    cell = cell[order]
    tid = tid[order]
    start = np.searchsorted(cell, np.arange(nx * ny))
    stop = np.searchsorted(cell, np.arange(nx * ny), side="right")

    qi = ((xq - x0) / h).astype(np.int64)
    qj = ((yq - y0) / h).astype(np.int64)
    valid = (qi >= 0) & (qi < nx) & (qj >= 0) & (qj < ny) & np.isfinite(xq) & np.isfinite(yq)
    qidx = np.nonzero(valid)[0]
    qc = qi[qidx] * ny + qj[qidx]
    cnt = stop[qc] - start[qc]
    qq = np.repeat(qidx, cnt)
    cand = tid[np.repeat(start[qc], cnt) + (np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt))]
    ax, ay = X[cand, 0], Y[cand, 0]
    bx, by = X[cand, 1], Y[cand, 1]
    cx, cy = X[cand, 2], Y[cand, 2]
    px, py = xq[qq], yq[qq]
    det = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    with np.errstate(divide="ignore", invalid="ignore"):
        l1 = ((bx - px) * (cy - py) - (by - py) * (cx - px)) / det
        l2 = ((cx - px) * (ay - py) - (cy - py) * (ax - px)) / det
        l3 = 1 - l1 - l2
    score = np.minimum(np.minimum(l1, l2), l3)
    score[~np.isfinite(score)] = -np.inf
    ok = score >= -1e-12
    if ok.any():
        qq, cand, score = qq[ok], cand[ok], score[ok]
        o = np.lexsort((-score, qq))
        qq, cand = qq[o], cand[o]
        first = np.r_[True, qq[1:] != qq[:-1]]
        out[qq[first]] = cand[first]
    return out
