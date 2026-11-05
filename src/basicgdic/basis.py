"""Basis functions (phibuild and builders) and mesh generators."""

from __future__ import annotations

import math

import numpy as np

from .fdlibm import cos as mlcos, sin as mlsin
from .mlcompat import griddata_cubic, inpolygon, mlinspace, mround

BASIS_TYPES = [
    "Polynomial",
    "Harmonic",
    "Zernike",
    "B-Spline",
    "FEM Triangle (a)",
    "FEM Triangle (b)",
    "FEM Quad",
]


# ---------------------------------------------------------------- helpers
def boundratiovec(a, b, N, boundratio):
    N = max(N, 2)
    N = int(mround(N))
    boundratio = abs(boundratio)
    if N == 2:
        return np.array([a, b], dtype=float)
    if N == 3:
        return np.array([a, (a + b) / 2, b], dtype=float)
    x = np.zeros(N)
    Lt = b - a
    Ni = N - 2
    Li = Lt / (2 * boundratio + Ni - 1)
    Le = boundratio * Li
    x[0] = a
    x[1] = a + Le
    for k in range(2, N - 1):
        x[k] = x[k - 1] + Li
    x[-1] = b
    return x


def _meshgrid_nodes(xnode, ynode):
    Xn, Yn = np.meshgrid(xnode, ynode)
    return np.column_stack([Xn.ravel(order="F"), Yn.ravel(order="F")])


def _sort_nodes(node):
    sortlist = 1e9 * node[:, 0] + node[:, 1]
    I = np.argsort(sortlist, kind="stable")
    return node[I], I


def mfactorial(k):
    """MATLAB factorial for doubles (cumulative product in double precision)."""
    k = min(int(k), 171)
    out = 1.0
    for j in range(2, k + 1):
        out = out * float(j)
    return out


# ---------------------------------------------------------------- 1D families
def legendre1D(x, p):
    Ln = np.ones_like(x)
    Lk = x.copy()
    L = Ln
    for a in range(p + 1):
        if a == 0:
            L = Ln
        elif a == 1:
            L = Lk
        else:
            L = ((2 * a + 1) * x * Lk - a * Ln) / (a + 1)
            Ln = Lk
            Lk = L
    return L


def harmonic1D(x, p):
    dof = 1 if p == 0 else 1 + 2 * p
    period = 4
    P = np.zeros((x.size, dof))
    for k in range(1, dof + 1):
        P[:, k - 1] = 0.5 * (1 + (-1) ** k) * mlsin(k * np.pi * x / period) + 0.5 * (
            1 + (-1) ** (k - 1)
        ) * mlcos((k - 1) * np.pi * x / period)
    return P


def bsplines1D(x, knots, p):
    x = np.asarray(x, dtype=float).ravel()
    n = x.size
    Np = p
    knots = np.concatenate([np.full(Np, knots[0]), np.asarray(knots, float).ravel(), np.full(Np, knots[-1])])
    Ni = knots.size
    Nn = Ni - 1
    N = np.zeros((n, Nn))
    for i in range(1, Nn + 1):
        k0 = knots[i - 1]
        k1 = knots[i]
        if i == Nn - Np:
            I = (x >= k0) & (x <= k1)
        elif i > Nn - Np:
            I = (x > k0) & (x <= k1)
        else:
            I = (x >= k0) & (x < k1)
        N[I, i - 1] = 1
    for pp in range(1, Np + 1):
        Nn = Ni - (pp + 1)
        N1 = N
        N = np.zeros((n, Nn))
        for i in range(1, Nn + 1):
            ki = knots[i - 1]
            kip = knots[i + pp - 1]
            ki1 = knots[i]
            kip1 = knots[i + pp]
            if kip == ki:
                N[:, i - 1] = N1[:, i] * (kip1 - x) / (kip1 - ki1)
            elif kip1 == ki1:
                N[:, i - 1] = N1[:, i - 1] * (x - ki) / (kip - ki)
            else:
                N[:, i - 1] = N1[:, i - 1] * (x - ki) / (kip - ki) + N1[:, i] * (kip1 - x) / (kip1 - ki1)
    return N


