# watchterm

[![CI](https://github.com/yousuf-ar/watchterm/actions/workflows/ci.yml/badge.svg)](https://github.com/yousuf-ar/watchterm/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Real-time, zero-configuration performance monitoring for Python, right inside your terminal.**

Add a single decorator to any function — or run any script through the CLI — and watchterm opens a
live Terminal User Interface showing CPU usage, memory allocation and per-line bottlenecks while
your code runs. When it finishes (or you press Ctrl+C) you get a clean, shareable summary report
that exports to JSON or CSV.

```
pip install watchterm
```

---

## Why?

Traditional Python profiling tools have real usability problems:

- **Complex setup** — cProfile, memory_profiler and friends need boilerplate code, external
  servers or generate massive log files.
- **Static, unreadable output** — dense text tables dumped *after* the program ends make it hard
  to spot a memory leak or a CPU spike *while it happens*.
- **Heavy overhead** — many APM tools are paid, heavy, or built for production servers rather
  than quick local debugging.

watchterm trades enterprise features for immediacy: one import, one decorator, one live dashboard.

## Quickstart

### 1. Decorate any function

```python
from watchterm import watch

@watch
def my_pipeline():
    ...  # a live dashboard opens while this runs

@watch(interval=0.5, export="report.json", heatmap=False)
def transform(rows):
    ...  # parameters are optional
```

```bash
python my_script.py
```

While `my_pipeline()` runs, watchterm renders a live dashboard; when it returns, a summary report
is printed and (if `export=` was given) written to disk.

### 2. Or monitor a whole script from the CLI

```bash
watchterm run my_script.py --export report.json
watchterm run --interval 0.5 -m mypkg.benchmark
```

Everything after the script path that is not a watchterm option is forwarded to the script, exactly
like `python my_script.py <args>`.

## The live dashboard

```
╭──────────────────────────────────────────────────────────────────────────────────────╮
│  watchterm   demo_pipeline.py   pid 2690   up 00:01   CPU 45.8% ●   MEM 60.9 MB (+31.6 MB) ● │
╰──────────────────────────────────────────────────────────────────────────────────────╯
╭─────────────────────── Resources ───────────────────────╮╭───────── Watched functions ────────────╮
│ CPU  ▁█▁▁▁▂▄  45.8% (avg 22.4%)                         ││ function      calls    avg      max    │
│ MEM  ▁██████  60.9 MB (peak 60.9 MB)                    ││ stage.transform 1  1.00 s  1.00 s      │
│ samples 7 @ 0.20s · 2 cores · heap 13.0 MB              ││ stage.load       1  268.2 ms 268.2 ms  │
╰─────────────────────────────────────────────────────────╯╰────────────────────────────────────────╯
╭────────── Bottleneck heatmap — slowest lines ───────────╮╭─────────── Memory growth by line ──────╮
│ line                  time    hits  share               ││ line              growth               │
│ pipeline.py:25   800.1 ms       1  █████░░░  63%        ││ pipeline.py:15   12.8 MB  ████████    │
│ pipeline.py:20   268.1 ms  60,001  ██░░░░░░  21%        ││ pipeline.py:23   1.5 MB   █░░░░░░░    │
╰─────────────────────────────────────────────────────────╯╰────────────────────────────────────────╯
```

- **Resources** — CPU % and RSS memory sparklines with color-coded alerts
  (green → yellow at 60% CPU / 10% memory growth → red at 85% / 25%).
- **Watched functions** — call counter with min / avg / max latency for every `@watch` function.
- **Bottleneck heatmap** — the exact lines of *your* code consuming the most wall time.
- **Memory growth** — the lines allocating the most memory (peak observed), great for finding leaks.

See `docs/dashboard_preview.txt` for a full-size example frame and `docs/sample_report.txt` for a
real end-of-session report.

## The summary report

Every session ends with a rendered summary — including when the script crashes or you press
**Ctrl+C**:

```
───────────────────── watchterm summary — demo_pipeline.py ─────────────────────
    elapsed  3.67 s
        cpu  avg 76.6%  (87.5% of one core avg)
     memory  peak 134.7 MB  ·  growth +105.6 MB
python heap  current 315.0 KB · peak 44.6 MB (traced by tracemalloc)
                               Watched functions
  function    module    calls    total     avg      min      max   errors
  aggregate   __main__     1    1.52 s   1.52 s   1.52 s   1.52 s
  transform   __main__     1    1.00 s   1.00 s   1.00 s   1.00 s
  load        __main__     1   954.1 ms  954.1 ms 954.1 ms 954.1 ms
```

### Export formats

| Format | How | Contents |
| --- | --- | --- |
| JSON | `--export report.json` (or `export="report.json"` on the decorator) | meta, overall metrics, function stats, hot lines (time + memory), source snippets |
| CSV | `--export report.csv` | one flat table: `section,name,file,line,calls,total_s,avg_s,min_s,max_s,errors,share_pct,value_bytes,source` |

## CLI reference

```
watchterm run <script.py | -m module> [script args...] [options]

  --interval SECONDS   sampling interval (default 0.25)
  --no-heatmap         disable per-line time tracing
  --no-mem             disable tracemalloc tracking
  --no-children        do not sum CPU/memory of child processes
  --no-ui              headless mode (no dashboard, summary only)
  --export FILE        write the summary to .json or .csv
```

watchterm recognizes its own flags on either side of the script path; unknown flags are forwarded
to the script. Use ` -- ` to forward flags that clash with watchterm's own:

```bash
watchterm run my_script.py -- --export value-meant-for-the-script
```

## Profiling pytest

When pytest and watchterm are installed in the same environment, opt in to one
CPU and memory report for the whole test session:

```bash
pytest --watchterm
pytest --watchterm-export=report.json
pytest -s --watchterm
```

Exporting also enables monitoring. With pytest's default output capture,
watchterm skips the live dashboard and prints the summary at the end. Use
`-s` with an interactive terminal for the live dashboard. Functions already
decorated with `@watch` appear in the session's function statistics.

## Decorator API

```python
@watch(
    interval=0.25,       # sampling interval for the dashboard
    heatmap=True,        # per-line wall-time tracing of this function's file
    trace_mem=True,      # tracemalloc heap numbers + per-line growth
    ui=None,             # True forces dashboard / False disables / None auto
    export=None,         # ".json"/".csv" path written when the call returns
    label=None,          # display name (defaults to the qualified function name)
    heatmap_files=None,  # extra files to trace
)
```

Works on plain functions, `async def` functions and generators. Nested watched functions record
into the outermost session instead of opening their own dashboard.

You can also open a session manually around any block of code:

```python
from watchterm import WatchSession

with WatchSession(label="data job", export="job.json"):
    run_everything()
```

## Examples

```bash
git clone https://github.com/yousuf-ar/watchterm && cd watchterm
pip install -e .

python examples/demo_basic.py       # decorator quickstart
python examples/demo_leak.py        # watch a 20 MB leak get pinned to one line
watchterm run examples/demo_pipeline.py --export pipeline_report.json
```

## How it works

| Concern | Mechanism |
| --- | --- |
| CPU / RAM sampling | a daemon thread polls `psutil.Process` (children summed optionally); the interpreter is never blocked |
| Memory numbers | `tracemalloc` heap current/peak plus snapshot diffs against a session baseline |
| Per-line memory | `tracemalloc` snapshot `compare_to(..., "lineno")`, throttled to one snapshot every 2 s, keeping the *peak* growth per line so transient allocations still show |
| Per-line time | `sys.settrace` on the running thread, restricted to your own files — library code stays untraced and fast; time inside libraries is attributed to the calling line |
| Live UI | [`rich`](https://github.com/Textualize/rich) `Live` layout rebuilt each tick from immutable snapshots, so the sampler thread and the render thread never fight over state |
| Session safety | one process-wide owner per exclusive hook (dashboard, settrace, tracemalloc); extra sessions degrade gracefully to metrics-only mode |
| Headless mode | when stdout is not a TTY (CI, pipes, `--no-ui`) watchterm skips the dashboard and still prints/exports the full summary |

**Overhead:** the psutil sampler costs a few CPU-seconds per minute of wall time regardless of
program size. Line tracing adds roughly 1–3 µs per executed line of *your* files only.
`tracemalloc` slows allocations by ~2x while enabled; disable it with `trace_mem=False` /
`--no-mem` for allocation-heavy benchmarks.

## Limitations

- Line tracing covers the main thread only (worker threads are not traced in this version).
- Per-line memory attribution uses one stack frame; allocations made by a library on behalf of
  your line are attributed to the library's line, not yours.
- The dashboard assumes a reasonably modern terminal (Windows Terminal, iTerm2, tmux, GNOME
  Terminal, etc.). Without a TTY it degrades gracefully.
- `@watch` opens a session per top-level call; for long-lived request handlers prefer the CLI or
  a manual `WatchSession` around warm-up.

## Roadmap

- Flamegraph-style nested timeline from the line trace
- Async task tracking (asyncio task-level latency)
- Thread-aware line tracing opt-in
- Streaming reports to a local web view
- Pytest plugin (`pytest --watch`)

## Development

```bash
pip install -e ".[dev]"
pytest            # 25 tests: tracker, sparklines, decorator, line trace, memory, CLI
```

Project layout:

```
watchterm/
├── core/        metrics.py (psutil sampler) · tracker.py (call stats)
│                memory.py (tracemalloc) · linetrace.py (sys.settrace)
├── ui/          sparkline.py · dashboard.py (rich Live layout)
├── context.py   WatchSession: hook ownership + orchestration
├── watch.py     the @watch decorator
├── cli.py       `watchterm run ...`
└── report.py    summary rendering + JSON/CSV export
```

## License

MIT — see [LICENSE](LICENSE).
