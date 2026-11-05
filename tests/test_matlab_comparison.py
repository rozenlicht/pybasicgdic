"""Every scenario must reproduce the MATLAB reference result
(matlab_reference/results/<name>.mat)."""

import json
import warnings
from pathlib import Path

import pytest

from basicgdic.compare import compare
from basicgdic.scenario import run_scenario

ROOT = Path(__file__).resolve().parents[1]
SCEN = sorted(p.stem for p in (ROOT / "examples" / "scenarios").glob("*.json"))


@pytest.mark.slow
@pytest.mark.parametrize("name", SCEN)
def test_scenario_matches_matlab(name):
    reference = ROOT / "matlab_reference" / "results" / f"{name}.mat"
    if not reference.exists():
        pytest.skip("no MATLAB reference result")
    sc = json.loads((ROOT / "examples" / "scenarios" / f"{name}.json").read_text())
    sd = [a["straindef"] for a in sc["actions"] if a["op"] == "rescompute"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        s, _ = run_scenario(ROOT / "examples" / "scenarios" / f"{name}.json", verbose=False)
    rep = compare(s.D, str(reference), straindef=sd[-1] if sd else None, ui=s.ui, log=s.dialogs.log)
    assert not rep.failures, rep.summary()
