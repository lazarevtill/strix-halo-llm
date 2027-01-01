"""Audit the archived rotary error, timestamps and timings. Only precision.py needs NumPy."""
from pathlib import Path
import csv
import hashlib
import json
import math
import runpy

ROOT = Path(__file__).resolve().parent
PROBE = ROOT.parent / "rope-rounding"
REFERENCE = runpy.run_path(str(PROBE / "verify.py"))
check = REFERENCE["check"]
ARMS = ("rounding", "reduction", "remainder", "step")
BASE = (100, 32768, 1048000)
ORDERS = {"angle": (0, 1, 2, 2, 1, 0), "power": (0, 3, 3, 0)}
RUNS = "759aef288c633c9b9d87c107eb67c25b9d52db8c969f24ae043b380e2043ca2d"


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def rows(name):
    with (ROOT / (name + ".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def accuracy(runs, errors):
    shapes = [(m, w, k, n, BASE[i], 8 * n * k)
              for m, w, k, n, i, _ in REFERENCE["shapes"]() if i < 3]
    check(len(errors) == len(ARMS) * len(shapes), "Shape count")
    output = {}
    for tag in ARMS:
        data = [r for r in errors if r["arm"] == tag]
        layout = [tuple(int(r[x]) for x in ("mode", "width", "rotated", "rows", "position", "pairs")) for r in data]
        check(layout == shapes, "Shape order")
        series = runs[tag + "-native"]["metrics"]
        for pos, totals in zip(BASE, series, strict=True):
            sample = [r for r in data if int(r["position"]) == pos]
            check(all(bool(r["adjacent_max"]) == (int(r["rows"]) == 33) for r in sample), "Neighbors")
            sums = [sum(float(r[field]) for r in sample) for field in ("squared_error", "energy")]
            rms = math.sqrt(sums[0] / sums[1])
            check(totals["position"] == pos and math.isclose(rms, totals["relative_rms"], rel_tol=1e-12), tag)
            check(max(float(r["first_max"]) for r in sample) == totals["first_max"], "First pair")
            for field, column, count in [("phase", "all_max", 91200), ("adjacent", "adjacent_max", 76800)]:
                metric = totals[field]
                check(metric["count"] == count and 0 <= metric["median"] <= metric["p95"] <= metric["max"] <= math.pi,
                      "Quantiles")
                check(max(float(r[column]) for r in sample if r[column]) == metric["max"], column)
            output[tag, pos] = rms
    return output


def sensors(label, item, amd, win):
    a, w = ([p for p in table if p["run"] == label] for table in (amd, win))
    ticks = [int(p["adlx_ms"]) for p in a]
    check(all(0 < y - x <= 10000 for x, y in zip(ticks, ticks[1:])), "Stale device clock")
    for p in a:
        check(all(v == "0" if k.endswith("_status") else math.isfinite(float(v))
                  for k, v in p.items() if k != "run"), "ADLX")
        check(0 <= float(p["usage_pct"]) <= 100, "Utilization")
    for p in w:
        check(int(p["host_available"]) > 0 and int(p["working_set"]) >= 0, "Memory")
        check(sum(bool(p[k]) for k in ("gpu_shared", "gpu_dedicated", "gpu_committed")) in (0, 3), "GPU")
        check(all(math.isfinite(float(v)) and float(v) >= 0 for k, v in p.items() if k != "run" and v), "Windows")
    clocks = ([int(p["unix_ms"])/1000 for p in a], [float(p["unix_s"]) for p in w])
    start, end = item["begin"], item["end"]
    for raw, key in zip(clocks, ("amd", "windows")):
        check(len(raw) == item["raw_" + key] and len(raw) >= 2, "Sample count")
        check(all(0 < y - x <= 10 for x, y in zip(raw, raw[1:])), "Clock gap")
        check(raw[0] <= start < end <= raw[-1] + 5, "Coverage")
        inside = sum(start <= x <= end for x in raw)
        check(inside == item[key], key)
        if not inside:
            check(key == "windows" and label in ("rounding-separate", "reduction-separate")
                  and min(abs(t - end) for t in raw) <= 5, "No in-task readings")
        else:
            REFERENCE["coverage"](raw, start, end, 1)
    return clocks


def verify():
    check(digest(ROOT / "runs.json") == RUNS, "Manifest")
    data = json.loads((ROOT / "runs.json").read_text(encoding="utf-8"))
    check(digest(PROBE / "probe.cpp") == data["probe"], "Probe")
    for path, expected in data["sha256"].items():
        check(digest(ROOT / path) == expected, path)
    runs = data["runs"]
    order = {f"{group}-{i}": ARMS[idx] for group, seq in ORDERS.items() for i, idx in enumerate(seq, 1)}
    tests = {tag + "-" + mode for tag in ARMS for mode in ("native", "manual", "separate", "exact", "wider")}
    tests.remove("rounding-manual")
    check(set(runs) == tests | set(order), "Run matrix")
    for tag in ARMS:
        native = runs[tag + "-native"]
        for name in (s for s in tests if s.startswith(tag + "-")):
            sample = runs[name]
            check(sample["vulkan_sha256"] == native["vulkan_sha256"], "Library")
            if name.endswith(("exact", "wider")):
                expected = (174, 0) if name.endswith("exact") else (511, 1)
                check((sample["passed"], sample["unsupported"]) == expected, "Upstream counts")
            else:
                check(sample["array"] == native["array"] and sample["changed"] == 0, "Bitwise match")
    amd, win, times = rows("adlx"), rows("memory"), rows("timings")
    check(all({r["run"] for r in t} == runs.keys() for t in (amd, win)), "Unknown run")
    check([(r["run"], int(r["tokens"])) for r in times] == [(k, n) for k in order for n in (1, 4, 33)], "Timings")
    costs = {}
    for label, sample in runs.items():
        clocks = sensors(label, sample, amd, win)
        if label not in order:
            continue
        tag = order[label]
        check(sample["route"] == tag and sample["env"] == {"GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM": "1"}, "Route")
        check(all(sample[k] == runs[tag + "-native"][k] for k in ("test_sha256", "vulkan_sha256")), "Binary")
        prev = sample["begin"]
        for r in (p for p in times if p["run"] == label):
            start, end = float(r["begin"]), float(r["end"])
            ns, count = int(r["elapsed_ns"]), int(r["iterations"])
            check(prev <= start < end <= sample["end"] and count > 0, label)
            check(ns >= 7_400_000_000 and abs((end - start) * 1e9 - ns) < 20_000_000, "Elapsed time")
            for clock in clocks:
                REFERENCE["coverage"](clock, start, end, 2)
            costs[label, int(r["tokens"])] = ns / count / 1000
            prev = end
    return accuracy(runs, rows("errors")), costs


if __name__ == "__main__":
    rms, costs = verify()
    for arm in ARMS:
        print(arm, "relative RMS for bases", BASE, *(f"{rms[arm, b]:.7%}" for b in BASE))
    for group, order in ORDERS.items():
        for n in (1, 4, 33):
            us = [costs[f"{group}-{i}", n] for i in range(1, len(order) + 1)]
            for j in range(1, len(order)//2):
                print(f"{ARMS[order[j]]} {n:2} rows, cost vs rounding {us[j]/us[0]-1:+.2%} and {us[-j-1]/us[-1]-1:+.2%}")
