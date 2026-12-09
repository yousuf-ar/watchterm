"""Background system-metrics sampling built on psutil.

A daemon thread samples the watched process (and optionally its children) for
CPU percent and RSS memory at a fixed interval, keeping a bounded rolling
window that the dashboard and reports read from.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

try:
    import psutil
except ImportError:  # pragma: no cover - psutil is a hard dependency
    psutil = None  # type: ignore[assignment]


@dataclass
class Sample:
    """One metrics sample."""

    t: float
    cpu: float  # process CPU % summed across threads/children (may exceed 100)
    mem_mb: float  # RSS in MiB


class SystemMonitor:
    """Sample process CPU % and RSS memory in a background daemon thread."""

    def __init__(
        self,
        pid: Optional[int] = None,
        interval: float = 0.25,
        max_points: int = 600,
        include_children: bool = True,
        on_sample: Optional[Callable[[], None]] = None,
    ) -> None:
        if psutil is None:  # pragma: no cover
            raise RuntimeError("psutil is required for monitoring: pip install psutil")
        self._proc = psutil.Process(pid)
        self._interval = max(0.05, float(interval))
        self._max_points = max_points
        self._include_children = include_children
        self._on_sample = on_sample
        self._lock = threading.Lock()
        self._samples: List[Sample] = []
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._nproc = psutil.cpu_count(logical=True) or 1

    @property
    def pid(self) -> int:
        return self._proc.pid

    @property
    def nproc(self) -> int:
        """Number of logical cores, used to normalize CPU % for alerting."""
        return self._nproc

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        """Prime the CPU counter and launch the sampling thread."""
        try:
            self._proc.cpu_percent(None)  # first call primes the counter
        except psutil.Error:
            pass
        self._thread = threading.Thread(
            target=self._loop, name="watchterm-monitor", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Signal the thread to stop and wait briefly for it."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    # -- sampling ----------------------------------------------------------
    def _children_cpu_mem(self):
        cpu = 0.0
        mem = 0.0
        try:
            for child in self._proc.children(recursive=True):
                try:
                    cpu += child.cpu_percent(None)
                    mem += child.memory_info().rss
                except psutil.Error:
                    pass
        except psutil.Error:
            pass
        return cpu, mem

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                cpu = self._proc.cpu_percent(None)
                mem = self._proc.memory_info().rss
                if self._include_children:
                    c_cpu, c_mem = self._children_cpu_mem()
                    cpu += c_cpu
                    mem += c_mem
                sample = Sample(time.time(), cpu, mem / (1024.0 * 1024.0))
            except psutil.Error:
                sample = Sample(time.time(), 0.0, 0.0)
            with self._lock:
                self._samples.append(sample)
                overflow = len(self._samples) - self._max_points
                if overflow > 0:
                    del self._samples[:overflow]
            if self._on_sample is not None:
                try:
                    self._on_sample()
                except Exception:
                    pass
            self._stop.wait(self._interval)

    # -- access ------------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Consistent copy of current aggregates and rolling series."""
        with self._lock:
            samples = list(self._samples)
        if not samples:
            return {
                "count": 0,
                "cpu_series": [],
                "mem_series": [],
                "cpu": 0.0,
                "cpu_norm": 0.0,
                "avg_cpu": 0.0,
                "avg_cpu_norm": 0.0,
                "mem": 0.0,
                "peak_mem": 0.0,
                "mem_growth": 0.0,
                "mem_growth_pct": 0.0,
            }
        cpu = [s.cpu for s in samples]
        mem = [s.mem_mb for s in samples]
        latest = samples[-1]
        first_mem = mem[0]
        growth = mem[-1] - first_mem

        def norm(value: float) -> float:
            return min(100.0, value / self._nproc * 100.0) if self._nproc else value

        return {
            "count": len(samples),
            "cpu_series": cpu,
            "mem_series": mem,
            "cpu": latest.cpu,
            "cpu_norm": norm(latest.cpu),
            "avg_cpu": sum(cpu) / len(cpu),
            "avg_cpu_norm": sum(norm(c) for c in cpu) / len(cpu),
            "mem": latest.mem_mb,
            "peak_mem": max(mem),
            "mem_growth": growth,
            "mem_growth_pct": (growth / first_mem * 100.0) if first_mem > 0 else 0.0,
        }
