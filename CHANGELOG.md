# Changelog

## 0.1.0 — initial release

- `@watch` decorator with live TUI dashboard for sync, async and generator functions.
- `watchterm run script.py` / `watchterm run -m pkg.module` CLI.
- Live resource dashboard: CPU %, RSS memory, sparklines, color-coded alerts.
- Bottleneck heatmap: per-line wall time via `sys.settrace` for your own files.
- Memory growth per line via `tracemalloc` snapshots.
- Function call counter with min / avg / max latency and error counts.
- Summary report on exit (also on Ctrl+C) with JSON / CSV export.
- Graceful headless mode for CI, pipes and non-TTY environments.
