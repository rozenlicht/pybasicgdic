"""Generate small synthetic speckle image sequences with known deformation.

The speckle is an analytic sum of Gaussian dots, so every deformed frame is
rendered exactly (no interpolation): g(x + u(x)) = f(x).
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image


def render(xs, ys, cx, cy, amp, radius):
    img = np.zeros(xs.shape)
    for k in range(cx.size):
        img += amp[k] * np.exp(-((xs - cx[k]) ** 2 + (ys - cy[k]) ** 2) / (2 * radius[k] ** 2))
    return img


def inverse_map(X, Y, field, iterations=30):
    """Solve x0 + u(x0) = X for x0 by fixed-point iteration."""
    x0, y0 = X.copy(), Y.copy()
    for _ in range(iterations):
        ux, uy = field(x0, y0)
        x0, y0 = X - ux, Y - uy
    return x0, y0


FIELDS = {
    "translation": lambda x, y, c: (1.7 + 0 * x, -0.9 + 0 * y),
    "affine": lambda x, y, c: (
        1.2 + 0.010 * (x - c[0]) + 0.004 * (y - c[1]),
        -0.6 + 0.003 * (x - c[0]) - 0.008 * (y - c[1]),
    ),
    "quadratic": lambda x, y, c: (
        0.8 + 0.006 * (x - c[0]) + 4e-5 * (x - c[0]) ** 2,
        -0.4 - 0.005 * (y - c[1]) + 3e-5 * (x - c[0]) * (y - c[1]),
    ),
}


def make(kind, out, n=96, m=128, frames=3, seed=7, brightness=0.0, fmt="png"):
    rng = np.random.default_rng(seed)
    ndots = int(n * m / 18)
    cx = rng.uniform(-10, m + 10, ndots)
    cy = rng.uniform(-10, n + 10, ndots)
    amp = rng.uniform(0.4, 1.0, ndots)
    radius = rng.uniform(1.2, 2.4, ndots)
    yy, xx = np.mgrid[1 : n + 1, 1 : m + 1].astype(float)
    centre = (0.5 * (m + 1), 0.5 * (n + 1))
    out.mkdir(parents=True, exist_ok=True)
    names = []
    base = None
    for k in range(frames):
        s = k / max(frames - 1, 1)
        field = lambda x, y: tuple(s * v for v in FIELDS[kind](x, y, centre))
        x0, y0 = inverse_map(xx, yy, field)
        img = render(x0, y0, cx, cy, amp, radius)
        if base is None:
            base = (img.min(), img.max())
        img = (img - base[0]) / (base[1] - base[0])
        img = 20 + 200 * img * (1 + brightness * s) + 10 * brightness * s
        img = np.clip(np.round(img), 0, 255).astype(np.uint8)
        name = f"{kind}_{k:02d}.{fmt}"
        Image.fromarray(img).save(out / name)
        names.append(name)
    return names


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    a = p.parse_args()
    for kind in FIELDS:
        print(make(kind, a.out / kind))
    print(make("affine", a.out / "brightness", brightness=0.08, seed=11))