# ---------------------------------------------------------------- 2D builders
def _dyadic(Px, Py, outer_x=True):
    """phi(:,k) = (Py(:,ky) * Px(:,kx)')(:), kx outer loop."""
    n = Py.shape[0]
    m = Px.shape[0]
    Nx = Px.shape[1]
    Ny = Py.shape[1]
    phi = np.zeros((n * m, Nx * Ny))
    k = 0
    for kx in range(Nx):
        for ky in range(Ny):
            P = np.outer(Py[:, ky], Px[:, kx])
            phi[:, k] = P.ravel(order="F")
            k += 1
    return phi


def polynomial_philist(p):
    lst = []
    for k in range(p + 1):
        N = list(range(k + 1))
        for kk in range(len(N)):
            lst.append((N[kk], N[-1 - kk], 1))
    return lst


def buildphi_legendre(x, y, philist, roi):
    x = 2 * (x - 0.5 * (roi[0] + roi[1])) / (roi[1] - roi[0])
    y = 2 * (y - 0.5 * (roi[2] + roi[3])) / (roi[3] - roi[2])
    listx = [r for r in philist if r[2] == 1]
    phi = np.zeros((y.size * x.size, len(listx)))
    for k, (a, b, _) in enumerate(listx):
        Lx = legendre1D(x, a)
        Ly = legendre1D(y, b)
        phi[:, k] = np.outer(Ly, Lx).ravel(order="F")
    return phi


def buildphi_harmonic(x, y, p, roi):
    x = 1 * 2 * (x - 0.5 * (roi[0] + roi[1])) / (roi[1] - roi[0])
    y = 1 * 2 * (y - 0.5 * (roi[2] + roi[3])) / (roi[3] - roi[2])
    return _dyadic(harmonic1D(x, p), harmonic1D(y, p))


def buildphi_pseudozernike(x, y, maxp, roi):
    w = roi[1] - roi[0]
    h = roi[3] - roi[2]
    L = math.sqrt(w ** 2 + h ** 2)
    x = 2 * (x - 0.5 * (roi[0] + roi[1])) / L
    y = 2 * (y - 0.5 * (roi[2] + roi[3])) / L
    X, Y = np.meshgrid(x, y)
    Xc = X.ravel(order="F")
    Yc = Y.ravel(order="F")
    r = np.sqrt(Xc ** 2 + Yc ** 2)
    t = np.arctan2(Yc, Xc)
    maxp = max(maxp, 0)
    Nz = sum(range(1, 2 * (maxp + 1) + 1, 2))
    phi = np.zeros((r.size, Nz))
    for k in range(Nz):
        n = int(np.floor(np.sqrt(k)))
        mm = k - n ** 2 - n
        ma = abs(mm)
        for s in range(0, n - ma + 1):
            D = float((-1) ** s) * mfactorial(2 * n + 1 - s) / (
                mfactorial(s) * mfactorial(n - ma - s) * mfactorial(n + ma - s + 1)
            )
            phi[:, k] = phi[:, k] + D * r ** (n - s)
        if mm > 0:
            phi[:, k] = phi[:, k] * mlcos(ma * t)
        elif mm < 0:
            phi[:, k] = phi[:, k] * mlsin(ma * t)
    return phi


def buildphi_bspline(x, y, xknot, yknot, p, roi):
    Px = bsplines1D(x, xknot, p)
    Py = bsplines1D(y, yknot, p)
    Px[(x < roi[0]) | (x > roi[1]), :] = 0
    Py[(y < roi[2]) | (y > roi[3]), :] = 0
    return _dyadic(Px, Py)


def buildphi_femt3(x, y, nc, ec):
    X, Y = np.meshgrid(x, y)
    n, m = X.shape
    Xc = X.ravel(order="F")
    Yc = Y.ravel(order="F")
    N = nc.shape[0]
    phi = np.zeros((n * m, N))
    for k in range(ec.shape[0]):
        el = ec[k] - 1
        In = np.nonzero(inpolygon(Xc, Yc, nc[el, 0], nc[el, 1])[0])[0]
        p, q, r = 0, 1, 2
        for _ in range(3):
            xp, yp = nc[el[p]]
            xq, yq = nc[el[q]]
            xr, yr = nc[el[r]]
            den = xr * yq - xq * yr - xr * yp + xp * yr + xq * yp - xp * yq
            a = (yr - yq) / den
            b = -(xr - xq) / den
            c = (xr * yq - xq * yr) / den
            node = el[p]
            I = np.nonzero(phi[:, node] != 0)[0]
            In = np.setdiff1d(In, I)
            Nv = a * Xc[In] + b * Yc[In] + c
            phi[In, node] = phi[In, node] + Nv
            p, q, r = q, r, p
    return phi


