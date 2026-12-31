"""Verify the guarded synthetic gather packet offline, or check a fresh reproduction. Python 3.10+."""
import argparse
import hashlib
import json
import re
import runpy
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent / "gather-heads"
PIN = "0b87aaacb693aabf60756fc1c7c7b2d2643d0933970a00853790a6bd812b62db"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


# Reuse the earlier packet's shapes, tabular format and numeric sensor checks.
for file, digest in {
    "verify.py": "605761addb79248e4a486b2817811e91ccb50b4a25fd299b0691140e7eaa22aa",
    "sensors.py": "6c4827e175334097f6593df71f0d500de0434f0e8c99fa758bc8dad3da78873a",
    "rounding.py": "96cdfaf0c9d1543df627d89ddcea0192269b660f91f17b761fc9c68a242da1e0",
}.items():
    require(sha((PREVIOUS / file).read_bytes()) == digest, f"expected sibling gather-heads/{file}")
v = SimpleNamespace(**runpy.run_path(str(PREVIOUS / "verify.py")))
s = v.s
TEST = [*v.TEST, "bounded-off", "bounded-on"]
RUNS = TEST + [f"timing{i}-{arm}" for i, arm in enumerate(v.ARMS, 1)]
SCORES = [(8192, 2, 0), (32767, 2, 1), (32767, 3, 1), (32767, 4, 1), (32768, 2, 1), (32768, 3, 1),
 (32768, 4, 1), (32769, 2, 1), (32769, 3, 1), (32769, 4, 1), (32831, 4, 6), (32833, 4, 7),
 (65535, 3, 0), (131071, 4, 0), (250048, 2, 11), (250048, 3, 11), (250048, 4, 11), (250112, 1, 0),
 (250112, 2, 0), (250112, 3, 0), (250112, 4, 0), (262208, 4, 0), (262209, 4, 1), (312512, 2, 7),
 (500031, 2, 1), (500032, 2, 0), (500033, 2, 6), (500033, 4, 6), (500864, 4, 0), (750016, 3, 0),
 (1000064, 4, 0), (1048640, 4, 1), (1048641, 4, 0), (32768, 5, 1), (32771, 2, 5), (32771, 4, 5),
 (32772, 4, 2), (32773, 4, 3), (32774, 4, 4), (32775, 4, 8), (32776, 4, 9), (32777, 4, 10)]
SHAPES = {
    "scores": SCORES,
    "graph": v.SHAPES["wide"]["graph"],
    "bounded": v.SHAPES["bounded"]["graph"] + [
        (k, w, 0) for k in (32704, 32768, 32832, 65536, 131072) for w in (3, 4)],
    "cross": v.SHAPES["bounded"]["focus"] + [(32768, 3, 0), (32768, 4, 0)]
             + [shape for shape in v.SHAPES["wide"]["focus"] if shape[0] > 262208],
}
GUARD = "pc.n_tokens >= 3 && pc.n_tokens <= 4 && pc.n_keys >= 32768 && pc.n_keys <= 1048640"


def route(group, arm, shape):
    k, w, mode = shape
    if group == "scores" and (w > 4 or mode not in (0, 1, 6, 11)):
        return "unfused"
    return "heads" if arm == "on" and 3 <= w <= 4 and 32768 <= k <= 1048640 else "stock"


def samples(data, item, perf):
    if item["run"] != "timing3-on":
        return s.samples(data, item, perf)
    # One final Windows row after exit has host counters only. Preserve the row
    # in the CSV. Validate it separately and leave it outside every timed span.
    records = data["memory.csv"][item["run"]]
    times = s.stamps(records, "time")
    tail = records[-1]
    require(times[-1] > item["end"] and all(tail[k] == "" for k in s.HOST[3:] + s.GPU)
            and 0 < int(tail["host_available"]) <= int(tail["host_visible"])
            and all(s.numeric(tail[k]) >= 0 for k in s.PAGE)
            and all(tail[k].isdigit() for k in s.OTHERS), "invalid final host sample")
    view = dict(data)
    view["memory.csv"] = {item["run"]: records[:-1]}
    return s.samples(view, dict(item, total_windows=item["total_windows"] - 1), perf)


