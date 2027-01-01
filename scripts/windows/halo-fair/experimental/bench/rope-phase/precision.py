"""Measure the rotary part of the sibling rope-rounding probe against binary64."""

from functools import lru_cache
from pathlib import Path
import hashlib
import json

import numpy as np

BASE = (100, 32768, 1048000)
WIDTHS = (64, 128, 256, 512)
MODES = (0, 2, 8, 40)
HEADS = 16
TOKENS = (1, 4, 33)
VALUES = 18_677_760
FIELDS = ("mode", "width", "rotated", "rows", "position", "pairs", "squared_error",
          "energy", "first_max", "all_max", "adjacent_max")


def require(condition, message):
    if not condition:
        raise ValueError(message)


@lru_cache(None)
def inputs(width, n):
    """Reproduce the probe's LCG, then normalize and weight in binary64."""
    def numbers():
        state = 91311 + n + width
        while True:
            state = (1664525 * state + 1013904223) & 0xffffffff
            yield ((state >> 16) - 32768) / 16384

    data = np.fromiter(numbers(), dtype="f8", count=(n * HEADS + 1) * width)
    x = data[:-width].reshape(n, HEADS, width)
    return x / np.sqrt((x * x).mean(axis=-1, keepdims=True) + 1e-6) * data[-width:]


def angles(mode, k, n, base):
    """Same component selection as the probe. All positions include their row number."""
    pair = np.arange(k // 2)
    section = k // 6 + 1
    axis = 0
    if mode == 8:
        axis = np.select([pair < section, pair < 2 * section], [0, 1], 2)
    elif mode == 40:
        tail = k // 2 - 2 * section
        axis = np.select([(pair % 3 == 1) & (pair < 3 * section),
                          (pair % 3 == 2) & (pair < 3 * tail),
                          (pair % 3 == 0) & (pair < 3 * section)], [1, 2, 0], 3)
    pos = base + np.arange(n)[:, None] + 113 * axis
    return pos * np.power(1e7, -2.0 * pair / k)


def pairs(x, mode, k):
    if mode == 0:
        return x[:, :, :k:2] + 1j * x[:, :, 1:k:2]
    return x[:, :, :k // 2] + 1j * x[:, :, k // 2:k]


def shapes():
    for m in MODES:
        for w in WIDTHS:
            for k in (w // 4, w):
                for n in TOKENS:
                    yield m, w, k, n


def analyze(path):
    """Use the first graph. Count bit differences against the unfused graph separately."""
    require(path.stat().st_size == 8 * VALUES, "unexpected dump size")
    raw = np.memmap(path, mode="r", dtype="<f4")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    rows, summary = [], []
    phases = {b: [] for b in BASE}
    steps = {b: [] for b in BASE}
    offset = changed = 0
    for mode, width, k, n in shapes():
        x = inputs(width, n)
        z = pairs(x, mode, k)
        size = n * HEADS * width
        for index, base in enumerate((*BASE, BASE[0])):
            both = raw[offset:offset + 2 * size].reshape(2, n, HEADS, width)
            offset += 2 * size
            require(np.isfinite(both).all(), "non-finite output")
            bits = both.view("<u4")
            changed += int(np.count_nonzero(bits[0] != bits[1]))
            if index == 0:
                initial = bits
            elif index == 3:
                require(np.array_equal(initial, bits), "position reset changed the output")
                continue
            value = both[0].astype("f8")
            if k < width:
                require(np.max(np.abs(value[:, :, k:] - x[:, :, k:])) < 2e-6,
                        "unexpected change in unrotated channels")
            y = pairs(value, mode, k)
            ref = z * np.exp(1j * angles(mode, k, n, base))[:, None, :]
            # Combining all heads avoids unstable angles from a single tiny vector.
            cross = (y * ref.conj()).sum(axis=1)
            require(np.abs(cross).min() > 1e-10, "ambiguous direction")
            err = np.abs(np.angle(cross))
            phases[base].append(err.ravel())
            adjacent = None
            if n == 33:
                delta = np.abs(np.angle(cross[1:] * cross[:-1].conj()))
                steps[base].append(delta.ravel())
                adjacent = float(delta.max())
            rows.append((mode, width, k, n, base, y.size, float((np.abs(y-ref)**2).sum()),
                         float((np.abs(ref)**2).sum()), float(err[:, 0].max()), float(err.max()), adjacent))
    require(offset == len(raw), "dump layout mismatch")
    for base in BASE:
        sample = [r for r in rows if r[4] == base]
        error = sum(r[6] for r in sample)
        energy = sum(r[7] for r in sample)
        result = {"position": base, "relative_rms": (error / energy) ** 0.5,
                  "first_max": max(r[8] for r in sample)}
        for field, bins in (("phase", phases), ("adjacent", steps)):
            values = np.concatenate(bins[base])
            p50, p95, peak = np.quantile(values, [.5, .95, 1])
            result[field] = {"count": len(values), "median": float(p50),
                             "p95": float(p95), "max": float(peak)}
        summary.append(result)
    return {"sha256": digest, "changed": changed, "positions": summary}, rows


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    print(json.dumps(analyze(parser.parse_args().dump)[0], indent=2, allow_nan=False))
