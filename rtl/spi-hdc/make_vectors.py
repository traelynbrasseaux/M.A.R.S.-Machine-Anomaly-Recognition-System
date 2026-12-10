"""Generate deterministic SPI operations and independent Python HDC expectations."""

import binascii
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "host"))
from mhm.models.hdc import item_memory

m = item_memory(0x1234ABCD, 4096, 16, 45)
rng = np.random.default_rng(731)
rows = []
votes = [np.zeros(4096, dtype=int), np.zeros(4096, dtype=int)]
counts = [0, 0]
proto = [None, None]


def majority(v, n):
    return np.where(2 * v == n, m.tiebreak, 2 * v > n)


def enc(q):
    return majority(sum((m.ids[f] ^ m.levels[v]).astype(int) for f, v in enumerate(q)), len(q))


def add(op, ctx, q=(), expected=0):
    seq = len(rows) + 1
    p = bytearray(64)
    p[:6] = bytes([0xA5, op, ctx, len(q), seq & 255, seq >> 8])
    p[6 : 6 + len(q)] = bytes(q)
    c = binascii.crc_hqx(p[:62], 0xFFFF)
    p[62:] = c.to_bytes(2, "little")
    rows.append((p, expected))


for ctx in range(2):
    add(1, ctx)
for _n in range(4):
    for ctx, nf in [(0, 39), (1, 45)]:
        q = rng.integers(0, 16, nf, dtype=np.uint8)
        add(2, ctx, q)
        votes[ctx] += enc(q)
        counts[ctx] += 1
for ctx in range(2):
    proto[ctx] = majority(votes[ctx], counts[ctx])
    add(3, ctx)
for n in range(4):
    for ctx, nf in [(0, 39), (1, 45)]:
        q = (
            np.full(nf, 0 if n == 0 else 15, dtype=np.uint8)
            if n < 2
            else rng.integers(0, 16, nf, dtype=np.uint8)
        )
        add(4, ctx, q, int(np.count_nonzero(enc(q) != proto[ctx])))
# Clearing one context must not disturb the other.
add(1, 0)
q = np.zeros(45, dtype=np.uint8)
add(4, 1, q, int(np.count_nonzero(enc(q) != proto[1])))
Path("logs/spi-hdc-vectors.hex").write_text(
    "\n".join(f"{b:02x}" for p, e in rows for b in p) + "\n"
)
Path("logs/spi-hdc-expected.hex").write_text("\n".join(f"{e:04x}" for p, e in rows) + "\n")
print(len(rows), "operations")
