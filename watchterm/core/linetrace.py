"""Per-line wall-time tracing (the time side of the bottleneck heatmap).

Uses ``sys.settrace`` on the *current thread only*. Only whitelisted files are
traced, so library/framework code stays fast; time spent inside libraries is
attributed to the calling line in your own file — exactly what you want when
hunting bottlenecks in your code.
"""
from __future__ import annotations

import os
import sys
import time
from collections import defaultdict
from typing import Dict, List, Sequence, Tuple

from ..util import read_source_line

LineKey = Tuple[str, int]


class LineProfiler:
    """Accumulate wall time and hit counts per executed line of whitelisted files."""

    def __init__(self, include_files: Sequence[str]) -> None:
        self.include_files = tuple(
            os.path.abspath(f) for f in include_files if f and os.path.abspath(f) != ""
        )
        self.hits: Dict[LineKey, int] = defaultdict(int)
        self.totals: Dict[LineKey, float] = defaultdict(float)
        self._last: Dict[int, Tuple[LineKey, float]] = {}
        self._norm_cache: Dict[str, str] = {}
        self._active = False

    # -- lifecycle ---------------------------------------------------------
    @property
    def active(self) -> bool:
        return self._active

    def start(self) -> None:
        if not self.include_files or self._active:
            return
        sys.settrace(self._trace)
        self._active = True

    def stop(self) -> None:
        if self._active:
            sys.settrace(None)
        self._active = False
        self._last.clear()

    # -- trace callbacks -----------------------------------------------------
    def _trace(self, frame, event, arg):
        filename = frame.f_code.co_filename
        norm = self._norm_cache.get(filename)
        if norm is None:
            norm = os.path.abspath(filename)
            self._norm_cache[filename] = norm
        if norm.startswith(self.include_files):
            return self._trace_lines
        return None

    def _trace_lines(self, frame, event, arg):
        try:
            if event == "line":
                now = time.perf_counter()
                key = (frame.f_code.co_filename, frame.f_lineno)
                prev = self._last.get(id(frame))
                if prev is not None:
                    prev_key, t0 = prev
                    self.hits[prev_key] += 1
                    self.totals[prev_key] += now - t0
                self._last[id(frame)] = (key, now)
            elif event == "return":
                now = time.perf_counter()
                prev = self._last.pop(id(frame), None)
                if prev is not None:
                    prev_key, t0 = prev
                    self.hits[prev_key] += 1
                    self.totals[prev_key] += now - t0
        except Exception:  # never let tracing break user code
            pass
        return self._trace_lines

    # -- access ------------------------------------------------------------
    def grand_total(self) -> float:
        return sum(self.totals.values())

    def top(self, limit: int = 6) -> List[dict]:
        """Top lines by cumulative time, with source snippets and share %."""
        if not self.totals:
            return []
        grand = self.grand_total()
        ranked = sorted(self.totals.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        rows: List[dict] = []
        for (filename, lineno), total in ranked:
            rows.append(
                {
                    "file": filename,
                    "line": lineno,
                    "source": read_source_line(filename, lineno),
                    "hits": self.hits.get((filename, lineno), 0),
                    "total_s": total,
                    "pct": (total / grand * 100.0) if grand > 0 else 0.0,
                }
            )
        return rows
