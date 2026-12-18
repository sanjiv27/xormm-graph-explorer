# XorMM Graph Explorer

This app uses XorMM to search encrypted friend lists. You can look up friends of friends and see what the server learns when you run the same search twice.

## Try it

Open [explorer.html](demos/explorer.html) on GitHub, click **Download raw file** and open the saved file in your browser. It replays saved searches offline.

1. Choose **Four friends** and start at **D**. Leave **Pad the second round** on. D’s only friend is A. Through A, D can reach B and C in two steps.
2. Click **Compare runs**. Each search sends three tokens in the second round. One repeats across both runs.
3. Switch to **Swap A and D**. Keep D selected and click **Compare runs** again. Now D has three friends and all three tokens repeat.

With padding on, **each search returns 432 bytes** on either graph. The size alone gives no clue whether D has one friend or three.

## Why the tokens repeat

A token lets the server look up one person’s encrypted friend list. The first round uses D’s token. The client decrypts the result and learns who to look up next.

In **Four friends**, the client only needs A’s token for the second round. It adds two random tokens to match the largest friend count in the graph. The server returns three encrypted blocks per token.

A’s token stays the same until the index is rebuilt. The two random tokens change every time. **Counting the tokens that repeat tells the server how many friends D has.**

## Run fresh searches

Use Python 3.11 on macOS or Linux.

```sh
git clone https://github.com/sanjiv27/xormm-graph-explorer.git
cd xormm-graph-explorer
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 app.py
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). The app starts on **Social circle**, a larger graph where D has three friends.

![Social circle showing D’s three friends and seven people exactly two steps away](docs/explorer.png)

The app simulates the client and server in one Python process with access to the original graph. Use sample data only.

## How it scales

The [Stanford SNAP Facebook graph](https://snap.stanford.edu/data/ego-Facebook.html) has 4,039 people and 88,234 friendships. XorMM stores all the lists in one shared table that took **7.82 MB**. Padding every list to the length of the largest would take **151.95 MB**.

The tradeoff is the cost of a search. The largest list has 1,045 friends. Even someone with one friend gets a **39.35 MB** response for a padded two-hop search.

We checked all 4,039 one-hop searches and three padded two-hop searches against the original graph. All matched.

[Implementation and benchmarks](docs/implementation.md) · [Raw results](results/benchmark.json)

The design follows Wang et al., [*Practical Volume-Hiding Encrypted Multi-Maps with Optimal Overhead and Beyond*](https://www.sigsac.org/ccs/CCS2022/proceedings/ccs-proceedings.html) (ACM CCS 2022).
