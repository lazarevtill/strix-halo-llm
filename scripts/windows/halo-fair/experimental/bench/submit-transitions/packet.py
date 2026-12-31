"""Reconstruct each comparison from the public synthetic receipts. No GPU or subprocesses."""
import argparse
import csv
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
import sensors
import verify as fixture

EXPECTED = "5bebd99aad0dd19c25bb4180f928e695ea3f51a42c63426d1927e2bb513b55a1"
BASE = {"revision": "fa786e7e98e32a671afe3bdae7fefb98f21f2d8c",
        "gather_tree": "08b7996bf08dd9c0659f13f6bd2cb6e2636df612"}
HEADERS = {
    "receipts.csv": "run checked_values complete begin_us end_us pairs",
    "routes.csv": "run step width route current previous estimate work submits buffers",
    "pairs.csv": "run pair first_ns second_ns",
}
ORDER = [("test", False), ("test", True), ("perf", False),
         ("perf", True), ("perf", True), ("perf", False)]
need = sensors.require
sha = sensors.sha


def table(raw, columns):
    rows = csv.reader(io.StringIO(raw.decode("ascii")), strict=True)
    header = columns.split()
    need(next(rows) == header, "wrong columns")
    for row in rows:
        need(len(row) == len(header), "invalid table width")
        yield row


def route(row, step, width):
    i, n, kind, active, previous, estimate, work, count, buffers = row
    need((i, n) == (str(step), str(width)), "wrong route order")
    if kind == "replay":
        need(not any((active, previous, estimate, work, count)), "unexpected replay fields")
        return f"TRANSITION_REPLAY width={n} buffers={buffers}"
    need(kind == "record" and not buffers, "unexpected recording fields")
    return (f"TRANSITION_SUBMIT current={active} previous={previous} "
            f"estimate={estimate} work={work} submits={count}")


def comparisons(items):
    result = {}
    for phase in ("first_ms", "second_ms", "pair_ms"):
        a1, b1, b2, a2 = (x[phase]["mean"] for x in items)
        pct = lambda a, b: round(100 * (1 - b / a), 6)
        result[phase] = {"off_mean": round((a1 + a2) / 2, 6), "on_mean": round((b1 + b2) / 2, 6),
                         "ab_reduction_pct": pct(a1, b1), "ba_reduction_pct": pct(a2, b2),
                         "reduction_pct": pct(a1 + a2, b1 + b2)}
    return result


def reconstruct(files):
    meta = sensors.check(files)
    info = meta["runs"]
    need(len(info) % 6 == 0 and info, "need complete six-run blocks")
    need(all(a["end"] < b["start"] for a, b in zip(info, info[1:])), "overlapping or unordered runs")
    patches = {r["variant"] + ".patch" for r in info}
    sources = sorted(patches | {"transition.cpp", "CMakeLists.txt", "sensors.py", "verify.py"})
    pins = {k: sha(files[k].replace(b"\r\n", b"\n")) for k in sources}
    need(all(pins[k] == fixture.FILES[k] for k in patches | {"transition.cpp", "CMakeLists.txt"}),
         "unexpected source")
    tables = {k: sha(files[k]) for k in [*HEADERS, "sensors.json"]}
    receipt, routes, pairs = (table(files[k], header) for k, header in HEADERS.items())
    runs, groups = [], []
    for j in range(0, len(info), 6):
        ref = info[j]
        variant, widths, record = (ref[k] for k in ("variant", "widths", "record"))
        a, b = widths
        need((a, b) in fixture.WIDTHS, "unsupported pair")
        group = str(1 + j // 6)
        for i, (mode, enabled) in enumerate(ORDER):
            sensor = info[j + i]
            run = str(j + i + 1)
            need([sensor[k] for k in ("run", "mode", "enabled", "variant", "widths", "record")] ==
                 [run, mode, enabled, variant, widths, record], "invalid comparison order or policy")
            ident, checked, complete, begin, end, count = next(receipt)
            need((ident, checked, complete) == (run, str(8192 * (a + b)), "1"), "incomplete CPU checks")
            result = dict(run=run, series=group, mode=mode, enabled=enabled, checked_values=int(checked))
            if mode == "test":
                need(not any((begin, end, count)), "unexpected timing in test")
                trace = []
                for n, width in enumerate(widths * 4, 1):
                    ident, *values = next(routes)
                    need(ident == run, "mismatched route")
                    trace.append(route(values, n, width))
                result.update(fixture.route([], trace, a, b, variant if enabled else None, record))
            else:
                window = sensor["window"]
                need(int(begin) / 1e6 == window["start"] and int(end) / 1e6 == window["end"]
                     and 5 <= int(count) < 50000, "window differs from telemetry")
                lines = [f"WINDOW {a} {b} {begin} {end} {count}"]
                for index in range(1, int(count) + 1):
                    ident, ordinal, first, second = next(pairs)
                    need(ident == run and ordinal == str(index), "mismatched duration")
                    lines.append(f"PAIR {first} {second}")
                result.update(fixture.timing(lines, [], a, b))
                result["test"] = str(j + 1 + int(enabled))
            runs.append(result)
        groups.append(dict(series=group, variant=variant, widths=widths, replay=not record,
                           tests=[x["run"] for x in runs[-6:-4]], perf=[x["run"] for x in runs[-4:]],
                           comparison=comparisons(runs[-4:])))
    need(all(next(t, None) is None for t in (receipt, routes, pairs)), "extra records")
    return dict(schema=1, source={**BASE, "sha256": pins}, tables=tables, series=groups, runs=runs)


def verify(folder=ROOT, expected_sha=EXPECTED):
    folder = Path(folder)
    raw = (folder / "summary.json").read_bytes()
    need(sha(raw) == expected_sha, "summary digest mismatch")
    data = json.loads(raw)
    names = [*HEADERS, "sensors.json", *sensors.FIELDS, "transition.cpp",
             "CMakeLists.txt", "sensors.py", "verify.py"]
    names += [k for k in ("growth.patch", "current.patch") if k in data["source"]["sha256"]]
    result = reconstruct({k: (folder / k).read_bytes() for k in names})
    need(data == result, "comparison differs from raw receipts")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--sha256", default=EXPECTED)
    args = parser.parse_args()
    try:
        m = verify(args.folder, args.sha256)
        print("Verified", len(m["series"]), "series,", len(m["runs"]), "runs,",
              sum(x.get("pairs", 0) for x in m["runs"]), "timed pairs")
        for g in m["series"]:
            row = g["comparison"]["pair_ms"]
            print(g["variant"], *g["widths"], "replay" if g["replay"] else "record",
                  "pair time reduction AB / BA (%)", row["ab_reduction_pct"], row["ba_reduction_pct"])
    except (ValueError, KeyError, TypeError, StopIteration, OSError, csv.Error, OverflowError):
        raise SystemExit("Packet verification failed") from None
