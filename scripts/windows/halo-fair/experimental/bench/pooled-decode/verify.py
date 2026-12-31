"""Verify the complete pooled-decode snapshot offline with Python 3.10 or newer."""
from argparse import ArgumentParser
import csv
from decimal import Decimal
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import mean

ROOT = Path(__file__).resolve().parent
ORDER = [("test", "control"), ("test", "candidate")] + [
    ("perf", a) for a in ("control", "candidate", "candidate", "control")]
SHAPES = [(k, w, s) for w in range(1, 5)
          for k, s in [(8192, 0), (250112, 0)] + ([(250112 + (w-1)*320, 1)] if w > 1 else [])]
PATCH = "pooled-decode.patch"
PATCHES = ["01-base.patch", "02-fair.patch", "experimental/03-prefix.patch",
           "experimental/04-vulkan.patch", "experimental/bench/gather/indexer.patch",
           "experimental/bench/compact/compact.patch", "experimental/bench/gather-guard/gather-guard.patch", PATCH]
TREES = {"revision": "fa786e7e98e32a671afe3bdae7fefb98f21f2d8c",
         "control": "953dfad64d8fd45d02f1f5a41f604222c2a56cb9",
         "server": "08b7996bf08dd9c0659f13f6bd2cb6e2636df612",
         "fixture": "1cd3fd6104356054321a79f60de145821f1e9ad0"}
FIELDS = {"adlx.csv": "run unix_ms adlx_ms usage_pct usage_status clock_mhz clock_status vram_clock_mhz vram_clock_status temp_c temp_status power_w power_status",
          "memory.csv": "run unix_s host_available working_set dedicated shared committed PagesInputPersec PagesOutputPersec CommittedBytes",
          "checks.csv": "run shape status",
          "timings.csv": "run columns queries skew iterations us start end adlx memory"}


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(file):
    return sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def name(k, w, s):
    return f"keys={k},width={w},skew={s}"


