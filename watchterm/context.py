"""WatchSession: the runtime heart of watchterm.

Orchestrates the psutil sampler, the tracemalloc tracker, the sys.settrace
line profiler and the live rich dashboard, then prints/exports a summary
report when the block ends — including on Ctrl+C or script errors.

Only one session per process may own the interactive dashboard, the line
tracer and tracemalloc. Additional sessions degrade gracefully to metrics-only
mode so nested or threaded usage never corrupts the terminal.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from rich.console import Console
from rich.live import Live
from rich.markup import escape

from .core.linetrace import LineProfiler
from .core.memory import MemoryTracker
from .core.metrics import SystemMonitor
from .core.tracker import CallTracker, GLOBAL_TRACKER
from .report import Report
from .ui.dashboard import Dashboard

TOP_FUNCS = 6
TOP_LINES = 5

_PKG_DIR = os.path.dirname(os.path.abspath(__file__))


class _TLS(threading.local):
    def __init__(self) -> None:
        self.session: Optional["WatchSession"] = None


_tls = _TLS()


def current_session() -> Optional["WatchSession"]:
    """The WatchSession active on the current thread, if any."""
    return _tls.session


def set_current_session(session: Optional["WatchSession"]) -> None:
    """Bind/unbind the thread-local active session (used by the CLI too)."""
    _tls.session = session


_HOOK_LOCK = threading.Lock()
_ui_owner: Optional["WatchSession"] = None
_trace_owner: Optional["WatchSession"] = None
_mem_owner: Optional["WatchSession"] = None


def infer_user_files() -> List[str]:
    """Best-effort guess of the user's file: first stack frame outside watchterm."""
    import inspect

    frame = inspect.currentframe()
    try:
        while frame is not None:
            filename = frame.f_code.co_filename
            if filename and not filename.startswith(_PKG_DIR) and filename != "<string>":
                return [filename]
            frame = frame.f_back
    finally:
        del frame
    return []


