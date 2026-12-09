"""Thread-safe registry of watched-function call statistics.

One process-wide :data:`GLOBAL_TRACKER` collects every ``@watch`` call so that
nested watched functions all appear in the report of the outermost session.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass
class FunctionStat:
    """Aggregated statistics for one watched function."""

    name: str
    module: str
    calls: int = 0
    total_s: float = 0.0
    min_s: float = float("inf")
    max_s: float = 0.0
    errors: int = 0

    @property
    def avg_s(self) -> float:
        return self.total_s / self.calls if self.calls else 0.0


class CallTracker:
    """Accumulate min/avg/max latency and call counts per function."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stats: Dict[Tuple[str, str], FunctionStat] = {}

    def record(self, name: str, module: str, duration_s: float, error: bool = False) -> None:
        with self._lock:
            key = (module, name)
            stat = self._stats.get(key)
            if stat is None:
                stat = FunctionStat(name=name, module=module)
                self._stats[key] = stat
            stat.calls += 1
            stat.total_s += duration_s
            stat.min_s = min(stat.min_s, duration_s)
            stat.max_s = max(stat.max_s, duration_s)
            if error:
                stat.errors += 1

    def all_stats(self) -> List[FunctionStat]:
        """Snapshot sorted by total time, descending."""
        with self._lock:
            stats = [
                FunctionStat(
                    name=s.name,
                    module=s.module,
                    calls=s.calls,
                    total_s=s.total_s,
                    min_s=s.min_s,
                    max_s=s.max_s,
                    errors=s.errors,
                )
                for s in self._stats.values()
            ]
        stats.sort(key=lambda s: s.total_s, reverse=True)
        return stats

    def reset(self) -> None:
        """Clear all recorded statistics (mainly useful in tests)."""
        with self._lock:
            self._stats.clear()


GLOBAL_TRACKER = CallTracker()
