"""Run scenarios in Python and compare them with the MATLAB reference results
(matlab_reference/results/<name>.mat).

usage: python tools/compare_with_matlab.py [name ...] [--cached] [--all] [--ok]
"""

from __future__ import annotations

import pickle
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from basicgdic.compare import compare  # noqa: E402
from basicgdic.scenario import run_scenario  # noqa: E402


def run(name, cached=False, show_ok=False):
    cache = ROOT / "build" / "matlab_comparison" / f"{name}.pkl"
    cache.parent.mkdir(parents=True, exist_ok=True)
    if cached and cache.exists():
        D, ui, log = _unpack(pickle.loads(cache.read_bytes()))
    else:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            s, _ = run_scenario(ROOT / "examples" / "scenarios" / f"{name}.json")
        D, ui, log = s.D, s.ui, s.dialogs.log
        cache.write_bytes(pickle.dumps({"D": D, "ui": ui, "log": log}))
    reference = ROOT / "matlab_reference" / "results" / f"{name}.mat"
    if not reference.exists():
        print(f"===== {name}: no MATLAB reference result")
        return True
    import json

    acts = json.loads((ROOT / "examples" / "scenarios" / f"{name}.json").read_text())["actions"]
    sd = [a["straindef"] for a in acts if a["op"] == "rescompute"]
    rep = compare(D, str(reference), straindef=sd[-1] if sd else None, ui=ui, log=log)
    print(f"===== {name}")
    print(rep.summary(show_ok=show_ok))
    return not rep.failures


def _unpack(obj):
    if isinstance(obj, dict) and "D" in obj and "ui" in obj:
        return obj["D"], obj["ui"], obj["log"]
    return obj, None, None


def main(argv):
    cached = "--cached" in argv
    show_ok = "--ok" in argv
    names = [a for a in argv if not a.startswith("--")]
    if "--all" in argv or not names:
        names = sorted(p.stem for p in (ROOT / "examples" / "scenarios").glob("*.json"))
    ok = all([run(n, cached, show_ok) for n in names])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
