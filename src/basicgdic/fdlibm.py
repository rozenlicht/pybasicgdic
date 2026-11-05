"""Bitwise port of MATLAB's elementwise sin/cos (fdlibm 5.3, no FMA).

MATLAB R2025b evaluates ``cos``/``sin`` with ``mu::Cos<double>`` /
``mu::Sin<double>`` in libmwmathutil, which are fdlibm's
``__ieee754_rem_pio2`` + ``__kernel_cos`` / ``__kernel_sin`` compiled
without contraction. The platform libm (and numpy) differ in the last ULP
for a fraction of inputs; this module reproduces MATLAB exactly.
"""
import numpy as np

_C1 = 4.16666666666666019037e-02
_C2 = -1.38888888888741095749e-03
_C3 = 2.48015872894767294178e-05
_C4 = -2.75573143513906633035e-07
_C5 = 2.08757232129817482790e-09
_C6 = -1.13596475577881948265e-11

_S1 = -1.66666666666666324348e-01
_S2 = 8.33333333332248946124e-03
_S3 = -1.98412698298579493134e-04
_S4 = 2.75573137070700676789e-06
_S5 = -2.50507602534068634195e-08
_S6 = 1.58969099521155010221e-10

_INVPIO2 = 6.36619772367581382433e-01
_PIO2_1 = 1.57079632673412561417e+00
_PIO2_1T = 6.07710050650619224932e-11
_PIO2_2 = 6.07710050630396597660e-11
_PIO2_2T = 2.02226624879595063154e-21
_PIO2_3 = 2.02226624871116645580e-21
_PIO2_3T = 8.47842766036889956997e-32

_NPIO2_HW = np.array([
    0x3FF921FB, 0x400921FB, 0x4012D97C, 0x401921FB, 0x401F6A7A, 0x4022D97C,
    0x4025FDBB, 0x402921FB, 0x402C463A, 0x402F6A7A, 0x4031475C, 0x4032D97C,
    0x40346B9C, 0x4035FDBB, 0x40378FDB, 0x403921FB, 0x403AB41B, 0x403C463A,
    0x403DD85A, 0x403F6A7A, 0x40407E4C, 0x4041475C, 0x4042106C, 0x4042D97C,
    0x4043A28C, 0x40446B9C, 0x404534AC, 0x4045FDBB, 0x4046C6CB, 0x40478FDB,
    0x404858EB, 0x404921FB], dtype=np.int64)


def _hi(x):
    return ((x.view(np.uint64) >> np.uint64(32)) & np.uint64(0x7FFFFFFF)).astype(np.int64)


def _exp(x):
    return ((x.view(np.uint64) >> np.uint64(52)) & np.uint64(0x7FF)).astype(np.int64)


def _hi_only(x):
    return (x.view(np.uint64) & np.uint64(0xFFFFFFFF00000000)).view(np.float64)


