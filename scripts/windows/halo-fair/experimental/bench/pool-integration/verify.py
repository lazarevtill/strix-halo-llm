"""Check the published six-process replay or an individual new full CPU capture."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
from statistics import median

HERE = Path(__file__).resolve().parent
ORDER = ("trace-a", "trace-b", "a1", "b1", "b2", "a2")
CASES = "run target first count width columns padded marks compact start_us stop_us prepare_ns fill_ns next_ns".split()
LENGTHS = (8192, 135094, 1000300, 1048576)
WIDTHS = (1, 2, 4)


def check(condition, what):
    if not condition:
        raise ValueError(what)


def digest(path):
    return hashlib.sha256(path.read_text(encoding="utf-8").encode()).hexdigest()


def schedule():
    yield 80, 0, 80, 4
    yield 81, 80, 324, 1
    yield 64, 404, 64, 4
    for target in LENGTHS:
        for i, lanes in enumerate(WIDTHS):
            for j in range(8):
                yield target, target - 24 + i * 8 + j, 1, lanes


def shapes(rows, footer, trace, window=None):
    check(footer == [4194304, 99, 16487, 16487 if trace else 0], "Missing or invalid PASS line")
    last = 0
    for row, (cap, pos, count, width) in zip(rows, schedule(), strict=True):
        pools = (pos + count) // 4
        marks = width * (pools - pos // 4)
        cols = 64 * (width * pools // 64 + 1)
        expected = [cap, pos, count, width, cols, count * width // 4 + width,
                    marks, int(marks <= 80) if trace else -1]
        check(row[:8] == expected, "Unexpected batch or trace route")
        start, stop, prepare, fill, advance = row[8:]
        check(last <= start <= stop and (window is None or stop <= window), "Out-of-order timestamps")
        check(prepare > 0 and fill > 0 and advance >= 0, "Stage time")
        check(prepare + fill + advance <= (stop - start + 2000) * 1000, "Elapsed time")
        last = stop


def capture(path, trace):
    records = [line.split(",") for line in path.read_text(encoding="utf-8-sig").splitlines()]
    check(len(records) == 100 and records[-1][0] == "PASS" and all(
        row[0] == "CASE" and len(row) == 14 for row in records[:-1]), "Incomplete capture")
    rows = [list(map(int, row[1:])) for row in records[:-1]]
    shapes(rows, list(map(int, records[-1][1:])), trace)
    return rows


def results(runs):
    output = ["# Time per batch in microseconds", "",
              "Each entry is the median of eight consecutive one-token steps per active sequence. "
              "The last two columns show 100 × (1 − B/A) for each order. Negative values mean a slowdown. "
              "The headings give the target length after all three widths. The first width begins 24 positions earlier.",
              "", "| Target | Width | Work | A1 | B1 | B2 | A2 | A1 then B1 | B2 then A2 |",
              "| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for cap in LENGTHS:
        for width in WIDTHS:
            for label in ("Fill", "Stages"):
                vals = []
                for key in ORDER[2:]:
                    group = [r for r in runs[key] if r[0] == cap and r[3] == width]
                    check(len(group) == 8, "Timing samples")
                    vals.append(median(r[11] if label == "Fill" else sum(r[10:]) for r in group))
                a, b, c, d = vals
                times = " | ".join(f"{t / 1000:.2f}" for t in vals)
                output.append(f"| {cap:,} | {width} | {label} | {times} | "
                              f"{100 * (1 - b/a):+.2f}% | {100 * (1 - c/d):+.2f}% |")
    return "\n".join(output) + "\n"


def verify(bench, folder):
    base = HERE / folder if folder else HERE
    parent = bench / "pool-end"
    check(digest(parent / "verify.py") == "c0a065b0114c0653daa83f9957ad9158248b7cd3e54cb87a20e0db48d35a91e9",
          "Expected pool-end telemetry checks")
    check(digest(parent / "fixture.py") == "06f5c4e1adbd29fd23b303696e2cdaed67c445a3dc0a0a116d302b12decab2ce",
          "Expected pool-end fixture")
    v = runpy.run_path(str(parent / "verify.py"))
    v["F"]["recipe"](bench)
    meta = json.loads((base / "runs.json").read_bytes())
    earlier = json.loads((parent / "runs.json").read_bytes())
    files = ("adlx.csv", "cases.csv", "memory.csv", "results.md", "host.cpp",
             "generate.py", "CMakeLists.txt", "verify.py")
    check(meta["sha256"] == {name: digest((base if name.endswith((".csv", ".md")) else HERE) / name) for name in files}, "Archive digest")
    check(meta["sha256"]["host.cpp"] == "e4f378776f5709aae1cf813f39e7c79f86df3bd6f2f42022c6739dfa3812e2e0",
          "Host probe source")
    check(all(meta[k] == earlier[k] for k in ("collectors", "compiler", "period_us", "windows_delay_us"))
          and meta["driver"] == "32.0.32031.5009", "Provenance")
    check(tuple(meta["runs"]) == ORDER, "Run order")

    def load(name, fields):
        items = v["table"](base, name + ".csv", fields)
        groups = {key: [r for r in items if r["run"] == key] for key in ORDER}
        check(items == [r for key in ORDER for r in groups[key]], "Missing or extra capture")
        return groups

    frames = load("cases", CASES)
    adlx, memory = load("adlx", v["ADLX"]), load("memory", v["MEMORY"])
    runs = {}
    for name, info in meta["runs"].items():
        end = info["window_us"]
        runs[name] = [[int(r[k]) for k in CASES[1:]] for r in frames[name]]
        shapes(runs[name], info["pass"], name.startswith("trace"), end)
        for kind, groups in (("adlx", adlx), ("windows", memory)):
            check(v["coverage"](groups[name], kind, end) == info[kind], "Sensor window")
        check(info["other_processes"] == (7 if folder else 8), "Other GPU processes")
    check(results(runs) == (base / "results.md").read_text(encoding="utf-8"), "Results table")
    totals = [sum(r[k]["in_window"] for r in meta["runs"].values()) for k in ("adlx", "windows")]
    label = "Standalone" if folder else "Relinked"
    print(f"{label}, six runs, 594 recorded batches, {totals[0]} ADLX and {totals[1]} Windows samples in range.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bench", type=Path, default=HERE.parent)
    cli.add_argument("--capture", type=Path)
    cli.add_argument("--trace", action="store_true")
    args = cli.parse_args()
    if args.capture:
        capture(args.capture, args.trace)
        print("Checked one full probe output. Sensor coverage requires a separate capture.")
    elif args.trace:
        cli.error("--trace requires --capture")
    else:
        verify(args.bench, "")
        verify(args.bench, "static")
