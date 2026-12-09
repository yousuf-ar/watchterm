"""The live rich dashboard rendered while a WatchSession runs.

The dashboard is a rich renderable: every refresh tick it rebuilds the layout
from a snapshot of session state, so the sampler thread can keep updating the
underlying data without touching rich from multiple paths.
"""
from __future__ import annotations

from typing import Any, Dict

from rich.console import RenderableType
from rich.layout import Layout
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ..util import fmt_clock, fmt_duration, human_bytes, human_mb, short_path
from .sparkline import cpu_color, mem_growth_color, sparkline


def _bar(frac: float, width: int = 8) -> str:
    frac = max(0.0, min(1.0, frac))
    filled = int(round(frac * width))
    return "█" * filled + "░" * (width - filled)


def _short(file: str) -> str:
    return short_path(file)


class Dashboard:
    """Rich renderable that draws the whole dashboard from live session state."""

    def __init__(self, session) -> None:
        self.session = session

    # -- rich protocol -------------------------------------------------------
    def __rich_console__(self, console, options):
        yield self._build()

    # -- layout ---------------------------------------------------------------
    def _build(self) -> RenderableType:
        d = self.session.ui_snapshot()
        layout = Layout()
        layout.split_column(
            Layout(
                Panel(self._header(d), border_style="cyan", padding=(0, 1)), size=3
            ),
            Layout(name="middle"),
            Layout(name="bottom"),
        )
        layout["middle"].split_row(
            Panel(
                self._resources(d),
                title="Resources",
                border_style="cyan",
                padding=(0, 1),
            ),
            Panel(
                self._functions(d),
                title="Watched functions — top by total time",
                border_style="cyan",
                padding=(0, 1),
            ),
        )
        layout["bottom"].split_row(
            Panel(
                self._time_lines(d),
                title="Bottleneck heatmap — slowest lines",
                border_style="yellow",
                padding=(0, 1),
            ),
            Panel(
                self._mem_lines(d),
                title="Memory growth by line — peak",
                border_style="magenta",
                padding=(0, 1),
            ),
        )
        return layout

    # -- panels ---------------------------------------------------------------
    def _header(self, d: Dict[str, Any]) -> Text:
        t = Text()
        t.append(" watchterm ", style="bold white on blue")
        t.append(
            f"  {escape(str(d['label']))}   pid {d['pid']}   up {fmt_clock(d['elapsed'])}"
        )
        if d["samples"]:
            cpu_style = cpu_color(d["cpu_norm"])
            t.append("   CPU ", style="dim")
            t.append(f"{d['cpu']:.1f}%", style=cpu_style)
            t.append(" ●", style=cpu_style)
            mem_style = mem_growth_color(d["mem_growth_pct"])
            t.append("   MEM ", style="dim")
            t.append(human_mb(d["mem"]), style=mem_style)
            sign = "+" if d["mem_growth"] >= 0 else ""
            t.append(f" ({sign}{human_mb(abs(d['mem_growth']))})", style=mem_style)
            t.append(" ●", style=mem_style)
        return t

    def _resources(self, d: Dict[str, Any]) -> Text:
        t = Text()
        if not d["samples"]:
            t.append("waiting for first samples…", style="dim")
            return t
        cpu_style = cpu_color(d["cpu_norm"])
        mem_style = mem_growth_color(d["mem_growth_pct"])
        t.append("CPU", style="bold")
        t.append(f"  {sparkline(d['cpu_series'], 24)}  ", style=cpu_style)
        t.append(f"{d['cpu']:.1f}% ", style=cpu_style)
        t.append(f"(avg {d['avg_cpu']:.1f}%)\n", style="dim")
        t.append("MEM", style="bold")
        t.append(f"  {sparkline(d['mem_series'], 24)}  ", style=mem_style)
        t.append(f"{human_mb(d['mem'])} ", style=mem_style)
        t.append(f"(peak {human_mb(d['peak_mem'])})\n", style="dim")
        t.append(
            f"samples {d['samples']} @ {d['interval']:.2f}s · {d['cores']} cores",
            style="dim",
        )
        if d["traced_current"] is not None:
            t.append(f" · heap {human_bytes(d['traced_current'])}", style="dim")
        return t

    def _functions(self, d: Dict[str, Any]) -> RenderableType:
        stats = d["functions"]
        if not stats:
            return Text("no @watch functions called yet", style="dim")
        table = Table(box=None, expand=True, pad_edge=False)
        table.add_column("function", ratio=2, overflow="ellipsis")
        table.add_column("calls", justify="right", no_wrap=True)
        table.add_column("avg", justify="right", no_wrap=True)
        table.add_column("max", justify="right", no_wrap=True)
        table.add_column("min", justify="right", no_wrap=True)
        for st in stats:
            avg_style = (
                "red" if st.avg_s >= 0.5 else ("yellow" if st.avg_s >= 0.1 else "green")
            )
            name = escape(st.name)
            if st.errors:
                name += f" [red]({st.errors} err)[/]"
            table.add_row(
                name,
                f"{st.calls:,}",
                Text(fmt_duration(st.avg_s), style=avg_style),
                fmt_duration(st.max_s),
                fmt_duration(st.min_s),
            )
        return table

    def _time_lines(self, d: Dict[str, Any]) -> RenderableType:
        rows = d["hot_lines"]
        if not rows:
            return Text("no line data yet (or heatmap disabled)", style="dim")
        table = Table(box=None, expand=True, pad_edge=False)
        table.add_column("line", no_wrap=True)
        table.add_column("source", overflow="ellipsis", max_width=32)
        table.add_column("time", justify="right", no_wrap=True)
        table.add_column("hits", justify="right", no_wrap=True)
        table.add_column("share", no_wrap=True)
        for i, r in enumerate(rows):
            style = "bold red" if i == 0 else ("yellow" if r["pct"] >= 15.0 else "")
            table.add_row(
                f"{escape(_short(r['file']))}:{r['line']}",
                escape(r["source"]) or "—",
                fmt_duration(r["total_s"]),
                f"{r['hits']:,}",
                Text(f"{_bar(r['pct'] / 100.0)} {r['pct']:4.0f}%", style=style),
            )
        return table

    def _mem_lines(self, d: Dict[str, Any]) -> RenderableType:
        rows = d["mem_lines"]
        if not rows:
            return Text("no growth captured yet (or memory tracing disabled)", style="dim")
        top = rows[0]["growth"] or 1
        table = Table(box=None, expand=True, pad_edge=False)
        table.add_column("line", no_wrap=True)
        table.add_column("source", overflow="ellipsis", max_width=32)
        table.add_column("growth", justify="right", no_wrap=True)
        table.add_column("share", no_wrap=True)
        for i, r in enumerate(rows):
            style = "bold red" if i == 0 else ("yellow" if r["growth"] >= top / 2 else "")
            table.add_row(
                f"{escape(_short(r['file']))}:{r['line']}",
                escape(r["source"]) or "—",
                human_bytes(r["growth"]),
                Text(_bar(r["growth"] / top), style=style),
            )
        return table
