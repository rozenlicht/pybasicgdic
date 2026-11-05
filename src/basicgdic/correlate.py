"""Port of lib_bgdic/correlate.m (one coarse-grain step of global DIC)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from .mlcompat import SplineInterp2, colvec, gradient, maxeig, mldivide, mlinspace, mlogspace, mround
from .status import appendstatus

CONVSTR = ["converged", "diverged", "max. it.", "continued", "stopped"]
BESTIT_STR = ["residual", "change in disp.", "right hand member", "update in dof", "change in residual"]


@dataclass
class Hooks:
    """GUI interaction points of correlate/corsequence."""

    stop: Callable[[], bool] = lambda: False
    cont: Callable[[], bool] = lambda: False
    clear_continue: Callable[[], None] = lambda: None
    corstatus: Optional[Callable[[list], None]] = None
    liveview: Optional[Callable[[dict], None]] = None
    headless: Optional[Callable[[str], None]] = None
    freemem: Callable[[], float] = lambda: 0.0


def _matvec(phi, p):
    return phi @ p


def correlate(cg: dict, phi12, phi34, ini: dict, hooks: Hooks | None = None, corstatus: list | None = None):
    hooks = hooks or Hooks()
    headless = cg.get("headlessmode", False)
    status = corstatus if corstatus is not None else [""]

    def push_status(s):
        status.insert(0, s)
        if hooks.corstatus:
            hooks.corstatus(status)

    single = cg["precision"] == 1
    fdt = np.float32 if single else np.float64

    f = cg["f"]
    g = cg["g"]
    x = np.asarray(cg["x"], dtype=float)
    y = np.asarray(cg["y"], dtype=float)
    n, m = f.shape
    X, Y = np.meshgrid(x, y)
    roi = cg["roi"]
    Im = np.nonzero((x >= roi[0]) & (x <= roi[1]))[0]
    In = np.nonzero((y >= roi[2]) & (y <= roi[3]))[0]
    Xc = colvec(X)
    Yc = colvec(Y)
    Iroi = np.nonzero((Xc >= roi[0]) & (Xc <= roi[1]) & (Yc >= roi[2]) & (Yc <= roi[3]))[0]
    xroi = x[Im]
    yroi = y[In]
    mroi = xroi.size
    nroi = yroi.size
    froi = f[np.ix_(In, Im)]
    Xroi, Yroi = np.meshgrid(xroi, yroi)
    XI = X[np.ix_(In, Im)]
    YI = Y[np.ix_(In, Im)]
    if single:
        # double + single is evaluated in single
        XI = XI.astype(np.float32)
        YI = YI.astype(np.float32)

    cornquiver = ini["cornquiver"]
    cordofsupport = ini["cordofsupport"]
    corsparseness = ini["corsparseness"]
    corgradcrit = ini["corgradcrit"]
    cordivtol = ini["cordivtol"]

    tikhsteps = int(cg["tikhsteps"])
    tikhpar = mlogspace(np.log10(cg["tikhpar1"]), np.log10(cg["tikhpar2"]), tikhsteps)

    p = np.array(cg["p"], dtype=float).ravel()
    p_init = p.copy()
    Ndof = p.size
    Ndims = int(cg["Ndims"])
    Nphi = [int(v) for v in cg["Nphi"]]
    Idims = []
    start = 0
    for k in range(Ndims):
        Idims.append(np.arange(start, start + Nphi[k]))
        start += Nphi[k]
    Idofdim = np.concatenate([np.full(Nphi[k], k + 1) for k in range(len(Nphi))])
    Idofdof = np.concatenate([np.arange(Nphi[k]) for k in range(len(Nphi))])

    dx = np.mean(np.diff(xroi))
    dy = np.mean(np.diff(yroi))
    dfdx, dfdy = gradient(froi, dx, dy)
    dgdx, dgdy = gradient(g, dx, dy)

    P12 = phi12[Iroi, :]
    P34 = phi34[Iroi, :] if Ndims >= 3 else None

    support = np.sum(np.abs(P12), axis=1)
    if Ndims >= 3:
        support = support + np.sum(np.abs(P34), axis=1)
    support = support.reshape((nroi, mroi), order="F")

    mroiimg = cg["maskimg"][np.ix_(In, Im)]
    mcol = colvec(mroiimg)
    scol = colvec(support)
    Imask = np.nonzero((mcol == 1) | (scol == 0))[0]
    Iunmask = np.nonzero((mcol != 1) & (scol > 0))[0]
    Npx = Iunmask.size

    Nq = int(cornquiver)
    Iqn = mround(mlinspace(2, nroi - 1, Nq)).astype(int)
    Iqm = mround(mlinspace(2, mroi - 1, Nq)).astype(int)
    IQm, IQn = np.meshgrid(Iqm, Iqn)
    Iq = (colvec(IQn) - 1) + (colvec(IQm) - 1) * nroi
    Iq = np.intersect1d(Iq, Iunmask)

    lview = dict(
        xlim=(x[0], x[-1]),
        ylim=(y[0], y[-1]),
        xroi=xroi,
        yroi=yroi,
        X=colvec(Xroi)[Iq],
        Y=colvec(Yroi)[Iq],
        r=froi,
        U1=np.zeros(Iq.size),
        U2=np.zeros(Iq.size),
        inc=cg["inc"],
        Ninc=cg["Ninc"],
        icg=cg["icg"],
        it=0,
    )

    Ntot = np.zeros(Ndof)
    Nsup = np.zeros(Ndof)
    nz12 = P12 != 0
    Ntot[Idims[0]] = nz12.sum(axis=0)
    Nsup[Idims[0]] = nz12[Iunmask].sum(axis=0)
    Ntot[Idims[1]] = Ntot[Idims[0]]
    Nsup[Idims[1]] = Nsup[Idims[0]]
    if Ndims >= 3:
        nz34 = P34 != 0
        Ntot[Idims[2]] = nz34.sum(axis=0)
        Nsup[Idims[2]] = nz34[Iunmask].sum(axis=0)
    for k in range(3, Ndims):
        Ntot[Idims[k]] = Ntot[Idims[2]]
        Nsup[Idims[k]] = Nsup[Idims[2]]

    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = Nsup / Ntot
    Isup = np.nonzero(ratio > cordofsupport)[0]
    Iunsup = np.nonzero(~(ratio > cordofsupport) & ~np.isnan(ratio))[0]

    push_status(f"({Isup.size:3d}/{sum(Nphi):3d}) free dof")

    if Iunsup.size:
        parts = ""
        for k, v in enumerate(Iunsup, start=1):
            parts = str(v + 1) if k == 1 else parts + "," + str(v + 1)
            if k % 10 == 0:
                parts += " "
        s = f"({Isup.size:3d}/{sum(Nphi):3d}) free dof, unsupported: [{parts}]"
        statstr = appendstatus([""], s)
        if cg.get("headlessmode") and hooks.headless:
            hooks.headless(s)
    else:
        s = f"({Isup.size:3d}/{sum(Nphi):3d}) free dof"
        statstr = appendstatus([""], s)

    with np.errstate(invalid="ignore", divide="ignore"):
        sparseness = Ntot / Npx
    usesparse = bool(np.mean(sparseness) < corsparseness)
    if single:
        usesparse = False
    sprs = 1 if usesparse else 0

    phiU = P12
    froi_c = colvec(froi)
    fpow = {3: None, 4: froi_c, 5: froi_c ** 2, 6: froi_c ** 3}

    gspl = SplineInterp2(x, y, g)
    gxspl = None
    gyspl = None

    def warp_grad(U1, U2):
        nonlocal gxspl, gyspl
        if gxspl is None:
            gxspl = SplineInterp2(x, y, dgdx)
            gyspl = SplineInterp2(x, y, dgdy)
        return gxspl(XI + U1, YI + U2, 0.0), gyspl(XI + U1, YI + U2, 0.0)

    Uo1 = np.zeros((nroi, mroi))
    Uo2 = np.zeros((nroi, mroi))
    Uo3 = np.zeros((nroi, mroi))
    it = 0
    div = 0.0
    ndu = np.inf
    convcrit = np.array([np.inf, np.inf, np.inf, -np.inf])
    itstore = []
    eigval_max = None
    M = None
    b = None
    gradx = grady = None
    L = None
    converged = None
    du = np.array([np.inf, np.inf, np.inf])

    convparstr = ["|du|", "|b|", "|dp|", "|dr|"]
    s = f"{'it':>3s}, {convparstr[0]:>10s}, {convparstr[1]:>10s}, {convparstr[2]:>10s}, {convparstr[3]:>10s}, {'div':>4s}, {'sp':>3s}"
    statstr = appendstatus(statstr, s)
    if headless and hooks.headless:
        hooks.headless(s)
    push_status(f"{'it':>2s},{convparstr[cg['convparam'] - 1]:>9s},{'mean|r|':>13s},{'div':>4s}")

    def fields(pv):
        pv = pv.astype(fdt)
        U1 = (P12 @ pv[Idims[0]]).reshape((nroi, mroi), order="F")
        U2 = (P12 @ pv[Idims[1]]).reshape((nroi, mroi), order="F")
        Us = [0.0, 0.0, 0.0, 0.0]
        for k in range(2, Ndims):
            Us[k - 2] = (P34 @ pv[Idims[k]]).reshape((nroi, mroi), order="F")
        return U1, U2, Us

    def gtilde(U1, U2, Us):
        gt = gspl(XI + U1, YI + U2, 0.0)
        U3, U4, U5, U6 = Us
        q = U3 + U4 * gt + U5 * gt ** 2 + U6 * gt ** 3
        if np.isscalar(q):
            q = np.full_like(gt, q)
        return gt, q.astype(gt.dtype, copy=False)

    while True:
        it += 1
        if hooks.stop():
            return {"converged": 4}
        U1, U2, Us = fields(p)
        gt, q = gtilde(U1, U2, Us)
        if it == 1:
            du = np.array([ndu, ndu, ndu])
        else:
            du = np.array(
                [np.max(np.abs(colvec(U1) - colvec(Uo1))), np.max(np.abs(colvec(U2) - colvec(Uo2))), np.max(np.abs(colvec(q) - colvec(Uo3)))],
                dtype=float,
            )
        Uo1, Uo2, Uo3 = U1, U2, q
        r = froi - (gt + q)
        rc = colvec(r).copy()
        rc[Imask] = 0
        r = rc.reshape((nroi, mroi), order="F")

        if hooks.liveview and (cg["liveview"] == 2 or (cg["liveview"] == 1 and it == 1)):
            lview.update(it=it, r=r, U1=colvec(U1)[Iq], U2=colvec(U2)[Iq])
            hooks.liveview(dict(lview))

        gm = cg["gradient"]
        if gm == 2:
            gx, gy = warp_grad(U1, U2)
            gradx = 0.5 * (dfdx + gx)
            grady = 0.5 * (dfdy + gy)
            Lupdate = True
        elif gm == 3:
            if it == 1:
                gradx = dfdx
                grady = dfdy
                Lupdate = True
            else:
                Lupdate = False
        elif gm == 4:
            gradx, grady = warp_grad(U1, U2)
            Lupdate = True
        else:
            if it > 2 and convcrit[cg["convparam"] - 1] < corgradcrit * cg["convcrit"]:
                Lupdate = False
            else:
                gx, gy = warp_grad(U1, U2)
                gradx = 0.5 * (dfdx + gx)
                grady = 0.5 * (dfdy + gy)
                Lupdate = True

        if hooks.stop():
            return {"converged": 4}

        ru = rc[Iunmask]
        if Lupdate:
            gxu = colvec(gradx)[Iunmask]
            gyu = colvec(grady)[Iunmask]
            blocks = []
            for k in range(Ndims):
                if k == 0:
                    blocks.append(gxu[:, None] * phiU[Iunmask, :])
                elif k == 1:
                    blocks.append(gyu[:, None] * phiU[Iunmask, :])
                elif k == 2:
                    blocks.append(P34[Iunmask, :])
                else:
                    blocks.append(fpow[k + 1][Iunmask][:, None] * P34[Iunmask, :])
            L = np.hstack(blocks)
        if cg["memsave"] == 0:
            b = L.T @ ru
        else:
            # b(I) = Li'*r is assigned into a double array
            b = np.zeros(Ndof)
            for i in range(Ndims):
                b[Idims[i]] = L[:, Idims[i]].T @ ru
        if Lupdate:
            if cg["memsave"] == 0:
                M = L.T @ L
                M = 0.5 * (M + M.T)  # dsyrk result is exactly symmetric
            else:
                M = np.zeros((Ndof, Ndof))
                for i in range(Ndims):
                    for j in range(Ndims):
                        M[np.ix_(Idims[i], Idims[j])] = blocks[i].T @ blocks[j]
                M = _symmetrize_like_matlab(M)
            eigval_max = maxeig(M)

        if tikhsteps == 0:
            alpha = 0.0
        elif it <= tikhsteps:
            alpha = _mixed(tikhpar[it - 1], eigval_max)
        else:
            alpha = _mixed(tikhpar[-1], eigval_max)
        adt = np.float32 if isinstance(alpha, np.float32) else np.float64
        Mt = (alpha * np.eye(Ndof)).astype(adt)
        bt = (alpha * (p_init - p).astype(adt)) if adt == np.float32 else alpha * (p_init - p)

        dp = np.zeros(Ndof)
        A = M[np.ix_(Isup, Isup)] + Mt[np.ix_(Isup, Isup)]
        rhs = b[Isup] + bt[Isup]
        dp[Isup] = mldivide(A, rhs)
        p = p + dp

        nb = np.linalg.norm(rhs) / Npx
        ndp = np.linalg.norm(dp[Isup])
        mr = np.mean(np.abs(ru)) * 100
        ndu = np.linalg.norm(du)
        dr = mr if it == 1 else mr - itstore[-1]["mr"]
        if single:
            # [double; double; double; single] concatenates to single
            convcrit = np.array([ndu, nb, ndp, dr], dtype=np.float32).astype(float)
            mr = float(np.float32(mr))
        else:
            convcrit = np.array([ndu, nb, ndp, dr])

        if it > 3 and convcrit[3] > cordivtol:
            div = div + 1
        else:
            div = div - 0.5
        div = max(div, 0.0)

        itstore.append(dict(it=it, mr=mr, convcrit=convcrit.copy(), p=p.copy(), div=div, tikhonov=alpha))

        s = f"{it:3d}, {_e(convcrit[0])}, {_e(convcrit[1])}, {_e(convcrit[2])}, {_e(convcrit[3])}, {div:4.1f}, {sprs:3d}"
        statstr = appendstatus(statstr, s)
        if headless and hooks.headless:
            hooks.headless(s)
        push_status(f"{it:2d},{_e(convcrit[cg['convparam'] - 1], 9, 2)},{mr:13.6e},{div:4.1f}")

        if it > 2 and abs(convcrit[cg["convparam"] - 1]) < abs(cg["convcrit"]):
            converged = 1
            break
        if div >= cg["maxdiv"]:
            converged = 2
            break
        if it >= cg["maxit"]:
            converged = 3
            break
        if hooks.cont():
            converged = 4
            hooks.clear_continue()
            break
        if hooks.stop():
            return {"converged": 5}

    bestit_sel = cg["bestit"]
    updatebestit = False
    bestit = it
    if isinstance(bestit_sel, str):
        if bestit_sel == "residual":
            bestit = int(np.argsort([s["mr"] for s in itstore], kind="stable")[0]) + 1
            updatebestit = True
        elif bestit_sel in ("change in disp.", "right hand member", "update in dof"):
            row = {"change in disp.": 0, "right hand member": 1, "update in dof": 2}[bestit_sel]
            bestit = int(np.argsort([s["convcrit"][row] for s in itstore], kind="stable")[0]) + 1
            updatebestit = True
        elif bestit_sel == "change in residual":
            bestit = int(np.argsort([abs(s["convcrit"][3]) for s in itstore], kind="stable")[0]) + 1
            updatebestit = True
    if updatebestit:
        p = itstore[bestit - 1]["p"]
        U1, U2, Us = fields(p)
        gt, q = gtilde(U1, U2, Us)
        r = froi - (gt + q)
        rc = colvec(r).copy()
        rc[Imask] = 0
        r = rc.reshape((nroi, mroi), order="F")

    free = hooks.freemem()
    s = f"{CONVSTR[converged - 1]}, using iteration {bestit} (free memory: {_g(mround(free * 1e-6))} Mb)"
    statstr = appendstatus(statstr, s)
    if headless and hooks.headless:
        hooks.headless(s)
    push_status(f"{CONVSTR[converged - 1]}, using iteration {bestit}")

    if hooks.liveview and cg["liveview"] >= 1:
        lview.update(it=it, r=r, U1=colvec(U1)[Iq], U2=colvec(U2)[Iq])
        hooks.liveview(dict(lview))

    itable = np.zeros((it, 13))
    for k in range(it):
        st = itstore[k]
        itable[k, 0] = cg["inc"]
        itable[k, 1] = cg["icg"]
        itable[k, 2] = k + 1
        itable[k, 3] = Ndof
        itable[k, 4] = Npx
        itable[k, 5] = st["mr"]
        itable[k, 6:10] = st["convcrit"]
        itable[k, 10] = st["tikhonov"]
        itable[k, 11] = st["div"]
        itable[k, 12] = converged if (k + 1) == bestit else 0

    U3, U4, U5, U6 = Us
    if cg["dimensions"] == 3:
        U3 = -U3

    dic = dict(
        itstore=itstore,
        itable=itable,
        p=p,
        U1=U1,
        U2=U2,
        froi=froi,
        gt=gt,
        xroi=xroi,
        yroi=yroi,
        r=r,
        q=q,
        In=In + 1,
        Im=Im + 1,
        Imask=Imask + 1,
        Iunmask=Iunmask + 1,
        statstr=statstr,
        converged=converged,
        Ndims=Ndims,
    )
    if Ndims >= 3:
        dic["U3"] = U3
    if Ndims >= 4:
        dic["U4"] = U4
    if Ndims >= 5:
        dic["U5"] = U5
    if Ndims >= 6:
        dic["U6"] = U6
    return dic


def _mixed(a, b):
    """a*b with MATLAB class rules (single wins over double)."""
    if isinstance(b, np.float32) or isinstance(a, np.float32):
        return np.float32(a) * np.float32(b)
    return float(a) * float(b)


def _symmetrize_like_matlab(M):
    # Off-diagonal blocks Li'*Lj and Lj'*Li hold the same dot products.
    return 0.5 * (M + M.T)


def _e(v, width=10, prec=3):
    """MATLAB %W.Pe formatting (Inf/NaN spelled like MATLAB)."""
    if np.isinf(v):
        s = "Inf" if v > 0 else "-Inf"
        return f"{s:>{width}s}"
    if np.isnan(v):
        return f"{'NaN':>{width}s}"
    return f"{v:{width}.{prec}e}"


def _g(v):
    v = float(v)
    if v == int(v):
        return str(int(v))
    return f"{v:g}"
