"""Run with python3 evaluate.py [--facebook]. Writes JSON and plots."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import sys
from time import perf_counter

import cryptography
import numpy as np

from graphs import FACEBOOK, exact_two, graph_from_edges, load_graph, toy
from xormm import WIDTH, setup

OUT = Path(__file__).parent / "results"


def stars(limit):
    """Partition 128 edges into stars. Keep 256 vertices including isolates."""
    edges = ((i // limit, 128 + i) for i in range(128))
    return graph_from_edges(edges, range(256))


def timings(values):
    return dict(count=len(values), median_ms=float(np.median(values)),
                p95_ms=float(np.percentile(values, 95)), samples_ms=values)


def check(errors, kind, source, expected, actual):
    if actual != expected:
        errors.append(dict(query=kind, source=source, missing=sorted(expected - actual),
                           extra=sorted(actual - expected)))


def measure(name, graph, builds, one_sources, two_sources):
    errors, setup_times, retries = [], [], []
    limit = max(map(len, graph.values()))
    print(f"{name}: max degree {limit}, projected two-hop payload "
          f"{WIDTH * limit * (limit + 1):,} bytes per query", flush=True)
    for _ in range(builds - 1):
        client, server, stats = setup(graph)
        setup_times.append(stats.pop("setup_s") * 1000)
        retries.append(stats.pop("retries"))
        del client, server
    # Keep the final build for the query runs.
    client, server, stats = setup(graph)
    setup_times.append(stats.pop("setup_s") * 1000)
    retries.append(stats.pop("retries"))
    report = dict(**stats, setup=timings(setup_times), retries=retries, mismatches=errors,
                  degree_counts=dict(sorted(Counter(map(len, graph.values())).items())))
    for kind, sources, query in [("one", one_sources, client.one_hop),
                                  ("two", two_sources, client.two_hop)]:
        elapsed = []
        for v in sources:
            start = perf_counter()
            actual = query(server, v)
            elapsed.append(1000 * (perf_counter() - start))
            check(errors, kind, v, graph[v] if kind == "one" else exact_two(graph, v), actual)
        blocks = limit if kind == "one" else limit * (1 + limit)
        report[kind] = dict(**timings(elapsed), sources=list(sources), blocks=blocks,
                            response_bytes=blocks * WIDTH, reads=3 * blocks)
        print(f"  {kind}: {len(sources)} queries, median {np.median(elapsed):.3f} ms", flush=True)
    report["two_degrees"] = [len(graph[v]) for v in two_sources]
    # Peak for this Python process so far, including graph and previous runs.
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report["process_peak_bytes_so_far"] = peak if sys.platform == "darwin" else peak * 1024
    return report


def leakage(graph):
    client, server, _ = setup(graph, trace=True)
    frequencies = Counter(map(len, graph.values()))
    observations = []
    for v in sorted(graph):
        batches = []
        for padded in [False, True, True]:
            actual = client.two_hop(server, v, padded=padded)
            if actual != exact_two(graph, v):
                raise RuntimeError(f"Leakage test mismatch for {v} padded={padded}")
            batches.append(server.trace[-1])
        plain, first, second = batches
        observations.append(dict(person=chr(v), degree=len(graph[v]), direct_blocks=len(graph[v]),
                                 one_hop_blocks=server.trace[-2].blocks,
                                 unpadded_tokens=len(plain.tokens), padded_tokens=len(first.tokens),
                                 repeated_tokens=len(set(first.tokens) & set(second.tokens)),
                                 same_degree_people=frequencies[len(graph[v])]))
    return observations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--facebook", action="store_true", help="include full SNAP one-hop sweep")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    meta = dict(platform=platform.platform(), machine=platform.machine(),
                logical_cpus=os.cpu_count(), processor=platform.processor(), python=platform.python_version(),
                cryptography=cryptography.__version__, numpy=np.__version__, width=WIDTH)
    data = dict(environment=meta, leakage=leakage(toy()), swapped=leakage(toy(True)))
    graph = toy()
    data["toy"] = measure("toy", graph, 10, sorted(graph), sorted(graph))
    data["stars"] = [measure("stars", stars(limit), 10, [128]*25, [128]*25)
                     for limit in [1, 2, 4, 8, 16, 32, 64, 128]]
    reports = [data["toy"], *data["stars"]]
    if args.facebook:
        meta["dataset_sha256"] = hashlib.sha256(FACEBOOK.read_bytes()).hexdigest()
        graph = load_graph()
        order = sorted(graph, key=lambda v: (len(graph[v]), v))
        sample = [order[0], order[len(order)//2], order[-1]]
        data["facebook"] = measure("facebook", graph, 5, sorted(graph), sample)
        reports.append(data["facebook"])
    path = OUT / ("benchmark.json" if args.facebook else "small.json")
    path.write_text(json.dumps(data, indent=2) + "\n")
    print(f"Saved {path}", flush=True)
    if any(r["mismatches"] for r in reports):
        raise SystemExit("Correctness failure. See mismatches in the JSON.")
    from plots import render
    render(data, OUT if args.facebook else OUT / "small")


if __name__ == "__main__":
    main()
