"""Audit the three compiler experiments without a GPU or inference server."""
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

root = Path(__file__).resolve().parent


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def main():
    info = json.loads((root / "runs.json").read_text(encoding="utf-8"))
    runs = info["runs"]
    arms = ["control", "reuse", "split"]
    check(set(runs) == {arm + "-" + phase for arm in arms for phase in ("test", "perf")},
          "Expected one correctness and one timing run per arm")
    tables = {}
    for filename in ("timings.csv", "adlx.csv", "memory.csv"):
        data = (root / filename).read_bytes().replace(b"\r\n", b"\n")
        check(sha256(data).hexdigest() == info["sha256"][filename], filename)
        tables[filename] = list(csv.DictReader(data.decode().splitlines()))
    for label, run in runs.items():
        check(not run["stale"] and not run["overlap"], label)
        if label.endswith("-test"):
            check(run["passed"] == 56, label)
        for key, clock, scale in (("adlx", "unix_ms", 1000), ("memory", "unix_s", 1)):
            points = [r for r in tables[key + ".csv"] if r["run"] == label]
            check(len(points) == run[key], label)
            inside = sum(run["start"] <= float(r[clock]) / scale <= run["end"] for r in points)
            check(inside == run[key + "_in_window"] and inside > 0, label)
            if key == "adlx":
                for r in points:
                    check(all(r[s + "_status"] == "0" for s in ("clock", "usage", "vram_clock", "temp", "power")), label)
                ticks = [int(r["adlx_ms"]) for r in points]
                check(all(a < b for a, b in zip(ticks, ticks[1:])), label)
    rows = tables["timings.csv"]
    check(len(rows) == len({(r["m"], r["n"], r["k"], r["chain"]) for r in rows}) == 56, "Shape count")
    for r in rows:
        for arm in arms:
            check(int(r[arm + "_runs"]) > 0 and Decimal(r[arm + "_us"]) > 0, "Invalid measurement")
    print("Verified 56 shapes across three settings and six telemetry windows.")
    for n in (1, 2, 4, 5, 6, 7, 8):
        cells = [r for r in rows if int(r["n"]) == n]
        check(len(cells) == 8, "Cases per width")
        ratios = [Decimal(r["split_us"]) / Decimal(r["reuse_us"]) for r in cells]
        print(f"{n} columns, median split / reuse time {median(ratios):.3f}")


if __name__ == "__main__":
    main()