def _t6_shape(l):
    return np.vstack(
        [
            l[0] * (2 * l[0] - 1),
            l[1] * (2 * l[1] - 1),
            l[2] * (2 * l[2] - 1),
            4 * l[0] * l[1],
            4 * l[1] * l[2],
            4 * l[2] * l[0],
        ]
    )


def _t6_L(z):
    s3 = 1 / np.sqrt(3)
    return np.vstack(
        [
            (1 / 3) - z[0] - s3 * z[1],
            (1 / 3) + z[0] - s3 * z[1],
            (1 / 3) + (2 / np.sqrt(3)) * z[1],
        ]
    )


def _t6_dN(z):
    s3 = np.sqrt(3)
    z1, z2 = z
    rows = [
        (4 * z1 + (4 * s3 * z2) / 3 - 1 / 3, (4 * z2) / 3 + (4 * s3 * z1) / 3 - s3 / 9),
        (4 * z1 - (4 * s3 * z2) / 3 + 1 / 3, (4 * z2) / 3 - (4 * s3 * z1) / 3 - s3 / 9),
        (np.zeros_like(z1), (16 * z2) / 3 + (2 * s3) / 9),
        (-8 * z1, (8 * z2) / 3 - (8 * s3) / 9),
        ((8 * s3 * z2) / 3 + 4 / 3, (8 * s3 * z1) / 3 - (16 * z2) / 3 + (4 * s3) / 9),
        (-(8 * s3 * z2) / 3 - 4 / 3, (4 * s3) / 9 - (8 * s3 * z1) / 3 - (16 * z2) / 3),
    ]
    d1 = np.vstack([r[0] for r in rows])
    d2 = np.vstack([r[1] for r in rows])
    return d1, d2


def _dilate_same(mask, S):
    """conv2(double(mask), ones(S,S), 'same') > 0."""
    if S <= 1:
        return mask.copy()
    n, m = mask.shape
    full = np.zeros((n + S - 1, m + S - 1), dtype=bool)
    idx = np.nonzero(mask)
    for di in range(S):
        for dj in range(S):
            full[idx[0] + di, idx[1] + dj] = True
    top = S // 2
    return full[top : top + n, top : top + m]


def _newton_inverse(shape, dshape, xel, xpx, z0, maxit=60):
    """Solve sum_i N_i(z) x_i = xpx per pixel by Newton iterations."""
    z = z0.copy()
    for _ in range(maxit):
        Nz = shape(z)
        f = (Nz.T @ xel) - xpx
        d1, d2 = dshape(z)
        J11 = d1.T @ xel[:, 0]
        J12 = d2.T @ xel[:, 0]
        J21 = d1.T @ xel[:, 1]
        J22 = d2.T @ xel[:, 1]
        det = J11 * J22 - J12 * J21
        with np.errstate(divide="ignore", invalid="ignore"):
            dz1 = -(J22 * f[:, 0] - J12 * f[:, 1]) / det
            dz2 = -(-J21 * f[:, 0] + J11 * f[:, 1]) / det
        z = z + np.vstack([dz1, dz2])
        if np.all(np.abs(f) < 1e-13 * (1 + np.abs(xpx))):
            break
    return z


