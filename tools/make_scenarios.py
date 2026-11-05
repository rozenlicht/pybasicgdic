"""Generate the synthetic scenario matrix in examples/scenarios/."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "examples" / "scenarios"

ROI = [12.3, 10.6, 116.8, 86.2]


def files(kind):
    pre = "affine" if kind == "brightness" else kind
    return {"op": "fileadd", "dir": f"@examples/data/{kind}", "files": [f"{pre}_{k:02d}.png" for k in range(3)]}


def basis(i, typ, name, rows="1", cols="1", order="1", boundary="1.4142"):
    return {"op": "basis", "id": i, "type": typ, "name": name, "boundary": boundary, "rows": rows, "cols": cols, "order": order}


def s(tag, **kw):
    d = {"op": "set", "tag": tag}
    d.update(kw)
    return d


def single(kind, b, extra=(), post=(), strain="small strain", pre=()):
    """One basis, final step only."""
    acts = [files(kind), {"op": "roi", "rect": ROI}, *pre, b]
    acts += [s("prepBon", value=0), s("prepCon", value=0), s("finalbasis", value=1), s("corliveview", value=1)]
    acts += list(extra)
    acts += [{"op": "press", "tag": "corgo"}]
    if strain:
        acts += [{"op": "rescompute", "straindef": strain}]
    acts += list(post)
    return acts


def ladder(kind, extra=(), pre=(), strain="small strain", post=()):
    acts = [files(kind), {"op": "roi", "rect": ROI}, *pre]
    acts += [
        basis(1, "Polynomial", "p1", order="1"),
        basis(2, "Polynomial", "p2", order="2"),
        basis(3, "B-Spline", "b33", rows="3", cols="3", order="3"),
        basis(4, "B-Spline", "b44", rows="4", cols="4", order="3"),
    ]
    acts += [s("prepAon", value=1), s("prepAbasis", value=1), s("prepBbasis", value=2), s("prepCbasis", value=3), s("finalbasis", value=4)]
    acts += [s("prepAlevel", string="2"), s("prepAblur", string="3"), s("prepBlevel", string="1"), s("prepBblur", string="2"), s("prepClevel", string="0"), s("prepCblur", string="0.5")]
    acts += [s("corliveview", value=1), *extra, {"op": "press", "tag": "corgo"}]
    if strain:
        acts += [{"op": "rescompute", "straindef": strain}]
    acts += list(post)
    return acts


SC = {}
P2 = basis(1, "Polynomial", "p2", order="2")

# basis families on the quadratic field
SC["quad_poly3"] = single("quadratic", basis(1, "Polynomial", "p3", order="3"))
SC["quad_harmonic"] = single("quadratic", basis(1, "Harmonic", "h2", order="2"))
SC["quad_zernike"] = single("quadratic", basis(1, "Zernike", "z3", order="3"))
SC["quad_bspline"] = single("quadratic", basis(1, "B-Spline", "b34", rows="3", cols="4", order="2"))
SC["quad_t3a"] = single("quadratic", basis(1, "FEM Triangle (a)", "t3a", rows="3", cols="3", order="1"))
SC["quad_t3b"] = single("quadratic", basis(1, "FEM Triangle (b)", "t3b", rows="3", cols="4", order="1"))
SC["quad_t6a"] = single("quadratic", basis(1, "FEM Triangle (a)", "t6a", rows="2", cols="2", order="2"))
SC["quad_t6b"] = single("quadratic", basis(1, "FEM Triangle (b)", "t6b", rows="2", cols="3", order="2"))
SC["quad_q4"] = single("quadratic", basis(1, "FEM Quad", "q4", rows="3", cols="3", order="1"))
SC["quad_q8"] = single("quadratic", basis(1, "FEM Quad", "q8", rows="2", cols="3", order="2"))

# coarse-graining ladder with blur and image processing
SC["trans_ladder"] = ladder("translation")
SC["quad_ladder_improc"] = ladder(
    "quadratic",
    extra=[s("prepAimprocess", value=2), s("prepBimprocess", value=5), s("prepCimprocess", value=3), s("finalimprocess", value=6)],
)

# brightness / relaxation
for k, nm in enumerate(["constant", "linear", "quadratic", "cubic"], start=2):
    SC[f"bright_relax_{nm}"] = single("brightness", basis(1, "Polynomial", "p1", order="1"), extra=[s("dicrelaxation", value=k)])
SC["bright_relax_basis"] = single(
    "brightness",
    basis(1, "Polynomial", "p1", order="1"),
    pre=[],
    extra=[basis(2, "B-Spline", "b22", rows="2", cols="2", order="2"), s("dicrelaxation", value=3), s("dicrelbasis", value=3)],
)
SC["affine_3d"] = single("affine", P2, extra=[s("dicdimensions", value=2)])

# solver options
SC["affine_memsave0"] = single("affine", P2, extra=[s("dicmemsave", value=1)])
SC["affine_memsave2"] = single("affine", P2, extra=[s("dicmemsave", value=3)])
for k, nm in enumerate(["gradfg", "gradf", "gradg"], start=2):
    SC[f"affine_grad_{nm}"] = single("affine", P2, extra=[s("finalgradient", value=k)])
for k, nm in enumerate(["b", "dp", "dr"], start=2):
    SC[f"affine_conv_{nm}"] = single("affine", P2, extra=[s("dicconvparam", value=k)])
SC["affine_bestit_r"] = single("affine", P2, extra=[s("dicbestit", value=1), s("finalconvcrit", string="1e-12"), s("finalmaxit", string="6")])
SC["affine_tikh"] = single("affine", P2, extra=[s("finaltikhpar1", string="0.1"), s("finaltikhpar2", string="1e-3"), s("finaltikhsteps", string="4")])
SC["affine_lagrange"] = single("affine", P2, extra=[s("diclagrange", string="0.5")])
SC["affine_maxdiv"] = single("affine", basis(1, "B-Spline", "b55", rows="5", cols="5", order="3"), extra=[s("dicmaxdiv", string="1"), s("finalconvcrit", string="1e-14")])
for k, nm in [(1, "zero"), (3, "prev"), (4, "previg"), (5, "reuse")]:
    SC[f"affine_inciguess_{nm}"] = single("affine", P2, extra=[s("dicinciguess", value=k)])

# initial guess tools (images are small: 30 px subsets)
IG = {"op": "iguessaddauto", "answers": ["30", "50", "2", "3", "true"], "rect": [30.2, 25.4, 98.7, 70.1]}
SC["trans_iguess_auto"] = single("translation", P2, pre=[IG], extra=[s("dicinciguess", value=2)])
SC["trans_iguess_auto_noupd"] = single(
    "translation", P2, pre=[{"op": "iguessaddauto", "answers": ["30", "50", "2", "2", "false"], "rect": [30.2, 25.4, 98.7, 70.1]}]
)
SC["trans_iguess_tools"] = single(
    "translation",
    P2,
    pre=[
        {"op": "press", "tag": "iguessimprocess"},
        IG,
        {"op": "iguessframe", "frame": 2, "kind": "zero"},
        {"op": "iguessframe", "frame": 2, "kind": "interpolate"},
        {"op": "iguessframe", "frame": 3, "kind": "auto", "answers": ["30", "50", "false"]},
        {"op": "queue", "kind": "ginputjn", "value": [[40, 30]]},
        {"op": "callback", "tag": "iguessdelone", "fn": "iguessdelone"},
        {"op": "queue", "kind": "selectarea", "value": [[80, 50], [110, 50], [110, 80], [80, 80], [80, 50]]},
        {"op": "callback", "tag": "iguessdelbox", "fn": "iguessdelbox"},
    ],
    extra=[s("dicinciguess", value=4)],
)
SC["affine_iguess_manual"] = single(
    "affine",
    P2,
    pre=[
        s("iguesszoomselect", value=1),
        {"op": "queue", "kind": "ginputjn", "value": [[60, 45]]},
        {"op": "queue", "kind": "ginputjn", "value": [[60.4, 45.2]]},
        {"op": "queue", "kind": "ginputjn", "value": [[61.3, 45.9, 1]]},
        {"op": "queue", "kind": "ginputjn", "value": [[0, 0, 3]]},
        {"op": "press", "tag": "iguessaddmanual"},
    ],
)

# masks
SC["affine_masks"] = single(
    "affine",
    P2,
    pre=[
        {"op": "mask", "tool": "rect", "mode": "add", "points": [[20.5, 15.2], [40.1, 30.7]]},
        {"op": "mask", "tool": "ellipse", "mode": "add", "points": [[70, 50], [80, 50], [70, 58]],
         "curve": [[80, 50], [77, 55.6], [70, 58], [63, 55.6], [60, 50], [63, 44.4], [70, 42], [77, 44.4], [80, 50]]},
        {"op": "mask", "tool": "polygon", "mode": "add", "points": [[90, 20], [110, 25], [100, 40], [90, 20]]},
        {"op": "mask", "tool": "spot 5px", "mode": "del", "point": [30, 22]},
        {"op": "mask", "tool": "bspline", "mode": "add", "points": [[20, 60], [40, 60], [40, 80], [20, 80], [20, 60]],
         "curve": [[25, 62], [35, 62], [38, 70], [35, 78], [25, 78], [22, 70], [25, 62]]},
        {"op": "mask", "tool": "spot 10px", "mode": "add", "point": [100.3, 70.6]},
    ],
)
SC["affine_mask_invert"] = single(
    "affine",
    P2,
    pre=[
        {"op": "mask", "tool": "rect", "mode": "add", "points": [[5, 5], [120, 90]]},
        {"op": "mask", "tool": "spot 50px", "mode": "intersect", "point": [64, 48]},
        {"op": "press", "tag": "maskinvert"},
    ],
)

# strain definitions
for nm in ["logarithmic strain", "Green-Lagrange strain", "Euler-Almansi strain", "membrane strain", "none"]:
    SC["quad_strain_" + nm.split()[0].lower().replace("-", "")] = single("quadratic", basis(1, "B-Spline", "b33", rows="3", cols="3", order="3"), strain=nm)
SC["affine_3d_membrane"] = single("affine", P2, extra=[s("dicdimensions", value=2)], strain="membrane strain")

# cor2iguess
SC["affine_cor2iguess"] = single("affine", P2, post=[{"op": "cor2iguess", "answers": ["4", "5"]}])

# precision
SC["affine_single"] = single("affine", P2, extra=[s("dicprecision", value=1)])
SC["quad_single_ladder"] = ladder("quadratic", extra=[s("dicprecision", value=1)])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, acts in SC.items():
        (OUT / f"{name}.json").write_text(json.dumps({"description": name, "actions": acts}, indent=1))
    print(len(SC), "scenarios")
    print(" ".join(SC))


if __name__ == "__main__":
    main()
