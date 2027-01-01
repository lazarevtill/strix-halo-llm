"""Recompute the archived Vulkan comparisons and validate the source and measurement evidence."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import runpy
from statistics import mean

ROOT = Path(__file__).resolve().parent
SRC = runpy.run_path(str(ROOT/"source.py"))
check, digest = SRC["check"], SRC["digest"]
DIAG = runpy.run_path(str(ROOT/"check_dispatch.py"))
STEPS = [(mode, arm) for mode in ("test", "long", "perf") for arm in (0, 2, 4)]
STEPS += [("perf", arm) for arm in (4, 2, 0)]
MATRIX = [(32768, 256), (131072, 256), (262144, 256), (131072, 128)]
METRICS = "usage_pct clock_mhz vram_clock_mhz temp_c power_w".split()
STATES = [k.rsplit("_", 1)[0]+"_status" for k in METRICS]
FIELDS = {
    "checks": "run keys queries case status output_u64 spans weight_pitch mask_pitch trace_count".split(),
    "timings": "run keys queries iterations us".split(),
    "adlx": ["run", "us", "device_ms"] + [s for pair in zip(METRICS, STATES) for s in pair],
    "memory": ("run us host_available working_set private_bytes cpu_seconds dedicated shared committed "
               "adapter_dedicated adapter_shared adapter_committed PagesInputPersec PagesOutputPersec "
               "CommittedBytes other_over_100mib").split(),
}
FILES = ["source.py", "verify.py", "check_dispatch.py", "lanes.py", *SRC["PATCHES"]]
ARCHIVE = [k+".csv" for k in FIELDS] + ["results.md"]


def guard(bench):
    path = bench/"gather-guard/verify.py"
    check(digest(path) == "49404360ad14c4f3adf62e32f31ad3ba2d087b1954a77e2b1f86c837d21b98c7", "Guard helper")
    return runpy.run_path(str(path))


def switches(mode, arm):
    env = dict(GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM="1", GGML_VK_INDEXER_GATHER="1",
               HALO_GATHER_PROBES="1", HALO_GATHER_SPANS="long" if mode == "long" else "1")
    if mode != "perf":
        env["GGML_VK_INDEXER_TRACE"] = "1"
    if arm:
        env["GGML_VK_INDEXER_SPANS"] = str(arm)
    return env


def build_proof(build, parent):
    old = ("fp32", "fp16", "bt1", "bt2", "bt4")
    modules = build["modules"]
    check(set(modules) == {*old, *("stock-"+n for n in old), "spans2", "spans4"}, "SPIR-V set")
    for n in old:
        check(modules[n] == modules["stock-"+n], "Existing shader changed")
    check(len({modules[n]["digest"] for n in ("fp16", "spans2", "spans4")}) == 3, "Span binaries")
    for name, mod in modules.items():
        width = 64*int(name[-1]) if "bt" in name else 256
        check(mod["bytes"] > 0 and mod["dots"] == (32 if "bt" in name else 64)
              and mod["barriers"] == 3 and mod["width"] == width, name)
        if name.startswith("spans"):
            check(all(mod[k] == modules["fp16"][k] for k in ("dots", "barriers")), name)
        check(all(re.fullmatch("[0-9a-f]{64}", mod[k]) for k in ("digest", "disassembly")), name)
    a, b = build["control"], build["candidate"]
    check(set(a) == set(b) == set(parent["binaries"]), "Build outputs")
    check({k for k in a if a[k] != b[k]} == {"ggml-vulkan.dll"}, "Unexpected build drift")
    check(all(a[k] == v for k, v in parent["binaries"].items() if k != "test-ops.exe"), "Parent control")
    check(all(re.fullmatch("[0-9a-f]{64}", v) for d in (a, b, build["tools"]) for v in d.values()), "Build hash")


def coverage(points, kind, end, guard):
    # Reuse the published clock and return-code checks with both clocks shifted.
    times = [int(p["us"]) for p in points]
    inside = [t for t in times if 0 <= t <= end]
    check(len(times) >= (3 if kind == "adlx" else 2) and len(inside) >= 2, "Missing samples")
    record = {"start": 0, "end": end/1e6, kind: len(times), kind+"_in_window": len(inside)}
    adapted = [dict(p, unix_ms=t/1000, unix_s=t/1e6, adlx_ms=p.get("device_ms")) for p, t in zip(points, times)]
    guard["coverage"](record, adapted, kind)
    if kind == "adlx":
        check(int(points[0]["device_ms"]) == 0, "Device clock zero")
        for p in points:
            check(0 <= float(p["usage_pct"]) <= 100 and all(float(p[k]) >= 0 for k in
                  ("clock_mhz", "vram_clock_mhz", "power_w")), "Invalid sensor values")
    else:
        check(times[0] <= 0, "Missing memory lead-in")
        for p in points:
            gpu = [p[k] for k in ("dedicated", "shared", "committed")]
            check(all(gpu) or not any(gpu), "Partial allocation sample")
            check(all(math.isfinite(float(p[k])) and float(p[k]) >= 0 for k in FIELDS["memory"][2:]
                      if k not in ("dedicated", "shared", "committed") or p[k]), "Invalid host counter")
            check(0 < int(p["adapter_dedicated"]) <= int(p["adapter_committed"]), "Adapter counters")
    gap = lambda seq: max(b-a for a, b in zip(seq, seq[1:]))
    item = dict(total=len(times), inside=len(inside), first_us=inside[0], last_us=inside[-1],
                max_gap_us=gap(times), max_inside_gap_us=gap(inside))
    if kind == "memory":
        item["process_gpu_inside"] = sum(0 <= t <= end and bool(p["dedicated"]) for p, t in zip(points, times))
    return item


def grade(rows, arm, long):
    expected = DIAG["layout"](long)
    routes = DIAG["active"](arm, long)
    tags = {}
    for row, shape in zip(rows, expected, strict=True):
        k, q, m = shape
        check(tuple(int(row[f]) for f in ("keys", "queries", "case")) == shape, "Diagnostic case")
        check(row["status"] == "OK" and re.fullmatch("[a-f0-9]{16}", row["output_u64"]), "Diagnostic output")
        expected_trace = next((r for r in routes if r[1] == k and r[2] == q), None)
        fields = [row[f] for f in ("spans", "weight_pitch", "mask_pitch", "trace_count")]
        want = ["", "", "", "0"]
        if expected_trace:
            want = list(map(str, (arm, *expected_trace[3:], 9)))
        check(fields == want, "Unexpected dispatch, pitch or trace count")
        tags[shape] = row["output_u64"]
    return tags


def capture(stdout, stderr, mode, arm):
    """Read the original backend output. Do not infer dispatch from a timing-only run."""
    out, err = [re.sub(r"\x1b\[[0-9;]*m", "", s) for s in (stdout, stderr)]
    check((mode, arm) in STEPS and "2/2 backends passed" in out and "Backend Vulkan0: OK" in out
          and not re.search(r"\b(?:FAILED|FAIL|SKIPPED)\b|not deterministic", out), "Backend result")
    narrow = list(map(int, re.findall(r"gathered indexer tokens=(\d+)", err)))
    check(narrow == ([4] if mode == "test" else []), "Narrow trace")
    if mode == "perf":
        check(not any(tag in out+err for tag in ("indexer spans=", "indexer tokens=", " output=",
                                                 "GGML_VK_INDEXER_TRACE")), "Tracing during perf")
        pattern = r"INDEXER_GATHER\(keys=(\d+),nb=(\d+),mode=0\):\s+(\d+) runs -\s+(\d+\.\d\d) us/run"
        rows = re.findall(pattern, out)
        check(len(rows) == out.count("INDEXER_GATHER(") == len(MATRIX), "Timing count")
        for (k, q, n, us), shape in zip(rows, MATRIX, strict=True):
            check((int(k), int(q)) == shape and 0 < float(us) < 1e7 and int(n)*(float(us)+.0051) >= 1e6,
                  "Timing capture")
        return narrow, rows, [[int(k), int(q), int(n), float(us)] for k, q, n, us in rows]
    long = mode == "long"
    tags = DIAG["parse_text"](out, err, arm, long)
    check(f"{len(tags)}/{len(tags)} tests passed" in out and err.count(" output=") == len(tags), "Check count")
    pattern = r"indexer spans=(\d+) keys=(\d+) tokens=(\d+) w_pitch=(\d+) m_pitch=(\d+)\b"
    counts = Counter(tuple(map(int, r)) for r in re.findall(pattern, err))
    check(counts == {r: 9 for r in DIAG["active"](arm, long)}, "Dispatch repetitions")
    rows = []
    for k, q, m in DIAG["layout"](long):
        route = next((r for r in counts if r[1:3] == (k, q)), None)
        trace = (route[0], *route[3:], counts[route]) if route else ("", "", "", 0)
        rows.append((k, q, m, "OK", tags[f"keys={k},nb={q},mode={m}"], *trace))
    return narrow, rows, tags


def compare(series):
    check(len(series) == 6, "Timing order")
    result = []
    for k, n in MATRIX:
        u = [s[k, n] for s in series]
        change = lambda i, j: 100*(u[i]/u[j]-1)
        result.append(dict(keys=k, tokens=n, us=u, eligible=n == 256, spans2=[change(1, 0), change(4, 5)],
                           spans4=[change(2, 0), change(3, 5)], stock_repeat=change(5, 0)))
    return result


def summary(pairs):
    out = ["# Elapsed time per complete gather and score graph", "",
           "Times are microseconds, averaged over two processes per setting. Each percentage compares "
           "a process to the unset control in the same sweep. Negative means faster. The 128-query row "
           "uses the ordinary scorer throughout. The last column compares the second unset run to the first.", "",
           "| Keys | Queries | Unset | 2 spans | 4 spans | 2 forward | 2 reverse | 4 forward | 4 reverse | Control drift |",
           "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for p in pairs:
        u = p["us"]
        times = [f"{mean([u[i], u[5-i]]):,.2f}" for i in range(3)]
        pct = [f"{d:+.2f}%" for d in (*p["spans2"], *p["spans4"], p["stock_repeat"])]
        out.append("| " + " | ".join([f"{p['keys']:,}", str(p["tokens"]), *times, *pct]) + " |")
    return "\n".join(out) + "\n"


def validate(meta, tables, guard):
    runs = meta["runs"]
    check(len(runs) == len(STEPS), "Run count")
    series, tags = [], {}
    for name, rows in tables.items():
        check(all(list(r) == FIELDS[name] and r["run"] in runs for r in rows), name)
    for i, (mode, arm) in enumerate(STEPS, 1):
        label = f"{mode}-{i:02}-s{arm}"
        run = runs[label]
        check((run["mode"], run["arm"]) == (mode, arm) and run["env"] == switches(mode, arm), label)
        check(run["rc"] == run["stale"] == 0 and 0 < run["end_us"] <= 420_000_000, "Window outcome")
        check(run["narrow"] == ([4] if mode == "test" else []), "Narrow control")
        check(type(run["other_names"]) is int and run["other_names"] >= 0, "Other process count")
        batch = {name: [r for r in rows if r["run"] == label] for name, rows in tables.items()}
        for kind in ("adlx", "memory"):
            check(coverage(batch[kind], kind, run["end_us"], guard) == run[kind], kind + " coverage")
        if mode != "perf":
            check(not batch["timings"], "Timed diagnostic")
            fingerprints = grade(batch["checks"], arm, mode == "long")
            check(tags.setdefault(mode, fingerprints) == fingerprints, "GPU fingerprint drift")
        else:
            check(not batch["checks"], "Diagnostics in timings")
            block = {}
            for r, shape in zip(batch["timings"], MATRIX, strict=True):
                check((int(r["keys"]), int(r["queries"])) == shape, "Timing shape")
                us, count = float(r["us"]), int(r["iterations"])
                check(re.fullmatch(r"\d+\.\d\d", r["us"]) and 0 < us < 1e7 and count > 0
                      and count*(us+.0051) >= 1e6, "Incomplete graph timing")
                block[shape] = us
            series.append(block)
    return compare(series)


def verify(root, bench, before=None, after=None):
    meta = json.loads((root/"runs.json").read_bytes())
    check(meta["sha256"] == {k: digest(root/k) for k in FILES+ARCHIVE}, "Archive digest")
    parent = SRC["sources"](root, bench, meta["changes"], before, after)
    check(meta["parent"] == parent["source"], "Parent patch manifest")
    check(all(meta[k] == parent[k] for k in ("backend", "driver", "interval_s", "collector")), "Provenance")
    build_proof(meta["build"], parent)
    g = guard(bench)
    pairs = validate(meta, {name: g["rows"](root/(name+".csv")) for name in FIELDS}, g)
    check(summary(pairs) == (root/"results.md").read_text(encoding="utf-8"), "Sweep summary")
    return pairs


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--bench", type=Path, default=ROOT.parent)
    cli.add_argument("--before", type=Path, help="Unmodified prefill test source")
    cli.add_argument("--after", type=Path, help="Source with both span patches applied")
    args = cli.parse_args()
    pairs = verify(ROOT, args.bench, args.before, args.after)
    print("Verified 39 checks, 24 timings and 12 monitored process windows.")
    print(summary(pairs))
