"""Verify the public synthetic benchmark snapshot using the Python standard library."""
import argparse
import csv
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIELDS = "run op type cells pools nb group slices m n k iterations us".split()
LINE = re.compile(r"^\s*(\w+)\((.*)\):\s+(\d+) runs -\s+([0-9.]+) us/run")
OPS = {"ggml_internal_top_k_rows": "picks", "FLASH_ATTN_EXT": "attention", "MUL_MAT": "dense"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def timings(run, path):
    """Read only supported synthetic cases. Do not copy the raw log."""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if " us/run" not in line:
            continue
        hit = LINE.match(line)
        require(hit is not None, "Unexpected timing format")
        name, args, reps, us = hit.groups()
        op = OPS[name]
        a = dict(re.findall(r"(\w+)=(\w+)", args))
        if op == "picks":
            values = [a["type_res"], a["n_kv"], a["n_pick"], a["nb"], a["n_group"], "", "", "", ""]
        elif op == "attention":
            values = [a["type_KV"], a["n_cells"], "", a["nb"], "", a["n_slices"], "", "", ""]
        else:
            values = [a["type_a"], "", "", "", "", "", a["m"], a["n"], a["k"]]
        require(values[0] in {"i32", "f16", "q5_1", "q8_0"}, "Unexpected type")
        require(all(not v or v.isdecimal() for v in values[1:]), "Unexpected dimensions")
        yield [run, op, *values, reps, us]


def load_csv(name, digest):
    data = (HERE / name).read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(data).hexdigest() == digest, f"Digest mismatch for {name}")
    return list(csv.DictReader(data.decode("utf-8").splitlines()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", nargs=2, action="append", metavar=("RUN", "FILE"))
    args = parser.parse_args()
    info = json.loads((HERE / "runs.json").read_text(encoding="utf-8"))
    runs = info["runs"]
    tables = {name: load_csv(name, sha) for name, sha in info["sha256"].items()}
    times = tables["timings.csv"]
    for table in tables.values():
        require(set(r["run"] for r in table) == set(runs), "Run coverage changed")
    for run, meta in runs.items():
        rows = [r for r in times if r["run"] == run]
        require(len(rows) == meta["cases"], f"Case count mismatch for {run}")
        require(all(int(r["iterations"]) > 0 and Decimal(r["us"]) > 0 for r in rows), run)
        for name, clock, unit, field in (("telemetry.csv", "unix_ms", 1000, "adlx"),
                                         ("memory.csv", "unix_s", 1, "windows")):
            samples = [r for r in tables[name] if r["run"] == run]
            stamps = [float(r[clock]) / unit for r in samples]
            require(all(b > a for a, b in zip(stamps, stamps[1:])), f"Stale {field} clock")
            # Windows collection can end up to one polling interval before the run stops.
            slack = info["interval_s"] if field == "windows" else 0
            require(stamps[0] <= meta["start"] <= meta["end"] <= stamps[-1] + slack, f"Coverage gap for {run}")
            inside = sum(meta["start"] <= t <= meta["end"] for t in stamps)
            require([inside, len(samples)] == meta[field], f"Bad {field} counts for {run}")
            if field == "adlx":
                ticks = [int(s["adlx_ms"]) for s in samples]
                require(all(b > a for a, b in zip(ticks, ticks[1:])), "Stale ADLX data")
                require(all(s[k] == "0" for s in samples for k in s if k.endswith("_status")),
                        "Unexpected ADLX return code")
    for run, file in args.log or []:
        require(run in runs, "Unknown run")
        expected = [[r[f] for f in FIELDS] for r in times if r["run"] == run]
        require(list(timings(run, Path(file))) == expected, f"Raw timing mismatch for {run}")

    print(f"Verified {len(times)} timings, {len(runs)} runs and {len(tables['telemetry.csv'])} ADLX samples.")
    if args.log:
        print(f"Matched {len(args.log)} original logs.")
    for left, right in (("pair-control", "pair-staged"), ("fa-control", "fa-staged")):
        require(runs[left]["fixture"] == runs[right]["fixture"], "Fixture hashes differ")
        def selected(run):
            result = {}
            for r in times:
                if r["run"] != run:
                    continue
                key = (r["cells"], r["nb"], r["group"], r["slices"])
                outputs = result.setdefault(key, {})
                require(r["type"] not in outputs, "Duplicate case")
                outputs[r["type"]] = Decimal(r["us"])
            return result
        control = selected(left)
        print(right, "cells / nb / group / slices     control us   staged us   ratio")
        for key, output in selected(right).items():
            require(set(output) == ({"i32", "f16"} if key[2] else {"q5_1"}), "Missing output")
            shape = " / ".join(x or "-" for x in key)
            result = sum(output.values())
            if key not in control:
                print(f"  {shape:<35} unpaired   {result:>9}")
                continue
            require(control[key].keys() == output.keys(), "Mismatched outputs")
            initial = sum(control[key].values())
            print(f"  {shape:<35} {initial:>9}   {result:>9}   {initial/result:.2f}x")


if __name__ == "__main__":
    main()
