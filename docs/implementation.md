# How XorMM stores a graph

Each person is a key in a multimap. The values for that key are the person’s friends. We store each friendship in both directions so either person can look up the other.

## Building the table

In the [four-person example](../README.md#try-it), A’s list is B, C, D. To retrieve the second entry, the server needs A’s search token and the number 2. Together they identify three cells in a shared table. XORing those cells recovers the encrypted ID for C.

Here’s how [setup](../xormm/core.py) makes that work.

1. **Choose the cells.** The client derives a token for each person using HMAC-SHA256. It uses that token as a second HMAC key to pick one cell in each third of the table for every list position.
2. **Find an order.** Pick a cell used by just one remaining entry. Save the entry and cell together, then remove the entry from consideration. Repeat until all entries are accounted for. If this process gets stuck, try a fresh key.
3. **Fill the table.** Start with random bytes. Work through the saved entries backwards. For each entry, set the chosen cell to the encrypted ID XORed with the other two cells. Reading all three together cancels those two values and returns the encrypted ID.

The client encrypts each 8-byte ID with AES-256-GCM. The nonce takes 12 bytes and the tag takes 16, giving 36 bytes per cell. The tag also binds the ID to its source and list position. A lookup past the end of a list produces a block that almost certainly fails authentication. The client discards it.

This prototype uses two HMAC steps in place of the paper’s constrained PRF. It assumes the server follows the protocol. The server sees repeated tokens and table addresses. The client cannot detect missing results from a dishonest server. Changes to the graph require rebuilding the table.

## Try a query in Python

From the project root with the [environment active](../README.md#run-fresh-searches), run `python3` and paste this example. Here 1 through 4 stand for A through D.

```python
from xormm import WIDTH, setup
from xormm.graphs import graph_from_edges

graph = graph_from_edges([(1, 2), (1, 3), (1, 4), (2, 3)])
client, server, stats = setup(graph, trace=True)

assert client.one_hop(server, 4) == {1}
server.trace.clear()
assert client.two_hop(server, 4) == {2, 3}
assert sum(batch.blocks for batch in server.trace) * WIDTH == 432
```

## What a search costs

Let ℓ be the largest friend count in the graph and d the starting person’s friend count. Each token costs 32 bytes to send. The server reads three cells per returned block.

| Search | Tokens sent | Blocks returned |
| --- | ---: | ---: |
| One hop | 1 | ℓ |
| Two hops without padding | 1 + d | ℓ(1 + d) |
| Two hops with padding | 1 + ℓ | ℓ(1 + ℓ) |

For D in **Four friends**, ℓ is 3 and d is 1. Padding raises the response from 6 blocks (216 bytes) to 12 blocks (432 bytes). These sizes count the encrypted blocks alone.

## Facebook benchmark

The [saved run](../results/benchmark.json) used 176,468 directed entries. The table held 217,089 cells. We calculated the padded baseline as 4,039 people × 1,045 cells × 36 bytes.

| Operation | Trials | Median local time |
| --- | ---: | ---: |
| Build and verify the index | 5 | 3.118 s |
| One hop | 4,039 | 11.63 ms |
| Padded two hops | 3 | 11.814 s |

The three two-hop searches started at vertices 11, 2023 and 107. They had 1, 25 and 1,045 friends respectively. Timings include work on both sides of the query. They exclude network delays and the comparison with the original graph.

[Storage](../results/storage.png) · [Response size](../results/response.png) · [Latency](../results/latency.png) · [Repeated tokens](../results/leakage.png)

## Run the checks

Run these commands in the project root with the virtual environment active. The quick benchmark writes to `results/small.json` and `results/small/`.

```sh
python3 -m unittest -v
python3 -m xormm.demo
python3 -m benchmarks.evaluate
```

The full benchmark and export commands below **replace the saved results, plots and offline demos**.

```sh
python3 -m benchmarks.evaluate --facebook
python3 app.py --export
python3 -m xormm.demo --html
```