def buildphi_femt6(x, y, node, conn):
    X, Y = np.meshgrid(x, y)
    n, m = X.shape
    Xc = X.ravel(order="F")
    Yc = Y.ravel(order="F")
    phi = np.zeros((n * m, node.shape[0]))
    tol = 1e-6
    for iel in range(conn.shape[0]):
        el = conn[iel] - 1
        xel = node[el]
        R = np.sqrt((xel[:, 0][:, None] - xel[:, 0][None, :]) ** 2 + (xel[:, 1][:, None] - xel[:, 1][None, :]) ** 2).max()
        S = int(np.ceil(0.1 * R))
        poly = el[[0, 3, 1, 4, 2, 5]]
        In = inpolygon(X, Y, node[poly, 0], node[poly, 1])[0]
        In = _dilate_same(In, S)
        Ipx = np.nonzero(In.ravel(order="F"))[0]
        xpx = np.column_stack([Xc[Ipx], Yc[Ipx]])
        Z1, Z2 = np.meshgrid(mlinspace(-0.7, 0.7, 10 * S), mlinspace(-0.5, 0.8, 10 * S))
        zz = np.vstack([Z1.ravel(order="F"), Z2.ravel(order="F")])
        Xel = _t6_shape(_t6_L(zz)).T @ xel
        z = np.vstack(griddata_cubic(Xel[:, 0], Xel[:, 1], [zz[0], zz[1]], xpx[:, 0], xpx[:, 1]))
        l = _t6_L(z)
        Iin = np.nonzero(
            (l[0] >= -tol) & (l[0] <= 1 + tol) & (l[1] >= -tol) & (l[1] <= 1 + tol) & (l[2] >= -tol) & (l[2] <= 1 + tol)
        )[0]
        vals = _t6_shape(_t6_L(z[:, Iin])).T
        phi[np.ix_(Ipx[Iin], el)] = vals
    return phi


def _q4_shape(z):
    return np.vstack(
        [
            0.25 * (1 - z[0]) * (1 - z[1]),
            0.25 * (1 + z[0]) * (1 - z[1]),
            0.25 * (1 + z[0]) * (1 + z[1]),
            0.25 * (1 - z[0]) * (1 + z[1]),
        ]
    )


def _q4_dN(z):
    d1 = np.vstack([0.25 * (-1 + z[1]), 0.25 * (1 - z[1]), 0.25 * (1 + z[1]), 0.25 * (-1 - z[1])])
    d2 = np.vstack([0.25 * (-1 + z[0]), 0.25 * (-1 - z[0]), 0.25 * (1 + z[0]), 0.25 * (1 - z[0])])
    return d1, d2


def _q8_shape(z):
    z1, z2 = z
    return np.vstack(
        [
            -0.25 * (1 - z1) * (1 - z2) * (1 + z1 + z2),
            -0.25 * (1 + z1) * (1 - z2) * (1 - z1 + z2),
            -0.25 * (1 + z1) * (1 + z2) * (1 - z1 - z2),
            -0.25 * (1 - z1) * (1 + z2) * (1 + z1 - z2),
            0.5 * (1 - z1 ** 2) * (1 - z2),
            0.5 * (1 + z1) * (1 - z2 ** 2),
            0.5 * (1 - z1 ** 2) * (1 + z2),
            0.5 * (1 - z1) * (1 - z2 ** 2),
        ]
    )


def _q8_dN(z):
    z1, z2 = z
    d1 = np.vstack(
        [
            0.25 * (2 * z1 + z2 - 2 * z1 * z2 - z2 ** 2),
            0.25 * (2 * z1 - z2 - 2 * z1 * z2 + z2 ** 2),
            0.25 * (2 * z1 + z2 + 2 * z1 * z2 + z2 ** 2),
            0.25 * (2 * z1 - z2 + 2 * z1 * z2 - z2 ** 2),
            -z1 + z1 * z2,
            -0.5 * (z2 ** 2 - 1),
            -z1 - z1 * z2,
            0.5 * (z2 ** 2 - 1),
        ]
    )
    d2 = np.vstack(
        [
            0.25 * (z1 + 2 * z2 - 2 * z1 * z2 - z1 ** 2),
            0.25 * (-z1 + 2 * z2 + 2 * z1 * z2 - z1 ** 2),
            0.25 * (z1 + 2 * z2 + 2 * z1 * z2 + z1 ** 2),
            0.25 * (-z1 + 2 * z2 - 2 * z1 * z2 + z1 ** 2),
            0.5 * (z1 ** 2 - 1),
            -z2 - z1 * z2,
            -0.5 * (z1 ** 2 - 1),
            -z2 + z1 * z2,
        ]
    )
    return d1, d2


def _quad_affine_guess(xel, xpx):
    # bilinear guess from the parallelogram spanned at node 1
    A = np.column_stack([(xel[1] - xel[0]) / 2, (xel[3] - xel[0]) / 2])
    c = (xel[0] + xel[1] + xel[2] + xel[3]) / 4
    return np.linalg.solve(A, (xpx - c).T)


