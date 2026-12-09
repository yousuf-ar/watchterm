"""Memory accounting built on tracemalloc.

Tracks headline numbers (current/heap traced bytes, peak) and, periodically,
per-line allocation growth since the session baseline — the memory side of
the bottleneck heatmap. Snapshot recomputation is throttled to keep the live
dashboard cheap.
"""
from __future__ import annotations

import os
import time
import tracemalloc
from typing import Dict, List, Optional, Sequence, Tuple

from ..util import read_source_line


class MemoryTracker:
    """tracemalloc wrapper: peak/current bytes plus per-line growth tables.

    The per-line table keeps the *peak* growth ever observed for each line
    since the session baseline, so transient allocations (freed before exit)
    still show up in the final report.
    """

    def __init__(self, nframes: int = 1, refresh_interval: float = 2.0) -> None:
        self.nframes = max(1, int(nframes))
        self.refresh_interval = float(refresh_interval)
        self._owned = False
        self._baseline: Optional[tracemalloc.Snapshot] = None
        self._rows_cache: List[dict] = []
        self._peak_rows: Dict[Tuple[str, int], dict] = {}
        self._last_refresh = 0.0
        self.current_b: Optional[int] = None
        self.peak_b: Optional[int] = None
        # Observer-effect allocations (tracemalloc's own bookkeeping and
        # watchterm internals) never belong in the user's heatmap.
        exclude = {os.path.abspath(tracemalloc.__file__) if tracemalloc.__file__ else ""}
        import watchterm as _wt

        exclude.add(os.path.dirname(os.path.abspath(_wt.__file__)) + os.sep)
        self._exclude_files = tuple(p for p in exclude if p)

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        """Start tracemalloc if not already running, then take the baseline."""
        if not tracemalloc.is_tracing():
            tracemalloc.start(self.nframes)
            self._owned = True
        self._baseline = tracemalloc.take_snapshot()
        self.refresh_now()

    def stop(self) -> None:
        """Stop tracemalloc only if this tracker started it; keep final numbers."""
        if self._owned and tracemalloc.is_tracing():
            tracemalloc.stop()
        self._baseline = None

    # -- refresh -------------------------------------------------------------
    def refresh_now(self) -> None:
        """Force-refresh headline numbers and the per-line growth table."""
        if tracemalloc.is_tracing():
            self.current_b, self.peak_b = tracemalloc.get_traced_memory()
        self._rows_cache = self._compute_rows()
        self._last_refresh = time.monotonic()

    def poll(self) -> None:
        """Cheap periodic update: headline numbers now, rows only when due."""
        if not tracemalloc.is_tracing():
            return
        self.current_b, self.peak_b = tracemalloc.get_traced_memory()
        if time.monotonic() - self._last_refresh >= self.refresh_interval:
            self._rows_cache = self._compute_rows()
            self._last_refresh = time.monotonic()

    def _compute_rows(self) -> List[dict]:
        if self._baseline is None or not tracemalloc.is_tracing():
            return []
        try:
            stats = tracemalloc.take_snapshot().compare_to(self._baseline, "lineno")
        except Exception:
            return []
        positive = [st for st in stats if st.size_diff > 0]
        positive.sort(key=lambda st: st.size_diff, reverse=True)
        rows: List[dict] = []
        for st in positive:
            if not st.traceback:
                continue
            frame = st.traceback[0]
            rows.append(
                {
                    "file": frame.filename,
                    "line": frame.lineno,
                    "growth": st.size_diff,
                    "count_diff": st.count_diff,
                }
            )
        self._merge_peaks(rows)
        return rows

    def _merge_peaks(self, rows: List[dict]) -> None:
        """Remember the maximum growth ever seen per line (monotonic table)."""
        for r in rows:
            if self._excluded(r["file"]):
                continue
            key = (r["file"], r["line"])
            known = self._peak_rows.get(key)
            if known is None or r["growth"] > known["growth"]:
                self._peak_rows[key] = dict(r)

    def _excluded(self, filename: str) -> bool:
        norm = os.path.abspath(filename)
        return norm.startswith(self._exclude_files)

    # -- access ------------------------------------------------------------
    def growth_by_line(
        self, limit: int = 6, include_files: Optional[Sequence[str]] = None
    ) -> List[dict]:
        """Top lines by *peak* allocation growth, preferring the user's files."""
        rows = sorted(
            self._peak_rows.values(), key=lambda r: r["growth"], reverse=True
        )
        if include_files:
            inc = tuple(os.path.abspath(f) for f in include_files if f)
            if inc:
                filtered = [
                    r for r in rows if os.path.abspath(r["file"]).startswith(inc)
                ]
                if filtered:
                    rows = filtered
        out: List[dict] = []
        for r in rows[:limit]:
            row = dict(r)
            row["source"] = read_source_line(row["file"], row["line"])
            out.append(row)
        return out
