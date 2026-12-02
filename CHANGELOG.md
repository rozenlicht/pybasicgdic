# Changelog

All notable changes to PyBasicGDIC are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/), versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- Repository layout: the original MATLAB program, the scripts that run it
  and its saved results now live together under `matlab_reference/`
  (previously `vendor/`, `oracle/` and `golden/`). Comparison tools were
  renamed to `tools/compare_with_matlab.py` and
  `tools/compare_headless_with_matlab.py`.

### Fixed
- `mpmath` is now declared as a dependency; it is needed by the
  MATLAB-exact `cos`/`sin` for very large arguments and was missing from
  clean installs.

## [2.3.2] - 2026-12-02

### Fixed
- Positioning a mask, a region, or an initial-guess point shows a crosshair.
  The waiting cursor comes back once the click is finished.
- Open dialogs list every file of that type. A saved state no longer has to
  be named basicgdic.mat, and a mask, guess, or basis no longer has to use
  the default file name.

## [2.3.1] - 2026-12-02

### Fixed
- The Mac app opens on macOS 12.3 and later. PySide 6.12 was built for macOS 26 only, so older Macs reported that PyBasicGDIC could not be opened.
- The Windows app opens when the system code page is not UTF-8. The layout file is UTF-8, and a Traditional Chinese Windows read it as cp950.

## [2.3.0] - 2026-12-02

### Added
- Pattern evaluation shows a progress bar, and says how to stop it.
- Escape cancels the rectangle, or stops the evaluation. It also stops on its own after 120 seconds.
- A short initial guess now explains itself: the polynomial is only a smooth start, and the correlation still runs.

### Fixed
- Evaluating a pattern no longer leaves the window stuck after the double-click. The spline extrapolates off the grid, as MATLAB does, and a failure shows a dialog and turns the controls back on.

## [2.2.0] - 2026-12-01

### Added
- Intel Mac disk image (`macos-x86_64`), Developer ID signed and
  notarized the same way as the Apple Silicon build.

## [2.1.0] - 2026-12-01

### Changed
- The window can be resized and shown full screen. Fonts stay at their
  design size, so the extra pixels go to the plots and controls.
- DIC steps 1 and 2 start off. Their fields stay disabled after a
  correlation, and they are drawn gray.
- The basis soften and alpha sliders are labelled.

### Fixed
- The slider under a plot updates the frame or basis function as the
  thumb moves.

## [2.0.0] - 2026-10-21

### Added
- Python/Qt reconstruction of MATLAB BasicGDIC 1.0, matching MATLAB R2025b
  on 55 scripted test cases (14,421 checks).
- Startup citation dialog crediting Jan Neggers, with DOI links.
- Results colour limits autoscale across all frames, plus an **auto** button.
- `L memory` (Mem. save) control with descriptive labels and tooltip.
- Multi-size application icon pack (PNG/ICO/ICNS) and desktop shortcut installer.
- GitHub Actions CI and packaging for macOS (Apple Silicon) and Windows,
  with automatic version tagging on every push to `main`.

### Changed
- Application display name is now **PyBasicGDIC** (package/CLI remain
  `basicgdic` for compatibility).
- GUI forced to light mode.

