"""Verify the published synthetic indexer data with the Python standard library."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
BASE = ["01-base.patch", "02-fair.patch", "experimental/03-prefix.patch", "experimental/04-vulkan.patch"]
PUBLISHED = ["../gather/indexer.patch", "../gather/fixture.patch"]
LOCAL = ["gather-guard.patch", "gather-guard-fixture.patch"]
TABLES = ["checks.csv", "adlx.csv", "memory.csv"]


def check(ok, what):
    if not ok:
        raise ValueError(what)


def digest(file):
    return sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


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


RUNS = {
    "original-off":       ("gather", "base",      []),
    "stride-control":     ("stride", "control",   []),
    "stride-previous":    ("stride", "previous",  ["1", "2", "3"]),
    "stride-candidate":   ("stride", "candidate", ["1", "2"]),
    "original-candidate": ("gather", "candidate", ["1", "2", "3", "4"]),
    "pitch-control":      ("pitch", "control",   []),
    "pitch-previous":     ("pitch", "previous",  ["3"]),
    "pitch-candidate":    ("pitch", "candidate", []),
}


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def flags(probe, arm):
    env = {"GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM": "1", "HALO_GATHER_PROBES": "1",
           "GGML_VK_INDEXER_TRACE": "1"}
    if arm != "base":
        env["GGML_VK_INDEXER_GATHER"] = "1"
    if probe in ("stride", "pitch"):
        env["HALO_GATHER_STRIDE"] = "1"
    return env


def expected_shapes(probe):
    if probe == "pitch":
        return {"keys=257,nb=3,mode=5"}
    if probe == "stride":
        shapes = {(257, 2, 0), (257, 3, 5), (257, 1, 6), (257, 4, 7)}
        shapes |= {(257, 3, mode) for mode in (2, 3, 4, 8, 9, 10)}
    else:
        shapes = {(k, n, mode) for n in (1, 2, 3, 4, 5, 8) for k, mode in ((65, 1), (8191, 1), (32768, 0))}
        shapes |= {(4097, 2, m) for m in (2, 3, 4)} | {(131071, 4, 0), (262144, 1, 0)}
    return {f"keys={k},nb={n},mode={m}" for k, n, m in shapes}


def verify(base=None):
    packet = json.loads((ROOT/"runs.json").read_text(encoding="utf-8"))
    original = ROOT.parent/"gather"
    ref = json.loads((original/"runs.json").read_text(encoding="utf-8"))
    source = packet["source"]
    check(source["order"] == BASE + PUBLISHED + LOCAL, "Patch order")
    check(source["revision"] == ref["source"]["revision"] == "fa786e7e98e32a671afe3bdae7fefb98f21f2d8c", "Revision")
    check(source["baseline_sha256"] == ref["source"]["baseline_sha256"], "Baseline provenance")
    check(set(source["baseline_sha256"]) == set(BASE), "Missing baseline")
    check(set(source["trees"]) == {"stock", "probe", "guard"} and
          all(re.fullmatch("[a-f0-9]{40}", s) for s in source["trees"].values()), "Source trees")
    if base:
        for file in BASE:
            check(digest(base/file) == source["baseline_sha256"][file], file)
    check(set(packet["sha256"]) == set(LOCAL + TABLES + PUBLISHED), "File set")
    for file in LOCAL + TABLES + PUBLISHED:
        check(digest(ROOT/file) == packet["sha256"][file], file)
    for field in ("adapter", "backend", "interval_s", "driver", "collector"):
        check(packet[field] == ref[field], field)
    check(packet["adapter"] == "AMD Radeon 8060S" and packet["backend"] == "Windows Vulkan", "Backend")
    check(packet["interval_s"] == 2 and re.fullmatch(r"\d+(?:\.\d+){3}", packet["driver"]), "Parameters")
    check(set(packet["collector"]) == {"amd-metrics.exe", "amd-metrics.cpp", "memory.ps1"}, "Collectors")
    check(set(packet["recorder"]) == {"original", "expanded"}, "Recorders")
    check(re.fullmatch("[a-f0-9]{64}", packet["prefill_recorder"]), "Pitch recorder")
    binaries = packet["binaries"]
    check(set(binaries) == {"base", "control", "previous", "candidate"}, "Builds")
    check(binaries["base"] == ref["binaries"], "Original binary set")
    for group in (packet["collector"], packet["recorder"], source["baseline_sha256"], *binaries.values()):
        check(all(re.fullmatch("[a-f0-9]{64}", v) for v in group.values()), "Invalid digest")
    for group in binaries.values():
        check(set(group) == {"test-ops.exe", "ggml.dll", "ggml-base.dll", "ggml-cpu.dll", "ggml-vulkan.dll"}, "Build files")
    for file in ("ggml.dll", "ggml-base.dll", "ggml-cpu.dll"):
        check(len({b[file] for b in binaries.values()}) == 1, file)
    check(len({binaries[k]["test-ops.exe"] for k in ("control", "previous", "candidate")}) == 1, "Fixture drift")
    check(len({b["ggml-vulkan.dll"] for b in binaries.values()}) == 3, "Vulkan variants")
    check(binaries["base"]["ggml-vulkan.dll"] == binaries["previous"]["ggml-vulkan.dll"], "Previous DLL")
    tables = {file: rows(ROOT/file) for file in TABLES}
    check(set(packet["runs"]) == set(RUNS), "Run set")
    check(all(row["run"] in RUNS for table in tables.values() for row in table), "Run ID")
    by_probe, previous = {}, 0
    for name, (probe, arm, hits) in RUNS.items():
        record = packet["runs"][name]
        check((record["probe"], record["arm"], record["mode"]) == (probe, arm, "test"), name)
        check(record["start"] >= previous and record["end"] > record["start"], "Clock")
        previous = record["end"]
        check(record["env"] == flags(probe, arm) and record["dispatch"] == hits, "Route "+name)
        check(record.get("filter") == ("mode=5" if probe == "pitch" else None), "Filter "+name)
        check(record["rc"] == record["overlap"] == record["stale"] == 0, "Run status")
        check(isinstance(record["other_gpu_entries"], int) and record["other_gpu_entries"] >= 0, "Background")
        for series in ("adlx", "memory"):
            data = [r for r in tables[series+".csv"] if r["run"] == name]
            coverage(record, data, series)
            check(record[series+"_in_window"] == 1, "Window size")
        checks = [r for r in tables["checks.csv"] if r["run"] == name]
        shape_map = {r["shape"]: r["output_u64"] for r in checks}
        check(set(shape_map) == expected_shapes(probe) and len(shape_map) == len(checks), "Cases")
        check(all(r["status"] == "OK" and re.fullmatch("[0-9a-f]{16}", r["output_u64"]) for r in checks), "Check")
        check(by_probe.setdefault(probe, shape_map) == shape_map, "Output fingerprint mismatch")
        print(name, len(checks), "checks, dispatched widths", hits)
    check(packet["runs"]["original-off"] == ref["runs"]["gather-test-base01"], "Reference metadata")
    for file, data in tables.items():
        check(digest(original/file) == ref["sha256"][file], "Reference "+file)
        def omit_run(table, target):
            return [{k: v for k, v in r.items() if k != "run"} for r in table if r["run"] == target]
        check(omit_run(data, "original-off") == omit_run(rows(original/file), "gather-test-base01"), "Reference rows")
    check(by_probe["pitch"].items() <= by_probe["stride"].items(), "Isolated pitch output")
    print("Matched 10 three-way and 23 paired outputs plus the isolated pitch replay")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, help="Optional baseline patch directory")
    verify(parser.parse_args().base)
