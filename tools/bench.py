"""Small wall-clock comparison: Python BasicGDIC vs the original MATLAB R2025b program.

usage:
  python tools/bench.py                     # default short set
  python tools/bench.py affine_single quad_t6b
  python tools/bench.py --python-only ...   # skip MATLAB
  python tools/bench.py --matlab-only ...
  python tools/bench.py --reuse-results ... # use timings stored in matlab_reference/results/*.mat

Writes build/bench_report.txt and build/bench/<name>_{py,ml}.json timing dumps.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

DEFAULT = ["affine_single", "quad_bspline", "quad_t6b", "affine_poly", "trans_iguess_auto"]
MATLAB = Path("/Applications/MATLAB_R2025b.app/bin/matlab")


def _actions(name: str) -> list[dict]:
    return json.loads((ROOT / "examples" / "scenarios" / f"{name}.json").read_text())["actions"]


def _label(a: dict) -> str:
    bits = [a["op"]]
    for k in ("tag", "type", "kind", "straindef", "tool", "mode", "name"):
        if k in a and a[k] not in (None, ""):
            bits.append(str(a[k]))
            break
    return " ".join(bits)


def run_python(name: str) -> dict:
    from basicgdic.scenario import run_scenario

    t0 = time.perf_counter()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        _, timing = run_scenario(ROOT / "examples" / "scenarios" / f"{name}.json", verbose=True)
    wall = time.perf_counter() - t0
    return {"name": name, "engine": "python", "wall_s": wall, "timing": [float(x) for x in timing]}


def run_matlab_batch(names: list[str], outdir: Path) -> dict[str, dict]:
    """One MATLAB -batch session for all names (avoids repeated JVM startup)."""
    if not MATLAB.is_file():
        raise FileNotFoundError(f"MATLAB not found at {MATLAB}")
    outdir.mkdir(parents=True, exist_ok=True)
    log = outdir / "matlab_batch.log"
    lines = [f"addpath('{ROOT / 'matlab_reference' / 'scripts'}');"]
    for name in names:
        scen = ROOT / "examples" / "scenarios" / f"{name}.json"
        mat = outdir / f"{name}_matlab.mat"
        lines.append(f"fprintf('\\n===== {name} =====\\n');")
        lines.append(f"run_scenario('{scen}', '{mat}');")
        lines.append("close all force;")
    lines.append("exit;")
    cmd = " ".join(lines)
    t0 = time.perf_counter()
    with open(log, "w") as lf:
        proc = subprocess.run(
            [str(MATLAB), "-batch", cmd],
            cwd=str(ROOT),
            stdout=lf,
            stderr=subprocess.STDOUT,
        )
    batch_wall = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"MATLAB batch failed (rc={proc.returncode}); see {log}")

    import scipy.io

    out: dict[str, dict] = {}
    for name in names:
        mat = outdir / f"{name}_matlab.mat"
        if not mat.is_file():
            raise RuntimeError(f"MATLAB did not write {mat}; see {log}")
        o = scipy.io.loadmat(mat, squeeze_me=True, struct_as_record=False)["oracle"]
        timing = [float(x) for x in o.timing]
        out[name] = {
            "name": name,
            "engine": "matlab",
            "wall_s": float(sum(timing)),  # action sum; batch startup shared
            "batch_wall_s": batch_wall,
            "timing": timing,
            "matlab_version": str(o.matlab_version),
            "computer": str(o.computer),
        }
    return out


def load_matlab_result(name: str) -> dict:
    """Timings recorded when the MATLAB reference result was made."""
    import scipy.io

    reference = ROOT / "matlab_reference" / "results" / f"{name}.mat"
    o = scipy.io.loadmat(reference, squeeze_me=True, struct_as_record=False)["oracle"]
    timing = [float(x) for x in o.timing]
    return {
        "name": name,
        "engine": "matlab-reference",
        "wall_s": float(sum(timing)),
        "timing": timing,
        "matlab_version": str(o.matlab_version),
        "computer": str(o.computer),
    }


def compare(name: str, py: dict, ml: dict) -> str:
    acts = _actions(name)
    lines = [f"=== {name} ==="]
    lines.append(
        f"{'step':<4} {'action':<36} {'MATLAB':>8} {'Python':>8} {'ratio':>7}"
    )
    lines.append("-" * 68)
    n = min(len(acts), len(py["timing"]), len(ml["timing"]))
    for i in range(n):
        mt, pt = ml["timing"][i], py["timing"][i]
        ratio = pt / mt if mt > 1e-9 else float("inf")
        # Only detail steps that matter (≥50 ms on either side) or all if few.
        if n <= 12 or mt >= 0.05 or pt >= 0.05:
            lines.append(f"{i+1:<4d} {_label(acts[i]):<36.36} {mt:8.3f} {pt:8.3f} {ratio:7.2f}x")
    mt, pt = sum(ml["timing"]), sum(py["timing"])
    lines.append("-" * 68)
    lines.append(
        f"{'':4} {'action sum':<36} {mt:8.3f} {pt:8.3f} {pt/mt if mt else 0:7.2f}x"
    )
    lines.append(
        f"{'':4} {'process wall':<36} {ml['wall_s']:8.3f} {py['wall_s']:8.3f} "
        f"{py['wall_s']/ml['wall_s'] if ml['wall_s'] else 0:7.2f}x"
    )
    if ml.get("matlab_version"):
        lines.append(f"MATLAB: {ml['matlab_version']}  ({ml.get('computer','')})")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="*", default=DEFAULT)
    p.add_argument("--python-only", action="store_true")
    p.add_argument("--matlab-only", action="store_true")
    p.add_argument("--reuse-results", action="store_true", help="use timings stored in matlab_reference/results/*.mat")
    args = p.parse_args(argv)

    outdir = ROOT / "build" / "bench"
    outdir.mkdir(parents=True, exist_ok=True)
    report_parts = [
        "BasicGDIC wall-clock bench — Python vs MATLAB R2025b",
        f"scenarios: {', '.join(args.names)}",
        "",
    ]
    summary_rows = []

    py_results: dict[str, dict] = {}
    ml_results: dict[str, dict] = {}

    if not args.matlab_only:
        for name in args.names:
            print(f"\n----- python {name} -----", flush=True)
            py_results[name] = run_python(name)
            (outdir / f"{name}_py.json").write_text(json.dumps(py_results[name], indent=2))

    if not args.python_only:
        if args.reuse_results:
            for name in args.names:
                ml_results[name] = load_matlab_result(name)
                (outdir / f"{name}_ml.json").write_text(json.dumps(ml_results[name], indent=2))
        else:
            print("\n----- matlab batch -----", flush=True)
            ml_results = run_matlab_batch(args.names, outdir)
            for name, ml in ml_results.items():
                (outdir / f"{name}_ml.json").write_text(json.dumps(ml, indent=2))

    for name in args.names:
        py, ml = py_results.get(name), ml_results.get(name)
        if py and ml:
            block = compare(name, py, ml)
            print(block, flush=True)
            report_parts.append(block)
            summary_rows.append(
                (
                    name,
                    sum(ml["timing"]),
                    sum(py["timing"]),
                    sum(py["timing"]) / sum(ml["timing"]) if sum(ml["timing"]) else 0,
                )
            )

    if summary_rows:
        report_parts.append("Summary (action-sum seconds; ratio = Python/MATLAB)")
        report_parts.append(f"{'scenario':<22} {'MATLAB':>8} {'Python':>8} {'ratio':>7}")
        report_parts.append("-" * 48)
        for name, mt, pt, r in summary_rows:
            report_parts.append(f"{name:<22} {mt:8.2f} {pt:8.2f} {r:7.2f}x")
        mt = sum(r[1] for r in summary_rows)
        pt = sum(r[2] for r in summary_rows)
        report_parts.append("-" * 48)
        report_parts.append(f"{'TOTAL':<22} {mt:8.2f} {pt:8.2f} {pt/mt if mt else 0:7.2f}x")
        report_parts.append("")
        report_parts.append(
            "Notes: compared numbers are per-action sums (GUI callbacks), not "
            "MATLAB -batch process startup. Ratio > 1 means Python is slower."
        )

    text = "\n".join(report_parts) + "\n"
    report = ROOT / "build" / "bench_report.txt"
    report.write_text(text)
    print(text)
    print(f"wrote {report}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
