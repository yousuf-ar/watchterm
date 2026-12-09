"""Sparklines and color-coded severity helpers for the terminal UI."""
from __future__ import annotations

from typing import List, Sequence

BLOCKS = "▁▂▃▄▅▆▇█"


def sparkline(values: Sequence[float], width: int = 32) -> str:
    """Render the tail of *values* as Unicode block bars, auto-scaled."""
    if not values:
        return ""
    tail: List[float] = list(values[-max(1, width):])
    lo, hi = min(tail), max(tail)
    if hi - lo < 1e-9:
        mid = BLOCKS[len(BLOCKS) // 2]
        return mid * len(tail)
    span = hi - lo
    out = []
    for v in tail:
        frac = (v - lo) / span
        idx = min(len(BLOCKS) - 1, int(frac * len(BLOCKS)))
        out.append(BLOCKS[idx])
    return "".join(out)


def cpu_color(value_norm: float) -> str:
    """Severity style for a CPU percent normalized to one core (0-100)."""
    if value_norm >= 85.0:
        return "bold red"
    if value_norm >= 60.0:
        return "yellow"
    return "green"


def mem_growth_color(growth_pct: float) -> str:
    """Severity style for memory growth relative to the start of the session."""
    if growth_pct >= 25.0:
        return "bold red"
    if growth_pct >= 10.0:
        return "yellow"
    return "green"
