# XorMM Graph Explorer

**Can a server answer a friend-of-a-friend query without learning how many friends you have?**

We built an encrypted index for an undirected graph. Every lookup returns the same number of blocks. In the example below D has three friends, yet the server returns five blocks in the first round. The client can tell which three decrypt successfully. The server can still recognize a token it has seen before. Running the same two-hop query twice shows why that matters.

![XorMM explorer in dark mode. D has three direct neighbors, seven people exactly two hops away and a 1,080-byte response.](docs/explorer.png)

*The 14-person example. Orange marks direct neighbors. Teal marks people exactly two hops away. The trace shows the two requests that produced the result.*

[Run the explorer](#run-the-explorer) · [Walk through a query](#walk-through-a-query) · [Build the index](#build-the-index) · [See the leakage](#what-a-repeated-search-reveals) · [Results](#measured-results) · [Reproduce the experiments](#reproduce-the-experiments) · [Troubleshooting](#troubleshooting)

## Run the explorer

### Open it without installing anything

Download [explorer.html](demos/explorer.html) and open the saved file in a browser. On GitHub, use **Download raw file**. The file contains its own styles, JavaScript and recorded searches. No Python process or internet connection is needed. The [smaller demo](demos/demo.html) focuses on the two four-person graphs.

### Run fresh queries

To get the project, clone the private repository with an account that has access.

```sh
git clone https://github.com/sanjiv27/xormm-graph-explorer.git
cd xormm-graph-explorer
```

The commands below assume macOS or Linux and a shell in the repository root. Python 3.11 is a convenient choice for the pinned dependencies. The recorded measurements used Python 3.9.6. To check the version selected by your shell, run `python3 --version`.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 app.py
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Leave the terminal open while you use the app. Press **Ctrl+C** there to stop it. For a different port run `python3 app.py --port 8766` and change the URL to match.

| Entry point | Where the results come from | When to use it |
|---|---|---|
| `demos/explorer.html` | Two saved Python traversals per graph, source and padding choice | Give a repeatable walkthrough without a server |
| `python3 app.py` | Fresh traversals on a cached index for each example graph | See how the same real tokens mix with new dummy tokens |
| `python3 -m xormm.demo` | New keys and fresh toy traversals with a printed trace | Check each round in a terminal |
| `python3 -m xormm.demo --facebook 11` | A new index over the bundled SNAP edge list | Test a real vertex and compare both answers with plaintext |
| **Benchmarks** tab | Measurements from [benchmark.json](results/benchmark.json) | Inspect the saved experiments without running them again |

The browser can query the 14-person circle and both four-person graphs. The Facebook dataset is used by the command line and benchmark scripts. Switching to **Benchmarks** never starts a large traversal.

### What to try first

1. Choose **Four friends** and start at **D**. Leave **Pad the second round** on. You should get A as a direct friend and B and C as two-hop results.
2. Hover over B or focus it with Tab. The graph highlights D → A → B. If there are multiple shortest paths the interface highlights one of them.
3. Turn padding off. D’s result stays the same. The response falls from 432 bytes to 216 bytes. The server can now count the number of friends directly from the second request.
4. Turn padding on and choose **Compare runs**. Both requests have three tokens. One token appears in both.
5. Choose **Swap A and D**, keep D selected and compare again. All three tokens repeat. The public graph sizes are unchanged.

Clicking a result makes it the new source. Drag to pan. The controls in the graph let you zoom, reset the view or expand it. Press Escape to leave the expanded view. The theme button switches between light and dark without issuing a query. The first visit follows your system setting. The browser remembers a preference when it allows local storage.

## Walk through a query

Our graph has one undirected edge for each friendship. We turn it into a **multimap**, a lookup table where one key can have several values. For example, the edge AD contributes D to A’s list and A to D’s list. The two directions are separate encrypted entries.

| Symbol | Meaning | Four friends | Facebook |
|---|---|---:|---:|
| m | Number of vertices | 4 | 4,039 |
| E | Set of undirected edges, shown by size | 4 | 88,234 |
| n | Number of directed entries, twice the edge count | 8 | 176,468 |
| ℓ | Maximum number of neighbors of any vertex | 3 | 1,045 |
| s | Number of 36-byte cells in the index | 42 | 217,089 |
| b | Number of cells in each of the three regions | 14 | 72,363 |

Write N(v) for v’s direct neighbors. We want vertices whose **shortest path** from v has length exactly two.

$$
N_2(v) = \left(\bigcup_{u \in N(v)} N(u)\right) \setminus \left(N(v) \cup \{v\}\right).
$$

A two-edge walk can return to the source or reach an existing friend through a triangle. Subtracting both sets removes these cases. Taking a union removes duplicates. This is why B’s only answer is D even though B → A → C also takes two steps. B and C already share an edge.

### D’s two rounds

The edges are AB, AC, AD and BC. A has the largest list, so each token returns three candidate blocks.

```text
      D
      |
      A
     / \
    B---C
```

| Step | What the client does | What the index server observes |
|---|---|---|
| First round | Send D’s token. One candidate decrypts to A. Two fail authentication. | 1 token, 9 logical cell reads, 3 blocks |
| Second round | Shuffle A’s token with two fresh dummy tokens. Keep the permutation locally. | 3 tokens, 27 logical cell reads, 9 blocks |
| Local filtering | A’s list yields B, C and D. Drop D. Keep B and C. | No return message identifying the valid results |

That gives **4 tokens, 36 reads and 12 returned blocks**. The request carries 4 × 32 = 128 bytes. The response carries 12 × 36 = 432 bytes. Reads count uses of a cell, so the number of distinct addresses may be smaller. The traffic numbers describe the simulated protocol. They exclude HTTP headers, encoded JSON and the extra lookups used to check correctness.

## Build the index

[xormm/graphs.py](xormm/graphs.py) builds a dictionary of neighbor sets. [xormm/core.py](xormm/core.py) implements the cryptographic operations, setup and query logic. The index is static. Its keys and table must stay together for the lifetime of a build.

### 1. Encode a row

A row identifies a source v, its one-based ordinal i and the neighbor u at that ordinal. The code visits sources and their neighbors in ascending order. IDs and ordinals are unsigned 8-byte integers in big-endian order. The toy examples use `ord("A")` through `ord("D")`. The real graph uses its numeric IDs.

The client uses independent random 32-byte position and encryption keys. Here `||` means byte concatenation. The strings in quotes are literal ASCII bytes. The region number t is a single byte.

```text
token(v)  = HMAC-SHA256(position_key, "person/" || encode(v))
digest(t) = HMAC-SHA256(token(v), "slot/" || encode(i) || byte(t))
slot(t)   = t × b + (big_endian_integer(digest(t)) mod b),  t = 0, 1, 2
AAD(v,i)  = "edge/" || encode(v) || encode(i)
```

The server can reproduce the addresses from a token and an ordinal. It does not receive the key that creates other people’s tokens. The three address ranges are disjoint, so one row always selects three different cells. Different rows can share cells.

### 2. Peel the rows

With default slack β = 32, the implementation chooses the smallest positive multiple of three at least as large as ⌊1.23n⌋ + β. Write s = 3b. For n = 8 this rounds 41 up to 42 cells.

Each row imposes a single equation. Once a target ciphertext C is assigned, the XOR of its three cells must equal C. A cell used by just one remaining row can serve as its **pivot**.

1. Record each cell’s current row count and the XOR of its incident row IDs.
2. Queue cells with count one. At count one the XOR is the ID of the only remaining row, including when that ID is zero.
3. Pop a cell and recheck its count. Skip stale queue entries. Save the row and pivot on the stack, then remove the row from all three cells.
4. If the queue empties early, choose a new position key and rebuild the addresses. The default limit is 64 attempts. After that, setup raises an error. The caller can explicitly increase `beta`.

A larger table can make peeling easier at the cost of storage. The factor 1.23 is a design target. Success on a particular graph still depends on the sampled positions.

### 3. Encrypt and solve in reverse

After a successful peel, the client encrypts each 8-byte neighbor with AES-256-GCM. A set tracks randomly sampled nonces during the build. Any duplicate is resampled. Associated data binds the ciphertext to its expected source and ordinal.

| Component | Bytes | Purpose |
|---|---:|---|
| Nonce | 12 | Distinct input for each encryption under the build key |
| Encrypted neighbor | 8 | Fixed-width vertex ID |
| Authentication tag | 16 | Checks the payload and associated data |
| **Total per target** | **36** | Also the width of a table cell and a returned candidate |

Initialize the entire NumPy table with random bytes. Visit the stack backwards. If p is the pivot and q and r are the other cells, set **X[p] = C ⊕ X[q] ⊕ X[r]**. XORing all three now gives C because each of the other two values cancels itself.

For a small example, imagine one byte from each cell. With target `0xA6` and other values `0x12` and `0x34`, the pivot is `0x80`. Reading back `0x80 XOR 0x12 XOR 0x34` recovers `0xA6`. The implementation applies the same operation to all 36 bytes.

**Why reverse order works.** At the moment a row was peeled, its pivot belonged to no other row still present. Those still-present rows are exactly the rows solved before it in reverse. Updating the pivot therefore leaves all previously solved equations intact. Randomizing the free cells after solving could break them. Setup checks every original equation in batches and marks the finished array read-only.

### 4. Retrieve and filter

The index server evaluates every ordinal from 1 through ℓ for every token. It XORs the three addressed cells and returns the result. If no real entry was assigned to that ordinal, there is no equation requiring a valid ciphertext. The client attempts authenticated decryption with the expected associated data. It drops invalid tags. A missing candidate need not be statistically independent of the table or other responses.

To expand one hop further, the client makes a token for each direct neighbor. If padding is enabled it appends fresh 32-byte random strings until there are ℓ requests. It shuffles the list with system randomness. Every request takes the same server path. The client processes dummy responses but never keeps their results.

## What a repeated search reveals

| Start | Direct neighbors | Exactly two hops | Unpadded round 2 tokens | Padded round 2 tokens | Tokens shared on repeat |
|---|---|---|---:|---:|---:|
| A | B, C, D | ∅ | 3 | 3 | 3 |
| B | A, C | D | 2 | 3 | 2 |
| C | A, B | D | 2 | 3 | 2 |
| D | A | B, C | 1 | 3 | 1 |

The original edges are AB, AC, AD and BC. The comparison graph has DB, DC, DA and BC. Both have m = 4, n = 8 and ℓ = 3. For D the first round reads nine cells and returns three blocks. Round two reads 27 and returns nine. This costs 432 response bytes plus 128 request bytes before framing. Logical reads count repeated cell addresses.

**A single response length hides the degree.** An ordinary list returns one block per friend. XorMM always returns ℓ blocks per token. Expanding only real friends would reveal the degree through the next request count. Padding fixes that count too.

**Repeating the traversal exposes the degree.** Under one index key the same real neighbor tokens appear in both shuffled batches. The fresh dummies change. Except for token collisions, the intersection size is exactly the degree. The server only needs token equality and traversal boundaries. The demo compares full tokens and shows short hashes. In the random-function model a union bound on accidental collisions is at most (2ℓ choose 2) / 2²⁵⁶. Using a PRF adds its distinguishing term. Earlier searches can also expose links.

This rules out a graph-level guarantee that reveals only public sizes and repeated sources. It is consistent with the underlying multimap allowing equality between individual queries. Swapping A and D keeps the sizes fixed but changes the intersection for D. See the [observed counts](results/leakage.png).

![Two searches for D in the 14-person graph. Three token fingerprints repeat across the two batches of five.](docs/compare.png)

*D has three friends in the social circle. The two requests each carry five tokens. Python compares the full 32-byte tokens before the browser highlights the matching positions. A short fingerprint is only a display label.*

### Which observer learns what?

| Observer | What it can see |
|---|---|
| Client | The source, keys, shuffled batch positions and decrypted results |
| Simulated index server | Table contents, dimensions, tokens, equality across requests, addressed cells, order, batch sizes and response lengths |
| Local demonstration process | Both roles, plaintext reference graph, query parameters, expected answers and timings |
| Reader of a saved HTML demo | Example graph, answers, recorded counts and abbreviated token hashes |

**Security boundary.** This is a static simulation with an honest-but-curious index server. The process running the HTTP interface contains the client and the reference graph too. A source label is visible in its URL. The demonstration is designed to show what the index server can infer inside that simulation. Use only sample data.

The prototype uses two levels of HMAC in place of the paper’s constrained PRF. The experiments establish correctness on the tested inputs. They do not prove adaptive security. AES-GCM checks individual candidates. A malicious server can omit a result or return a damaged block that gets discarded as invalid. There is no proof of completeness. The code does not hide timing or address equality. Updates require rebuilding the index.

### How the cost grows

Let d be the source degree. One request token occupies 32 bytes. Every candidate occupies 36 bytes and costs three logical reads.

| Search | Request tokens | Candidate blocks | Logical reads | Response bytes |
|---|---:|---:|---:|---:|
| One hop | 1 | ℓ | 3ℓ | 36ℓ |
| Two hops without second-round padding | 1 + d | ℓ(1 + d) | 3ℓ(1 + d) | 36ℓ(1 + d) |
| Two hops with padding | 1 + ℓ | ℓ(1 + ℓ) | 3ℓ(1 + ℓ) | 36ℓ(1 + ℓ) |

The storage cost is 36s bytes for the table. Naive padding uses 36mℓ bytes. Their ratio is s/(mℓ) when ℓ is positive. A large difference between average degree and maximum degree can save storage while making two-hop queries expensive.

Peeling scans the rows and cells in linear time per attempt. The implementation also sorts the vertices and their neighbor sets. Setup keeps the input graph, address triples, stack, nonce set, targets and table in memory. The server materializes each entire batch of candidate blocks. The peak query buffer for the padded second round alone is 36ℓ² bytes, before Python and NumPy overhead.

## Measured results

[Full measurements](results/benchmark.json) · [Storage](results/storage.png) · [Response bytes](results/response.png) · [Latency](results/latency.png)

On the [Stanford SNAP combined Facebook graph](https://snap.stanford.edu/data/ego-Facebook.html) we measured 4,039 vertices, 88,234 unique edges, 176,468 entries and ℓ = 1,045. Every one-hop query matched the plaintext set. We ordered vertices by degree and then ID. The first, middle and last vertices were 11, 2023 and 107 with degrees 1, 25 and 1,045. All three padded two-hop answers matched. This is a sample of three sources.

| Operation | Trials | Median | p95 | Response bytes per query |
|---|---:|---:|---:|---:|
| Setup including verification | 5 | 3.118 s | 3.844 s | — |
| One hop | 4,039 | 11.63 ms | 17.13 ms | 37,620 |
| Padded two hops | 3 | 11.814 s | 12.127 s | 39,350,520 |

The two-hop p95 summarizes just three observations. The payload sizes follow from the block counts. We measured local execution without a network. Setup includes validation, retries, encryption, assignment and verification. It excludes file loading. Query times include token generation, server evaluation, client filtering and set operations. Plaintext comparisons run outside the timer. Queries use the last index built. No Facebook setup needed a retry. Three of the 80 synthetic builds needed one retry each.

**Storage.** The NumPy table holds 217,089 cells or 7,815,204 bytes. A padded baseline would require 4,220,755 cells or 151,947,180 bytes at the same width. This baseline is calculated. The table uses 5.1434% of that space. The estimate 1.23 × average degree / maximum degree gives 5.1426%. The two client keys total 64 bytes. These numbers exclude object overhead, public dimensions, setup workspace and the plaintext benchmark graph. On the tiny example the 32-cell slack dominates. The table uses 42 cells versus 12 padded.

**Time and traffic.** The controlled graphs split 128 edges into equal stars over 256 vertices with isolates as needed. We queried leaf 128 for 25 trials per operation per maximum degree. Each configuration used ten setup trials. Moving from ℓ = 16 to ℓ = 128 raised the median two-hop latency from 3.36 ms to 204.35 ms. One hop costs ℓ blocks. A padded traversal costs ℓ + ℓ² blocks even for a leaf. At the Facebook maximum this is 1,093,070 blocks. The global maximum determines the cost for every source.

**Degree ambiguity.** Facebook has 227 distinct degrees. Only 30 occur once. A degree of 25 leaves 55 possible people. This count assumes the observer already has the same graph’s degree distribution.

**Environment.** Apple M2, 8 cores, 8 GB, macOS 26.0.1 arm64, Python 3.9.6, cryptography 46.0.3, NumPy 1.26.4, Matplotlib 3.9.4. Peak process RSS through the full benchmark before plotting was 126.7 MiB. This includes the harness and earlier runs. Fresh keys, shuffles and local timing vary between runs.

![Serialized table storage versus calculated padded storage](results/storage.png)

### Controlled cost measurements

Every graph below has 256 vertices, 128 edges and 348 index cells. Vertex 128 is always a leaf. Changing the center degrees lets us measure how much the busiest person affects a query for someone with only one friend.

| ℓ | Setup median (ms) | Setup retries across 10 builds | One hop median (ms) | Two hops median (ms) | Two hops p95 (ms) | Two-hop response (bytes) |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 9.178 | 1 | 0.017 | 0.045 | 0.264 | 72 |
| 2 | 8.517 | 1 | 0.028 | 0.102 | 0.347 | 216 |
| 4 | 8.838 | 0 | 0.089 | 0.268 | 0.525 | 720 |
| 8 | 6.349 | 1 | 0.094 | 0.932 | 1.505 | 2,592 |
| 16 | 6.541 | 0 | 0.186 | 3.360 | 4.704 | 9,792 |
| 32 | 4.910 | 0 | 0.365 | 11.904 | 13.610 | 38,016 |
| 64 | 4.922 | 0 | 0.691 | 45.111 | 50.063 | 149,760 |
| 128 | 4.950 | 0 | 1.431 | 204.348 | 272.732 | 594,432 |

![Response size on synthetic star graphs](results/response.png)

![Median and p95 latency on synthetic star graphs](results/latency.png)

## Reproduce the experiments

Run from the repository root with the virtual environment active. The pinned libraries are cryptography for HMAC and AES-GCM, NumPy for the table and statistics, and Matplotlib for the figures. The HTTP server and test runner use the standard library. The benchmark imports the Unix `resource` module. Use macOS or Linux to reproduce it.

```sh
python3 -m unittest -v
python3 -m xormm.demo
python3 -m benchmarks.evaluate
```

The quick benchmark writes `results/small.json` and plots to `results/small/`. These are ignored by Git. To reproduce the full study and update the offline copies, run the following commands. They replace the saved measurements, graphs and HTML exports in this checkout.

```sh
python3 -m benchmarks.evaluate --facebook
python3 app.py --export
python3 -m xormm.demo --html
```

Run `python3 -m benchmarks.plots` to regenerate just the figures from the existing benchmark JSON. The PNGs and README describe the archived experiment. If you replace the JSON, refresh any reported numbers and screenshots before presenting a new run. Fresh keys, shuffled tokens, retries and machine load can change between executions.

### Check the data

The bundled [compressed edge list](data/facebook_combined.txt.gz) comes from Stanford SNAP. The SHA-256 digest below identifies the original compressed bytes.

```text
125e84db872eeba443d270c70315c256b0af43a502fcfe51f50621166ad035d7
```

On macOS run `shasum -a 256 data/facebook_combined.txt.gz`. On Linux use `sha256sum data/facebook_combined.txt.gz`. The graph loader accepts plain text and gzip files. Each nonempty line should contain two integer IDs separated by whitespace. A `#` starts a comment. Reversed and duplicate edges collapse into one friendship. Self-loops contribute a known vertex without adding a neighbor. Use `vertices=` to retain isolated IDs that never appear in any line.

### Read the raw output

[results/benchmark.json](results/benchmark.json) contains the following objects.

| Key | Contents |
|---|---|
| `environment` | Platform, CPU count, library versions, block width and data checksum |
| `toy`, `stars[]`, `facebook` | Dimensions, byte counts, setup samples, per-build retries, degree frequencies and query measurements |
| `one`, `two` within a run | Sources in trial order, elapsed milliseconds, median, p95, blocks, logical reads and response bytes |
| `two_degrees` | Source degrees in the same order as the two-hop samples |
| `leakage`, `swapped` | Toy counts for ordinary lists, unpadded and padded expansion and repeated batches |
| `mismatches` within a run | Query type, source, missing answers and unexpected answers |
| `process_peak_bytes_so_far` | Peak resident memory for the process through that point, including earlier graphs |

The script checks plaintext sets after each timed query. It records mismatches in JSON and exits before plotting if the measured answers disagree. The separate leakage check raises immediately on a mismatch. The plotted counts and payload sizes come from the protocol dimensions. They do not include network latency or serialization of the local UI.

## Use the Python API

Here is a complete example you can run from the project directory. The fifth vertex is isolated. The triangle tests the exclusion of direct friends.

```python
from xormm.graphs import graph_from_edges, exact_two
from xormm import WIDTH, setup

graph = graph_from_edges([(1, 2), (1, 3), (1, 4), (2, 3)], vertices=range(1, 6))
client, server, stats = setup(graph, trace=True)

assert client.one_hop(server, 4) == {1}
server.trace.clear()
answer = client.two_hop(server, 4)
assert answer == exact_two(graph, 4) == {2, 3}
assert sum(r.blocks for r in server.trace) * WIDTH == 432
assert client.two_hop(server, 4, padded=False) == answer
assert client.two_hop(server, 5) == set()
print(stats)
```

`setup` expects a simple undirected adjacency dictionary whose values are sets. The IDs must fit within an unsigned 64-bit integer. Invalid graphs raise `ValueError`. With tracing disabled the server has no trace list. With tracing enabled, each evaluation appends a `Batch` with full tokens, returned block count and logical reads. Clear it between experiments if you need per-search totals.

### Local HTTP interface

The server binds to `127.0.0.1`. It provides a demonstration interface. It has no authentication and is intended for the local machine only.

| Request | Behavior |
|---|---|
| `GET /` | Assemble the current HTML, JavaScript, CSS, graph layouts and saved benchmark summary |
| `GET /query?graph=toy&source=D&padded=1` | Run two traversals against the same index and return the results and token comparison |
| Missing or invalid graph, source or padding value | HTTP 400 |
| Unknown path | HTTP 404 |

Use `circle`, `toy` or `swap` for `graph`. Use an uppercase vertex label present in that graph. Set `padded` to `0` or `1`. With the app running, try this from another terminal.

```sh
curl -fsS 'http://127.0.0.1:8765/query?graph=toy&source=D&padded=1' | python3 -m json.tool
```

The JSON contains `first` and `repeat`. Each has `direct`, `answer` and two `rounds`. Each round includes abbreviated token hashes, blocks and reads. `overlap` counts common full tokens. `common` contains the zero-based positions to highlight in each second-round batch. For the request above, expect `direct = ["A"]`, `answer = ["B", "C"]` and `overlap = 1`. Actual fingerprints and order vary.

[xormm/web.py](xormm/web.py) caches one index per example graph. Each request uses its own trace. Each traversal is checked against the plaintext two-hop answer. An additional one-hop query separately checks the direct list. Only the two rounds from a single traversal count toward **Per search**. Restarting the process rebuilds indexes with fresh keys. The exported explorer stores 44 paired cases from 22 source choices and two padding settings.

## Tests and project files

Run commands from the repository root. The Python modules use package imports, so use `python3 -m` for the demo and benchmark commands.

```text
xormm-graph-explorer/
├── app.py             Start the explorer or export it
├── README.md
├── requirements.txt
├── xormm/             Index, graph logic, web handler and command-line demo
├── ui/                HTML templates, JavaScript and CSS
├── demos/             Standalone HTML files you can open directly
├── benchmarks/        Experiment runner and plotting code
├── tests/             Unit tests and HTTP handler checks
├── data/              Compressed SNAP edge list
├── results/           Measurements and generated figures
└── docs/              Screenshots for this README
```

| File | Responsibility |
|---|---|
| [xormm/core.py](xormm/core.py) | HMAC addressing, nonce handling, peeling, reverse assignment, server XOR and client filtering |
| [xormm/graphs.py](xormm/graphs.py) | Normalize graph input, construct the two toy worlds and compute the plaintext reference |
| [app.py](app.py) | Start the local HTTP server or write the offline explorer |
| [xormm/web.py](xormm/web.py) | Define the example graphs, cache their indexes and serve queries |
| [xormm/paths.py](xormm/paths.py) | Resolve the dataset, UI, results and export directories from the checkout |
| [ui/index.html](ui/index.html), [ui/style.css](ui/style.css), [ui/app.js](ui/app.js) | Page template, theme, graph interaction, results, token comparison and benchmark view |
| [xormm/demo.py](xormm/demo.py), [ui/replay.html.in](ui/replay.html.in) | Command-line walkthrough and four-person HTML template |
| [benchmarks/evaluate.py](benchmarks/evaluate.py), [benchmarks/plots.py](benchmarks/plots.py) | Benchmarks, degree counts, recorded measurements and plots |
| [tests/test_xormm.py](tests/test_xormm.py) | Toy answers, graph validation, isolates, duplicate paths, random graphs, tag checks, wrong keys, peeling failures and retries |
| [tests/test_app.py](tests/test_app.py) | Exercise HTTP handling with socket pairs and compare all 44 live settings and their replays with the reference |
| [requirements.txt](requirements.txt) | Versions used for the archived run |
| [docs/explorer.png](docs/explorer.png), [docs/compare.png](docs/compare.png) | Full-page Firefox captures of the example graph and repeated search |

To modify the explorer, edit the files in `ui/`. To add a graph, supply its title, integer adjacency sets and matching single-letter layout in `NETWORKS` in `xormm/web.py`. The browser uses single-character labels to encode the endpoints of an edge. Larger numeric datasets belong in the Python API. Run the tests and regenerate `demos/explorer.html` after updating the interface. The older `demos/demo.html` has a separate template.

## Troubleshooting

| Symptom | What to check |
|---|---|
| The browser shows HTML source on GitHub | Download the raw HTML and open the local file. |
| The token order stays the same on refresh | A downloaded HTML file replays recorded searches. Start `app.py` and open the localhost URL for fresh runs. |
| Port 8765 is already in use | Stop the old app with Ctrl+C in its terminal or start on a different port with `--port 8766`. |
| Local listening ports are blocked | Use the offline explorer. The command-line demo and socket-pair tests also work without a listening TCP port. |
| The app cannot find benchmark data | Restore `results/benchmark.json` from the repository or run the full evaluation. |
| Matplotlib warns about a read-only cache | On macOS or Linux, run `export MPLCONFIGDIR="$(mktemp -d)"` in the current shell. |
| Setup runs out of attempts | Check that the graph is well formed. Try `setup(graph, beta=64)` and record the changed storage budget. |
| A two-hop run takes much longer than expected | Calculate `36 * limit * (1 + limit)` response bytes first. A low-degree source still pays the maximum-degree cost with padding on. |

## Sources and scope

- Jianfeng Wang, Shi-Feng Sun, Tianci Li, Saiyu Qi and Xiaofeng Chen. [*Practical Volume-Hiding Encrypted Multi-Maps with Optimal Overhead and Beyond*](https://www.sigsac.org/ccs/CCS2022/proceedings/ccs-proceedings.html), ACM CCS 2022. The project follows the XorMM construction with the implementation choices described above.
- Julian McAuley and Jure Leskovec. *Learning to Discover Social Circles in Ego Networks*, NIPS 2012. [Stanford SNAP data page](https://snap.stanford.edu/data/ego-Facebook.html) and [original compressed edge list](https://snap.stanford.edu/data/facebook_combined.txt.gz).
- The CS 666 project plan supplied the four-person examples and the repeated-query exercise. The timings and graphs in this README come from our implementation. The comparison uses a calculated padded baseline. We did not implement dprfMM or VXorMM.
- The explorer layout draws on our Sim2Find hackathon interface. [Neo4j Bloom](https://neo4j.com/docs/bloom-user-guide/current/bloom-visual-tour/bloom-scene-interactions/) and [Sigma.js](https://www.sigmajs.org/how-to/interactivity/hover-search/) informed the graph controls and hover behavior.