class WatchSession:
    """Context manager that monitors CPU/memory, renders the live dashboard
    and prints/exports a summary report when the block ends.

    Args:
        label: Display name shown in the dashboard and report header.
        interval: Sampling interval in seconds (>= 0.05).
        heatmap: Enable per-line wall-time tracing of your own files.
        trace_mem: Enable tracemalloc headline numbers and per-line growth.
        ui: ``True`` forces the dashboard, ``False`` disables it, ``None`` (the
            default) auto-enables it when stdout is a TTY and this session can
            own it.
        export: Optional ``.json`` or ``.csv`` path written at session end.
        heatmap_files: Files to trace; defaults to the caller's own file.
        max_points: Rolling window size for the sparkline series.
        include_children: Also sum CPU/memory of child processes.
    """

    def __init__(
        self,
        label: str = "watchterm",
        interval: float = 0.25,
        heatmap: bool = True,
        trace_mem: bool = True,
        ui: Optional[bool] = None,
        export: Optional[str] = None,
        heatmap_files: Optional[Sequence[str]] = None,
        max_points: int = 600,
        include_children: bool = True,
        console: Optional[Any] = None,
    ) -> None:
        self.label = label
        self.interval = max(0.05, float(interval))
        self.heatmap_requested = bool(heatmap)
        self.trace_mem_requested = bool(trace_mem)
        self.ui_requested = ui
        self.export = export
        self.heatmap_files = list(heatmap_files) if heatmap_files else None
        self.max_points = max_points
        self.include_children = include_children
        self.console = console  # rich Console override (testing/embedding)

        self.tracker: CallTracker = GLOBAL_TRACKER
        self.monitor: Optional[SystemMonitor] = None
        self.line_profiler: Optional[LineProfiler] = None
        self.mem_tracker: Optional[MemoryTracker] = None
        self.dashboard: Optional[Dashboard] = None
        self.live = None

        self.t0: float = 0.0
        self.started_at: str = ""
        self.elapsed: float = 0.0
        self.interrupted: bool = False
        self.owns_ui = False
        self.owns_trace = False
        self.owns_mem = False
        self.export_path: Optional[str] = None
        self._tls_set = False

    # -- context manager -------------------------------------------------------
    def __enter__(self) -> "WatchSession":
        self.t0 = time.perf_counter()
        self.started_at = datetime.now().astimezone().isoformat(timespec="seconds")

        self._tls_set = current_session() is None
        if self._tls_set:
            set_current_session(self)

        global _ui_owner, _trace_owner, _mem_owner
        with _HOOK_LOCK:
            self.owns_ui = _ui_owner is None
            want_trace = self.heatmap_requested and _trace_owner is None
            want_mem = self.trace_mem_requested and _mem_owner is None
            if self.owns_ui:
                _ui_owner = self
            if want_trace:
                _trace_owner = self
            if want_mem:
                _mem_owner = self
        self.owns_trace = want_trace
        self.owns_mem = want_mem

        self.monitor = SystemMonitor(
            interval=self.interval,
            max_points=self.max_points,
            include_children=self.include_children,
            on_sample=self._on_sample,
        )
        self.monitor.start()

        if self.owns_mem:
            self.mem_tracker = MemoryTracker()
            self.mem_tracker.start()

        if self.owns_trace:
            files = self.heatmap_files or infer_user_files()
            profiler = LineProfiler(files)
            profiler.start()
            if profiler.active:
                self.line_profiler = profiler

        self._start_ui()
        if self.live is None and self.ui_requested is not False and self.owns_ui:
            (self.console or Console()).print(
                f"[dim]watchterm: monitoring [bold]{escape(str(self.label))}[/] "
                f"(headless — no TTY; summary on exit)[/]"
            )
        return self

    def _on_sample(self) -> None:
        """Called by the sampler thread each tick; keeps memory peaks fresh."""
        if self.mem_tracker is not None:
            try:
                self.mem_tracker.poll()
            except Exception:
                pass

    def _start_ui(self) -> None:
        try:
            is_tty = sys.stdout.isatty()
        except Exception:
            is_tty = False
        enabled = (self.ui_requested is True) or (
            self.ui_requested is None and self.owns_ui and is_tty
        )
        if not enabled or not self.owns_ui:
            return
        try:
            self.dashboard = Dashboard(self)
            self.live = Live(
                self.dashboard,
                refresh_per_second=max(2.0, 1.0 / self.interval),
                screen=False,
                console=self.console or Console(),
            )
            self.live.start()
        except Exception:
            import traceback

            Console(stderr=True).print("[dim]watchterm: dashboard unavailable:[/]")
            traceback.print_exc(file=sys.stderr)
            self.dashboard = None
            self.live = None

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.elapsed = time.perf_counter() - self.t0
        self.interrupted = exc_type is not None and issubclass(exc_type, KeyboardInterrupt)

        if self._tls_set:
            set_current_session(None)

        if self.line_profiler is not None:
            self.line_profiler.stop()
        if self.mem_tracker is not None:
            try:
                self.mem_tracker.refresh_now()
            except Exception:
                pass
            self.mem_tracker.stop()
        if self.monitor is not None:
            self.monitor.stop()
        if self.live is not None:
            try:
                self.live.stop()
            except Exception:
                pass
            self.live = None

        global _ui_owner, _trace_owner, _mem_owner
        with _HOOK_LOCK:
            if _ui_owner is self:
                _ui_owner = None
            if _trace_owner is self:
                _trace_owner = None
            if _mem_owner is self:
                _mem_owner = None

        self._emit_report()
        return False  # never suppress user exceptions

    def _emit_report(self) -> None:
        report = Report(self)
        try:
            report.render(self.console or Console())
        except Exception:
            import traceback

            Console(stderr=True).print(
                "[red]watchterm:[/] summary rendering failed:"
            )
            traceback.print_exc(file=sys.stderr)
        if self.export:
            try:
                self.export_path = report.save(self.export)
            except Exception as err:
                Console().print(
                    f"[red]watchterm:[/] could not write export file "
                    f"{self.export!r}: {err}"
                )

    # -- data for the dashboard ---------------------------------------------------
    def ui_snapshot(self) -> Dict[str, Any]:
        """Consistent view of session state for the dashboard render tick."""
        mon = self.monitor.snapshot() if self.monitor is not None else {}
        if self.mem_tracker is not None:
            self.mem_tracker.poll()
        return {
            "label": self.label,
            "pid": self.monitor.pid if self.monitor is not None else 0,
            "elapsed": time.perf_counter() - self.t0,
            "interval": self.interval,
            "cores": self.monitor.nproc if self.monitor is not None else 1,
            "samples": mon.get("count", 0),
            "cpu": mon.get("cpu", 0.0),
            "cpu_norm": mon.get("cpu_norm", 0.0),
            "avg_cpu": mon.get("avg_cpu", 0.0),
            "cpu_series": mon.get("cpu_series", []),
            "mem": mon.get("mem", 0.0),
            "peak_mem": mon.get("peak_mem", 0.0),
            "mem_growth": mon.get("mem_growth", 0.0),
            "mem_growth_pct": mon.get("mem_growth_pct", 0.0),
            "mem_series": mon.get("mem_series", []),
            "traced_current": self.mem_tracker.current_b if self.mem_tracker else None,
            "traced_peak": self.mem_tracker.peak_b if self.mem_tracker else None,
            "functions": self.tracker.all_stats()[:TOP_FUNCS],
            "hot_lines": self.line_profiler.top(TOP_LINES) if self.line_profiler else [],
            "mem_lines": (
                self.mem_tracker.growth_by_line(TOP_LINES, self.heatmap_files)
                if self.mem_tracker
                else []
            ),
        }
