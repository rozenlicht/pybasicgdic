# MATLAB reference

PyBasicGDIC is a port of a MATLAB program. This folder holds everything
needed to check that the Python version behaves the same as the original.

```
matlab_reference/
  original/   The unmodified MATLAB BasicGDIC by Jan Neggers (read-only copy)
  scripts/    MATLAB scripts that run the original program on our test cases
  results/    What the original program produced, one .mat file per test case
```

## How the check works

1. A **test case** (a *scenario*) is a JSON file in `../examples/scenarios/`.
   It lists the images to load, the region of interest, the basis
   functions, and which buttons to press. There are 55 of them.
2. `scripts/make_results.m` opens the original MATLAB program, performs
   those steps, and saves the program state to `results/<scenario>.mat`.
   Pop-up dialogs are answered automatically by the stand-ins in
   `scripts/stubs/`.
3. The Python port performs the same steps and `tools/compare_with_matlab.py`
   compares its state with the saved MATLAB result. Counts, flags,
   strings, and indices must match exactly; floating-point values are
   reported by how far they differ.

## The results are not in git

The `.mat` files in `results/` total about 676 MB (one of them is 528 MB),
so only this README is committed. Without them:

- `pytest -m "not slow"` runs normally.
- The slow comparison tests (`pytest -m slow`) skip themselves.

## Regenerating the results

You need MATLAB R2025b. In MATLAB, from the repository root:

```matlab
addpath matlab_reference/scripts
make_results({'affine_poly'})     % one scenario, or a cell array of names
```

The results and a `.log` per scenario appear in `results/`. Then, from a
shell:

```bash
python tools/compare_with_matlab.py --all
```

## Other scripts

| Script | Purpose |
|---|---|
| `run_scenario.m` | Replay one scenario on the original program and save its state |
| `run_headless.m` | Same for the command-line (headless) mode of BasicGDIC |
| `dump_gui.m` | Export the original GUI layout (panels, controls, geometry) to JSON |
| `matlab_delaunay.m` | Reference Delaunay triangulations for `tools/cgal_validate.py` |
| `structdiff.m` | Print class/size differences between two MATLAB structs |
| `original_dir.m` | Location of the original program (override with `BGDIC_SOURCE`) |
