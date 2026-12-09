"""Summary report: rendered tables at session end plus JSON/CSV export."""
from __future__ import annotations

import csv
import json
import os
import platform
import sys
from dataclasses import asdict
from datetime import datetime
from typing import Any, Dict, Optional

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from rich.text import Text

from ._version import __version__
from .ui.sparkline import mem_growth_color
from .util import fmt_duration, human_bytes, short_path


class Report:
    """Build, render and export the end-of-session summary."""

    def __init__(self, session) -> None:
        self.session = session

    # -- data ---------------------------------------------------------------
    def build(self) -> Dict[str, Any]:
        s = self.session
        mon = s.monitor.snapshot() if s.monitor is not None else {}

        func_rows = []
        for st in s.tracker.all_stats():
            row = asdict(st)
            row["avg_s"] = st.avg_s
            func_rows.append(row)

        hot = s.line_profiler.top(10) if s.line_profiler is not None else []
        mem_rows = (
            s.mem_tracker.growth_by_line(10, s.heatmap_files)
            if s.mem_tracker is not None
            else []
        )
        traced_cur = s.mem_tracker.current_b if s.mem_tracker is not None else None
        traced_peak = s.mem_tracker.peak_b if s.mem_tracker is not None else None

        return {
            "meta": {
                "tool": "watchterm",
                "version": __version__,
                "label": s.label,
                "pid": os.getpid(),
                "started_at": s.started_at,
                "elapsed_s": round(s.elapsed, 3),
                "python": sys.version.split()[0],
                "platform": platform.platform(),
            },
            "overall": {
                "samples": mon.get("count", 0),
                "avg_cpu_pct": round(mon.get("avg_cpu", 0.0), 1),
                "avg_cpu_pct_per_core": round(mon.get("avg_cpu_norm", 0.0), 1),
                "peak_rss_mb": round(mon.get("peak_mem", 0.0), 1),
                "rss_start_mb": round(mon["mem_series"][0], 1) if mon.get("mem_series") else None,
                "rss_end_mb": round(mon.get("mem", 0.0), 1),
                "rss_growth_mb": round(mon.get("mem_growth", 0.0), 1),
                "heap_current_bytes": traced_cur,
                "heap_peak_bytes": traced_peak,
                "interrupted": s.interrupted,
            },
            "functions": func_rows,
            "hot_lines_time": hot,
            "memory_growth_lines": mem_rows,
        }

    # -- export ---------------------------------------------------------------
    def save(self, path: str) -> str:
        """Write the report to ``path``; format inferred from extension (JSON default)."""
        path = os.path.abspath(path)
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        data = self.build()
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            self._write_csv(path, data)
        else:  # .json or anything else -> JSON
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, default=str)
        return path

    def _write_csv(self, path: str, data: Dict[str, Any]) -> None:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                [
                    "section",
                    "name",
                    "file",
                    "line",
                    "calls",
                    "total_s",
                    "avg_s",
                    "min_s",
                    "max_s",
                    "errors",
                    "share_pct",
                    "value_bytes",
                    "source",
                ]
            )
            ov = data["overall"]
            for key, value in ov.items():
                if value is None:
                    continue
                writer.writerow(["overall", key, "", "", "", "", "", "", "", "", "", value, ""])
            for f in data["functions"]:
                writer.writerow(
                    [
                        "function",
                        f["name"],
                        f["module"],
                        "",
                        f["calls"],
                        round(f["total_s"], 6),
                        round(f["avg_s"], 6),
                        round(f["min_s"], 6) if f["min_s"] != float("inf") else "",
                        round(f["max_s"], 6),
                        f["errors"],
                        "",
                        "",
                        "",
                    ]
                )
            for r in data["hot_lines_time"]:
                writer.writerow(
                    [
                        "line_time",
                        "",
                        r["file"],
                        r["line"],
                        "",
                        round(r["total_s"], 6),
                        "",
                        "",
                        "",
                        "",
                        round(r["pct"], 2),
                        "",
                        r["source"],
                    ]
                )
            for r in data["memory_growth_lines"]:
                writer.writerow(
                    [
                        "line_memory",
                        "",
                        r["file"],
                        r["line"],
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        r["growth"],
                        r["source"],
                    ]
                )

    # -- rendering --------------------------------------------------------------
    def render(self, console: Optional[Console] = None) -> None:
        console = console or Console()
        data = self.build()
        meta, ov = data["meta"], data["overall"]

        console.print()
        console.rule(f"[bold cyan]watchterm summary[/] — {escape(str(meta['label']))}")

        overview = Table(box=None, show_header=False, pad_edge=False, expand=False)
        overview.add_column(style="dim", justify="right", no_wrap=True)
        overview.add_column(no_wrap=False)

        elapsed = Text(fmt_duration(meta["elapsed_s"]))
        if ov["interrupted"]:
            elapsed.append("  (stopped with Ctrl+C)", style="bold yellow")
        overview.add_row("elapsed", elapsed)
        overview.add_row(
            "cpu",
            Text(
                f"avg {ov['avg_cpu_pct']:.1f}%  "
                f"({ov['avg_cpu_pct_per_core']:.1f}% of one core avg)"
            ),
        )
        mem_text = Text(f"peak {human_bytes(ov['peak_rss_mb'] * 1024 ** 2)}")
        if ov["rss_start_mb"]:
            growth_pct = ov["rss_growth_mb"] / ov["rss_start_mb"] * 100.0
            mem_text.append("  ·  growth ")
            mem_text.append(
                f"{ov['rss_growth_mb']:+.1f} MB", style=mem_growth_color(growth_pct)
            )
        overview.add_row("memory", mem_text)
        if ov["heap_peak_bytes"] is not None:
            overview.add_row(
                "python heap",
                Text(
                    f"current {human_bytes(ov['heap_current_bytes'] or 0)} · "
                    f"peak {human_bytes(ov['heap_peak_bytes'])} (traced by tracemalloc)"
                ),
            )
        console.print(overview)

        if data["functions"]:
            table = Table(
                title="Watched functions", title_style="bold", box=box.SIMPLE, expand=True
            )
            table.add_column("function", overflow="fold")
            table.add_column("module", overflow="ellipsis", max_width=24)
            table.add_column("calls", justify="right")
            table.add_column("total", justify="right")
            table.add_column("avg", justify="right")
            table.add_column("min", justify="right")
            table.add_column("max", justify="right")
            table.add_column("errors", justify="right")
            for f in data["functions"]:
                table.add_row(
                    escape(f["name"]),
                    escape(f["module"]),
                    f"{f['calls']:,}",
                    fmt_duration(f["total_s"]),
                    fmt_duration(f["avg_s"]),
                    fmt_duration(f["min_s"]) if f["min_s"] != float("inf") else "—",
                    fmt_duration(f["max_s"]),
                    str(f["errors"]) if f["errors"] else "",
                )
            console.print(table)
        else:
            console.print(
                Text("no @watch functions were called in this session", style="dim")
            )

        if data["hot_lines_time"]:
            table = Table(
                title="Bottleneck heatmap — slowest lines (wall time)",
                title_style="bold",
                box=box.SIMPLE,
                expand=True,
            )
            table.add_column("line", no_wrap=True)
            table.add_column("source", overflow="fold")
            table.add_column("time", justify="right")
            table.add_column("hits", justify="right")
            table.add_column("share", justify="right")
            for r in data["hot_lines_time"]:
                style = "bold red" if r is data["hot_lines_time"][0] else ""
                table.add_row(
                    f"{escape(short_path(r['file']))}:{r['line']}",
                    escape(r["source"]) or "—",
                    fmt_duration(r["total_s"]),
                    f"{r['hits']:,}",
                    Text(f"{r['pct']:.1f}%", style=style),
                )
            console.print(table)

        if data["memory_growth_lines"]:
            table = Table(
                title="Memory growth by line — peak since session start",
                title_style="bold",
                box=box.SIMPLE,
                expand=True,
            )
            table.add_column("line", no_wrap=True)
            table.add_column("source", overflow="fold")
            table.add_column("growth", justify="right")
            table.add_column("allocs", justify="right")
            top = data["memory_growth_lines"][0]["growth"] or 1
            for r in data["memory_growth_lines"]:
                style = "bold red" if r is data["memory_growth_lines"][0] else ""
                table.add_row(
                    f"{escape(short_path(r['file']))}:{r['line']}",
                    escape(r["source"]) or "—",
                    Text(human_bytes(r["growth"]), style=style),
                    f"{r['count_diff']:+,}",
                )
            console.print(table)

        notes = Text()
        if self.session.line_profiler is None:
            notes.append("line heatmap: off", style="dim")
        if self.session.mem_tracker is None:
            if notes.plain:
                notes.append(" · ")
            notes.append("memory tracing: off", style="dim")
        if notes.plain:
            console.print(notes)
        if self.session.export_path:
            console.print(f"[dim]exported → {escape(self.session.export_path)}[/]")
