"""Verify the archived CPU samples, optionally compile a fresh isolated harness."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
from hashlib import sha256
from statistics import median
import csv
import json
import math
import os
import subprocess
import tempfile

root = Path(__file__).resolve().parent
meta = json.loads((root/"metadata.json").read_text())


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def digest(path):
    return sha256(normalized(path)).hexdigest()


def summarize(rows):
    grouped = defaultdict(dict)
    for row in rows:
        check(len(row) == 9, "unexpected sample width")
        shape = tuple(map(int, row[:6]))
        index = int(row[6])
        pair = tuple(map(float, row[7:]))
        check(index not in grouped[shape], "duplicate iteration")
        check(all(v > 0 and math.isfinite(v) for v in pair), "invalid duration")
        grouped[shape][index] = pair
    check(len(grouped) == 12, "shape count")
    results = {}
    for shape, samples in grouped.items():
        check(set(samples) == set(range(8)), "incomplete sample set")
        a, b = map(median, zip(*samples.values()))
        results[shape] = (round(a, 4), round(b, 4))
        if __name__ == "__main__":
            print(*shape, f"control={a:.3f} compact={b:.3f} us")
    return results


def verify():
    for name, expected in meta["files"].items():
        check(digest(root/name) == expected, f"checksum mismatch in {name}")
    for unit in ("host-syntax", "check", "off", "bench"):
        check(any(e["unit"] == unit and e["phase"] == "finish" and e["status"] == 0
                  for e in meta["execution"]), f"missing successful {unit}")
    with (root/"timings.csv").open(newline="") as f:
        table = csv.reader(f)
        next(table)
        return summarize(table)


def extract(source, candidate):
    text = normalized(source).decode()
    begin = "static bool kpool_compact_enabled()" if candidate else "struct llama_memory_hybrid_idx::kpool_layout {"
    first = text[text.index(begin):text.index("bool llama_memory_hybrid_idx::kpool_shared_update(")]
    return first + text[text.index("void llama_memory_hybrid_idx_context::kpool_build_state("):]


def reproduce(checkout, work, run):
    source = work/meta["source"]
    source.parent.mkdir()
    original = checkout/meta["source"]
    check(digest(original) == meta["control_sha256"], "control source mismatch")
    source.write_bytes(normalized(original))
    patch = work/"compact.patch"
    patch.write_bytes(normalized(root/"compact.patch"))
    subprocess.run(["git", "apply", str(patch)], cwd=work, check=True)
    check(digest(source) == meta["compact_sha256"], "patched source mismatch")
    for name, path in (("base", original), ("candidate", source)):
        (work/(name+".inc")).write_text(extract(path, name == "candidate"), encoding="utf8")
    if not run:
        print("Matched both source digests")
        return
    cmd = ["cl.exe", "/nologo", "/TP", "/DWIN32", "/D_WINDOWS", "/EHsc", "/O2", "/Ob2", "/DNDEBUG",
           "-std:c++17", "-MD", "/utf-8", "/bigobj", "-D_CRT_SECURE_NO_WARNINGS", "-I"+str(work),
           root/"test.cpp", "/Fe:probe.exe"]
    subprocess.run(cmd, cwd=work, check=True)
    for i, mode in enumerate(("check", "off", "bench")):
        env = dict(os.environ, GGML_KPOOL_COMPACT="0" if mode == "off" else "1")
        output = subprocess.check_output([work/"probe.exe", mode], cwd=work, env=env, text=True).strip()
        print(output)
        if mode != "bench":
            check(output == meta["checks"][i], "unexpected differential result")
        else:
            summarize([row[1:] for row in csv.reader(output.splitlines()) if row and row[0] == "B"])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--source", type=Path)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    verify()
    check(not args.run or args.source, "--run requires --source")
    if args.source:
        with tempfile.TemporaryDirectory() as work:
            reproduce(args.source.resolve(), Path(work), args.run)
