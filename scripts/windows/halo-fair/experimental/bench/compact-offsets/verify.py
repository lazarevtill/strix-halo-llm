"""Verify archived paired CPU work and mode-level coverage. Standard library, no build."""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
from statistics import median

HERE = Path(__file__).resolve().parent
FIELDS = "mode phase slots length tokens columns mask_bytes marks padded_marks pair repeat us16 us80".split()
TABLES = ("timings.csv", "adlx.csv", "memory.csv")
EXTRA = ("extra.inc", "offset_checks.inc", "mask-cases.inc", "compact80.patch")
CHECKS = [s for flag in (1, 0) for s in (
    f"PASS mode={flag} cases=9574 threshold=336 offsets=448 wrap=360 reuse=1800 dup=452 cancel=564 pad=6163 full={flag} b16=79 b17=64",
    f"PASS mask_bounds=160 compact={flag}")]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plan():
    for residue in range(4):
        for kind in ("prefill", "mixed", "decode"):
            for reuse in (False, True):
                mode = kind + ("-reuse" if reuse else "") + (f"-r{residue}" if residue else "")
                shapes = [(w, 1048576, w if kind == "decode" else 256) for w in (1, 2, 4)]
                if kind == "mixed":
                    shapes.pop(0)
                elif kind == "decode":
                    shapes.insert(0, (1, 8192, 1))
                else:
                    shapes = [(1, 131072, 256)] + shapes + [(4, 1048576, 255)]
                for w, capacity, n in shapes:
                    length = capacity // w - 4 + residue
                    suffix = ([n-w+1] + [1]*(w-1) if kind == "mixed"
                              else [n//w + (i < n%w) for i in range(w)])
                    marks = sum(j % 4 == 3 for count in suffix for j in range(length-count, length))
                    padded = n//4 + w
                    columns = (w*(length//4)//64 + 1)*64
                    require(sum(suffix) == n and marks <= padded <= 80 and (marks > 16) == (n >= 64), mode)
                    for phase in (("reuse",) if reuse else ("fill", "step")):
                        for pair in range(8):
                            yield (mode, phase, w, length, n, columns, 2*n*columns,
                                   marks, padded, pair, 1 if n >= 64 else 4)


def check_times(records):
    groups, raw = defaultdict(list), defaultdict(list)
    for row, work in zip(records, plan(), strict=True):
        mode, phase, _, length = work[:4]
        require(list(row) == FIELDS and list(row.values())[:-2] == list(map(str, work)), "Unexpected job " + mode)
        a, b = row["us16"], row["us80"]
        require(all(re.fullmatch(r"[0-9]+\.[0-9]{3}", v) and 0 < float(v) < 1e7 for v in (a, b)), mode)
        groups[mode.split("-")[0], phase, length % 4].append(100*(1-float(b)/float(a)))
        raw[mode].append(",".join(map(str, ("M", *work[1:7], 0, *work[9:], a, b))) + "\n")
    require(len(raw) == 24 and sum(map(len, raw.values())) == 1056, "Mode or pair count")
    return groups, raw


def verify(bench, root=HERE):
    meta = json.loads((root/"runs.json").read_text(encoding="utf8"))
    guard = runpy.run_path(str(bench/"gather-guard/verify.py"))
    digest, rows, coverage = (guard[k] for k in ("digest", "rows", "coverage"))
    files = TABLES + EXTRA + ("fixture.py",)
    require(meta["sha256"] == {p: digest(root/p) for p in files}, "Table or fixture hash")
    require(all(digest(bench/p) == pin for p, pin in meta["dependencies"].items()), "Recipe mismatch")
    require(meta["checks"] == CHECKS and set(meta["builds"]) == {"paired", "replay"}, "Check summaries")
    for role, build in meta["builds"].items():
        require(build["rc"] == [0]*4 and re.fullmatch("[a-f0-9]{64}", build["exe_sha256"]), role)
    groups, raw = check_times(rows(root/"timings.csv"))
    runs = meta["runs"]
    require([s["mode"] for s in runs] == list(raw), "Mode sequence")
    for series in ("adlx", "memory"):
        chunks = defaultdict(list)
        for row in rows(root/(series+".csv")):
            chunks[row["mode"]].append(row)
        require(list(chunks) == list(raw), "Unexpected sensor mode")
        previous = 0
        for rec in runs:
            mode = rec["mode"]
            require(previous <= rec["start"] < rec["end"] and rec["rc"] == rec["stale"] == rec["violations"] == 0, mode)
            previous = rec["end"]
            require(len(raw[mode]) == rec["pairs"] and sha256("".join(raw[mode]).encode()).hexdigest()
                    == rec["stdout_lf_sha256"], "Original timing output " + mode)
            require(len(chunks[mode]) >= 2, "Insufficient sensor trace")
            coverage(rec, chunks[mode], series)
        require(sum(s[series+"_in_window"] for s in runs) == 28, "In-window readings")
    return groups


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--bench", type=Path, default=HERE.parent)
    data = verify(cli.parse_args().bench)
    print("Verified 24 modes / 1,056 pairs. Percent less CPU time, by length modulo four.")
    for kind, phase in sorted(set(k[:2] for k in data)):
        print(f"{kind:7} {phase:5}", *(f"{median(data[kind, phase, r]):+6.2f}" for r in range(4)))
