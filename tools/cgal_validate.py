"""Validate basicgdic.cgal_dt2.delaunay against MATLAB delaunay output.

    python tools/cgal_validate.py gen      # writes build/dt_cases.mat
    (MATLAB) matlab_reference/scripts/matlab_delaunay.m   # writes build/dt_matlab.mat
    python tools/cgal_validate.py check
"""

import sys
import time
from pathlib import Path

import numpy as np
import scipy.io as sio

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from basicgdic.basis import meshgen_T3a, meshgen_T3b  # noqa: E402
from basicgdic.cgal_dt2 import delaunay  # noqa: E402


def cases():
    rng = np.random.default_rng(12345)
    out = []
    for n in (3, 4, 5, 7, 10, 16, 17, 30, 64, 100, 300):
        for r in range(3):
            out.append(rng.random((n, 2)) * 100)
    for n in (20, 60, 200):
        for r in range(3):
            out.append(rng.integers(0, 6, (n, 2)).astype(float))
    for nx, ny in ((2, 2), (3, 2), (2, 3), (4, 4), (5, 3), (7, 9), (12, 10), (20, 15), (31, 27)):
        X, Y = np.meshgrid(np.linspace(0, 1, nx) * 37.3 + 1.1, np.linspace(0, 1, ny) * 21.7 - 3.0)
        out.append(np.column_stack([X.ravel(order="F"), Y.ravel(order="F")]))
    roi = np.array([12.3, 116.8, 10.6, 86.2])
    for nr, nc in ((2, 2), (2, 3), (3, 3), (3, 5), (4, 4), (5, 7), (8, 6), (10, 10)):
        for br in (1.0, 1.4142, 2.0):
            out.append(meshgen_T3b(nr, nc, br, roi)[0])
            out.append(meshgen_T3a(nr, nc, br, roi)[0])
    t = np.linspace(0, 2 * np.pi, 13)[:-1]
    out.append(np.column_stack([np.cos(t), np.sin(t)]))
    out.append(np.column_stack([np.r_[np.cos(t), 0], np.r_[np.sin(t), 0]]))
    out.append(np.column_stack([np.arange(6.0), 2 * np.arange(6.0)]))
    for n in (700, 2000, 5000):
        out.append(rng.random((n, 2)) * 1000)
    X, Y = np.meshgrid(np.arange(40.0), np.arange(35.0))
    out.append(np.column_stack([X.ravel(order="F"), Y.ravel(order="F")]))
    return out


def main(argv):
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    if argv[0] == "gen":
        C = cases()
        cell = np.empty((len(C), 1), dtype=object)
        for i, c in enumerate(C):
            cell[i, 0] = np.asarray(c, dtype=float)
        sio.savemat(build / "dt_cases.mat", {"cases": cell})
        print(f"{len(C)} cases")
        return 0
    C = cases()
    M = sio.loadmat(build / "dt_matlab.mat")["tri"]
    filtering = "--filter" in argv
    bad = 0
    t0 = time.time()
    for i, c in enumerate(C):
        ref = np.asarray(M[i, 0], dtype=np.int64).reshape(-1, 3) if M[i, 0].size else np.zeros((0, 3), np.int64)
        got = delaunay(c[:, 0], c[:, 1], filtering=filtering)
        same = got.shape == ref.shape and np.array_equal(got, ref)
        if not same:
            bad += 1
            setsame = got.shape == ref.shape and sorted(map(lambda r: tuple(sorted(r)), got.tolist())) == sorted(map(lambda r: tuple(sorted(r)), ref.tolist()))
            print(f"case {i}: n={len(c)} MISMATCH shape {got.shape} vs {ref.shape} same-set={setsame}")
    print(f"{len(C) - bad}/{len(C)} identical ({time.time() - t0:.1f}s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
