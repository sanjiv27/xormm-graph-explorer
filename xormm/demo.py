"""Inspect live toy queries, save a visual replay, or run one SNAP query."""
import argparse
import json
from hashlib import sha256

from .graphs import exact_two, load_graph, toy
from .core import WIDTH, setup
from .paths import DEMOS, UI


def names(ids):
    return ", ".join(map(chr, sorted(ids))) or "∅"


def alias(token):
    return sha256(token).hexdigest()[:8]


def observe(graph, client, server, source):
    server.trace.clear()
    direct = client.one_hop(server, source)
    server.trace.clear()
    for _ in range(2):
        answer = client.two_hop(server, source)
        if answer != exact_two(graph, source) or direct != graph[source]:
            raise RuntimeError("Query mismatch")
    start, first, again, second = server.trace
    assert start == again
    common = set(first.tokens).intersection(second.tokens)
    return dict(source=chr(source), direct=names(direct), answer=names(answer),
                start=start, first=first, second=second, common=common)


def show(record):
    print(f"\nClient  /  {record['source']}  →  {record['direct']}  →  exact two hops {record['answer']}")
    for key, label in [("start", "Round 1"), ("first", "Round 2"), ("second", "Round 2 on repeat")]:
        batch = record[key]
        print(f"  {label:18} {'  '.join(map(alias, batch.tokens)):30} "
              f"{batch.reads:2} reads   {batch.blocks} blocks")
    print(f"  Shared tokens   {len(record['common'])}")


def facebook(source):
    graph = load_graph()
    if source not in graph:
        raise SystemExit("Choose a vertex ID from 0 to 4038.")
    client, server, stats = setup(graph)
    print(f"Index size {stats['table_bytes']:,} bytes. Projected response "
          f"{WIDTH * server.limit * (1 + server.limit):,} bytes.", flush=True)
    direct = client.one_hop(server, source)
    answer = client.two_hop(server, source)
    if direct != graph[source] or answer != exact_two(graph, source):
        raise RuntimeError("Query mismatch")
    print(f"Vertex {source} has {len(direct)} neighbors and {len(answer)} exact two-hop matches.")
    print("Both queries matched the plaintext graph.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--facebook", type=int, metavar="ID")
    parser.add_argument("--html", action="store_true", help="write demos/demo.html with all eight toy cases")
    args = parser.parse_args()
    if args.facebook is not None:
        return facebook(args.facebook)
    panels = {}
    for swapped in [False, True]:
        graph = toy(swapped)
        client, server, stats = setup(graph, trace=True)
        print("A and D swapped" if swapped else "Original graph")
        print(f"{stats['slots']} cells, {stats['retries']} retries. Tokens shown as short hashes.")
        for source in sorted(graph):
            record = observe(graph, client, server, source)
            if source == ord("D"):
                show(record)
                print()
            if args.html:
                panels[f"{int(swapped)}{chr(source)}"] = {
                    "neighbors": record["direct"], "answer": record["answer"],
                    "start": alias(record["start"].tokens[0]),
                    "overlap": len(record["common"]),
                    "batches": [[dict(label=alias(t), shared=t in record["common"])
                                 for t in record[k].tokens] for k in ("first", "second")],
                }
    if args.html:
        template = UI / "replay.html.in"
        DEMOS.mkdir(exist_ok=True)
        path = DEMOS / "demo.html"
        path.write_text(template.read_text().replace("/*records*/", json.dumps(panels)))
        print(f"Saved {path}")


if __name__ == "__main__":
    main()
