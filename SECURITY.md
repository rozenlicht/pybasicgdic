# Security Policy

## Supported versions

Only the latest release of PyBasicGDIC is supported with security fixes.

## Reporting a vulnerability

Please **do not** open a public issue for security problems.
Use GitHub's private vulnerability reporting (Security → Report a
vulnerability) on this repository, or contact the maintainer listed in
`pyproject.toml`.

Include steps to reproduce, the affected version, and any relevant
sample files. We aim to acknowledge reports within one week.

## Scope notes

PyBasicGDIC reads image files and MATLAB `.mat` state files. Treat
`.mat` files from untrusted sources with care: loading them exercises
HDF5 and image parsers. The application does not execute code embedded
in input files.