def _rem_pio2(x):
    """Return (n, y0, y1) with x = n*pi/2 + y0 + y1 (fdlibm semantics)."""
    ix = _hi(x)
    neg = np.signbit(x)
    n = np.zeros(x.shape, np.int64)
    y0 = x.copy()
    y1 = np.zeros_like(x)

    # |x| < 3pi/4: n = +-1
    m = (ix > 0x3FE921FB) & (ix <= 0x4002D97B)
    if m.any():
        xm, im, ngm = x[m], ix[m], neg[m]
        sg = np.where(ngm, -1.0, 1.0)
        z = xm - sg * _PIO2_1
        exact = im == 0x3FF921FB
        z2 = np.where(exact, z - sg * _PIO2_2, z)
        t = np.where(exact, sg * _PIO2_2T, sg * _PIO2_1T)
        a = z2 - t
        y0[m] = a
        y1[m] = (z2 - a) - t
        n[m] = np.where(ngm, -1, 1)

    # medium: |x| <= 2^19 * pi/2
    m = (ix > 0x4002D97B) & (ix <= 0x413921FB)
    if m.any():
        im = ix[m]
        t = np.abs(x[m])
        nn = np.trunc(t * _INVPIO2 + 0.5).astype(np.int64)
        fn = nn.astype(np.float64)
        r = t - fn * _PIO2_1
        w = fn * _PIO2_1T
        a = r - w
        quick = (nn < 32) & (im != _NPIO2_HW[np.clip(nn - 1, 0, 31)])
        j = im >> 20
        it2 = ~quick & ((j - _exp(a)) > 16)
        if it2.any():
            tt, f2 = r[it2], fn[it2]
            ww = f2 * _PIO2_2
            rr = tt - ww
            ww = f2 * _PIO2_2T - ((tt - rr) - ww)
            aa = rr - ww
            it3 = (j[it2] - _exp(aa)) > 49
            if it3.any():
                t3, f3 = rr[it3], f2[it3]
                w3 = f3 * _PIO2_3
                r3 = t3 - w3
                w3 = f3 * _PIO2_3T - ((t3 - r3) - w3)
                rr[it3] = r3
                ww[it3] = w3
                aa[it3] = r3 - w3
            r[it2], w[it2], a[it2] = rr, ww, aa
        b = (r - a) - w
        ngm = neg[m]
        y0[m] = np.where(ngm, -a, a)
        y1[m] = np.where(ngm, -b, b)
        n[m] = np.where(ngm, -nn, nn)

    # huge: Payne-Hanek in fdlibm; high-precision reduction gives the same split
    m = (ix > 0x413921FB) & (ix < 0x7FF00000)
    if m.any():
        import mpmath
        mpmath.mp.prec = 1200
        idx = np.flatnonzero(m)
        for k in idx:
            xv = mpmath.mpf(float(x.flat[k]))
            q = mpmath.nint(xv / (mpmath.pi / 2))
            rr = xv - q * (mpmath.pi / 2)
            a = float(rr)
            y0.flat[k] = a
            y1.flat[k] = float(rr - a)
            n.flat[k] = int(q % 4)
    m = ix >= 0x7FF00000
    if m.any():
        y0[m] = np.nan
        y1[m] = np.nan
    return n, y0, y1


def _kcos(x, y):
    ax = np.abs(x)
    z = x * x
    r = z * (_C1 + z * (_C2 + z * (_C3 + z * (_C4 + z * (_C5 + z * _C6)))))
    w = z * r - x * y
    small = ax < 0.3
    big = ax > 0.78125
    qx = _hi_only(ax) * 0.25
    res_mid = (1.0 - qx) - ((z * 0.5 - qx) - w)
    res_big = (w - (z * 0.5 - 0.28125)) + 0.71875
    res_small = (w + z * -0.5) + 1.0
    out = np.where(small, res_small, np.where(big, res_big, res_mid))
    return np.where(ax < 2.0 ** -27, 1.0, out)


def _ksin(x, y, iy):
    z = x * x
    v = z * x
    r = _S2 + z * (_S3 + z * (_S4 + z * (_S5 + z * _S6)))
    if iy == 0:
        out = x + v * (_S1 + z * r)
    else:
        out = x - ((z * (0.5 * y - v * r) - y) - v * _S1)
    return np.where(np.abs(x) < 2.0 ** -27, x, out)


def _eval(x, kind):
    x = np.asarray(x, dtype=np.float64)
    shape = x.shape
    x = np.ascontiguousarray(x).ravel()
    out = np.empty_like(x)
    ix = _hi(x)
    small = ix <= 0x3FE921FB
    if small.any():
        xs = x[small]
        out[small] = _kcos(xs, np.zeros_like(xs)) if kind == "cos" else _ksin(xs, np.zeros_like(xs), 0)
    big = ~small
    if big.any():
        n, y0, y1 = _rem_pio2(x[big])
        q = n & 3
        kc = _kcos(y0, y1)
        ks = _ksin(y0, y1, 1)
        if kind == "cos":
            res = np.select([q == 0, q == 1, q == 2], [kc, -ks, -kc], ks)
        else:
            res = np.select([q == 0, q == 1, q == 2], [ks, kc, -ks], -kc)
        res = np.where(ix[big] >= 0x7FF00000, np.nan, res)
        out[big] = res
    return out.reshape(shape) if shape else out[0]


def cos(x):
    return _eval(x, "cos")


def sin(x):
    return _eval(x, "sin")
