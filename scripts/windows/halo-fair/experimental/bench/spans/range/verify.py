"""Check the small and extended table sweeps using only the Python standard library."""
import csv
import hashlib
import json
import math
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parent
PARENT = runpy.run_path(str(ROOT.parent / "verify.py"))
KEYS = (128, 256, 512, 768, 1024, 2048, 3072, 4096, 6144, 8192, 16384, 32768)
SMALL = [(k, 256) for k in KEYS] + [(2048, 128)]
SERIES = ("small", "extended")
FIELDS = PARENT["FIELDS"]
check = PARENT["check"]
digest = PARENT["digest"]
MANIFEST = "90f1ce83f72729b478dd241a47e445ff7092a779a379c4feb8c3fa58caa0ae4c"


def layout(long):
    if long:
        return [(k, 256, 0) for k in KEYS[1:]] + [(2048, 128, 0)]
    return [(8192, 4, 0), (128, 128, 0), (128, 255, 14), (128, 257, 14),
            (127, 256, 0), (130, 256, 11), (193, 256, 16), (128, 256, 0),
            (129, 256, 15), (191, 256, 1), (8192, 256, 14)]


def active(spans, long):
    return {(spans, k, n, 11 if m == 15 else 4, k + 7 if m == 15 else k)
            for k, n, m in layout(long) if spans and n == 256 and k >= 128 and m not in (11, 16)}


def sensors(points, kind, end, mode):
    times = [int(row["us"]) for row in points]
    inside = [v for v in times if 0 <= v <= end]
    check(len(times) >= (3 if kind == "adlx" else 2), "Incomplete trace")
    check(len(inside) >= (2 if mode == "perf" else 1), "Missing in-task samples")
    check(times[0] <= 0 and inside[0] <= 5_000_000 and end - inside[-1] <= 5_000_000, "Boundary")
    check(all(0 < b - a <= 10_000_000 for a, b in zip(times, times[1:])), "Clock gap")
    if kind == "adlx":
        clock = [int(r["device_ms"]) for r in points]
        check(clock[0] == 0 and all(a < b for a, b in zip(clock, clock[1:])), "ADLX sample age")
        for row in points:
            for field, status in zip(PARENT["METRICS"], PARENT["STATES"]):
                value = float(row[field])
                check(row[status] == "0" and math.isfinite(value), "Sensor status")
                check(value >= 0 or field == "temp_c", "Negative counter")
            check(float(row["usage_pct"]) <= 100, "Percent")
    else:
        for row in points:
            gpu = [row[n] for n in ("dedicated", "shared", "committed")]
            check(all(gpu) or not any(gpu), "Partial GPU counters")
            for field in FIELDS["memory"][2:]:
                if field == "cpu_seconds" and row[field] in (None, ""):
                    continue
                if field in ("dedicated", "shared", "committed") and not row[field]:
                    continue
                value = float(row[field])
                check(math.isfinite(value) and value >= 0, "Memory counters")
            check(0 < int(row["adapter_dedicated"]) <= int(row["adapter_committed"]), "Adapter")
    available = {"cpu_readings": sum(p["cpu_seconds"] not in (None, "") for p in points),
                 "process_gpu_readings": sum(bool(p["committed"]) for p in points)} if kind == "memory" else {}
    return {**available, "total": len(points), "inside": len(inside),
            "max_gap_us": max(b - a for a, b in zip(times, times[1:]))}


def parse(series, data, tables, parent=ROOT.parent):
    # Load a fresh namespace so the shorter fixture cannot affect the extended sweep.
    engine = runpy.run_path(str(parent / "verify.py"))
    if series == "small":
        engine["MATRIX"][:] = SMALL
        engine["DIAG"].update(layout=layout, active=active)
    runs = data["runs"]
    check(len(runs) == len(engine["STEPS"]), "Run count")
    timings, tags = [], {}
    for name, rows in tables.items():
        check(all(list(r) == FIELDS[name] and r["run"] in runs for r in rows), "Table columns")
    for idx, (mode, arm) in enumerate(engine["STEPS"], 1):
        label = f"{mode}-{idx:02}-s{arm}"
        sample = runs[label]
        check(sample["env"] == engine["switches"](mode, arm), "Settings")
        check(sample["narrow"] == ([4] if mode == "test" else []), "Narrow route")
        check(sample["other_names"] >= 0 and 0 < sample["end_us"] <= 420_000_000, "Process window")
        rows = {k: [r for r in table if r["run"] == label] for k, table in tables.items()}
        for kind in ("adlx", "memory"):
            check(sensors(rows[kind], kind, sample["end_us"], mode) == sample[kind], "Coverage")
        if mode != "perf":
            check(not rows["timings"], "Unexpected timing")
            outputs = engine["grade"](rows["checks"], arm, mode == "long")
            check(tags.setdefault(mode, outputs) == outputs, "GPU fingerprint")
        else:
            check(not rows["checks"], "Unexpected diagnostic")
            block = {}
            for row, shape in zip(rows["timings"], engine["MATRIX"], strict=True):
                check((int(row["keys"]), int(row["queries"])) == shape, "Unexpected shape")
                us, count = float(row["us"]), int(row["iterations"])
                check(0 < us < 1e7 and count > 0 and count * (us + .0051) >= 1e6, "Short run")
                block[shape] = us
            timings.append(block)
    return engine["compare"](timings)


def sources(path, meta, backend, tests):
    """Check the hunk offsets and both ends of each change without touching the source."""
    inputs = {}
    for filename in ("scorer.patch", "small-guard.patch", "small-cases.patch"):
        expected = meta["patches"][filename]
        parts = (path/filename).read_text(encoding="utf-8").split("diff --git ")[1:]
        seen = set()
        for part in parts:
            rel = part.splitlines()[0].split()[0][2:]
            check(rel in expected and rel not in seen, "Patch target")
            seen.add(rel)
            folder = tests if rel.startswith("tests/") else backend
            if folder is None:
                continue
            if rel not in inputs:
                inputs[rel] = (folder/rel).read_text(encoding="utf-8")
            before = inputs[rel]
            after = PARENT["SRC"]["overlay"](before, part)
            values = [hashlib.sha256(s.encode()).hexdigest() for s in (before, after)]
            check(values == expected[rel], "Wrong source " + rel)
            inputs[rel] = after
        check(seen == set(expected), "Incomplete patch")


def verify(path=ROOT, backend=None, tests=None):
    check(digest(path/"runs.json") == MANIFEST, "Manifest")
    meta = json.loads((path/"runs.json").read_bytes())
    for filename, expected in meta["sha256"].items():
        check(digest(path/filename) == expected, filename)
    sources(path, meta, backend, tests)
    check(set(meta["sweeps"]) == set(SERIES), "Sweep count")
    out = {}
    for name in SERIES:
        item = meta["sweeps"][name]
        tables = {}
        for field in FIELDS:
            with (path/name/(field + ".csv")).open(encoding="utf-8", newline="") as f:
                tables[field] = list(csv.DictReader(f))
        out[name] = parse(name, item, tables)
        check(PARENT["summary"](out[name]) == (path/name/"results.md").read_text("utf-8"), "Summary")
    return out


if __name__ == "__main__":
    from argparse import ArgumentParser
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--backend", type=Path, help="Seven-patch source before scorer.patch")
    cli.add_argument("--tests", type=Path, help="Test sources after spans-fixture.patch")
    args = cli.parse_args()
    for key, pairs in verify(backend=args.backend, tests=args.tests).items():
        print(key)
        print(PARENT["summary"](pairs))
