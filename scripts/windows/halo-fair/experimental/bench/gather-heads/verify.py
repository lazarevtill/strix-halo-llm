"""Offline checks for the synthetic gather experiment. Python 3.10+."""
import argparse
import csv
import io
import json
import re
from pathlib import Path
import runpy
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
# Other benchmarks have an unrelated sensors.py in the chart process.
rounding = SimpleNamespace(**runpy.run_path(str(ROOT / "rounding.py")))
s = SimpleNamespace(**runpy.run_path(str(ROOT / "sensors.py")))
require, sha = s.require, s.sha

PIN = "6093a1ea4f366e8821dcd1b87ae4592c2083089203cc8361df15d9268561e248"
CHECKS = "run keys width mode_or_skew route passed compared_f32 differences max_abs".split()
TIMING = "run keys width skew start_us end_us runs graph_us adlx windows".split()
TEST = ["scores-off", "scores-on", "graph-off", "graph-on"]
ARMS = ["off", "on", "on", "off"]
SHAPES = {'bounded': {'scores': [(8192, 2, 0), (32767, 3, 1), (32768, 2, 1), (32769, 3, 1), (32770, 4, 1),
                        (32831, 2, 6), (32833, 4, 7), (65535, 3, 0), (131071, 4, 0), (250112, 1, 0),
                        (250112, 2, 0), (250112, 3, 0), (250112, 4, 0), (262144, 2, 1), (262208, 4, 0),
                        (262209, 4, 0), (32768, 5, 1), (32771, 2, 5), (32772, 2, 2), (32773, 2, 3),
                        (32774, 2, 4), (32775, 2, 8), (32776, 2, 9), (32777, 2, 10)],
             'graph': [(8192, 1, 0), (250112, 1, 0), (8192, 2, 0), (250112, 2, 0), (250432, 2, 1),
                       (8192, 3, 0), (250112, 3, 0), (250752, 3, 1), (8192, 4, 0), (250112, 4, 0),
                       (251072, 4, 1)],
             'focus': [(250112, 1, 0), (8192, 2, 0), (250112, 2, 0), (250432, 2, 1), (250112, 3, 0),
                       (250112, 4, 0), (251072, 4, 1)]},
 'wide': {'scores': [(8192, 2, 0), (250112, 1, 0), (262209, 4, 1), (312512, 2, 7), (500031, 2, 1),
                     (500032, 2, 0), (500033, 2, 6), (500864, 4, 0), (750016, 3, 0), (1000064, 4, 0),
                     (1048640, 4, 1), (1048641, 4, 0), (32768, 5, 1), (32771, 2, 5)],
          'graph': [(8192, 2, 0), (250112, 1, 0), (250432, 2, 1), (312512, 2, 1), (500032, 2, 0),
                    (500864, 4, 1), (750016, 3, 0), (1000064, 4, 0)],
          'focus': [(8192, 2, 0), (312512, 2, 1), (500032, 2, 0), (500864, 4, 1), (750016, 3, 0),
                    (1000064, 4, 0)]}}


def jobs(series):
    for name in series:
        if name == "rejected":
            yield from (name + "-" + x for x in TEST[:2])
        else:
            yield from (name + "-" + x for x in TEST)
            yield from (f"{name}-timing{i}-{arm}" for i, arm in enumerate(ARMS, 1))


def route(name, group, arm, shape):
    keys, width, mode = shape
    if group == "scores" and (width > 4 or mode not in (0, 1, 6)):
        return "unfused"
    limit = 1048640 if name == "wide" else 262208
    if arm == "on" and 2 <= width <= 4 and 32768 <= keys <= limit:
        return "heads"
    return "stock"


def rows(blob, columns):
    reader = csv.reader(io.StringIO(blob.decode("ascii")))
    require(next(reader) == columns, "wrong columns")
    return iter(reader)


