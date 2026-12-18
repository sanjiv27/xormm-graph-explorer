"""Exercise the HTTP handler without opening a listening port."""
import json
import socket
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

from xormm.web import Handler, NETWORKS, dataset
from xormm.graphs import exact_two


def request(url):
    client, server = socket.socketpair()
    with client, server, patch.object(Handler, "log_message"):
        client.sendall(f"GET {url} HTTP/1.0\r\nHost: localhost\r\n\r\n".encode())
        def serve():
            try:
                Handler(server, ("127.0.0.1", 12345), None)
            finally:
                server.shutdown(socket.SHUT_WR)
        client.settimeout(5)
        server.settimeout(5)
        with ThreadPoolExecutor(1) as pool, client.makefile("rb") as response:
            task = pool.submit(serve)
            headers, body = response.read().split(b"\r\n\r\n", 1)
            task.result()
        return int(headers.split()[1]), body.decode()


class ExplorerTests(unittest.TestCase):
    def test_live_page_and_bad_requests(self):
        status, html = request("/")
        self.assertEqual(status, 200)
        self.assertIn('"replay":false', html)
        self.assertNotIn('"runs":', html)
        self.assertEqual(request("/app.py")[0], 404)
        self.assertEqual(request("/query?graph=toy&source=M&padded=1")[0], 400)
        self.assertEqual(request("/query")[0], 400)

    def test_queries_and_replays(self):
        replay = dataset(True)
        for name, (_, graph, layout) in NETWORKS.items():
            net = replay["networks"][name]
            self.assertEqual(set(map(ord, layout)), set(graph))
            for v in layout:
                degree = len(graph[ord(v)])
                for p in [0, 1]:
                    status, payload = request(f"/query?graph={name}&source={v}&padded={p}")
                    self.assertEqual(status, 200)
                    for result in [json.loads(payload), net["runs"][v+str(p)]]:
                        self.assertEqual(result["overlap"], degree)
                        for i, which in enumerate(["first", "repeat"]):
                            copy = result[which]
                            self.assertEqual(set(map(ord, copy["direct"])), graph[ord(v)])
                            self.assertEqual(set(map(ord, copy["answer"])), exact_two(graph, ord(v)))
                            a, b = copy["rounds"]
                            self.assertEqual(len(a["tokens"]), 1)
                            self.assertEqual(len(b["tokens"]), net["limit"] if p else degree)
                            self.assertEqual(len(result["common"][i]), degree)
                            for batch in [a, b]:
                                self.assertEqual(batch["reads"], 3 * batch["blocks"])
                                self.assertEqual(batch["blocks"], net["limit"] * len(batch["tokens"]))
                                self.assertTrue(all(len(t) == 8 for t in batch["tokens"]))
