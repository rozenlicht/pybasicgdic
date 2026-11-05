# Changelog

All notable changes to PyBasicGDIC are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/), versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [2.0.0] - 2026-10-21

### Added
- Python/Qt reconstruction of MATLAB BasicGDIC 1.0 with MATLAB R2025b parity
  (55/55 scripted scenarios, 14,421 checks).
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

