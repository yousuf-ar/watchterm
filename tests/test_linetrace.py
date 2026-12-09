import os
import time

from watchterm.core.linetrace import LineProfiler

EXPECTED = sum(i % 3 for i in range(200_000))


def _work():
    total = 0
    for i in range(200_000):
        total += i % 3
    time.sleep(0.01)
    return total


def test_line_profiler_counts_lines():
    profiler = LineProfiler([os.path.abspath(__file__)])
    profiler.start()
    try:
        assert _work() == EXPECTED
    finally:
        profiler.stop()

    rows = profiler.top(10)
    assert rows, "expected at least one hot line"
    assert all(r["file"].endswith("test_linetrace.py") for r in rows)
    hottest = rows[0]
    assert hottest["total_s"] > 0
    assert hottest["hits"] > 0
    assert 0 < hottest["pct"] <= 100
    # the traced loop body must appear somewhere in the top rows
    assert any("total += i % 3" in r["source"] for r in rows)


def test_line_profiler_ignores_other_files():
    profiler = LineProfiler(["/nonexistent/definitely_not_this_file.py"])
    profiler.start()
    try:
        assert _work() == EXPECTED
    finally:
        profiler.stop()
    assert profiler.top(10) == []
