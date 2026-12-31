"""Verify the published synthetic indexer data with the Python standard library."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import mean

ROOT = Path(__file__).resolve().parent
BASE = ["01-base.patch", "02-fair.patch", "experimental/03-prefix.patch", "experimental/04-vulkan.patch"]
LOCAL = ["indexer.patch", "fixture.patch"]
FIXTURE = {"gather": "HALO_GATHER_PROBES", "cross": "HALO_INDEXER_CROSS", "guard": "HALO_INDEXER_PROBES"}
KEYS = {"gather": (8192, 32768, 65536, 131072, 262144),
        "cross": (32768, 40960, 49152, 57344, 65536, 81920, 98304),
        "guard": (8192, 32768, 131072, 262144)}
TABLES = ["timings.csv", "checks.csv", "adlx.csv", "memory.csv"]


def check(ok, what):
    if not ok:
        raise ValueError(what)


def digest(file):
    return sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def flags(probe, mode, arm):
    env = {"GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM": "1", FIXTURE[probe]: "1"}
    if arm == "short":
        if probe == "gather":
            env["GGML_VK_INDEXER_GATHER"] = "1"
        else:
            env["GGML_VK_INDEXER_SMALL"] = "all" if probe == "cross" else "1"
    if mode == "test":
        env["GGML_VK_INDEXER_TRACE"] = "1"
    return env


def coverage(record, points, series):
    clock, unit = ("unix_ms", 1000) if series == "adlx" else ("unix_s", 1)
    times = [float(p[clock]) / unit for p in points]
    check(len(points) == record[series], "Sample count")
    check(all(0 < b-a <= 10 for a, b in zip(times, times[1:])), "Invalid clock or gap")
    inside = [s for s in times if record["start"] <= s <= record["end"]]
    check(len(inside) == record[series + "_in_window"] and inside, "Window count")
    check(inside[0]-record["start"] <= 5 and record["end"]-inside[-1] <= 5, "Window edges")
    if series == "adlx":
        ticks = [int(r["adlx_ms"]) for r in points]
        check(all(a < b for a, b in zip(ticks, ticks[1:])), "Stale ADLX clock")
        for field in ("usage_pct", "clock_mhz", "vram_clock_mhz", "power_w", "temp_c"):
            status = field.rsplit("_", 1)[0] + "_status"
            check(all(p[status] == "0" and math.isfinite(float(p[field])) for p in points), field)
    else:
        for p in points:
            check(int(p["host_available"]) > 0, series)
            if p["working_set"] != "":
                check(int(p["working_set"]) >= 0, "Process memory")


def results(root=ROOT, base=None):
    meta = json.loads((root / "runs.json").read_text(encoding="utf-8"))
    check(meta["source"]["revision"] == "fa786e7e98e32a671afe3bdae7fefb98f21f2d8c", "Revision")
    check(meta["backend"] == "Windows Vulkan" and meta["adapter"] == "AMD Radeon 8060S", "Backend")
    check(meta["interval_s"] == 2 and re.fullmatch(r"\d+(?:\.\d+){3}", meta["driver"]), "Collection parameters")
    check(meta["source"]["patch_order"] == BASE + LOCAL, "Patch order")
    check(set(meta["source"]["baseline_sha256"]) == set(BASE), "Missing baseline checksum")
    check(set(meta["collector"]) == {"amd-metrics.exe", "amd-metrics.cpp", "memory.ps1"}, "Collector")
    check(set(meta["binaries"]) == {"test-ops.exe", "ggml.dll", "ggml-cpu.dll", "ggml-base.dll", "ggml-vulkan.dll"}, "Build")
    for group in [meta["source"]["baseline_sha256"], meta["binaries"], meta["collector"]]:
        check(all(re.fullmatch("[a-f0-9]{64}", s) for s in group.values()), "Checksum format")
    if base is not None:
        for file in BASE:
            check(digest(base / file) == meta["source"]["baseline_sha256"][file], file)
    runs = meta["runs"]
    tables = {}
    for file in TABLES + LOCAL:
        check(digest(root / file) == meta["sha256"][file], file)
        if file in TABLES:
            with (root / file).open(encoding="utf-8", newline="") as stream:
                tables[file] = list(csv.DictReader(stream))
            check(all(row["run"] in runs for row in tables[file]), "Unknown run")
    previous = 0
    tests, times, order = {}, {}, {}
    for name, record in sorted(runs.items(), key=lambda pair: pair[1]["start"]):
        probe, mode, arm = record["probe"], record["mode"], record["arm"]
        check(probe in FIXTURE and mode in ("test", "perf") and arm in ("base", "short"), name)
        check(record["start"] >= previous and record["end"] > record["start"], "Overlapping runs")
        previous = record["end"]
        check(record["rc"] == record["stale"] == record["overlap"] == 0, name)
        check(isinstance(record["other_gpu_entries"], int) and record["other_gpu_entries"] >= 0, "Background entries")
        check(record["env"] == flags(probe, mode, arm), "Unexpected switches")
        expected = []
        if mode == "test" and arm == "short":
            expected = ["1", "2", "3", "4"] if probe == "gather" else [["1", "1"], ["2", "2"], ["3", "4"], ["4", "4"]]
        check(record["dispatch"] == expected, "Dispatch mismatch " + name)
        for series in ("adlx", "memory"):
            coverage(record, [r for r in tables[series + ".csv"] if r["run"] == name], series)
        checks = [r for r in tables["checks.csv"] if r["run"] == name]
        timings = [r for r in tables["timings.csv"] if r["run"] == name]
        if mode == "test":
            size = {"gather": 23, "guard": 26}[probe]
            check(not timings and len(checks) == len({r["shape"] for r in checks}) == size, "Test shape count")
            check(all(r["status"] == "OK" for r in checks), "Failed check")
            if probe == "gather":
                expected = {(k,n,m) for n in (1,2,3,4,5,8) for k,m in [(65,1), (8191,1), (32768,0)]}
                expected |= {(4097,2,m) for m in (2,3,4)} | {(131071,4,0), (262144,1,0)}
                check({r["shape"] for r in checks} == {f"keys={k},nb={n},mode={m}" for k,n,m in expected}, "Gather cases")
                check(all(re.fullmatch("[0-9a-f]{16}", r["output_u64"]) for r in checks), "Output fingerprints")
            fingerprints = {r["shape"]: r["output_u64"] for r in checks}
            check(tests.setdefault(probe, fingerprints) == fingerprints, "Control and candidate outputs differ")
        else:
            check(not checks, "Test row in performance pass")
            widths = (1,2,4,8) if probe == "gather" else (1,2,3,4,8)
            expected = {(k,n) for k in KEYS[probe] for n in widths}
            check(len(timings) == len(expected) and {(int(r["keys"]),int(r["queries"])) for r in timings} == expected, name)
            for r in timings:
                us = Decimal(r["us"])
                check(us.is_finite() and us > 0 and int(r["iterations"]) > 0, "Invalid timing")
                times.setdefault((probe, int(r["keys"]), int(r["queries"])), {}).setdefault(arm, []).append(us)
        order.setdefault((probe, mode), []).append(arm)
    check(("gather", "test") in order and ("gather", "perf") in order, "Missing direct gather results")
    for pair, sequence in order.items():
        check(sequence.count("base") == sequence.count("short"), "Unpaired " + str(pair))
    return {key: (mean(arms["base"]), mean(arms["short"])) for key, arms in sorted(times.items())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, help="Optional baseline patch directory")
    args = parser.parse_args()
    values = results(base=args.base)
    print("Probe, keys, queries, baseline us, candidate us, change vs baseline")
    for (probe, k, n), (a, b) in values.items():
        print(f"{probe:7s} {k:6d} {n} {a:9.3f} {b:9.3f} {b/a - 1:+.1%}")