def check(files, meta):
    require(meta["sensors"] == s.META and [r["run"] for r in meta["runs"]] == RUNS, "setup or order")
    body = files["width34.patch"].decode("ascii")
    require(body.count("+                       " + GUARD + ";") == 1
            and body.count("-                       " + GUARD.replace(">= 3", ">= 2", 1) + ";") == 1, "guard")
    require([len(x) for x in SHAPES.values()] == [42, 8, 21, 14], "missing controls")
    require(sum(4 * k * w for k, w, _ in SCORES) == 128596684, "score size")
    data = s.load(files, RUNS)
    checks = v.rows(files["checks.csv"], v.CHECKS)
    timings = v.rows(files["timings.csv"], v.TIMING)
    paired = {}
    previous = 0
    for item in meta["runs"]:
        label = item["run"]
        group, arm = label.split("-")
        perf = group.startswith("timing")
        require(set(item) == set("run start end adlx windows snapshot_adlx total_adlx total_windows".split())
                and previous < item["start"] and item["snapshot_adlx"] == item["total_adlx"], "run coverage")
        active = samples(data, item, perf)
        previous = item["end"]
        last = item["start"]
        for shape in SHAPES["cross" if perf else group]:
            if not perf:
                n = shape[0]*shape[1] if group == "scores" and arm == "on" else None
                expected = [label, *shape, route(group, arm, shape), 1, *([n, 0, 0] if n else ["", "", ""])]
                require(next(checks, None) == list(map(str, expected)), "missing or incorrect control")
                continue
            require(shape in SHAPES["bounded" if shape[0] <= 262208 else "graph"], "untested layout")
            row = next(timings, [])
            require(len(row) == len(v.TIMING) and row[:4] == [label, *map(str, shape)], "timing layout")
            start, end, count, cost, na, nw = row[4:]
            start, end = int(start) / 1e6, int(end) / 1e6
            count, cost = int(count), s.numeric(cost)
            require(last <= start < end <= item["end"] and end-start >= 6.49
                    and count > 0 and cost > 0 and count*(cost+.006) >= 6500000
                    and count*(cost-.006)/1e6 <= end-start+.02, "invalid timing")
            s.coverage(dict(start=start, end=end, adlx=int(na), windows=int(nw)), *active, True)
            paired.setdefault(shape, []).append(cost)
            last = end
    require(next(checks, None) is None and next(timings, None) is None, "extra rows")
    return paired


def verify(root=ROOT):
    raw = (root/"manifest.json").read_bytes()
    require(sha(raw) == PIN, "manifest digest")
    meta = json.loads(raw)
    files = {}
    for name, stamp in meta["sha256"].items():
        require(Path(name).name == name, "filename")
        files[name] = (root/name).read_bytes()
        require(sha(files[name]) == stamp, f"modified {name}")
    old = (PREVIOUS/"manifest.json").read_bytes()
    require(sha(old) == v.PIN and meta["before"] == json.loads(old)["source"]["wide"], "wrong wide base")
    for patch in ("heads.patch", "fixture.patch", "wide.patch"):
        require(sha((PREVIOUS/patch).read_bytes()) == json.loads(old)["sha256"][patch], "base patch")
    return meta, check(files, meta)


def source(root, stamps, guard):
    for file, expected in stamps.items():
        raw = (root/file).read_bytes().replace(b"\r\n", b"\n")
        require(sha(raw) == expected, f"source mismatch in {file}")
        if file.endswith("ggml-vulkan.cpp"):
            require(raw.count(guard.encode()) == 1, "unexpected dispatch guard")


def text(path):
    raw = path.read_bytes()
    return raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")


