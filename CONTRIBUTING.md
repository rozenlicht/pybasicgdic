# Contributing to PyBasicGDIC

Thanks for helping improve the Python port of BasicGDIC!

## Ground rules

- PyBasicGDIC aims to stay behaviour-compatible with the MATLAB original
  by Jan Neggers. Changes that intentionally diverge from MATLAB (UX
  improvements, performance work) are welcome, but please call them out
  in the pull request and update the parity notes if numerics change.
- Keep the BSD 2-Clause licence and the Jan Neggers attribution intact.

## Development setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Checks before opening a PR

```bash
ruff check src tests tools
pytest -m "not slow"
```

If you have MATLAB R2025b available, also run the parity suite for the
scenarios you touched:

```bash
python tools/parity.py <scenario>   # needs golden/<scenario>.mat
```

Golden `.mat` files are not stored in git (too large). Regenerate them
with `oracle/run_bg.m` (see `oracle/bgdic_source.m`).

## Pull requests

- One topic per PR; describe the MATLAB behaviour you matched or the
  deliberate divergence.
- Add or update scenario JSONs in `examples/scenarios/` for new GUI flows.
- Update `CHANGELOG.md` under *Unreleased*.

## Releases

Merging to `main` automatically tests, packages (macOS arm64 + Windows),
bumps the patch tag, and publishes a GitHub Release. Maintainers only
need to bump `version` in `pyproject.toml` for minor/major releases.