def buildphi_femq4(x, y, node, conn):
    X, Y = np.meshgrid(x, y)
    n, m = X.shape
    Xc = X.ravel(order="F")
    Yc = Y.ravel(order="F")
    phi = np.zeros((n * m, node.shape[0]))
    tol = 1e-6
    for iel in range(conn.shape[0]):
        el = conn[iel] - 1
        xel = node[el]
        Ipx = np.nonzero(inpolygon(Xc, Yc, xel[:, 0], xel[:, 1])[0])[0]
        xpx = np.column_stack([Xc[Ipx], Yc[Ipx]])
        z = _newton_inverse(_q4_shape, _q4_dN, xel, xpx, _quad_affine_guess(xel, xpx))
        Iin = np.nonzero((np.abs(z[0]) <= 1 + tol) & (np.abs(z[1]) <= 1 + tol))[0]
        phi[np.ix_(Ipx[Iin], el)] = _q4_shape(z[:, Iin]).T
    return phi


def buildphi_femq8(x, y, node, conn):
    X, Y = np.meshgrid(x, y)
    n, m = X.shape
    Xc = X.ravel(order="F")
    Yc = Y.ravel(order="F")
    phi = np.zeros((n * m, node.shape[0]))
    tol = 1e-6
    for iel in range(conn.shape[0]):
        el = conn[iel] - 1
        xel = node[el]
        R = np.sqrt((xel[:, 0][:, None] - xel[:, 0][None, :]) ** 2 + (xel[:, 1][:, None] - xel[:, 1][None, :]) ** 2).max()
        S = int(np.ceil(0.1 * R))
        poly = el[[0, 4, 1, 5, 2, 6, 3, 7]]
        In = inpolygon(X, Y, node[poly, 0], node[poly, 1])[0]
        In = _dilate_same(In, S)
        Ipx = np.nonzero(In.ravel(order="F"))[0]
        xpx = np.column_stack([Xc[Ipx], Yc[Ipx]])
        Z1, Z2 = np.meshgrid(mlinspace(-2, 2, 15 * S), mlinspace(-2, 2, 15 * S))
        zz = np.vstack([Z1.ravel(order="F"), Z2.ravel(order="F")])
        Xel = _q8_shape(zz).T @ xel
        z = np.vstack(griddata_cubic(Xel[:, 0], Xel[:, 1], [zz[0], zz[1]], xpx[:, 0], xpx[:, 1]))
        Iin = np.nonzero((np.abs(z[0]) <= 1 + tol) & (np.abs(z[1]) <= 1 + tol))[0]
        phi[np.ix_(Ipx[Iin], el)] = _q8_shape(z[:, Iin]).T
    return phi


# ---------------------------------------------------------------- dispatcher
def phibuild(x, y, roi, basis, precision="double"):
    """Port of lib_bgdic/phibuild.m. ``basis`` is a dict with MATLAB fields."""
    x = np.asarray(x, dtype=float).ravel()
    y = np.asarray(y, dtype=float).ravel()
    roi = np.asarray(roi, dtype=float).ravel()
    t = basis["type"]
    if t == "polynomial":
        phi = buildphi_legendre(x, y, polynomial_philist(int(basis["order"])), roi)
    elif t == "harmonic":
        phi = buildphi_harmonic(x, y, int(basis["order"]), roi)
    elif t == "zernike":
        phi = buildphi_pseudozernike(x, y, int(basis["order"]), roi)
    elif t == "FEM-T":
        nodes = np.asarray(basis["coordinates"], dtype=float)
        conn = np.asarray(basis["connectivity"], dtype=np.int64)
        if int(basis["order"]) == 1:
            phi = buildphi_femt3(x, y, nodes, conn)
        else:
            phi = buildphi_femt6(x, y, nodes, conn)
    elif t == "FEM-Q":
        nodes = np.asarray(basis["coordinates"], dtype=float)
        conn = np.asarray(basis["connectivity"], dtype=np.int64)
        if int(basis["order"]) == 1:
            phi = buildphi_femq4(x, y, nodes, conn)
        else:
            phi = buildphi_femq8(x, y, nodes, conn)
    elif t == "bspline":
        phi = buildphi_bspline(
            x, y, np.asarray(basis["xknot"], float).ravel(), np.asarray(basis["yknot"], float).ravel(), int(basis["order"]), roi
        )
    else:
        raise ValueError(f"unknown basis type {t!r}")
    if precision == "single":
        phi = phi.astype(np.float32)
    return phi


