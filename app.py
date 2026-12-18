"""XorMM explorer. Run app.py for live queries or app.py --export for a portable replay."""
import argparse
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from demo import alias
from graphs import graph_from_edges, toy, exact_two
from xormm import setup, Server, WIDTH

ROOT = Path(__file__).resolve().parent
# Fixed drawing positions keep the same people in place across queries.
LAYOUT = {
    "D": (365, 195), "A": (222, 127), "E": (514, 116), "H": (409, 306),
    "B": (95, 188), "C": (316, 55), "F": (639, 183), "G": (555, 278),
    "I": (259, 306), "J": (108, 301), "K": (85, 67), "L": (671, 58),
    "M": (675, 314), "N": (510, 369),
}
SMALL = {"A": (365, 180), "B": (206, 305), "C": (524, 305), "D": (365, 52)}
EDGES = "DA DE DH AB AC EC EF EG HG HI BK CK BJ IJ FL EL GM GN HN".split()
# N is adjacent to H. E has five neighbors, leaving room for padding at D.
NETWORKS = {
    "circle": ("Social circle", graph_from_edges((ord(a), ord(b)) for a, b in EDGES), LAYOUT),
    "toy": ("Four friends", toy(), SMALL),
    "swap": ("Four friends · A/D swapped", toy(True), {**SMALL, "D": SMALL["A"], "A": SMALL["D"]}),
}


@lru_cache(maxsize=len(NETWORKS))
def index(name):
    return setup(NETWORKS[name][1])


def query(name, source, padded):
    graph = NETWORKS[name][1]
    person = ord(source)
    if person not in graph:
        raise ValueError("Unknown vertex")
    client, stored, _ = index(name)
    # Each query receives its own trace while sharing the immutable index.
    server = Server(stored.table, stored.limit, [])
    answer = client.two_hop(server, person, padded=padded)
    first, second = server.trace
    if answer != exact_two(graph, person):
        raise RuntimeError("Two-hop answer disagrees with the reference graph")
    # Recheck the direct list separately, outside the displayed traversal.
    neighbors = client.one_hop(stored, person)
    if neighbors != graph[person]:
        raise RuntimeError("One-hop answer disagrees with the reference graph")
    return dict(direct=sorted(map(chr, neighbors)), answer=sorted(map(chr, answer)),
                rounds=[dict(tokens=[alias(t) for t in r.tokens], blocks=r.blocks, reads=r.reads)
                        for r in (first, second)]), second.tokens


def pair(name, source, padded):
    first, t1 = query(name, source, padded)
    repeat, t2 = query(name, source, padded)
    shared = set(t1).intersection(t2)
    return dict(first=first, repeat=repeat, overlap=len(shared),
                common=[[i for i, token in enumerate(ts) if token in shared] for ts in (t1, t2)])


def dataset(replay):
    stats = json.loads((ROOT / "results/benchmark.json").read_text())
    fb = stats["facebook"]
    result = dict(replay=replay, width=WIDTH, networks={},
                  benchmark={k: fb[k] for k in ("m", "n", "limit", "table_bytes", "padded_bytes")},
                  costs=[[g["limit"], g["one"]["median_ms"], g["two"]["median_ms"]]
                         for g in stats["stars"]])
    result["benchmark"].update({k: fb[k]["median_ms"] for k in ("one", "two", "setup")})
    result["benchmark"]["checks"] = [fb[k]["count"] for k in ("one", "two")]
    result["benchmark"]["mismatches"] = len(fb["mismatches"])
    for name, (title, graph, layout) in NETWORKS.items():
        _, _, meta = index(name)
        record = dict(title=title, layout=layout, limit=meta["limit"], slots=meta["slots"],
                      edges=[chr(v) + chr(u) for v in sorted(graph) for u in sorted(graph[v]) if u > v])
        if replay:
            record["runs"] = {v + str(p): pair(name, v, bool(p)) for v in layout for p in [0, 1]}
        result["networks"][name] = record
    return result


def page(replay=False):
    folder = ROOT / "ui"
    return ((folder / "index.html").read_text()
            .replace("/*style*/", (folder / "style.css").read_text())
            .replace("/*script*/", (folder / "app.js").read_text())
            .replace("/*data*/", json.dumps(dataset(replay), separators=(",", ":"))))


class Handler(BaseHTTPRequestHandler):
    def send(self, status, content, mime):
        body = content.encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parts = urlsplit(self.path)
        if parts.path == "/":
            return self.send(200, page(), "text/html")
        if parts.path != "/query":
            return self.send(404, "Not found", "text/plain")
        params = parse_qs(parts.query)
        try:
            name, v, pad = (params[k][0] for k in ("graph", "source", "padded"))
            if name not in NETWORKS or v not in NETWORKS[name][2] or pad not in ("0", "1"):
                raise ValueError()
        except (KeyError, ValueError):
            return self.send(400, "Invalid query", "text/plain")
        self.send(200, json.dumps(pair(name, v, pad == "1")), "application/json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="generate explorer.html and exit")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.export:
        target = ROOT / "explorer.html"
        target.write_text(page(replay=True))
        print(target)
    else:
        try:
            server = HTTPServer(("127.0.0.1", args.port), Handler)
        except PermissionError:
            raise SystemExit("Local listening ports are blocked. Open explorer.html for replay mode.")
        with server as httpd:
            print(f"Open http://127.0.0.1:{httpd.server_port}/   (Ctrl+C to stop)", flush=True)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
