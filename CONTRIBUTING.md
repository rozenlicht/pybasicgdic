# Contributing to PyBasicGDIC

Thanks for helping improve the Python port of BasicGDIC!

## Ground rules

- PyBasicGDIC aims to stay behaviour-compatible with the MATLAB original
  by Jan Neggers. Changes that intentionally diverge from MATLAB (UX
  improvements, performance work) are welcome, but please call them out
  in the pull request and note it if numerical results change.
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

If you have MATLAB R2025b available, also compare the scenarios you
touched with the original program:

```bash
python tools/compare_with_matlab.py <scenario>   # needs matlab_reference/results/<scenario>.mat
```

The MATLAB result files are not stored in git (too large). Regenerate
them with `matlab_reference/scripts/make_results.m`; see
[matlab_reference/README.md](matlab_reference/README.md).

## Pull requests

- One topic per PR; describe the MATLAB behaviour you matched or the
  deliberate divergence.
- Add or update scenario JSONs in `examples/scenarios/` for new GUI flows.
- Update `CHANGELOG.md` under *Unreleased*.

## Releases

Merging to `main` automatically tests, packages (macOS arm64, macOS Intel, and Windows),
bumps the patch tag, and publishes a GitHub Release. Maintainers only
need to bump `version` in `pyproject.toml` for minor/major releases.
