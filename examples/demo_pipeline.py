"""Three-stage pipeline meant to be run through the CLI:

    watchterm run examples/demo_pipeline.py --export pipeline_report.json

The stages are also decorated with @watch, so the latency table fills even in
nested mode (the CLI session owns the dashboard; nested calls only record).
"""
import time

from watchterm import watch


@watch(label="stage.load")
def load(rows: int = 200_000):
    data = [{"id": i, "value": i % 23} for i in range(rows)]
    print(f"load: {len(data)} rows")
    return data


@watch(label="stage.transform")
def transform(data):
    time.sleep(0.3)  # <- fake I/O; should light up in the heatmap
    out = [row["value"] * 2 for row in data]
    print(f"transform: {len(out)} rows")
    return out


@watch(label="stage.aggregate")
def aggregate(out):
    buckets = {}
    for v in out:
        buckets[v % 11] = buckets.get(v % 11, 0) + 1
    time.sleep(0.1)
    print(f"aggregate: {len(buckets)} buckets")
    return buckets


def main():
    data = load()
    out = transform(data)
    print("result:", aggregate(out))


if __name__ == "__main__":
    main()
