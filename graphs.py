"""Undirected graphs and plaintext reference queries."""
import gzip
from pathlib import Path

FACEBOOK = Path(__file__).parent / "data" / "facebook_combined.txt.gz"


def graph_from_edges(edges, vertices=()):
    graph = {v: set() for v in vertices}
    for a, b in edges:
        graph.setdefault(a, set())
        graph.setdefault(b, set())
        if a != b:
            graph[a].add(b)
            graph[b].add(a)
    return graph


def load_graph(path=FACEBOOK, vertices=()):
    def edges(lines):
        for line in lines:
            line = line.partition("#")[0].strip()
            if line:
                a, b = line.split()
                yield int(a), int(b)

    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt") as lines:
        return graph_from_edges(edges(lines), vertices)


def toy(swapped=False):
    edges = ("DB", "DC", "DA", "BC") if swapped else ("AB", "AC", "AD", "BC")
    return graph_from_edges((ord(a), ord(b)) for a, b in edges)


def exact_two(graph, source):
    direct = graph.get(source, set())
    return set().union(*(graph[v] for v in direct)) - direct - {source}
