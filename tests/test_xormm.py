import random
import unittest
from unittest.mock import patch

import numpy as np

from xormm.graphs import exact_two, graph_from_edges, load_graph, toy
from xormm.core import WIDTH, peel, positions, setup, solve


class GraphTests(unittest.TestCase):
    def test_known_answers(self):
        graph = toy()
        client, server, stats = setup(graph)
        self.assertEqual((stats["m"], stats["n"], server.limit), (4, 8, 3))
        self.assertEqual(server.table.shape, (42, 36))
        self.assertEqual(server.table.dtype, np.uint8)
        self.assertFalse(server.table.flags.writeable)
        for v, direct, second in zip("ABCD", ["BCD", "AC", "AB", "A"], ["", "D", "D", "BC"]):
            self.assertEqual(client.one_hop(server, ord(v)), set(map(ord, direct)))
            self.assertEqual(client.two_hop(server, ord(v)), set(map(ord, second)))

    def test_normalization_and_isolates(self):
        graph = graph_from_edges([(0, 1), (1, 0), (1, 0), (2, 2)], [3])
        self.assertEqual(graph, {0: {1}, 1: {0}, 2: set(), 3: set()})
        for graph in [graph, {3: set()}, {}]:
            client, server, _ = setup(graph, trace=True)
            for source in [3, 999]:
                self.assertEqual(client.two_hop(server, source), set())
                self.assertEqual(len(server.trace[-1].tokens), server.limit)

    def test_random_graphs_and_two_paths_to_same_person(self):
        rng = random.Random(666)
        graphs = [graph_from_edges([(0, 1), (0, 2), (1, 3), (2, 3)])]
        for p in [.1, .35, .9]:
            graphs.append(graph_from_edges(((i, j) for i in range(15)
                          for j in range(i) if rng.random() < p), range(15)))
        for graph in graphs:
            client, server, _ = setup(graph)
            for v in graph:
                self.assertEqual(client.one_hop(server, v), graph[v])
                for padded in (True, False):
                    self.assertEqual(client.two_hop(server, v, padded=padded), exact_two(graph, v))

    def test_repeated_batches(self):
        for swapped, degree in [(False, 1), (True, 3)]:
            client, server, _ = setup(toy(swapped), trace=True)
            for _ in range(2):
                client.two_hop(server, ord("D"))
            first, batch1, repeat, batch2 = server.trace
            self.assertEqual(first, repeat)
            self.assertEqual((len(first.tokens), first.blocks, first.reads), (1, 3, 9))
            for batch in [batch1, batch2]:
                self.assertEqual((len(batch.tokens), batch.blocks, batch.reads), (3, 9, 27))
                self.assertEqual((first.blocks + batch.blocks) * WIDTH, 432)
            common = set(batch1.tokens).intersection(batch2.tokens)
            self.assertEqual(len(common), degree)
            self.assertEqual(common, {client.token(x) for x in toy(swapped)[ord("D")]})
            client.two_hop(server, ord("D"), padded=False)
            self.assertEqual(len(server.trace[-1].tokens), degree)

    def test_facebook_shape(self):
        graph = load_graph()
        self.assertEqual((len(graph), sum(map(len, graph.values())), max(map(len, graph.values()))),
                         (4039, 176468, 1045))

    def test_invalid_graph(self):
        for graph in [{1: {1}}, {1: {2}}, {-1: set()}, {2**64: set()}]:
            with self.assertRaises(ValueError):
                setup(graph)


class IndexTests(unittest.TestCase):
    def test_positions(self):
        for i in range(1, 50):
            slots = positions(bytes(32), i, 11)
            self.assertEqual([j // 11 for j in slots], [0, 1, 2])

    def test_stale_pivots_and_reverse_assignment(self):
        rows = [(0, 2, 4), (0, 3, 4), (1, 3, 4)]
        stack = peel(rows, 6)
        self.assertEqual(len(stack), 3)
        targets = np.arange(3 * WIDTH, dtype=np.uint8).reshape(3, WIDTH)
        table = solve(rows, stack, targets, 6)
        for row, target in zip(rows, targets):
            np.testing.assert_array_equal(np.bitwise_xor.reduce(table[list(row)]), target)
        self.assertIsNone(peel([(0, 1, 2)] * 2, 3))

    def test_retry_and_failure_bound(self):
        with patch("xormm.core.peel", side_effect=[None, None]):
            with self.assertRaisesRegex(RuntimeError, "after 2 attempts"):
                setup(toy(), max_attempts=2)
        attempts = []
        def fail_once(rows, size):
            attempts.append(rows)
            return None if len(attempts) == 1 else peel(rows, size)
        with patch("xormm.core.peel", side_effect=fail_once):
            client, server, stats = setup(toy())
        self.assertGreaterEqual(stats["retries"], 1)
        self.assertNotEqual(attempts[0], attempts[1])
        self.assertEqual(client.two_hop(server, ord("D")), {ord("B"), ord("C")})

    def test_aad_and_corrupt_block(self):
        client, server, _ = setup(toy())
        a = ord("A")
        reply = server.evaluate([client.token(a)])[0]
        self.assertEqual(client.filter(ord("D"), reply), set())
        self.assertEqual(client.filter(a, np.roll(reply, 1, axis=0)), set())
        reply[0, -1] ^= 1
        self.assertEqual(client.filter(a, reply), {ord("C"), ord("D")})

    def test_wrong_index_and_fresh_keys(self):
        client, server, _ = setup(toy())
        other, _, _ = setup(toy())
        self.assertNotEqual(client.token(65), other.token(65))
        self.assertFalse(other.one_hop(server, 65))


if __name__ == "__main__":
    unittest.main()
