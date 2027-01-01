"""Verify CPU archives or one new raw check/bench capture, without running a benchmark."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
from itertools import accumulate
import json
import math
from pathlib import Path
import re
import runpy
from statistics import median

HERE = Path(__file__).resolve().parent
F = runpy.run_path(str(HERE/"fixture.py"))
digest, require = F["digest"], F["require"]
TIMING = ("limit n sequences queries layout pools columns marks compact pair repeat order "
          "a_start_us a_stop_us b_start_us b_stop_us base_ns changed_ns").split()
METRICS = ("usage_pct", "clock_mhz", "vram_clock_mhz", "temp_c", "power_w")
STATUS = ("usage_status", "clock_status", "vram_clock_status", "temp_status", "power_status")
ADLX = ["run", "us", "device_ms"] + [field for pair in zip(METRICS, STATUS) for field in pair]
MEMORY = ("run us working_set peak_working_set private_bytes host_available cpu_seconds "
          "pages_in_s pages_out_s page_reads_s page_writes_s committed_bytes other_allocations").split()
SOURCES = ["fixture.py", "verify.py", *F["LOCAL"]]
TABLES = ["timings.csv", "adlx.csv", "memory.csv", "results.md"]
MODES = ["check16", "bench16", "check80", "bench80"]
N = (8192, 135094, 1048576)


def hole(i):
    return i % 29 == 1 or (i // 17) % 13 == 8


# A run of four positions repeats after 29*17*13 pools. The query suffix never drops cells.
PERIOD = 29*17*13
PREFIX = list(accumulate((not any(hole(4*k+j) for j in range(4)) for k in range(PERIOD)), initial=0))


def jobs(limit):
    require(limit in (16, 80), "Timed arm")
    for sequences in (1, 2, 4):
        for n in N:
            for q in (sequences, 256):
                first = n - q // sequences
                for layout in range(3 if sequences == 1 else 4):
                    before, marked = first//4, n//4 - first//4
                    if layout == 1:
                        cycles, tail = divmod(before, PERIOD)
                        before = cycles*PREFIX[-1] + PREFIX[tail]
                        marked = sum(not any(i < first and hole(i) for i in range(4*k, 4*k+4))
                                     for k in range(first//4, n//4))
                    pools, marks = sequences*(before + marked), sequences*marked
                    cols = (pools//64 + 1)*64
                    repeat = max(1, 4194304//(cols*(20+2*q)))
                    for pair in range(8):
                        yield [limit, n, sequences, q, layout, pools, cols, marks, int(marks <= limit),
                               pair, repeat, "BA" if pair % 2 else "AB"]


def times(rows, limit, start, end):
    groups = defaultdict(list)
    last = start
    for row, job in zip(rows, jobs(limit), strict=True):
        require(len(row) == len(TIMING) and row[:12] == list(map(str, job)), "Unexpected CPU case")
        a, b, c, d = map(int, row[12:16])
        require((last <= c < d <= a < b if job[-1] == "BA" else last <= a < b <= c < d)
                and max(b, d) <= end, "Timestamp or pair order")
        last = max(b, d)
        x, y = map(float, row[-2:])
        for raw, ns, span in zip(row[-2:], (x, y), (b-a, d-c)):
            require(re.fullmatch(r"[0-9]+\.[0-9]{3}", raw) and 0 < ns < 1e12
                    and abs(span - job[10]*ns/1000) < 2000, "Span vs steady clock")
        groups[tuple(job[1:5])].append((x, y, 100*(1-y/x)))
    require(len(groups) == 66, "Incomplete timing run")
    return groups


def capture(text, mode, start=0, end=10**18):
    """Validate raw stdout. Keep timestamps assigned to their own arms in BA."""
    rows = list(csv.reader(text.splitlines()))
    limit = int(mode[5:])
    count = 66 if mode.startswith("bench") else 450
    require(rows and rows.pop() == ["PASS", mode[:5], str(limit), str(count)], "Missing completion")
    if mode.startswith("check"):
        require(not rows and limit in (0, 16, 80), "Unexpected check output")
        return [], {}
    require(all(row and row.pop(0) == "BI" for row in rows), "Unexpected timing output")
    return rows, times(rows, limit, start, end)


def stats(rows):
    x, y, gain = zip(*rows)
    return median(x), median(y), median(gain), median(gain[::2]), median(gain[1::2])


def results(data):
    out = ["# Paired input-fill results", "",
           "Positive percentages mean less elapsed CPU time with the copy removed. "
           "Each row covers 11 shapes and 88 pairs. AB times the original first. BA times it second. "
           "Times are medians across pairs. The reduction is the median of individual paired ratios.", "",
           "| Limit | Queries | Positions per sequence | A µs | B µs | Reduction | AB | BA | Slower pairs |",
           "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for limit in (16, 80):
        for narrow in (True, False):
            label = "1 per sequence" if narrow else "256 total"
            for n in N:
                vals = [v for (length, w, q, _), group in data[limit].items()
                        if length == n and (q == w) == narrow for v in group]
                require(len(vals) == 88, "Aggregation count")
                a, b, delta, ab, ba = stats(vals)
                out.append(f"| {limit} | {label} | {n:,} | {a/1000:.3f} | {b/1000:.3f} | "
                           f"{delta:+.2f}% | {ab:+.2f}% | {ba:+.2f}% | {sum(v[2]<0 for v in vals)} |")
    out.extend(["", "## Across all three lengths", "",
                "Each row pools 264 pairs with equal weight per shape. A single case can differ substantially.", "",
                "| Limit | Queries | Reduction | AB | BA | Slower pairs |",
                "| ---: | --- | ---: | ---: | ---: | ---: |"])
    for limit in (16, 80):
        for narrow in (True, False):
            label = "1 per sequence" if narrow else "256 total"
            vals = [v for (_, w, q, _), group in data[limit].items() if (q == w) == narrow for v in group]
            _, _, delta, ab, ba = stats(vals)
            out.append(f"| {limit} | {label} | {delta:+.2f}% | {ab:+.2f}% | {ba:+.2f}% | {sum(v[2]<0 for v in vals)} |")
    return "\n".join(out) + "\n"


def coverage(rows, kind, end):
    require(len(rows) >= 2 and kind in ("adlx", "windows"), "Missing samples")
    t = [int(r["us"]) for r in rows]
    inside = [i for i, v in enumerate(t) if 0 <= v <= end]
    gaps = [b-a for a, b in zip(t, t[1:])]
    require(min(gaps) > 0 and max(gaps) <= 4_000_000 and len(inside) >= 2, "Sparse or stale samples")
    first, last = t[inside[0]], t[inside[-1]]
    require(first <= 4_000_000 and end-last <= 4_000_000, "Uncovered window edge")
    info = dict(samples=len(t), in_window=len(inside), first_us=first, last_us=last,
                max_gap_us=max(gaps), max_inside_gap_us=max(gaps[inside[0]:inside[-1]]))
    if kind == "adlx":
        device = [int(r["device_ms"]) for r in rows]
        require(device[0] == 0 and all(b > a for a, b in zip(device, device[1:])), "Stale device clock")
        for r in rows:
            require(all(r[k] == "0" for k in STATUS), "Sensor failure")
            require(all(math.isfinite(float(r[k])) for k in METRICS) and 0 <= float(r["usage_pct"]) <= 100
                    and all(float(r[k]) >= 0 for k in ("clock_mhz", "vram_clock_mhz", "power_w")), "Sensor value")
    else:
        cpu = []
        for i, r in enumerate(rows):
            for k in MEMORY[2:]:
                if k == "cpu_seconds" and not r[k] and i not in inside:
                    continue
                require(math.isfinite(float(r[k])) and float(r[k]) >= 0, "Windows value")
            require(0 < int(r["working_set"]) <= int(r["peak_working_set"]) and int(r["host_available"]) > 0,
                    "Windows memory")
            if i in inside:
                cpu.append(float(r["cpu_seconds"]))
        require(cpu == sorted(cpu) and cpu[-1] > cpu[0], "Process CPU clock")
    return info


def table(root, name, fields):
    with (root/name).open(encoding="utf-8", newline="") as src:
        lines = csv.reader(src)
        require(next(lines) == fields, "Unexpected " + name)
        return [dict(zip(fields, row, strict=True)) for row in lines]


def verify(root, bench):
    F["recipe"](bench, root)
    read = lambda name: (root/name).read_text(encoding="utf-8")
    meta = json.loads(read("runs.json"))
    require(meta["sha256"] == {k: digest(read(k)) for k in SOURCES + TABLES}, "Archive digest")
    require(meta["fixture"] == F["FILES"] and meta["period_us"] == 2_000_000
            and meta["windows_delay_us"] == 490_000 and meta["compiler"] == "MSVC 14.44.35207", "Run provenance")
    require(set(meta["collectors"]) == {"adlx_exe", "adlx_cpp", "windows_ps1"}
            and all(re.fullmatch("[a-f0-9]{64}", v) for v in [*meta["collectors"].values(), meta["probe_sha256"]]),
            "Collector or benchmark digest")
    runs = meta["runs"]
    modes = [r["mode"] for r in runs]
    require(modes in (MODES, MODES + ["check0"]), "Run sequence")
    for kind, name, fields in (("adlx", "adlx.csv", ADLX), ("windows", "memory.csv", MEMORY)):
        by_run = defaultdict(list)
        for row in table(root, name, fields):
            by_run[row["run"]].append(row)
        require(list(by_run) == modes, "Unmatched sensor runs")
        for rec in runs:
            mode = rec["mode"]
            require(coverage(by_run[mode], kind, rec["end_us"]) == rec[kind], mode + " coverage")
    timings = [list(row.values()) for row in table(root, "timings.csv", TIMING)]
    data = {}
    for rec in runs:
        mode = rec["mode"]
        require(rec["end_us"] > 0 and rec["pass"] == f"PASS,{mode[:5]},{int(mode[5:])},"
                + ("66" if mode.startswith("bench") else "450"), "Completion")
        if mode.startswith("bench"):
            limit = int(mode[5:])
            data[limit] = times(timings[:528], limit, 0, rec["end_us"])
            del timings[:528]
    require(not timings and results(data) == read("results.md"), "Summary or extra data")
    return modes


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--bench", type=Path, default=HERE.parent)
    cli.add_argument("--raw", nargs=2, metavar=("MODE", "FILE"))
    args = cli.parse_args()
    if args.raw:
        mode, file = args.raw
        require(mode in MODES + ["check0"], "Unknown mode")
        rows, groups = capture(Path(file).read_text(encoding="ascii"), mode)
        print(mode, "validated raw output only.", len(rows), "pairs.")
    else:
        modes = verify(HERE, args.bench)
        print("Verified 1,056 CPU timing pairs and", len(modes), "sensor windows.")
        print((HERE/"results.md").read_text(encoding="utf-8"))
