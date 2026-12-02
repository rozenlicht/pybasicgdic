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
results — checked against the original MATLAB program on 55 scripted
test cases (14,421 individual checks, all passing).

## Download

Pre-built apps are attached to each
[GitHub Release](https://github.com/rozenlicht/pybasicgdic/releases):

| Platform | Artefact |
|---|---|
| macOS (Apple Silicon, arm64) | `PyBasicGDIC-<version>-macos-arm64.dmg` |
| macOS (Intel, x86_64) | `PyBasicGDIC-<version>-macos-x86_64.dmg` |
| Windows (x64) | `PyBasicGDIC-<version>-windows-x64.zip` |
| Python wheel / sdist | `pybasicgdic-<version>.whl` / `.tar.gz` |

The Mac app needs macOS 12.3 or later.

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
pytest -m "not slow"             # fast suite (no MATLAB needed)
ruff check src tests tools
```

### Checking against the original MATLAB program

Each test case in `examples/scenarios/` is a JSON script of GUI steps
(load these images, set this region, press this button). The original
MATLAB program runs the same steps and its output is saved under
`matlab_reference/results/`; the Python port must reproduce it:

```bash
pytest -m slow                           # all test cases
python tools/compare_with_matlab.py affine_poly   # one, with a detailed report
```

The MATLAB result files are **not** in git (676 MB). Regenerate them
with MATLAB R2025b (see [matlab_reference/README.md](matlab_reference/README.md))
or download them from a release asset; without them the slow tests skip.
`tools/bench.py` compares run times between the two programs.

## Repository layout

```
src/basicgdic/        Python package (GUI, correlation engine, MAT I/O)
examples/data/        Test images
examples/scenarios/   Scripted test cases shared by Python and MATLAB
matlab_reference/     The original MATLAB program, the scripts that run it,
                      and its saved results (see its README)
tests/                pytest suites (fast + slow MATLAB comparison)
tools/                MATLAB comparison, benchmark, GUI smoke test, helpers
packaging/            PyInstaller spec and signing for desktop builds
.github/workflows/    CI + release packaging
```

## Releases

Every push to `main` is tested, packaged for macOS (Apple Silicon and
Intel) and Windows, tagged with the next patch version (e.g. `v2.0.1`), and
published as a GitHub Release with the artefacts above. See
[CHANGELOG.md](CHANGELOG.md).

## Licence & attribution

BSD 2-Clause. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
Copyright © 2017 Jan Neggers (original MATLAB code);
© 2026 Bart Verhaegh (Python port).
