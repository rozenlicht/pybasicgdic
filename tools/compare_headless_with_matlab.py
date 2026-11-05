"""Headless mode comparison: run `basicgdic input output` (Python CLI) on the
input file that MATLAB's GUI saved, and compare the output file and the
console text with MATLAB's headless run
(matlab_reference/results/headless_<name>.mat).

usage: python tools/compare_headless_with_matlab.py [name]
"""

from __future__ import annotations

import io
import re
import sys
import tempfile
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from basicgdic import matio  # noqa: E402
from basicgdic.cli import headless  # noqa: E402
from basicgdic.compare import compare  # noqa: E402
from basicgdic.sections import conform_D  # noqa: E402


def _console(text, outputfile):
    lines = []
    for ln in text.splitlines():
        if not re.match(r"^\d\d:\d\d:\d\d, ", ln):
            continue
        ln = ln[10:]
        ln = ln.replace(outputfile, "<outputfile>")
        ln = re.sub(r"free memory:? \d+ Mb", "free memory XX Mb", ln)
        ln = re.sub(r"Current free memory \d+ Mb", "Current free memory XX Mb", ln)
        lines.append(ln)
    return lines


def main(name="affine"):
    reference = ROOT / "matlab_reference" / "results" / f"headless_{name}.mat"
    G = matio.loadmat(str(reference))
    run_info = G["oracle"]  # MATLAB-side run details (variable name kept for old files)
    infile = str(run_info["inputfile"])
    outfile = str(ROOT / "build" / "headless" / f"{name}_output_python.mat")
    buf = io.StringIO()
    work = tempfile.mkdtemp(prefix="bgdic_headless_")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        _, code = headless(infile, outfile, cwd=work, stream=buf)
    D = conform_D(matio.loadmat(outfile)["bgdic"])
    D["gui"]["stat"] = [s.replace(outfile, str(run_info["outputfile"])) for s in D["gui"]["stat"]]
    rep = compare(D, str(reference))
    want = _console(str(run_info["console"]), str(run_info["outputfile"]))
    got = _console(buf.getvalue(), outfile)
    ok_console = want == got
    detail = ""
    if not ok_console:
        for i, (a, b) in enumerate(zip(got, want)):
            if a != b:
                detail = f"line {i}: {a!r} vs {b!r}"
                break
        else:
            detail = f"{len(got)} vs {len(want)} lines"
    rep.add("headless console", "exact", ok_console, detail)
    print(f"===== headless {name} (exit code {code}; MATLAB R2025b itself stops at: {run_info.get('crash')!r})")
    print(rep.summary())
    return 0 if not rep.failures else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
