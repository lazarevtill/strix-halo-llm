"""Verify saved synthetic data, or compare local probe dumps with --dumps UNFUSED CANDIDATE."""
import argparse
import csv
import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNS = "1615974bc092ee872f98b6901e06270a6b5345705bf7831c4784034667ad2d3a"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def shapes():
    for mode in (0, 2, 8, 40):
        for width in (64, 128, 256, 512):
            for dim in (width // 4, width):
                for tokens in (1, 4, 33):
                    for step in range(4):
                        yield mode, width, dim, tokens, step, 16 * width * tokens


def compare(paths):
    check(not paths[0].samefile(paths[1]), "Use two different capture files")
    with paths[0].open("rb") as ref, paths[1].open("rb") as candidate:
        for mode, width, dim, tokens, step, size in shapes():
            raw = ref.read(4 * size)
            check(len(raw) == 4 * size, "Truncated control")
            check(all(math.isfinite(x) for x, in struct.iter_unpack("<f", raw)), "Nonfinite output")
            check(raw == ref.read(len(raw)), "Unfused control mismatch")
            check(candidate.read(2 * len(raw)) == raw * 2,
                  f"Mismatch at mode {mode}, width {width}, rotated {dim}, tokens {tokens}, step {step}")
            if step == 0:
                first = raw
            else:
                check((first == raw) == (step == 3), "Position update or return failed")
        check(not ref.read(1) and not candidate.read(1), "Unexpected trailing bytes")
    print("384 array pairs match the unfused run bit for bit")


def table(name):
    with (ROOT / (name + ".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def coverage(samples, begin, end, minimum):
    t = [x for x in samples if begin <= x <= end]
    check(begin < end and len(t) >= minimum and t[0] - begin <= 5 and end - t[-1] <= 5,
          "Missing boundary samples")
    check(all(0 < y - x <= 10 for x, y in zip(t, t[1:])), "Stale sample or long gap")
    return len(t)


def verify():
    digest = lambda key: hashlib.sha256((ROOT / key).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    check(digest("runs.json") == RUNS, "Changed manifest")
    info = json.loads((ROOT / "runs.json").read_text(encoding="utf-8"))
    runs = info["runs"]
    for key, value in info["sha256"].items():
        check(digest(key) == value, key)
    pairs = table("pairs")
    check([tuple(map(int, list(r.values())[:6])) for r in pairs] == list(shapes()), "Shape coverage")
    check(sum(int(r["size"]) for r in pairs) == 18_677_760, "Value count")
    for arm in ("cpu", "unfused", "hand", "first", "original", "second"):
        count = [int(r[arm + "_changed"]) for r in pairs]
        expected = {"original": 933_918, "second": 3_331_816}.get(arm, 0)
        check(sum(count) == expected and all(0 <= x <= int(r["size"]) for x, r in zip(count, pairs)), arm)
        check(max(float(r[arm + "_max_abs"]) for r in pairs) == (4.76837158e-7 if expected else 0), arm)
    check(len({runs["test-" + k]["dump_sha256"] for k in ("unfused", "hand", "first")}) == 1, "Dump hashes")
    for k, expected in {"exact-before": (171, 3, 0), "exact-after": (174, 0, 0), "exact-traced": (174, 0, 0),
                        "wider-before": (511, 0, 1), "wider-after": (511, 0, 1), "wider-cpu": (512, 0, 0)}.items():
        check(tuple(runs[k][col] for col in ("passed", "failed", "unsupported")) == expected, k)
    cases = table("exceptions")
    check(Counter(r["status"] for r in cases) == {"OK": 6, "FAIL": 3, "not supported [Vulkan0]": 2},
          "Upstream outcomes")
    check(len({r["params"] for r in cases if "not supported" in r["status"]}) == 1, "Unsupported conversion")

    amd, mem, timing = table("adlx"), table("memory"), table("timings")
    keys = [f"{group}-{i}" for group in ("partial", "full") for i in (1, 2, 3, 4)]
    check([(r["run"], int(r["tokens"])) for r in timing] == [(k, n) for k in keys for n in (1, 4, 33)],
          "Timing matrix")
    for r in amd:
        check(all(v == "0" if k.endswith("_status") else math.isfinite(float(v))
                  for k, v in r.items() if k != "run"), "Invalid ADLX field")
    for k, sample in runs.items():
        a = [r for r in amd if r["run"] == k]
        w = [r for r in mem if r["run"] == k]
        timestamps = [int(r["unix_ms"]) / 1000 for r in a], [float(r["unix_s"]) for r in w]
        ticks = [int(r["adlx_ms"]) for r in a]
        check(all(x < y for x, y in zip(ticks, ticks[1:])), "Stale ADLX timestamp")
        for series, field in zip(timestamps, ("amd", "windows")):
            check(coverage(series, sample["begin"], sample["end"], 1) == len(series) == sample[field], k)
        if k not in keys:
            continue
        check(sample["route"] == ("hand" if k[-1] in "14" else "first"), "Run order")
        check(sample["vulkan_sha256"] == runs["test-" + sample["route"]]["vulkan_sha256"], k)
        check(all(int(r[col]) >= 0 for r in w for col in
                  ("gpu_dedicated", "gpu_shared", "gpu_committed", "working_set", "host_available")), k)
        prev = sample["begin"]
        for row in (r for r in timing if r["run"] == k):
            begin, end = float(row["begin"]), float(row["end"])
            ns = int(row["elapsed_ns"])
            check(prev <= begin < end <= sample["end"] and int(row["iterations"]) > 0, k)
            check(ns >= 7_400_000_000 and abs((end - begin) * 1e9 - ns) < 20_000_000, "Clock mismatch")
            for series in timestamps:
                coverage(series, begin, end, 2)
            prev = end
    for group in ("partial", "full"):
        for n in (1, 4, 33):
            a, b, c, d = [int(r["elapsed_ns"]) / int(r["iterations"]) / 1000 for r in timing
                          if r["run"].startswith(group) and int(r["tokens"]) == n]
            print(f"{group:7s} {n:2} tokens, cost change vs hand {b/a - 1:+.2%} and {c/d - 1:+.2%}")
    print("384 comparisons per arm, six upstream runs and 24 timed windows verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dumps", nargs=2, type=Path, metavar=("UNFUSED", "CANDIDATE"))
    args = parser.parse_args()
    if args.dumps:
        compare(args.dumps)
    else:
        verify()
