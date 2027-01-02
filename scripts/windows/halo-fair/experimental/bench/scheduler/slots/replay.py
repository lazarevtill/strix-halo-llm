"""Build the exact slot-policy replay from the pinned upstream source."""
from pathlib import Path
import csv
import hashlib
import sys

HERE = Path(__file__).resolve().parent
PIN = "4c5b980d899a26d7714b8e18e4ab2fe43750f5c8"
RESULTS = [(2, 100, 14, 2, 48896, 318196, 3843432, 536552),
           (3, 1000, 194, 17, 48896, 5203548, 34307544, 8794784),
           (4, 10000, 2154, 108, 48896, 65427196, 311881192, 107690472)]


def policy(source):
    code = source.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha1(b"blob %d\0" % len(code) + code).hexdigest() != PIN:
        raise ValueError("Wrong server-slot-sched.cpp revision")
    return code.decode("utf8")


def generate(code):
    lines = code.splitlines()
    def section(start, end):
        return "\n".join(lines[start - 1:end])

    stock = section(951, 1072)
    trial = stock.replace("        float f_sim_best = 0;\n",
                          "        float f_sim_best = 0;\n" + (HERE / "guard.cpp.in").read_text(encoding="utf8"))
    trial = trial.replace(section(1020, 1025), (HERE / "rank.cpp.in").read_text(encoding="utf8").rstrip())
    marker = "        if (ret != nullptr) {"
    assert trial.count(marker) == 1
    trial = trial.replace(marker, """        // Avoid displacing a useful branch for a small immediate improvement.
        if (better && best_reuse > raw_reuse &&
                (raw_reuse == 0 || best_reuse - raw_reuse > better->prompt->n_tokens() - best_reuse)) {
            ret = better;
            f_sim_best = better_sim;
        }

""" + marker)
    if "int32_t best_reuse = 0;" not in trial or "reuse > best_reuse" not in trial:
        raise ValueError("Missing scheduler edit")
    patched = code.replace(stock, trial).replace("#include <cstring>", "#include <cstdlib>\n#include <cstring>")
    harness = (HERE / "probe.cpp.in").read_text(encoding="utf8")
    for key, block in {"REUSE": section(20, 65), "FREE": section(922, 940),
                       "STOCK": stock.replace("::select(", "::stock("), "TRIAL": trial,
                       "SHARE": section(1074, 1083)}.items():
        marker = "@" + key + "@"
        if harness.count(marker) != 1:
            raise ValueError(marker)
        harness = harness.replace(marker, block)
    return harness, patched


def verify(path, enabled):
    with path.open(encoding="ascii", newline="") as f:
        rows = csv.reader(f)
        if next(rows) != ["slots", "cases", "improved", "tied", "largest", "total", "initial", "maximum"]:
            raise ValueError("Unexpected CSV fields")
        expected = RESULTS if enabled else [(r[0], r[1], 0, 0, 0, 0, r[-2], r[-1]) for r in RESULTS]
        if [tuple(map(int, r)) for r in rows] != expected:
            raise ValueError("Selection mismatch")
        return expected


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "generate":
        root, out = map(Path, sys.argv[2:])
        harness, patched = generate(policy(root / "tools/server/server-slot-sched.cpp"))
        for name, content in (("probe.cpp", harness), ("server-slot-sched.cpp", patched)):
            with (out / name).open("xb") as f:
                f.write(content.encode())
    elif len(sys.argv) == 4 and sys.argv[1] == "check" and sys.argv[3] in ("0", "1"):
        print(verify(Path(sys.argv[2]), sys.argv[3] == "1"))
    else:
        raise SystemExit("Use replay.py generate SRC OUT or replay.py check CSV 0|1")
