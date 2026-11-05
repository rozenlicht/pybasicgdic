"""Image operations: blur, coarse graining, masks, image gradients."""

from __future__ import annotations

import numpy as np

from .mlcompat import gradient, mround


def image_blur(A, R):
    """Port of lib_bgdic/image_blur.m (separable Gaussian, mirrored edges)."""
    dtype = A.dtype
    A = np.asarray(A, dtype=float)
    s = int(2 * np.ceil(4 * R + 0.5) - 1)
    xs = np.arange(1, s + 1, dtype=float)
    xk = xs - np.mean(xs)
    K = (1 / (np.sqrt(2 * np.pi) * R)) * np.exp(-(xk ** 2) / (2 * R ** 2))
    km = K.size
    for _ in range(2):
        an, am = A.shape
        Nm = km // 2
        if Nm >= am:
            A = A.T.copy()
            continue
        Amir = np.zeros((an, am + 2 * Nm))
        Im = np.arange(Nm + 1, Nm + am + 1)
        Iml = np.arange(Nm, 0, -1)
        Imr = np.arange(2 * Nm + am, Nm + am, -1)
        Jm = np.arange(1, am + 1)
        Jml = np.arange(2, Nm + 2)
        Jmr = np.arange(am, am + Nm) - Nm
        dst = np.concatenate([Iml, Im, Imr]) - 1
        src = np.concatenate([Jml, Jm, Jmr]) - 1
        Amir[:, dst] = A[:, src]
        # conv2(Amir, K, 'valid'): out(j) = sum_k K(k) * Amir(j + km - k)
        w = Amir.shape[1] - km + 1
        out = np.zeros((an, w))
        for k in range(km):
            out += K[k] * Amir[:, km - 1 - k : km - 1 - k + w]
        A = out.T.copy()
    return _cast_like(A, dtype)


def _cast_like(A, dtype):
    if np.issubdtype(dtype, np.integer):
        info = np.iinfo(dtype)
        return np.clip(mround(A), info.min, info.max).astype(dtype)
    return A.astype(dtype)


def improcessblur(f, g, blur):
    if blur > 0.3:
        return image_blur(f, blur), image_blur(g, blur)
    return f, g


IMPROCESS = ["none", "grad|xy|", "grad|x|", "grad|y|", "grad(xy)", "grad(x)", "grad(y)"]


def improcess_transform(f, kind):
    """Image transform of lib_bgdic/improcessgradient.m for one image."""
    if kind == "none":
        return f
    fx, fy = gradient(f)
    if kind == "grad|xy|":
        return np.sqrt(fx ** 2 + fy ** 2)
    if kind == "grad|x|":
        return np.abs(fx)
    if kind == "grad|y|":
        return np.abs(fy)
    if kind == "grad(xy)":
        return 0.5 * (fx + fy)
    if kind == "grad(x)":
        return fx
    if kind == "grad(y)":
        return fy
    return f


def improcessgradient(f, g, improcess):
    """lib_bgdic/improcessgradient.m.

    corsequence passes the popup *Value* (a number), so the string
    comparisons in the original never match and the images pass through
    unchanged. Strings are honoured for completeness.
    """
    if isinstance(improcess, str):
        return improcess_transform(f, improcess), improcess_transform(g, improcess)
    return f, g


def coarsegrain(A, level=1, maskthreshold=None, x=None, y=None):
    """Port of lib_bgdic/coarsegrain.m. Returns (A, x, y)."""
    A = np.asarray(A)
    n, m = A.shape[:2]
    xv = np.arange(1, m + 1, dtype=float) if x is None else np.asarray(x, dtype=float).ravel()
    yv = np.arange(1, n + 1, dtype=float) if y is None else np.asarray(y, dtype=float).ravel()
    if maskthreshold is None and A.dtype == bool:
        maskthreshold = 0
    if level == 0:
        return A, xv, yv
    A = A.astype(float)
    nantest = np.isnan(A).any()
    sps = 2 ** level
    cgn = n // sps
    cgm = m // sps
    cropn = n - cgn * sps
    cropm = m - cgm * sps
    cy1 = cropn - int(mround(cropn / 2))
    cy2 = cropn - cy1
    cx1 = cropm - int(mround(cropm / 2))
    cx2 = cropm - cx1
    A = A[cy1 : n - cy2, cx1 : m - cx2]
    xv = xv[cx1 : m - cx2]
    yv = yv[cy1 : n - cy2]
    n, m = A.shape
    for _ in range(level):
        if nantest:
            cgA = np.zeros((n // 2, m // 2))
            sumA = np.zeros((n // 2, m // 2))
            cgx = np.zeros(m // 2)
            cgy = np.zeros(n // 2)
            for i_n in range(2):
                for i_m in range(2):
                    Asub = A[i_n::2, i_m::2]
                    ok = ~np.isnan(Asub)
                    cgA[ok] = cgA[ok] + Asub[ok]
                    if i_n == 0:
                        cgx = cgx + xv[i_m::2]
                    if i_m == 0:
                        cgy = cgy + yv[i_n::2]
                    sumA = sumA + ok
            with np.errstate(invalid="ignore", divide="ignore"):
                A = cgA / sumA
            xv = cgx / 2
            yv = cgy / 2
        else:
            xv = (xv[0::2] + xv[1::2]) / 2
            yv = (yv[0::2] + yv[1::2]) / 2
            B = A[0::2, :] + A[1::2, :]
            A = (B[:, 0::2] + B[:, 1::2]) / 4
        n, m = A.shape
    if maskthreshold is not None:
        A = A > maskthreshold
    return A, xv, yv


def maskimage(I, n, m):
    """Logical (n x m) image from 1-based column-major indices."""
    Im = np.zeros(n * m, dtype=bool)
    I = np.asarray(I, dtype=np.int64).ravel()
    if I.size:
        Im[I - 1] = True
    return Im.reshape((n, m), order="F")


def maskindex(Im):
    """1-based column-major indices of true pixels."""
    return np.nonzero(np.asarray(Im).ravel(order="F"))[0] + 1


def image_erode(A, R):
    """lib_bgdic/image_erode.m: disc-kernel conv2(...,'same') and |A-1| < 1e-6."""
    from scipy.signal import convolve2d

    A = np.asarray(A, dtype=float)
    s = 2 * int(np.ceil(R + 0.5)) - 1
    x = np.arange(1, s + 1, dtype=float)
    x = x - x.mean()
    X, Y = np.meshgrid(x, x)
    K = np.zeros((s, s))
    K[X**2 + Y**2 <= R**2] = 1
    K = K / K.sum()
    A = convolve2d(A, K, mode="same")
    return np.abs(A - 1) < 1e-6
