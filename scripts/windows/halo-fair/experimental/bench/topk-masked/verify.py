"""Verify the published TOP_K snapshot offline using the Python standard library."""
from argparse import ArgumentParser
from decimal import Decimal
import json
import math
from pathlib import Path
import re
import runpy
from statistics import mean

ROOT = Path(__file__).resolve().parent
ORDER = [("test", "off"), ("test", "on")] + [("perf", x) for x in ("off", "on", "on", "off")]
TIMED = {(262144, r, p) for r in (1, 2, 4) for p in (0, 1, 2, 5)} | {(524288, 2, 1), (1048576, 4, 1)}
TESTED = {(65599, r, p) for r in (2, 3, 4) for p in range(9)}
TESTED |= {(k, r, 1) for r in (2, 3, 4) for k in (8192*r, 8192*r+1, 262144)}
TESTED |= {(262144, 1, 1), (262144, 5, 1), (524288, 2, 1), (1048576, 4, 1)}
CASES = {f"cols={k},rows={r},pattern={p}": k > 8192*r for k, r, p in TESTED}
LOCAL = ["masked-topk.patch", "masked-topk-fixture.patch"]


def switches(mode, arm):
    env = {"GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM": "1", "HALO_TOPK_MASKED_PROBES": "1",
           "GGML_VK_SPARSE_TOPK": "1", "GGML_VK_ROWS_PAIR_MIN": "8191", "GGML_VK_ROWS_DIRECT": "1",
           "GGML_VK_TINY_TILES": "1", "GGML_VK_INDEXER_GATHER": "1"}
    if mode == "test":
        env["GGML_VK_TOPK_MASKED_TRACE"] = "1"
    if arm == "on":
        env["GGML_VK_TOPK_MASKED"] = "1"
    return env


def route(arm):
    return {str(n): "topk_nary_masked_1024" if arm == "on" and 2 <= n <= 4 else "topk_f32_10"
            for n in range(1, 6)}


def results(root=ROOT, bench=None):
    bench = bench or root.parent
    shared = runpy.run_path(str(bench / "prefill/verify.py"))
    check, digest, rows, coverage = (shared[k] for k in ("check", "digest", "rows", "coverage"))
    ref = json.loads((bench / "prefill/runs.json").read_text(encoding="utf-8"))
    meta = json.loads((root / "runs.json").read_text(encoding="utf-8"))
    for k in ("adapter", "backend", "interval_s", "driver", "collector"):
        check(meta[k] == ref[k], k)
    check(set(meta["binaries"]) == set(ref["binaries"]), "Binary file list")
    check(set(meta["recorders"]) == {"trial", "monitor", "build"}, "Recorder provenance")
    for group in ("binaries", "recorders", "collector"):
        check(all(re.fullmatch(r"[0-9a-f]{64}", v) for v in meta[group].values()), group)
    src = meta["source"]
    check(src["revision"] == ref["source"]["revision"], "Source revision")
    check(src["server"] == "132a0a38913ba48eb3ab6b3dc48cf7610e7eb40e", "Server tree")
    check(src["fixture"] == "8d85c3ec4cc8ae9edf8b687ca3427ba9af2b0640", "Fixture tree")
    patches = [p.replace("prefill", "masked-topk") for p in shared["PATCHES"]]
    check(list(src["patches"]) == patches, "Patch order")
    for p in patches:
        check(src["patches"][p] == digest((root if p in LOCAL else bench.parents[1]) / p), p)
    modules = meta["modules"]
    check(set(modules) == {"stock", "default", "masked", "default-1024", "masked-1024"}, "Shader set")
    for record in modules.values():
        check(re.fullmatch("[0-9a-f]{64}", record["digest"]), "Shader digest")
        check(record["barriers"] >= 1 and record["atomics"] >= 1, "Generic histogram")
    check(modules["stock"]["digest"] == modules["default"]["digest"], "Stock SPIR-V")
    for suffix in ("", "-1024"):
        plain, fast = [modules[name+suffix] for name in ("default", "masked")]
        check(plain["digest"] != fast["digest"] and fast["sums"] >= plain["sums"] + 2, "Reductions")
    runs, tables = meta["runs"], {}
    check(set(meta["sha256"]) == set(shared["TABLES"]), "Table names")
    for name in shared["TABLES"]:
        check(meta["sha256"][name] == digest(root / name), name)
        tables[name] = rows(root / name)
        check(all(r["run"] in runs for r in tables[name]), "Unknown run")
    check(len(runs) == len(ORDER), "Run count")
    timings = {s: {"on": [], "off": []} for s in sorted(TIMED)}
    previous, fingerprints = 0, {}
    for i, (mode, arm) in enumerate(ORDER, 1):
        name = f"{mode}-{i:02}-{arm}"
        rec = runs[name]
        check((rec["mode"], rec["arm"]) == (mode, arm), name)
        check(previous <= rec["start"] < rec["end"] and math.isfinite(rec["end"]), "Run order")
        previous = rec["end"]
        check(rec["rc"] == rec["stale"] == rec["overlap"] == 0, "Run status")
        check(isinstance(rec["other_gpu_entries"], int) and rec["other_gpu_entries"] >= 0, "Background")
        group = {k: [r for r in table if r["run"] == name] for k, table in tables.items()}
        for series in ("adlx", "memory"):
            coverage(rec, group[series + ".csv"], series)
        check(rec["env"] == switches(mode, arm), "Switches")
        check(rec["dispatch"] == (route(arm) if mode == "test" else {}), "Host selection")
        tests, times = group["checks.csv"], group["timings.csv"]
        if mode == "test":
            check(not times and len(tests) == 40 and {x["shape"] for x in tests} == set(CASES), "Test matrix")
            for x in tests:
                tag, shape = x["output_u64"], x["shape"]
                check(x["status"] == "OK" and re.fullmatch("[0-9a-f]{16}", tag), "Correctness")
                if CASES[shape]:
                    check(fingerprints.setdefault(shape, tag) == tag, "Index order " + shape)
        else:
            check(not tests and len(times) == 14, "Timing count")
            parsed = [tuple(int(row[k]) for k in ("columns", "queries", "pattern")) for row in times]
            check(set(parsed) == TIMED, "Timing matrix")
            for shape, row in zip(parsed, times):
                value = Decimal(row["us"])
                check(int(row["iterations"]) > 0 and value.is_finite() and value > 0, "Timing")
                timings[shape][arm].append(value)
    check(len(fingerprints) == 37, "Non-radix comparisons")
    return {shape: tuple(mean(pair[a]) for a in ("off", "on")) for shape, pair in timings.items()}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, help="Optional directory containing the sibling benchmarks")
    args = parser.parse_args()
    print("Columns, query rows, pattern, off us, on us, time change")
    for shape, (off, on) in results(bench=args.bench).items():
        print(*shape, f"{off:.2f} {on:.2f} {on/off-1:+.1%}")
    print("Verified 80 CPU comparisons, 37 ordered tag pairs, 56 timings and both telemetry series.")