# ---------------------------------------------------------------- meshes
def meshgen_T3a(Nrows, Ncols, boundratio, roi):
    xnode = boundratiovec(roi[0], roi[1], Ncols, boundratio)
    ynode = boundratiovec(roi[2], roi[3], Nrows, boundratio)
    node = _meshgrid_nodes(xnode, ynode)
    if Ncols > 3:
        c = 0.5 * np.diff(xnode[1:3])[0]
        xn2 = boundratiovec(xnode[1] - c, xnode[-2] + c, Ncols - 1, 1)
    else:
        xn2 = np.zeros(0)
    if Nrows > 3:
        c = 0.5 * np.diff(ynode[1:3])[0]
        yn2 = boundratiovec(ynode[1] - c, ynode[-2] + c, Nrows - 1, 1)
    else:
        yn2 = np.zeros(0)
    if xn2.size and yn2.size:
        node = np.vstack([node, _meshgrid_nodes(xn2, yn2)])
    node, _ = _sort_nodes(node)
    return node, delaunay(node[:, 0], node[:, 1])


def meshgen_T3b(Nrows, Ncols, boundratio, roi):
    xnode = boundratiovec(roi[0], roi[1], Ncols, boundratio)
    ynode = boundratiovec(roi[2], roi[3], Nrows, boundratio)
    node, _ = _sort_nodes(_meshgrid_nodes(xnode, ynode))
    return node, delaunay(node[:, 0], node[:, 1])


def meshgen_Q4(Nrows, Ncols, boundratio, roi):
    xnode = boundratiovec(roi[0], roi[1], Ncols, boundratio)
    ynode = boundratiovec(roi[2], roi[3], Nrows, boundratio)
    node = _meshgrid_nodes(xnode, ynode)
    Inode = np.arange(1, node.shape[0] + 1).reshape((ynode.size, xnode.size), order="F")
    conn = []
    for icol in range(Ncols - 1):
        for irow in range(Nrows - 1):
            conn.append([Inode[irow, icol], Inode[irow, icol + 1], Inode[irow + 1, icol + 1], Inode[irow + 1, icol]])
    return node, np.array(conn, dtype=np.int64)


def meshgen_Q8(Nrows, Ncols, boundratio, roi):
    xnode = boundratiovec(roi[0], roi[1], Ncols, boundratio)
    ynode = boundratiovec(roi[2], roi[3], Nrows, boundratio)

    def expand(v, N):
        out = np.zeros(2 * N - 1)
        out[0::2] = v
        if N == 2:
            out[1] = (out[0] + out[2]) / 2
        else:
            d = (v[1] - v[0]) / 2
            e = (v[2] - v[1]) / 2
            out[1] = out[0] + d
            for k in range(4, out.size - 3 + 1, 2):
                out[k - 1] = out[k - 2] + e
            out[-2] = out[-1] - d
        return out

    xs = expand(xnode, Ncols)
    ys = expand(ynode, Nrows)
    node = _meshgrid_nodes(xs, ys)
    Inode = np.arange(1, node.shape[0] + 1).reshape((ys.size, xs.size), order="F")
    conn = []
    for icol in range(0, 2 * Ncols - 2, 2):
        for irow in range(0, 2 * Nrows - 2, 2):
            conn.append(
                [
                    Inode[irow, icol],
                    Inode[irow, icol + 2],
                    Inode[irow + 2, icol + 2],
                    Inode[irow + 2, icol],
                    Inode[irow, icol + 1],
                    Inode[irow + 1, icol + 2],
                    Inode[irow + 2, icol + 1],
                    Inode[irow + 1, icol],
                ]
            )
    conn = np.array(conn, dtype=np.int64)
    used = np.intersect1d(Inode.ravel(order="F"), conn.ravel())
    unused = np.setdiff1d(Inode.ravel(order="F"), conn.ravel())
    for i in range(unused.size):
        A = unused[i]
        conn[conn > A] -= 1
        unused = unused - 1
    return node[used - 1], conn


