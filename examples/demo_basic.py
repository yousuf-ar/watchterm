"""Decorator quickstart: @watch a single function.

Run directly (headless summary if not a TTY) or via the CLI::

    python examples/demo_basic.py
    watchterm run examples/demo_basic.py
"""
import time

from watchterm import watch


@watch
def churn(n: int = 120_000) -> int:
    """Mixed work: a busy loop, then a deliberately slow line."""
    total = 0
    for i in range(n):
        total += i % 7
    time.sleep(0.8)  # <- deliberately slow line; the heatmap will point here
    print("churn done, total =", total)
    return total


if __name__ == "__main__":
    churn()
