"""Measure a large synthetic index and replay after a revision."""

import argparse
from hashlib import sha256
import json
import random
from statistics import median, quantiles
import time

from kinweave.native import call

COMPONENT = 8


def fixture(people):
    if not COMPONENT <= people <= 10_000:
        raise ValueError("Benchmark size must be 8 to 10,000 people")
    return {
        "schema": 1, "title": "Anonymous benchmark",
        "people": [{"id": f"p{i}", "name": f"P{i}"} for i in range(people)],
        "links": [{"id": f"edge{i}", "parent": f"p{i - 1}", "child": f"p{i}", "kind": "biological"}
                  for i in range(people) if i % COMPONENT],
    }


def benchmark(people, repeats):
    if not 1 <= repeats <= 60:
        raise ValueError("Benchmark repetition limit is 60")
    tree = fixture(people)
    rng = random.Random(2845)
    starts = [rng.randrange(people // COMPONENT) * COMPONENT for _ in range(8)]
    pairs = [{"left": f"p{a}", "right": f"p{a + gap}"} for a in starts for gap in (1, 2, 3, 4)]
    request = dict(op="batch", tree=tree, pairs=pairs)
    samples = []
    expected = ("parent", "grandparent", "great-grandparent", "great-great-grandparent")
    fingerprints = set()
    for _ in range(repeats):
        before = time.perf_counter_ns()
        result = call(request)
        elapsed = (time.perf_counter_ns() - before) / 1_000_000
        if [x["primary"] for x in result] != list(expected) * len(starts):
            raise ValueError("Indexed relation result violates benchmark structure")
        samples.append(elapsed)
        fingerprints.add(sha256(json.dumps(result, sort_keys=True).encode()).hexdigest())
    removed = f"edge{starts[0] + 1}"
    tree["links"] = [row for row in tree["links"] if row["id"] != removed]
    after = call(request)
    if after[0]["primary"] is not None or len(fingerprints) != 1:
        raise ValueError("Indexed result did not refresh deterministically")
    return {"people": people, "queriesPerBatch": len(pairs), "completedBatches": len(samples),
            "milliseconds": samples, "medianMs": median(samples),
            "p95Ms": quantiles(samples, n=100, method="inclusive")[94] if repeats > 1 else samples[0],
            "fingerprint": fingerprints.pop(), "removedEdge": removed, "invalidation": after[0]["primary"] is None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--people", type=int, default=8000)
    parser.add_argument("--repeats", type=int, default=12)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.people, args.repeats), indent=2))


if __name__ == "__main__":
    main()
