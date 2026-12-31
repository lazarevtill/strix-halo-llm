"""Offline packet, source and paired trace checks. No subprocesses or GPU calls."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import statistics

ROOT = Path(__file__).resolve().parent
FILES = {
    "CMakeLists.txt": "4966a84266df82df94e55857d2169a5cc7924440d63a503241a19f6321643e58",
    "transition.cpp": "c0e40001197598991701e1b031c3c23dcfb4f5275f25620d4583779244563235",
    "current.patch": "1768bba04389c59a6ba0610bc4447e78bf594aa7edc83a30cd109f28fcc3ef19",
    "growth.patch": "7294012479e77b74dc9ff9508254a47ac68f9bc6fd6041781c6108aec7ede910",
}
SOURCE = {
    None: "d7554d0dcc6f296a6c78a51a066a490855d7cfcdc46fa25d8ff68eed3b497dd2",
    "current": "6e2dd70ec264529a350dfd754e7ecf47dda1ae23fc21265239fba0c98266dfa9",
    "growth": "a1cc8524dbde7ce757e7c281e63047c9d8586325e4567cad82b33bfed6e469f5",
}
WIDTHS = ((1, 256), (2, 256), (4, 256), (1, 64), (1, 1), (256, 256))
INITIAL = 2**64 - 1


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def estimate(policy, previous, width):
    work = 160 * 2048 * 4095 * width
    grow = 10**9 <= previous < INITIAL and width >= 64 and work >= 8 * previous
    return work if policy == "current" or (policy == "growth" and grow) else previous


def numbers(pattern, line):
    m = re.fullmatch(pattern, line)
    check(m, "malformed receipt")
    return tuple(map(int, m.groups()))


def read_pair(paths, a, b):
    out, err = (p.read_text(encoding="utf-8-sig") for p in paths)
    check(not re.search(r"FAIL|ERROR|failed to|not supported|device lost|invalid graph|NaN",
                        out + "\n" + err, re.I), "backend error")
    check("Found 1 Vulkan devices" in err and "uma: 1" in err and "8060S" in err,
          "expected one Vulkan device on the target UMA adapter")
    lines = out.strip().splitlines()
    check(len(lines) >= 2 and lines[0] == f"VERIFIED {a} {b} {4*2048*(a+b)}"
          and lines[-1] == "COMPLETE", "missing exact checks or wrong widths")
    return lines[1:-1], [s for s in err.splitlines() if s.startswith("TRANSITION_")]


def route(lines, traces, a, b, policy, record):
    check(not lines and len(traces) == 8, "expected four traced pairs")
    last = INITIAL
    counts, replay = [], []
    for i, (line, n) in enumerate(zip(traces, (a, b) * 4)):
        if i >= 4 and not record:
            w, buffers = numbers(r"TRANSITION_REPLAY width=(\d+) buffers=(\d+)", line)
            check(w == n and buffers > 0, "unexpected replay")
            replay.append(buffers)
            continue
        active, prev, est, total, count = numbers(
            r"TRANSITION_SUBMIT current=(\d+) previous=(\d+) estimate=(\d+) work=(\d+) submits=(\d+)", line)
        check(active == int(policy is not None) and prev == last and est == estimate(policy, last, n),
              "wrong switch, previous work or estimate")
        check(total == 160 * 2048 * 4095 * n and 0 < count <= 160, "unexpected work or submit count")
        counts.append(count)
        last = total
    check(not record or counts[2:4] * 2 == counts[4:], "unstable recording")
    return {"recorded_submits": counts, "replayed_buffers": replay}


def timing(lines, traces, a, b):
    check(lines and not traces, "need a timing window with tracing absent")
    start, end, count = numbers(fr"WINDOW {a} {b} (\d+) (\d+) (\d+)", lines[0])
    check(start > 0 and 7_450_000 <= end - start <= 60_000_000
          and 5 <= count == len(lines) - 1 < 50_000, "invalid window or pair count")
    pairs = [numbers(r"PAIR (\d+) (\d+)", s) for s in lines[1:]]
    check(all(min(p) > 0 for p in pairs), "invalid durations")
    totals = list(map(sum, pairs))
    check(.95 <= sum(totals) / ((end - start) * 1000) <= 1.01, "timings disagree with window")
    result = {"utc_us": [start, end], "pairs": count}
    for name, ns in zip(("first_ms", "second_ms", "pair_ms"), (*zip(*pairs), totals)):
        result[name] = {"mean": statistics.fmean(ns) / 1e6, "median": statistics.median(ns) / 1e6,
                        "p95": sorted(ns)[(95 * count - 1) // 100] / 1e6}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--variant", choices=["current", "growth"])
    parser.add_argument("--test", type=Path, nargs=2, metavar=("STDOUT", "STDERR"))
    parser.add_argument("--perf", type=Path, nargs=2, metavar=("STDOUT", "STDERR"))
    parser.add_argument("--widths", type=int, nargs=2, metavar=("FIRST", "SECOND"))
    parser.add_argument("--enabled", action="store_true")
    parser.add_argument("--record", action="store_true", help="expect replay disabled")
    args = parser.parse_args()
    for name, expected in FILES.items():
        check(digest(ROOT / name) == expected, f"changed input {name}")
    if args.source:
        path = args.source / "ggml/src/ggml-vulkan/ggml-vulkan.cpp"
        check(digest(path) == SOURCE[args.variant], "wrong Vulkan source or variant")
    if not args.test:
        check(not (args.perf or args.widths or args.enabled or args.record), "need --test")
        check(args.source or not args.variant, "need --source or --test")
        print("Packet inputs OK" + (", source OK" if args.source else ""))
        return
    check(args.variant and tuple(args.widths or ()) in WIDTHS, "need --variant and a supported --widths pair")
    a, b = args.widths
    policy = args.variant if args.enabled else None
    report = route(*read_pair(args.test, a, b), a, b, policy, args.record)
    if args.perf:
        report.update(timing(*read_pair(args.perf, a, b), a, b))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Verification failed: {exc}")
