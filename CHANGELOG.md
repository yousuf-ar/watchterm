# Changelog

## 0.1.1 — PyPI publishing

- PyPI-ready packaging: tagging `v0.1.1` (or later) publishes automatically so `pip install watchterm` works.
- New release workflow: builds sdist + wheel, runs `twine check`, smoke-tests the built wheel on Linux / macOS / Windows (Python 3.9 & 3.13) before publishing.
- Publishing uses PyPI Trusted Publishing (OIDC) — no API tokens stored in the repo; TestPyPI can be triggered manually first to validate metadata.
- `pyproject.toml` now reads the version dynamically from `watchterm/_version.py` (single source of truth), and the release workflow rejects `v*` tags that do not match it.
- `docs/RELEASING.md` documents the one-time trusted-publisher setup and the release checklist.

## 0.1.0 — initial release

- `@watch` decorator with live TUI dashboard for sync, async and generator functions.
- `watchterm run script.py` / `watchterm run -m pkg.module` CLI.
- Live resource dashboard: CPU %, RSS memory, sparklines, color-coded alerts.
- Bottleneck heatmap: per-line wall time via `sys.settrace` for your own files.
- Memory growth per line via `tracemalloc` snapshots.
- Function call counter with min / avg / max latency and error counts.
- Summary report on exit (also on Ctrl+C) with JSON / CSV export.
- Graceful headless mode for CI, pipes and non-TTY environments.
