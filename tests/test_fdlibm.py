from pathlib import Path

import numpy as np

from basicgdic import fdlibm

DATA = Path(__file__).parent / "data" / "matlab_trig_r2025b.npz"


def test_cos_sin_bitwise_equal_to_matlab():
    d = np.load(DATA)
    x = d["x"]
    for f, ref in ((fdlibm.cos, d["cos"]), (fdlibm.sin, d["sin"])):
        got = f(x)
        assert np.array_equal(got.view(np.uint64), ref.view(np.uint64))


def test_scalar_and_special_values():
    assert fdlibm.cos(0.0) == 1.0
    assert fdlibm.sin(0.0) == 0.0
    assert np.isnan(fdlibm.cos(np.inf))
    assert np.isnan(fdlibm.sin(np.nan))
    assert fdlibm.cos(np.array([[0.0, np.pi]])).shape == (1, 2)
