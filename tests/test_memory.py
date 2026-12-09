import os

from watchterm.core.memory import MemoryTracker


def test_growth_by_line():
    tracker = MemoryTracker()
    tracker.start()
    rows = []
    try:
        junk = [bytes(4096) for _ in range(256)]  # ~1 MB retained
        tracker.refresh_now()
        rows = tracker.growth_by_line(5, include_files=[os.path.abspath(__file__)])
        assert junk is not None  # keep the list alive until after the snapshot
    finally:
        tracker.stop()

    assert rows and rows[0]["growth"] > 0
    assert any("test_memory" in r["file"] for r in rows)
    assert tracker.current_b is not None and tracker.peak_b is not None


def test_growth_prefers_user_files():
    tracker = MemoryTracker()
    tracker.start()
    try:
        junk = [bytes(2048) for _ in range(128)]
        tracker.refresh_now()
        rows_all = tracker.growth_by_line(20)
        rows_user = tracker.growth_by_line(20, include_files=[os.path.abspath(__file__)])
        assert junk is not None
    finally:
        tracker.stop()

    if rows_all:
        # every returned user-filtered row must come from this test file
        assert all(os.path.abspath(r["file"]) == os.path.abspath(__file__) for r in rows_user)
