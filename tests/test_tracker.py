import threading

from watchterm.core.tracker import CallTracker


def test_record_and_aggregate():
    tracker = CallTracker()
    for _ in range(5):
        tracker.record("f", "m", 0.10)
    for _ in range(2):
        tracker.record("g", "m", 0.50)
    stats = {s.name: s for s in tracker.all_stats()}
    assert stats["f"].calls == 5
    assert abs(stats["f"].avg_s - 0.10) < 1e-9
    assert abs(stats["f"].min_s - 0.10) < 1e-9
    assert abs(stats["f"].max_s - 0.10) < 1e-9
    assert stats["g"].total_s > stats["f"].total_s  # sorted by total, descending


def test_error_counting():
    tracker = CallTracker()
    tracker.record("h", "m", 0.01, error=True)
    tracker.record("h", "m", 0.01)
    stat = tracker.all_stats()[0]
    assert stat.errors == 1
    assert stat.calls == 2


def test_thread_safety():
    tracker = CallTracker()

    def worker():
        for _ in range(200):
            tracker.record("x", "m", 0.0001)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    stats = tracker.all_stats()
    assert len(stats) == 1
    assert stats[0].calls == 1600