def layouts():
    cases = {}
    for k, w, s in SHAPES:
        size = k - 9
        bounds = ([0] + [250103 + 320*j for j in range(w)]) if s else [size*j//w for j in range(w+1)]
        pools = [b-a for a, b in zip(bounds, bounds[1:])]
        tails = [3, 0, 1, 2][:w]
        cells = [4*p+t for p, t in zip(pools, tails)]
        selected = [min(2048, 4*p)+t for p, t in zip(pools, tails)]
        cases[name(k, w, s)] = dict(keys=k, width=w, skew=bool(s), pools_per_query=pools, visible_cells=cells,
            selected_cells=selected, padded_slots=[2304-n for n in selected], tail_cells=tails,
            boundaries=bounds, attn_kv_capacity_per_tensor=4*k+256, score_cells=k*w,
            head_dim=128, query_heads=4, kv_heads=1, pool_size=4, top_k=512)
    return cases


def switches(mode, arm):
    env = {"HALO_POOLED_DECODE": "1", "GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM": "1"}
    if arm == "candidate":
        env["GGML_VK_INDEXER_GATHER"] = "1"
    if mode == "test":
        env["GGML_VK_INDEXER_TRACE"] = "1"
    return env


def telemetry(group, start, end, timed):
    check(math.isfinite(start) and math.isfinite(end) and 0 < start < end, "Interval")
    counts = {}
    for series, clock, unit in [("adlx", "unix_ms", 1000), ("memory", "unix_s", 1)]:
        rows = group[series + ".csv"]
        stamps = [float(r[clock])/unit for r in rows]
        check(all(math.isfinite(v) and v > 0 for v in stamps), "Invalid timestamps")
        check(all(0 < b-a <= 10 for a, b in zip(stamps, stamps[1:])), "Gap or reversed clock")
        window = [t for t in stamps if start <= t <= end]
        check(len(window) >= (2 if timed else 1), "Missing samples")
        check(window[0]-start <= 5 and end-window[-1] <= 5, "Window edges")
        counts[series] = len(window)
        if series == "adlx":
            ticks = [int(row["adlx_ms"]) for row in rows]
            check(all(a < b for a, b in zip(ticks, ticks[1:])), "Stale ADLX timestamps")
            for key in ("usage_pct", "clock_mhz", "vram_clock_mhz", "power_w", "temp_c"):
                code = key.rsplit("_", 1)[0] + "_status"
                check(all(row[code] == "0" and math.isfinite(float(row[key])) for row in rows), key)
        else:
            for row in rows:
                check(int(row["host_available"]) > 0 and int(row["working_set"]) > 0, "Memory")
                for key in FIELDS["memory.csv"].split()[4:]:
                    check(not row[key] or int(row[key]) >= 0, "Memory counter")
            if timed:
                check(any(start <= t <= end and all(row[k] for k in ("dedicated", "shared", "committed"))
                          for t, row in zip(stamps, rows)), "Missing GPU memory")
    return counts


def results(root=ROOT, bench=None):
    bench = bench or root.parent
    ref = json.loads((bench / "gather-guard/runs.json").read_text(encoding="utf8"))
    meta = json.loads((root / "runs.json").read_text(encoding="utf8"))
    for key in ("adapter", "backend", "interval_s", "driver", "collector"):
        check(meta[key] == ref[key], key)
    check(meta["layouts"] == layouts() and list(meta["layouts"]) == list(layouts()), "Layout coverage")
    check(set(meta["recorders"]) == {"trial", "analysis", "build"}, "Recorders")
    check(all(re.fullmatch("[0-9a-f]{64}", v) for v in meta["recorders"].values()), "Recorder digest")
    check(set(meta["binaries"]) == {"control", "candidate"}, "Binary arms")
    for arm, files in meta["binaries"].items():
        expected = dict(ref["binaries"][arm])
        expected["test-ops.exe"] = "20f0057b26e168ee7a1662ab74a27367e0fe412e343c11b87f1c9e014c3e9cde"
        check(files == expected, "Runtime identity")
    src = meta["source"]
    check(all(src[k] == pin for k, pin in TREES.items()), "Source revisions")
    check(list(src["patches"]) == PATCHES, "Patch order")
    for p in PATCHES:
        check(src["patches"][p] == digest((root if p == PATCH else bench.parents[1]) / p), p)
    check(src["patches"][PATCH] == "1ad09db2d807303314e18a89bcbed0059faba5c170dd258d559ce4565ae309f4", "Fixture digest")
    check(set(meta["sha256"]) == set(FIELDS), "Table set")
    runs = meta["runs"]
    check(list(runs) == [f"{m}-{i:02}-{a}" for i, (m, a) in enumerate(ORDER, 1)], "Run sequence")
    tables = {}
    for file, columns in FIELDS.items():
        check(digest(root / file) == meta["sha256"][file], file)
        with (root / file).open(encoding="utf8", newline="") as stream:
            reader = csv.DictReader(stream)
            check(reader.fieldnames == columns.split(), "Columns")
            tables[file] = list(reader)
        check(all(r["run"] in runs and None not in r and None not in r.values() for r in tables[file]), "Unknown row")
    values = {shape: {"candidate": [], "control": []} for shape in SHAPES}
    prev = 0
    for (run, rec), (mode, arm) in zip(runs.items(), ORDER):
        check((rec["mode"], rec["arm"]) == (mode, arm) and rec["env"] == switches(mode, arm), run)
        check(rec["dispatch"] == ([1, 2, 3, 4] if (mode, arm) == ("test", "candidate") else []), "Gather trace")
        check(prev <= rec["start"] < rec["end"], "Overlapping runs")
        prev = rec["end"]
        check(rec["rc"] == rec["stale"] == rec["overlap"] == 0 and
              type(rec["other_gpu_entries"]) is int and rec["other_gpu_entries"] >= 0, "Run status")
        group = {table: [r for r in rows if r["run"] == run] for table, rows in tables.items()}
        cov = telemetry(group, rec["start"], rec["end"], mode == "perf")
        for series, count in cov.items():
            check(count == rec[series+"_in_window"] and len(group[series+".csv"]) == rec[series], "Sample count")
        checks, times = group["checks.csv"], group["timings.csv"]
        if mode == "test":
            check(not times and [(r["shape"], r["status"]) for r in checks] ==
                  [(name(*shape), "OK") for shape in SHAPES], "CPU comparisons")
            continue
        check(not checks and len(times) == len(SHAPES), "Timing coverage")
        previous = rec["start"]
        for shape, row in zip(SHAPES, times):
            check(tuple(int(row[k]) for k in ("columns", "queries", "skew")) == shape, "Shape order")
            count, us = int(row["iterations"]), Decimal(row["us"])
            start, end = float(row["start"]), float(row["end"])
            check(previous <= start < end <= rec["end"], "Shape bounds")
            previous = end
            # The console rounds each mean to two decimals. Timed blocks include loop overhead.
            check(count > 0 and us.is_finite() and us > 0 and
                  count*(us+Decimal(".006")) >= 6500000 and end-start >= 6.49 and
                  count*(float(us)-.006)/1e6 <= end-start+.02, "Graph timing")
            for series, n in telemetry(group, start, end, True).items():
                check(n == int(row[series]), "Shape sensor count")
            values[shape][arm].append(us)
    return {k: (mean(v["control"]), mean(v["candidate"])) for k, v in values.items()}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, help="Directory containing the sibling benchmarks")
    args = parser.parse_args()
    print("Pooled columns, queries, skew, control us, candidate us, time change")
    for shape, (a, b) in results(bench=args.bench).items():
        print(*shape, f"{a:.2f} {b:.2f} {b/a-1:+.1%}")
    print("Verified 22 CPU comparisons, 44 complete graph timings and both telemetry series.")