def controls(paths):
    require(len({p.resolve() for p in paths}) == 6, "use six distinct control directories")
    for trial, p in zip(TEST, paths, strict=True):
        group, arm = trial.split("-")
        trace = text(p/"trace")
        out = re.sub(r"\x1b\[[0-9;]*m", "", text(p/"stdout"))
        scores = group == "scores"
        cases = SHAPES[group]
        fmt = "GATHER_HEADS(keys=%d,nb=%d,mode=%d)" if scores else "POOLED_DECODE(keys=%d,width=%d,skew=%d)"
        passed = re.findall(r"(?m)^\s*((?:POOLED_DECODE|GATHER_HEADS)\([^\n]+\)):\s*OK\s*$", out)
        require(passed == [fmt % x for x in cases] and f"{len(cases)}/{len(cases)} tests passed" in out
                and "2/2 backends passed" in out and not re.search(r"\bFAIL\b|not supported|failed to|unsupported intermediate|ERR =", out+trace), "CPU check")
        expected = {(x[0], x[1], int(route(group, arm, x) == "heads")) for x in cases
                    if route(group, arm, x) != "unfused"}
        hits = re.findall(r"(?m)^ggml_vulkan: gather_route keys=(\d+) tokens=(\d+) heads=([01])\r?$", trace)
        require(len(hits) == trace.count("gather_route") and {tuple(map(int, r)) for r in hits} == expected,
                "dispatch mismatch")
        if scores:
            marks = re.findall(r"(?m)^gather_scores keys=(\d+) tokens=(\d+) mode=(\d+) count=(\d+)\r?$", trace)
            require(len(marks) == trace.count("gather_scores")
                    and [tuple(map(int, m)) for m in marks] == [(k, w, f, k*w) for k, w, f in cases],
                    "incomplete score dumps")
    for k, w, mode in SCORES:
        a, b = [(p/f"{k}_{w}_{mode}"/"scores.f32").read_bytes() for p in paths[:2]]
        require(len(a) == 4*k*w and a == b, f"score mismatch {k} {w} {mode}")


def coverage(meta, root):
    """All run and inner shape spans. Empty gap means a single in-window observation."""
    files = {k: (root/k).read_bytes() for k in s.FIELDS}
    data = s.load(files, RUNS)
    times = {name: (s.stamps(data["adlx.csv"][name], "unix_ms", 1000),
                    s.stamps(data["memory.csv"][name], "time")) for name in RUNS}
    intervals = [(x["run"], "all", x["start"], x["end"]) for x in meta["runs"]]
    for label, k, w, skew, a, b, *_ in v.rows((root/"timings.csv").read_bytes(), v.TIMING):
        intervals.append((label, f"{k}/{w}/{skew}", int(a)/1e6, int(b)/1e6))
    print("run layout monitor samples first_offset_s end_margin_s longest_gap_s")
    for label, shape, a, b in intervals:
        for monitor, values in zip(("adlx", "windows"), times[label]):
            t = [x for x in values if a <= x <= b]
            gaps = [y-x for x, y in zip(t, t[1:])]
            print(label, shape, monitor, len(t), round(t[0]-a, 6), round(b-t[-1], 6),
                  round(max(gaps), 6) if gaps else "-")


describe = v.describe
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--controls", type=Path, nargs=6)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--filter", action="store_true")
    output.add_argument("--coverage", action="store_true")
    args = parser.parse_args()
    meta, paired = verify()
    if args.before:
        source(args.before, meta["before"], GUARD.replace(">= 3", ">= 2", 1))
    if args.source:
        source(args.source, meta["source"], GUARD)
    if args.controls:
        controls(args.controls)
    if args.coverage:
        coverage(meta, ROOT)
    elif args.filter:
        print("^(" + "|".join("keys=%d,width=%d,skew=%d" % x for x in SHAPES["cross"]) + ")$")
    else:
        print("keys width skew off1 on1 on2 off2 delta1_pct delta2_pct")
        for row in describe(paired):
            print(*row)
