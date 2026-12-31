"""Check the public short-query experiment without running a server or GPU."""
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise ValueError(message)


def results():
    meta = json.loads((root / "runs.json").read_text(encoding="utf-8"))
    tests = {"test-base01", "test-short01"}
    perf = ["perf-base01", "perf-short01", "perf-short02", "perf-base02"]
    runs = meta["runs"]
    check(set(runs) == tests.union(perf), "Run list")
    check(sorted(perf, key=lambda r: runs[r]["start"]) == perf, "Run order")
    tables = {}
    for name in ("timings.csv", "checks.csv", "adlx.csv", "memory.csv", "fixture.patch", "indexer.patch"):
        data = (root / name).read_bytes().replace(b"\r\n", b"\n")
        check(sha256(data).hexdigest() == meta["sha256"][name], name)
        if name.endswith(".csv"):
            tables[name] = list(csv.DictReader(data.decode("utf-8").splitlines()))
            check(all(r["run"] in runs for r in tables[name]), "Unknown run")
    for key, info in runs.items():
        check(info["rc"] == info["stale"] == info["overlap"] == 0, key)
        flags = {"GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM": "1", "HALO_INDEXER_PROBES": "1"}
        if "short" in key:
            flags["GGML_VK_INDEXER_SMALL"] = "1"
        if key in tests:
            flags["GGML_VK_INDEXER_TRACE"] = "1"
        check(info["env"] == flags, "Unexpected switch")
        trace = {("1", "1"), ("2", "2"), ("3", "4"), ("4", "4")} if key == "test-short01" else set()
        check(set(map(tuple, info["dispatch"])) == trace, "Dispatch mismatch")
        for series, clock, units in (("adlx", "unix_ms", 1000), ("memory", "unix_s", 1)):
            points = [r for r in tables[series + ".csv"] if r["run"] == key]
            times = [float(r[clock]) / units for r in points]
            check(len(times) == info[series], "Sample count")
            check(all(0 < b-a <= 10 for a, b in zip(times, times[1:])), "Clock or gap")
            inside = [t for t in times if info["start"] <= t <= info["end"]]
            check(len(inside) == info[series + "_in_window"] and len(inside) > 0, key)
            check(inside[0]-info["start"] <= 5 and info["end"]-inside[-1] <= 5, "Window edges")
            if series == "adlx":
                ticks = [int(r["adlx_ms"]) for r in points]
                check(all(a < b for a, b in zip(ticks, ticks[1:])), "Stale ADLX clock")
                for metric in ("usage", "clock", "vram_clock", "temp", "power"):
                    check(all(r[metric+"_status"] == "0" for r in points), "Invalid sensor")
    check(len(tables["checks.csv"]) == 52, "Expected 52 checks")
    shapes = []
    for key in tests:
        cases = [r["shape"] for r in tables["checks.csv"] if r["run"] == key and r["status"] == "OK"]
        check(len(set(cases)) == 26, "Unique passing cases")
        shapes.append(cases)
    check(shapes[0] == shapes[1], "Mismatched controls")
    count = (8192, 32768, 131072, 262144)
    width = (1, 2, 3, 4, 8)
    values = {}
    for r in tables["timings.csv"]:
        k = (r["run"], int(r["keys"]), int(r["queries"]))
        check(k not in values and int(r["iterations"]) > 0 and Decimal(r["us"]) > 0, "Duplicate or invalid timing")
        values[k] = Decimal(r["us"])
    check(len(values) == 80, "Expected 80 measurements")
    return {(n, q): tuple(mean(values["perf-"+arm+suffix, n, q] for suffix in ("01", "02"))
                          for arm in ("base", "short")) for n in count for q in width}


if __name__ == "__main__":
    print("Keys, queries, baseline us, candidate us, change vs baseline")
    for (n, q), (base, short) in results().items():
        print(f"{n:6d} {q} {base:8.3f} {short:8.3f} {short / base - 1:+.1%}")
