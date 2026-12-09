import asyncio
import json
import time

from watchterm import watch
from watchterm.context import current_session
from watchterm.core.tracker import GLOBAL_TRACKER

QUIET = dict(ui=False, heatmap=False, trace_mem=False)


def stats_by_name():
    """Map tracker stats by the short function name (qualnames may include scope)."""
    return {s.name.rsplit(".", 1)[-1]: s for s in GLOBAL_TRACKER.all_stats()}


def test_sync_decorator_records_stats():
    GLOBAL_TRACKER.reset()

    @watch(**QUIET)
    def work(n=3):
        time.sleep(0.01 * n)
        return n

    assert work(2) == 2
    stats = stats_by_name()
    assert stats["work"].calls == 1
    assert stats["work"].total_s >= 0.02
    assert stats["work"].errors == 0


def test_decorator_records_errors():
    GLOBAL_TRACKER.reset()

    @watch(**QUIET)
    def boom():
        raise ValueError("boom")

    try:
        boom()
    except ValueError:
        pass
    stats = stats_by_name()
    assert stats["boom"].calls == 1
    assert stats["boom"].errors == 1


def test_nested_watch_records_into_outer_session():
    GLOBAL_TRACKER.reset()

    @watch(**QUIET)
    def inner():
        return current_session() is not None

    @watch(**QUIET)
    def outer():
        return inner()

    assert outer() is True  # inner sees the outer session
    stats = stats_by_name()
    assert {"inner", "outer"} <= set(stats)


def test_async_support():
    GLOBAL_TRACKER.reset()

    @watch(**QUIET)
    async def ajob():
        await asyncio.sleep(0.02)
        return 42

    assert asyncio.run(ajob()) == 42
    stats = stats_by_name()
    assert stats["ajob"].calls == 1
    assert stats["ajob"].total_s >= 0.02


def test_generator_support():
    GLOBAL_TRACKER.reset()

    @watch(**QUIET)
    def gen(n):
        total = 0
        for i in range(n):
            total += i
            yield i

    assert list(gen(5)) == [0, 1, 2, 3, 4]
    stats = stats_by_name()
    assert stats["gen"].calls == 1


def test_export_json(tmp_path):
    GLOBAL_TRACKER.reset()

    @watch(**QUIET, export=str(tmp_path / "r.json"))
    def work():
        time.sleep(0.01)

    work()
    data = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert data["meta"]["tool"] == "watchterm"
    assert data["overall"]["peak_rss_mb"] > 0
    assert any(f["name"].endswith("work") for f in data["functions"])