def meshgen_T3toT6(node, conn, boundratio, roi):
    node = node.copy()
    Nel = conn.shape[0]
    conn2 = np.zeros((Nel, 6), dtype=np.int64)
    conn2[:, :3] = conn
    extra = []
    Nnode = node.shape[0]
    rx = roi[0:2]
    ry = roi[2:4]
    for iel in range(Nel):
        xel = node[conn[iel] - 1]
        for i, (i1, i2) in enumerate(((0, 1), (1, 2), (2, 0))):
            x1, x2 = xel[i1, 0], xel[i2, 0]
            y1, y2 = xel[i1, 1], xel[i2, 1]
            alpha = math.atan2(y2 - y1, x2 - x1)
            R = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)
            ax1 = np.any(x1 == rx)
            ay1 = np.any(y1 == ry)
            ax2 = np.any(x2 == rx)
            ay2 = np.any(y2 == ry)
            if ax1 and ay1 and ax2 and ay2:
                a = 0.5
            elif ax1 and ay1:
                a = 1 / (1 + 1 / boundratio)
            elif ax2 and ay2:
                a = 1 / (1 + boundratio)
            elif ax1 and np.all(x2 != rx) and ay2 and np.all(y1 != ry):
                a = 0.5
            elif ax2 and np.all(x1 != rx) and ay1 and np.all(y2 != ry):
                a = 0.5
            elif x1 == roi[0] and x2 == roi[0]:
                a = 0.5
            elif x1 == roi[1] and x2 == roi[1]:
                a = 0.5
            elif y1 == roi[2] and y2 == roi[2]:
                a = 0.5
            elif y1 == roi[3] and y2 == roi[3]:
                a = 0.5
            elif ax1 or ay1:
                a = 1 / (1 + 1 / boundratio)
            elif ax2 or ay2:
                a = 1 / (1 + boundratio)
            else:
                a = 0.5
            extra.append((a * R * mlcos(alpha) + x1, a * R * mlsin(alpha) + y1))
            Nnode += 1
            conn2[iel, 3 + i] = Nnode
    node = np.vstack([node, np.array(extra)])
    conn = conn2
    Nnode = node.shape[0]
    sweeptol = 1e-6
    Iuniq = np.arange(Nnode)
    for i in range(Nnode):
        I = np.nonzero((np.abs(node[Iuniq, 0] - node[i, 0]) < sweeptol) & (np.abs(node[Iuniq, 1] - node[i, 1]) < sweeptol))[0]
        if I.size > 1:
            for k in range(1, I.size):
                conn[conn == I[k] + 1] = I[0] + 1
                node[I[k], :] = np.nan
    Inode = np.arange(1, Nnode + 1)
    used = np.intersect1d(Inode, conn.ravel())
    unused = np.setdiff1d(Inode, conn.ravel())
    for i in range(unused.size):
        A = unused[i]
        conn[conn > A] -= 1
        unused = unused - 1
    node = node[used - 1]
    node, I = _sort_nodes(node)
    c2 = conn.copy()
    for k in range(node.shape[0]):
        conn[c2 == I[k] + 1] = k + 1
    return node, conn


def rotatemesh(node, xc, yc, alpha):
    beta = np.arctan2(node[:, 1] - yc, node[:, 0] - xc)
    R = np.sqrt((node[:, 0] - xc) ** 2 + (node[:, 1] - yc) ** 2)
    ux = R * mlcos(alpha * (np.pi / 180) + beta) - (node[:, 0] - xc)
    uy = R * mlsin(alpha * (np.pi / 180) + beta) - (node[:, 1] - yc)
    return np.column_stack([node[:, 0] + ux, node[:, 1] + uy])


def delaunay(x, y):
    """MATLAB delaunay(x, y), 1-based, in MATLAB's row order and vertex rotation."""
    from .cgal_dt2 import delaunay as cgal_delaunay

    return cgal_delaunay(x, y)


def plotgrid(m, n, Nplot):
    """basisbuild's plot coordinates."""
    plotx = mlinspace(1, m, Nplot)
    ploty = mlinspace(1, n, mround(n * Nplot / m))
    return plotx, ploty
