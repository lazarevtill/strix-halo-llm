"""Verify the wide-query Vulkan fixtures, sensor traces and two reversed timing sweeps."""
from decimal import Decimal
import json
from pathlib import Path
import re
import runpy
from statistics import mean

ROOT = Path(__file__).resolve().parent
GUARD = runpy.run_path(str(ROOT.parent / "gather-guard/verify.py"))
check, digest, rows, coverage = (GUARD[k] for k in ("check", "digest", "rows", "coverage"))
TABLES = ["adlx.csv", "memory.csv", "checks.csv", "timings.csv"]
PATCHES = GUARD["BASE"] + [
    "experimental/bench/gather/indexer.patch",
    "experimental/bench/compact/compact.patch",
    "experimental/bench/gather-guard/gather-guard.patch",
    "prefill.patch",
    "experimental/bench/gather/fixture.patch",
    "experimental/bench/gather-guard/gather-guard-fixture.patch",
    "prefill-fixture.patch",
]


def cases(long):
    if long:
        return [(262144, q, int(q == 17)) for q in (8, 16, 17, 64, 256)], []
    yes = [(8192, 5, 0), (8193, 8, 0), (8193, 9, 1), (8193, 15, 6), (8192, 16, 13),
           (8193, 17, 14), (16385, 31, 0), (8193, 32, 1), (8193, 64, 0),
           (8193, 255, 14), (8192, 256, 0)]
    no = [(8192, 4, 0), (8191, 6, 0), (8193, 257, 0)]
    no += [(8193, 32+m, m) for m in (2, 3, 4, 5, 7, 8, 9, 10, 11, 12)]
    return yes, no


def results(root=ROOT):
    meta = json.loads((root / "runs.json").read_text(encoding="utf-8"))
    ref = json.loads((root.parent / "gather/runs.json").read_text(encoding="utf-8"))
    for key in ("adapter", "backend", "interval_s", "driver", "collector"):
        check(meta[key] == ref[key], key)
    check(set(meta["binaries"]) == set(ref["binaries"]), "Binary file set")
    for code in [*meta["binaries"].values(), meta["prefill_recorder"], *meta["collector"].values()]:
        check(re.fullmatch("[0-9a-f]{64}", code), "Digest")
    src = meta["source"]
    check(src["revision"] == ref["source"]["revision"], "Upstream revision")
    check(src["server"] == "24b42523aeb854b2fa127ee5ed95a3eb6cf95156", "Patched tree")
    check(src["fixture"] == "6d4e28c96cb9112b9eec793361f1b12ea0cf6a4d", "Fixture tree")
    check(set(src["patches"]) == set(PATCHES), "Patch list")
    for f in PATCHES:
        base = root if f.startswith("prefill") else root.parents[2]
        check(src["patches"][f] == digest(base/f), f)
    check(set(meta["sha256"]) == set(TABLES), "Table list")
    tables = {}
    runs = meta["runs"]
    for f in TABLES:
        check(meta["sha256"][f] == digest(root/f), f)
        tables[f] = rows(root/f)
        check(all(r["run"] in runs for r in tables[f]), "Unknown run")
    order = [(mode, tile) for mode in ("test", "long", "perf") for tile in (0, 8, 16)]
    order += [("perf", tile) for tile in (16, 8, 0)]
    check(len(runs) == len(order), "Run count")
    expected = {(k, n) for k in (32768, 131072, 262144) for n in (4, 8, 16, 32, 64, 256)}
    samples = {shape: {tile: [] for tile in (0, 8, 16)} for shape in sorted(expected)}
    previous, fingerprints = 0, {}
    for i, (mode, tile) in enumerate(order, 1):
        name = f"{mode}-{i:02}-bt{tile}"
        r = runs[name]
        check((r["mode"], r["arm"]) == (mode, str(tile)), name)
        check(previous <= r["start"] < r["end"], "Run order")
        previous = r["end"]
        check(r["rc"] == r["stale"] == r["overlap"] == 0, "Run status")
        check(isinstance(r["other_gpu_entries"], int) and r["other_gpu_entries"] >= 0, "Background")
        group = {f: [x for x in t if x["run"] == name] for f, t in tables.items()}
        for series in ("adlx", "memory"):
            coverage(r, group[series + ".csv"], series)
        env = GUARD["flags"]("gather", "candidate")
        env["HALO_GATHER_PREFILL"] = "long" if mode == "long" else "1"
        if tile:
            env["GGML_VK_INDEXER_PREFILL"] = str(tile)
        if mode == "perf":
            del env["GGML_VK_INDEXER_TRACE"]
        check(r["env"] == env, "Switches")
        check(r["dispatch"] == (["4"] if mode == "test" else []), "Narrow dispatch")
        t, c = group["timings.csv"], group["checks.csv"]
        if mode == "perf":
            check(not c and not r["wide"] and len(t) == len(expected), "Performance rows")
            check({(int(x["keys"]), int(x["queries"])) for x in t} == expected, "Timing shapes")
            for x in t:
                us = Decimal(x["us"])
                check(int(x["iterations"]) > 0 and us.is_finite() and us > 0, "Timing")
                samples[int(x["keys"]), int(x["queries"])][tile].append(us)
        else:
            yes, no = cases(mode == "long")
            wide = sorted([n, tile, k] for k, n, _ in yes) if tile else []
            check(r["wide"] == wide, "Wide dispatch")
            shapes = {f"keys={k},nb={n},mode={m}" for k, n, m in yes + no}
            check(not t and len(c) == len(shapes) and {x["shape"] for x in c} == shapes, "Cases")
            check(all(x["status"] == "OK" and re.fullmatch("[a-f0-9]{16}", x["output_u64"]) for x in c), "CPU checks")
            tags = {x["shape"]: x["output_u64"] for x in c}
            check(fingerprints.setdefault(mode, tags) == tags, "Output mismatch")
    return {shape: tuple(mean(t[width]) for width in (0, 8, 16)) for shape, t in samples.items()}


if __name__ == "__main__":
    for shape, times in results().items():
        print(*shape, *(f"{v:.2f}" for v in times))
    print("Three paths matched on 29 shapes. Verified 108 timings and both telemetry series.")
