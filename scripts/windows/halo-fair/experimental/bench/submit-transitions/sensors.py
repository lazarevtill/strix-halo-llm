"""Offline sensor verification. The timing ledger should pin sensors.json with --sha256."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re

# Match the sibling topk-register sensor columns and coverage rules.
AMD = "unix_ms adlx_ms usage_pct usage_status clock_mhz clock_status vram_clock_mhz vram_clock_status temp_c temp_status power_w power_status".split()
HOST = "time host_visible host_available working_set peak_working_set private_bytes cpu_seconds".split()
PAGE = "PagesInputPersec PagesOutputPersec PageReadsPersec PageWritesPersec CommittedBytes".split()
GPU = "DedicatedUsage SharedUsage TotalCommitted".split()
OTHERS = "other_processes other_allocations_over_100MiB".split()
FIELDS = {"adlx.csv": AMD, "memory.csv": HOST + PAGE + GPU + OTHERS}
META = {
    "driver": "32.0.32031.5009", "interval_s": 2, "memory_start_delay_s": 0.49,
    "collector": {
        "amd-metrics.exe": "d28e768805d997982c7b5cdf41eb7a18a47e3d2e4f7a5be56cc71ad2dbf3b7b5",
        "amd-metrics.cpp": "a9c52e94bd20cfa494b706051f739e4f00a36c2881b4b27acdc945d8b0b1be30",
        "memory.ps1": "5891c762758f4098d0b0caa1b4502b11cbb7f5df7f52dd2150a590d8721ba037",
    },
}
LABEL = re.compile(r"(?=.{1,48}$)(?:[1-9][0-9]*|(?:current|growth|stock|control|off|on|replay|record|test|perf|run|r)(?:[-_](?:current|growth|stock|control|off|on|replay|record|test|perf|run|[0-9]+))*[0-9]*)")
WIDTHS = [[1, 256], [2, 256], [4, 256], [1, 64], [1, 1], [256, 256]]


def require(ok, what):
    if not ok:
        raise ValueError(what)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def numeric(x):
    require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", str(x))
            and math.isfinite(float(x)), "invalid or missing counter")
    return float(x)


def stamps(data, field, divisor=1):
    t = [numeric(row[field]) / divisor for row in data]
    require(t and all(a < b for a, b in zip(t, t[1:])), "stale timestamps")
    return t


def coverage(scope, at, wt, windows, perf):
    start, end = scope["start"], scope["end"]
    require(type(start) in (float, int) and type(end) in (float, int)
            and 0 < start < end < math.inf, "invalid interval")
    for key, times in (("adlx", at), ("windows", wt)):
        inside = [t for t in times if start <= t <= end]
        require(type(scope[key]) is int and scope[key] == len(inside) >= (2 if perf else 1)
                and inside[0] - start <= 5 and end - inside[-1] <= 5
                and all(y - x <= 10 for x, y in zip(inside, inside[1:])), "incomplete coverage")
    if perf:
        require(any(start <= t <= end and row[GPU[0]] for t, row in zip(wt, windows)), "no GPU memory samples")


def check(files, expected_sha=None):
    manifest = files["sensors.json"]
    require(expected_sha is None or sha(manifest) == expected_sha, "manifest digest mismatch")
    meta = json.loads(manifest)
    require(set(meta) == set(META) | {"runs", "tables"} and all(meta[k] == v for k, v in META.items()),
            "unexpected collector provenance")
    require(set(meta["tables"]) == set(FIELDS) and meta["runs"], "missing sensor table or runs")
    ids = [row["run"] for row in meta["runs"]]
    require(len(ids) == len(set(ids)) and all(LABEL.fullmatch(i) for i in ids), "invalid or duplicate labels")
    tables = {}
    for filename, fields in FIELDS.items():
        raw = files[filename]
        require(sha(raw) == meta["tables"][filename], "sensor table digest mismatch")
        reader = csv.DictReader(io.StringIO(raw.decode("ascii")))
        require(reader.fieldnames == ["run"] + fields, "wrong sensor columns")
        table = tables[filename] = {i: [] for i in ids}
        for row in reader:
            require(None not in row and None not in row.values() and row["run"] in table, "invalid row")
            table[row["run"]].append(row)
    seen = set()
    for item in meta["runs"]:
        require(set(item) == set("run mode variant enabled record widths start end adlx windows total_adlx total_windows window".split())
                and item["mode"] in ("test", "perf") and item["variant"] in ("current", "growth")
                and item["widths"] in WIDTHS and all(type(item[k]) is bool for k in ("enabled", "record")),
                "unexpected run fields")
        require(item["start"] not in seen, "repeated run")
        seen.add(item["start"])
        adlx, win = (tables[k][item["run"]] for k in ("adlx.csv", "memory.csv"))
        require(len(adlx) == item["total_adlx"] and len(win) == item["total_windows"], "raw count mismatch")
        at, wt = stamps(adlx, "unix_ms", 1000), stamps(win, "time")
        stamps(adlx, "adlx_ms")
        for r in adlx:
            require(all(r[k] == "0" for k in AMD[3::2]) and all(numeric(r[k]) >= 0 for k in AMD[::2])
                    and float(r["usage_pct"]) <= 100 and r["unix_ms"].isdigit() and r["adlx_ms"].isdigit(),
                    "invalid ADLX values or status")
        for t, r in zip(wt, win):
            require(all(numeric(r[k]) >= 0 for k in HOST[:-1] + PAGE + OTHERS)
                    and all(r[k].isdigit() for k in OTHERS)
                    and 0 < int(r["host_available"]) <= int(r["host_visible"]), "invalid host counters")
            require((not item["start"] <= t <= item["end"] and r["cpu_seconds"] == "")
                    or numeric(r["cpu_seconds"]) >= 0, "missing process counter")
            require(all(r[k] == "" for k in GPU) or all(numeric(r[k]) >= 0 for k in GPU), "partial GPU counters")
        perf = item["mode"] == "perf"
        coverage(item, at, wt, win, perf)
        window = item["window"]
        if perf:
            require(set(window) == {"start", "end", "adlx", "windows"}
                    and item["start"] <= window["start"] < window["end"] <= item["end"]
                    and 7.45 <= window["end"] - window["start"] <= 60, "invalid timing bounds")
            coverage(window, at, wt, win, True)
        else:
            require(window is None, "unexpected timing on correctness run")
    return meta


def verify(folder, expected_sha=None):
    return check({k: (Path(folder) / k).read_bytes() for k in [*FIELDS, "sensors.json"]}, expected_sha)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    try:
        runs = verify(args.folder, args.sha256)["runs"]
        print("Verified", len(runs), "runs,", sum(r["total_adlx"] for r in runs), "ADLX samples,",
              sum(r["total_windows"] for r in runs), "Windows samples")
    except (OSError, ValueError, KeyError, TypeError, OverflowError, csv.Error):
        raise SystemExit("Sensor verification failed") from None
