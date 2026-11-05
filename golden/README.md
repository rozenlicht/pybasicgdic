# MATLAB golden outputs

This folder holds reference outputs (`<scenario>.mat`) produced
by running the original MATLAB BasicGDIC (R2025b) on the scenarios in
`../examples/scenarios/`, via `../oracle/run_bg.m`.

The `.mat` files (~676 MB in total) and MATLAB run logs are intentionally
**not** committed to git. Without them, the slow parity tests skip
automatically.

To regenerate locally (MATLAB R2025b + the vendored sources in
`../vendor/BasicGDIC-master/`):

```matlab
addpath ../oracle
run_bg({'affine_poly'})   % or a cell array of scenario names
```

Place the generated files here, then run:

```bash
.venv/bin/python tools/parity.py --all
```
