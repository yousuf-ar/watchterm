"""Simulate a slow memory leak so the memory heatmap has something to find.

    python examples/demo_leak.py
"""
import time

from watchterm import watch


@watch(label="leaky_batch", interval=0.2)
def leaky_batch(rounds: int = 40) -> None:
    """Retain ~0.5 MB per round — watch the MEM sparkline climb and the
    'Memory growth by line' panel point at the append line."""
    kept = []
    for r in range(rounds):
        kept.append(bytes(512 * 1024) + b"x")  # ~0.5 MB retained per round
        time.sleep(0.05)
    print(f"retained {len(kept)} chunks ({len(kept) * 0.5:.1f} MB)")


if __name__ == "__main__":
    leaky_batch()