def check(files, meta):
    require(meta["sensors"] == s.META, "monitor settings")
    series = list(meta["source"])
    require(series in (["bounded"], ["bounded", "wide"]), "missing series")
    ids = list(jobs(["rejected", *series]))
    require([r["run"] for r in meta["runs"]] == ids, "missing or reordered runs")
    data = s.load(files, ids)
    checks = rows(files["checks.csv"], CHECKS)
    timings = rows(files["timings.csv"], TIMING)
    paired = {}
    previous = 0
    for item in meta["runs"]:
        tag = item["run"]
        trial, group, arm = tag.split("-")
        name = "bounded" if trial == "rejected" else trial
        perf = group.startswith("timing")
        require(set(item) == set("run start end adlx windows snapshot_adlx total_adlx total_windows".split())
                and item["start"] > previous, "unexpected or overlapping run")
        previous = item["end"]
        active = s.samples(data, item, perf)
        count = item["snapshot_adlx"]
        if tag == "rejected-scores-on":
            require(count is None, "rejected trial has no final monitor summary")
        elif tag == "wide-scores-off":
            require(count == len(active[0])-1 and active[0][-1] > item["end"], "late ADLX sample")
        else:
            require(count == len(active[0]), "ADLX snapshot count")
        last = item["start"]
        for shape in SHAPES[name]["focus" if perf else group]:
            if not perf:
                bad = trial == "rejected" and arm == "on" and shape in rounding.CASES
                n = shape[0]*shape[1] if group == "scores" and arm == "on" else ""
                mismatch = rounding.compare(*shape) if bad else ((0, 0) if n else ("", ""))
                expected = [tag, *shape, route(name, group, arm, shape), int(not bad), n, *mismatch]
                require(next(checks) == list(map(str, expected)), "control or dispatch differs")
                continue
            row = next(timings)
            require(row[:4] == [tag, *map(str, shape)], "wrong timing shape")
            a, b, count, us, na, nw = row[4:]
            start, end = int(a)/1e6, int(b)/1e6
            count, us = int(count), s.numeric(us)
            require(last <= start < end <= item["end"] and 6.49 <= end - start
                    and count > 0 and us > 0 and count*(us+.006) >= 6500000
                    and count*(us-.006)/1e6 <= end-start+.02, "invalid timing")
            s.coverage(dict(start=start, end=end, adlx=int(na), windows=int(nw)), *active, True)
            paired.setdefault((name, *shape), []).append(us)
            last = end
    require(next(checks, None) is None and next(timings, None) is None, "extra records")
    return paired


def describe(paired):
    for shape, (a, b, c, d) in paired.items():
        yield (*shape, a, b, c, d, round(100*(b/a-1), 2), round(100*(c/d-1), 2))


def verify(root):
    raw = (root/"manifest.json").read_bytes()
    require(sha(raw) == PIN, "manifest digest mismatch")
    meta = json.loads(raw)
    files = {}
    for name, digest in meta["sha256"].items():
        require(Path(name).name == name, "invalid filename")
        files[name] = (root/name).read_bytes()
        require(sha(files[name]) == digest, f"modified {name}")
    return meta, check(files, meta)


def traces(name, paths):
    for trial, path in zip(TEST, paths, strict=True):
        group, arm = trial.split("-")
        raw = path.read_bytes()
        text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
        expected = set()
        for shape in SHAPES[name][group]:
            needed = route(name, group, arm, shape)
            if needed != "unfused":
                expected.add((shape[0], shape[1], int(needed == "heads")))
        hits = re.findall(r"ggml_vulkan: gather_route keys=(\d+) tokens=(\d+) heads=([01])\b", text)
        require(len(hits) == text.count("gather_route")
                and {tuple(map(int,r)) for r in hits} == expected, "dispatch mismatch")


def compare(name, paths):
    require(paths[0].resolve() != paths[1].resolve(), "supply different output directories")
    for k, w, m in SHAPES[name]["scores"]:
        a, b = [(p/f"{k}_{w}_{m}"/"scores.f32").read_bytes() for p in paths]
        require(len(a) == k*w*4 and a == b, f"score mismatch {k} {w} {m}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=SHAPES, default="bounded")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("OFF", "ON"))
    parser.add_argument("--traces", nargs=4, type=Path)
    parser.add_argument("--filter", action="store_true")
    args = parser.parse_args()
    meta, paired = verify(ROOT)
    require(args.variant in meta["source"], "variant absent from this packet")
    if args.source:
        for file, value in meta["source"][args.variant].items():
            raw = (args.source/file).read_bytes().replace(b"\r\n", b"\n")
            require(sha(raw) == value, f"unexpected source {file}")
    if args.compare:
        compare(args.variant, args.compare)
    if args.traces:
        traces(args.variant, args.traces)
    if args.filter:
        print("^("+"|".join("keys=%d,width=%d,skew=%d" % x for x in SHAPES[args.variant]["focus"])+")$")
    else:
        print("Verified", len(meta["runs"]), "runs including rejected control")
        print("variant keys width skew off1 on1 on2 off2 delta1_pct delta2_pct")
        for row in describe(paired):
            print(*row)
