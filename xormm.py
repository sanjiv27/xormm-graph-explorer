"""Static graph prototype. Only the table, dimensions and tokens go to Server."""
from collections import deque
from dataclasses import dataclass, field
import os
import secrets
from time import perf_counter

import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, hmac
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

WIDTH = 12 + 8 + 16
KEY_BYTES = 32


def encode(value):
    return value.to_bytes(8, "big")


def person_token(key, person):
    mac = hmac.HMAC(key, hashes.SHA256())
    mac.update(b"person/" + encode(person))
    return mac.finalize()


def positions(token, ordinal, block_size):
    mac = hmac.HMAC(token, hashes.SHA256())
    mac.update(b"slot/" + encode(ordinal))
    slots = []
    for t in range(3):
        branch = mac.copy()
        branch.update(bytes([t]))
        slots.append(t * block_size + int.from_bytes(branch.finalize(), "big") % block_size)
    return tuple(slots)


def aad(source, ordinal):
    return b"edge/" + encode(source) + encode(ordinal)


def peel(rows, size):
    # When the count is one, the XOR of live row IDs is the sole remaining ID.
    count = [0] * size
    incident = [0] * size
    for j, row in enumerate(rows):
        for slot in row:
            count[slot] += 1
            incident[slot] ^= j
    queue = deque(k for k, degree in enumerate(count) if degree == 1)
    stack = []
    while queue:
        pivot = queue.popleft()
        if count[pivot] != 1:
            continue
        j = incident[pivot]
        stack.append((j, pivot))
        for slot in rows[j]:
            count[slot] -= 1
            incident[slot] ^= j
            if count[slot] == 1:
                queue.append(slot)
    return stack if len(stack) == len(rows) else None


def solve(rows, stack, targets, size):
    table = np.frombuffer(os.urandom(size * WIDTH), dtype=np.uint8).reshape(size, WIDTH).copy()
    for j, pivot in reversed(stack):
        a, b, c = rows[j]
        # Cancel the old pivot value. Free cells keep their original random bytes.
        table[pivot] ^= targets[j] ^ table[a] ^ table[b] ^ table[c]
    for start in range(0, len(rows), 8192):
        a, b, c = np.asarray(rows[start:start + 8192]).T
        if not np.array_equal(table[a] ^ table[b] ^ table[c], targets[start:start + len(a)]):
            raise RuntimeError("Equation verification failed before upload")
    table.setflags(write=False)
    return table


@dataclass(frozen=True)
class Batch:
    tokens: tuple
    blocks: int
    reads: int


@dataclass
class Server:
    table: np.ndarray
    limit: int
    trace: list = field(default=None)

    def evaluate(self, tokens):
        """Return one ordered row of limit candidates per token."""
        tokens = tuple(tokens)
        result = np.empty((len(tokens), self.limit, WIDTH), dtype=np.uint8)
        block_size = len(self.table) // 3
        for j, token in enumerate(tokens):
            if len(token) != KEY_BYTES:
                raise ValueError("Expected a 32-byte token")
            for i in range(self.limit):
                a, b, c = positions(token, i + 1, block_size)
                result[j, i] = self.table[a] ^ self.table[b] ^ self.table[c]
        if self.trace is not None:
            blocks = result.shape[0] * result.shape[1]
            self.trace.append(Batch(tokens, blocks, blocks * 3))
        return result


@dataclass(frozen=True)
class Client:
    position_key: bytes = field(repr=False)
    cipher: AESGCM = field(repr=False)

    def token(self, person):
        return person_token(self.position_key, person)

    def filter(self, source, candidates):
        neighbors = set()
        for i, cell in enumerate(candidates, 1):
            raw = bytes(cell)
            try:
                plain = self.cipher.decrypt(raw[:12], raw[12:], aad(source, i))
            except InvalidTag:
                continue
            neighbors.add(int.from_bytes(plain, "big"))
        return neighbors

    def one_hop(self, server, source):
        return self.filter(source, server.evaluate([self.token(source)])[0])

    def two_hop(self, server, source, *, padded=True):
        direct = self.one_hop(server, source)
        requests = [(v, self.token(v)) for v in sorted(direct)]
        if padded:
            requests.extend((None, os.urandom(KEY_BYTES)) for _ in range(server.limit - len(direct)))
        secrets.SystemRandom().shuffle(requests)
        replies = server.evaluate(token for _, token in requests)
        reached = set()
        for (v, _), candidates in zip(requests, replies):
            # Run the same checks for a dummy, but never keep its answer.
            decoded = self.filter(source if v is None else v, candidates)
            if v is not None:
                reached.update(decoded)
        return reached - direct - {source}


def setup(graph, *, beta=32, max_attempts=64, trace=False):
    """Build and check the entire index locally before instantiating the server."""
    started = perf_counter()
    if beta < 0 or max_attempts < 1:
        raise ValueError("Expected nonnegative slack and a positive attempt limit")
    for v, neighbors in graph.items():
        if type(v) is not int or not 0 <= v < 2**64:
            raise ValueError("Use unsigned 64-bit vertex IDs")
        if v in neighbors or not isinstance(neighbors, set) or any(v not in graph.get(u, ()) for u in neighbors):
            raise ValueError("Expected a simple undirected graph of neighbor sets")
    n = sum(map(len, graph.values()))
    limit = max(map(len, graph.values()), default=0)
    block_size = max(1, (123 * n // 100 + beta + 2) // 3)
    size = 3 * block_size
    people = sorted(graph)
    for retries in range(max_attempts):
        key = os.urandom(KEY_BYTES)
        rows = []
        for v in people:
            token = person_token(key, v)
            rows.extend(positions(token, i, block_size) for i in range(1, len(graph[v]) + 1))
        stack = peel(rows, size)
        if stack is not None:
            break
    else:
        raise RuntimeError(f"Peeling failed after {max_attempts} attempts. Increase beta.")

    cipher = AESGCM(os.urandom(KEY_BYTES))
    targets = np.empty((n, WIDTH), dtype=np.uint8)
    nonces = set()
    j = 0
    for v in people:
        for i, u in enumerate(sorted(graph[v]), 1):
            nonce = os.urandom(12)
            while nonce in nonces:
                nonce = os.urandom(12)
            nonces.add(nonce)
            raw = nonce + cipher.encrypt(nonce, encode(u), aad(v, i))
            targets[j] = np.frombuffer(raw, dtype=np.uint8)
            j += 1
    table = solve(rows, stack, targets, size)
    client = Client(key, cipher)
    server = Server(table, limit, [] if trace else None)
    stats = dict(m=len(graph), n=n, limit=limit, beta=beta, slots=size, retries=retries,
                 setup_s=perf_counter() - started, table_bytes=table.nbytes,
                 padded_bytes=len(graph) * limit * WIDTH, client_key_bytes=2 * KEY_BYTES)
    return client, server, stats
