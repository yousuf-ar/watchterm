"""Small shared helpers: human-friendly formatting and cached source lookup."""
from __future__ import annotations

import os
from typing import Dict, List, Optional

_SOURCE_CACHE: Dict[str, Optional[List[str]]] = {}
_MAX_CACHED_FILES = 64


def human_bytes(num_bytes: float) -> str:
    """Format a byte count with binary units, e.g. ``12.3 MB`` or ``940 B``."""
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(value) < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:,.1f} {unit}"
        value /= 1024.0
    return f"{value:,.1f} TB"


def human_mb(mem_mb: float) -> str:
    """Format a value already expressed in mebibytes (as sampled by psutil)."""
    return human_bytes(mem_mb * 1024.0 * 1024.0)


def fmt_duration(seconds: float) -> str:
    """Format seconds as ``1.23 s`` / ``45.6 ms`` / ``120 µs``."""
    if seconds >= 1.0:
        return f"{seconds:,.2f} s"
    if seconds >= 1e-3:
        return f"{seconds * 1e3:,.1f} ms"
    return f"{seconds * 1e6:,.1f} µs"


def fmt_clock(seconds: float) -> str:
    """Format seconds as ``mm:ss`` (or ``h:mm:ss`` past one hour)."""
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def short_path(filename: str) -> str:
    """Compact path for display: relative to cwd when possible, else basename."""
    try:
        rel = os.path.relpath(filename, os.getcwd())
        if not rel.startswith(".."):
            return rel
    except ValueError:
        pass
    return os.path.basename(filename)


def read_source_line(filename: str, lineno: int, max_len: int = 64) -> str:
    """Return the source text at ``filename:lineno`` (cached), or '' if unavailable."""
    key = os.path.abspath(filename)
    cached = _SOURCE_CACHE.get(key, False)  # False = not seen yet, None = unreadable
    if cached is False:
        lines: Optional[List[str]] = None
        if len(_SOURCE_CACHE) < _MAX_CACHED_FILES:
            try:
                with open(key, "r", encoding="utf-8", errors="replace") as fh:
                    lines = fh.read().splitlines()
            except OSError:
                lines = None
        _SOURCE_CACHE[key] = lines
        cached = lines
    if not cached or lineno < 1 or lineno > len(cached):
        return ""
    text = cached[lineno - 1].strip()
    if len(text) > max_len:
        return text[: max_len - 1] + "…"
    return text
