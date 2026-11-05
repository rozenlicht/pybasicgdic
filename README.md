# PyBasicGDIC

**PyBasicGDIC** is a cross-platform Python/Qt port of
[BasicGDIC](https://github.com/Jann5s/BasicGDIC), the MATLAB graphical user
interface for 2D **global digital image correlation (GDIC)** originally
written by **Jan Neggers** (© 2017, BSD 2-Clause).

> Original code in MATLAB by Jan Neggers. Ported to Python by Bart Verhaegh.
> Please cite the underlying methods — see [CITATION.cff](CITATION.cff) or
> the startup dialog in the app.

Unlike local (subset-based) DIC packages, BasicGDIC minimises image
residuals **globally** over the whole region of interest, with a choice of
basis functions (polynomial, harmonic, Zernike, B-spline and FEM
T3/T6/Q4/Q8 meshes). The Python port reproduces the MATLAB R2025b
behaviour — GUI layout, dialogs, `.mat` (v7.3) save/load and numerical
results — validated against MATLAB oracle runs (55/55 scenarios,
14,421 checks).

## Download

Pre-built apps are attached to each
[GitHub Release](https://github.com/rozenlicht/pybasicgdic/releases):

| Platform | Artefact |
|---|---|
| macOS (Apple Silicon, arm64) | `PyBasicGDIC-<version>-macos-arm64.dmg` |
| Windows (x64) | `PyBasicGDIC-<version>-windows-x64.zip` |
| Python wheel / sdist | `pybasicgdic-<version>.whl` / `.tar.gz` |

Release builds are Developer ID signed and notarized when the
maintainer's signing secrets are configured (see
[packaging/SIGNING.md](packaging/SIGNING.md)); unsigned local builds
need right-click → **Open** on first launch.

## Install from source

Requires Python ≥ 3.10.

```bash
git clone https://github.com/rozenlicht/pybasicgdic.git PyBasicGDIC
cd PyBasicGDIC
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
basicgdic                        # or: pybasicgdic
```

Headless mode mirrors `basicgdic(inputfile, outputfile)`:

```bash
basicgdic input.mat output.mat
```

Test images live in `examples/data/` (`affine`, `translation`,
`brightness`, `quadratic`, `al`).

### Desktop shortcut (optional)

```bash
python tools/install_desktop_shortcut.py
```

Creates `~/Applications/PyBasicGDIC.app` (macOS), a freedesktop entry
(Linux), or a Desktop shortcut (Windows), using the bundled icon pack.

## Development

```bash
pip install -e ".[dev]"
pytest -m "not slow"             # fast suite (no MATLAB goldens needed)
ruff check src tests tools
```

The full parity suite (`pytest -m slow`, `tools/parity.py --all`)
compares against MATLAB golden files in `golden/*.mat`. Those binaries
are **not** in git (676 MB); regenerate them with MATLAB R2025b via
`oracle/run_bg.m`, or download them from a release asset. Scenario
definitions in `examples/scenarios/` are the source of truth, and the
upstream MATLAB tree is preserved in `vendor/BasicGDIC-master/`.

Performance notes and the parity report live in `tools/bench.py` and
in the release assets.

## Repository layout

```
src/basicgdic/     Python package (GUI, correlation engine, MAT I/O)
examples/          Synthetic test images + scripted scenarios
oracle/            MATLAB drivers that produce golden outputs
vendor/            Upstream BasicGDIC MATLAB sources (reference)
tests/             pytest suites (fast + slow parity)
tools/             Parity, bench, GUI smoke and packaging helpers
packaging/         PyInstaller spec for desktop builds
.github/workflows/ CI + release packaging
```

## Releases

Every push to `main` is tested, packaged for macOS (Apple Silicon) and
Windows, tagged with the next patch version (e.g. `v2.0.1`), and
published as a GitHub Release with the artefacts above. See
[CHANGELOG.md](CHANGELOG.md).

## Licence & attribution

BSD 2-Clause. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
Copyright © 2017 Jan Neggers (original MATLAB code);
© 2026 Bart Verhaegh (Python port).
