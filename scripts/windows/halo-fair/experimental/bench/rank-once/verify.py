"""Verify synthetic row expansion records without a GPU. Files are relative to this script."""
from pathlib import Path
import csv
import hashlib
import json
import re
import runpy
import sys

ROOT = Path(__file__).resolve().parent
RUNS = "aa42bef98df260366855681a4fb76e8c8cfad94a6d677c8f979b0ed804c1b15c"
MONITOR = runpy.run_path(str(ROOT.parent / "rope-phase/verify.py"))
check = MONITOR["check"]
digest = MONITOR["digest"]


def rows(name):
    with (ROOT / (name + ".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def verify_sources(sources, before):
    overlay = runpy.run_path(str(ROOT.parent / "spans/source.py"))["overlay"]
    parts = re.split(r"(?m)^--- a/", (ROOT / "rank-once.patch").read_text(encoding="utf-8"))
    check(len(parts) == 5 and parts.pop(0) == "", "Patch sections")
    for section in parts:
        name, target, _ = section.split("\n", 2)
        check(target == "+++ b/" + name and name in sources, "Source target")
        if before:
            src = (before / name).read_text(encoding="utf-8")
            hashes = [hashlib.sha256(x.encode()).hexdigest() for x in (src, overlay(src, section))]
            check(hashes == sources[name], "Wrong input or result for " + name)


def verify(before=None):
    check(__debug__ and digest(ROOT / "runs.json") == RUNS, "Manifest or disabled assertions")
    data = json.loads((ROOT / "runs.json").read_text(encoding="utf-8"))
    for name, pin in data["sha256"].items():
        check(digest(ROOT / name) == pin, name)
    verify_sources(data["sources"], before)
    q = runpy.run_path(str(ROOT / "qualify.py"))
    runs = data["runs"]
    order = {f"{group}-{i}": (group, arm) for group in q["groups"]
             for i, arm in enumerate(("stock", "once", "once", "stock"), 1)}
    check(set(runs) == {"stock", "once", *order}, "Run set")
    amd, win, times = rows("adlx"), rows("memory"), rows("timings")
    check(all({p["run"] for p in t} == runs.keys() for t in (amd, win)), "Sample sets")
    expected = [[arm, *k, q["size"](k), "|".join(q["route"](k, arm))]
                for arm in ("stock", "once") for k in q["test"]]
    check([list(r.values()) for r in rows("checks")] == [list(map(str, x)) for x in expected], "Dispatch")
    check(runs["stock"]["score"] == runs["once"]["score"] and runs["stock"]["end"] < runs["once"]["begin"],
          "Archive fingerprints or order")
    check([tuple(r.values())[:4] for r in times] == [(key, *map(str, k[:3])) for key, (g, _) in order.items()
                                                    for k in q["labels"](g)], "Timing set")
    costs = {}
    for label, sample in runs.items():
        clocks = MONITOR["sensors"](label, sample, amd, win)
        group, arm = order.get(label, ("all", label))
        check((sample["group"], sample["arm"]) == (group, arm), "Order")
        check(all(sample[k] == runs["stock"][k] for k in ("test_sha256", "vulkan_sha256")), "Binaries")
        check(sample["env"] == q["flags"](arm, "test" if group == "all" else "perf"), "Flags")
        if group == "all":
            check(sum(map(q["size"], q["test"])) == sample["size"], "Dump length")
            continue
        i = int(label[-1])
        prev = sample["begin"]
        check(runs["once" if i == 1 else f"{group}-{i-1}"]["end"] < prev, "Run order")
        for r in (p for p in times if p["run"] == label):
            start, end = float(r["begin"]), float(r["end"])
            ns, count = int(r["elapsed_ns"]), int(r["iterations"])
            check(prev <= start < end <= sample["end"] and 10 <= count < 1_000_000, label)
            check(7.49 <= end - start <= 60 and .995 <= ns / ((end - start) * 1e9) <= 1.001, "Elapsed")
            for clock in clocks:
                MONITOR["REFERENCE"]["coverage"](clock, start, end, 2)
            shape = tuple(int(r[k]) for k in ("keys", "rows", "layout"))
            costs.setdefault(shape, []).append(ns / count / 1000)
            prev = end
    check(len(costs) == 17 and all(len(t) == 4 for t in costs.values()), "Complete comparison")
    return costs


def compare(stock, once):
    check(stock.is_file() and once.is_file() and not stock.samefile(once), "Need two separate files")
    q = runpy.run_path(str(ROOT / "qualify.py"))
    q["equal_controls"](stock, once)
    proof = json.loads((ROOT / "runs.json").read_text(encoding="utf-8"))["runs"]["stock"]
    with stock.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    check(h.hexdigest() == proof["score"], "Both outputs must also match the archived CPU check")
    print("Both dumps match all", proof["size"], "bytes")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--compare"]:
        check(len(args) == 3, "Usage: verify.py --compare stock.bin once.bin")
        verify()
        compare(Path(args[1]), Path(args[2]))
    else:
        check(len(args) <= 1, "Usage: verify.py [path-to-unpatched-gather-tree]")
        times = verify(Path(args[0]) if args else None)
        runpy.run_path(str(ROOT / "qualify.py"))["check"]()
        for shape, (a, b, c, d) in times.items():
            print(*shape, f"{100*(b/a-1):+.2f}%", f"{100*(c/d-1):+.2f}%")
