"""Render the model-free comparisons in docs from the same inputs used by the checks."""
import argparse
import csv
from decimal import Decimal
from html import escape
from io import StringIO
import json
from pathlib import Path
import re
import runpy
from statistics import median

from replay_snapshots import EDITS, FOUR, GUIDE, UPSTREAM
from shared_context import prefix_bytes, split_snapshots

SCRIPTS = Path(__file__).resolve().parent
BENCH = SCRIPTS / "windows/halo-fair/experimental/bench"
OUT = SCRIPTS.parent / "docs/assets/charts"


def slot_rows():
    """Mean positions still needed to finish a synthetic input of length 65,536."""
    folder = BENCH / "scheduler/slots"
    result = runpy.run_path(str(folder / "replay.py"))["verify"](folder / "on.csv", True)
    return [[f"{slots} slots", round(initial / n), round((initial - saved) / n)]
            for slots, n, _, _, _, saved, initial, _ in result]


def checkpoint_rows():
    folder = BENCH / "scheduler/checkpoints"
    summary = runpy.run_path(str(folder / "replay.py"))["summarize"](folder / "branches.csv")
    return [[f"{cap} checkpoints", summary[cap, "stock"][3], summary[cap, "spread"][3]]
            for cap in (4, 8, 32)]


def helper_batches():
    """Read the helper and cumulative backfill counts checked by the CPU fixture."""
    source = (BENCH / "scheduler/policy.cpp.in").read_text(encoding="utf-8")
    def values(name):
        [row] = re.findall(r"int " + name + r"\[\] = \{([\d,]+)\};", source)
        return [int(v) for v in row.split(",")]

    chunks, long = values("chunks"), values("l")
    if len(chunks) != len(long) or sum(chunks) != 1300 or long[-1] != 2796:
        raise ValueError("Unexpected scheduler case")
    for i, count in enumerate(chunks):
        full = count + long[i] - (long[i-1] if i else 0)
        if full != 1024:
            raise ValueError("Expected a full batch with backfill")
        yield [f"Batch {i + 1}", full, count]


def file_cases():
    """Compare file-level prefix trees. A worker always receives its full input."""
    pairs = [{"a.h": str(i), "lib.h": str(i % 2) * 8192} for i in range(4)]
    overlap = [{"api.h": str(i % 2) * 8192, "edit": str(i)} for i in range(4)]
    for worker in overlap[:3]:
        worker["note"] = "x"
    edits = [dict(f) for f in pairs]
    for worker in edits[:3]:
        worker["note"] = "x"
    for label, snapshots in [
        ("Two pairs", pairs),
        ("Three plus one", [{**f, "lib.h": str(int(i == 3)) * 8192}
                            for i, f in enumerate(pairs)]),
        ("Overlapping sets", overlap),
        ("Edits before the library", edits),
        ("All different", [{"a.h": str(i), "lib.h": str(i) * 8192} for i in range(4)]),
    ]:
        costs = []
        for order in (False, True):
            common, tails = split_snapshots(snapshots, group_related=order)
            blocks = [common + tail for tail in tails]
            for source, block in zip(snapshots, blocks, strict=True):
                if dict(map(json.loads, block.split("\n")[:-1])) != source:
                    raise ValueError("Snapshot changed")
            costs.append(prefix_bytes(blocks))
        if costs[1] > costs[0]:
            raise ValueError("File order increased the estimated work")
        yield [label, *costs]


def paired_edits():
    """Count the common leading text while keeping both messages complete."""
    from os.path import commonprefix

    for count in (0, 36, 144):
        index = "#pragma once\n" + "".join(
            f"constexpr int lane_{n:03}_timeout_ms = {20 + n % 17};\n" for n in range(count))
        snapshots = [
            {"project.txt": "A00000000\n",
             "a-policy.h": f"constexpr int RETRY_LIMIT = {limit};\n",
             "z-index.h": index + f"constexpr int BUILD_ID = {build};\n"}
            for limit, build in [(3, 100001), (5, 700002)]
        ]
        matches = []
        for align in (False, True):
            common, tails = split_snapshots(snapshots, align_pair=align)
            for data, tail in zip(snapshots, tails, strict=True):
                files = (common + tail).split("\n")[:-1]
                if len(files) != len(data) or dict(map(json.loads, files)) != data:
                    raise ValueError("Changed a file while aligning the edits")
            matches.append(len((common + commonprefix(tails)).encode("utf-8")))
        yield [f"{count} declarations before edit", *matches]


def submission_pairs():
    """Means weight each timed process equally. packet.py separately replays the receipts."""
    series = json.loads((BENCH / "submit-transitions/summary.json").read_text(encoding="utf-8"))["series"]
    records = {(g["variant"], *g["widths"], g["replay"]): g["comparison"] for g in series}
    cases = [
        ("Current, 1 → 256", "current", 1, 256, True),
        ("Growth, 1 → 256", "growth", 1, 256, True),
        ("Growth, 1 → 256, no replay", "growth", 1, 256, False),
        ("Growth, 2 → 256", "growth", 2, 256, True),
        ("Growth, 4 → 256", "growth", 4, 256, True),
        ("Growth, 1 → 64", "growth", 1, 64, True),
        ("Growth, 1 → 1", "growth", 1, 1, True),
        ("Growth, 256 → 256", "growth", 256, 256, True),
    ]
    if len(series) != len(cases) or set(records) != {tuple(key) for _, *key in cases}:
        raise ValueError("Missing, duplicate or unexpected Vulkan transition series")

    def rows(phase, items):
        result = []
        for name, *key in items:
            x = records[tuple(key)][phase]
            result.append([name, x["off_mean"], x["on_mean"]])
        return result

    return rows("pair_ms", cases), rows("first_ms", cases[:-1])


def gather_heads():
    root = BENCH / "gather-heads"
    _, timings = runpy.run_path(str(root / "verify.py"))["verify"](root)
    dual, wider = [], []
    for (_, keys, width, skew), (off1, on1, on2, off2) in timings.items():
        if width == 1 or keys < 32768:
            continue
        rows = dual if width == 2 else wider
        label = f"{width} {'uneven' if skew else 'equal'} · {keys:,} rows"
        rows.append([label, round((off1 + off2) / 2, 3), round((on1 + on2) / 2, 3)])
    if (len(dual), len(wider)) != (4, 6):
        raise ValueError("Incomplete four-head scoring comparison")
    return dual, wider


def guarded_gather():
    packet = runpy.run_path(str(BENCH / "gather-heads-34/verify.py"))
    _, timings = packet["verify"]()
    rows = []
    for shape, (off1, on1, on2, off2) in sorted(timings.items()):
        if packet["route"]("cross", "on", shape) != "heads":
            continue
        keys, width, skew = shape
        label = f"{width} {'uneven' if skew else 'equal'} · {keys:,} keys"
        # Weight both run orders equally, even when the baselines differ.
        rows.append([label, 100, round(50 * (on1 / off1 + on2 / off2), 2)])
    if len(timings) != 14 or len(rows) != 8:
        raise ValueError("Incomplete guarded gather comparison")
    return rows


def reused_rows():
    probe = runpy.run_path(str(BENCH / "gather-reuse/verify.py"))
    _, pairs = probe["verify"]()
    rows = []
    for variant, group, keys, width, skew, route, *times in pairs:
        if (variant, group) != ("probe", "focus"):
            continue
        layout = "short" if route == "stock" else "uneven" if skew else "equal"
        # Median saving of the two reversed pairs, as a share of baseline time.
        rows.append([f"{width} {layout} · {keys:,} keys", 100, round(100 - float(times[6]), 2)])
    if len(pairs) != 32 or len(rows) != 6:
        raise ValueError("Incomplete repeated-row comparison")
    return rows


def full_table_rows():
    verify = runpy.run_path(str(BENCH / "gather-full-table/verify.py"))["verify"]
    _, pairs = verify()
    rows = []
    for group, baseline, keys, width, mode, layout, before, after, *times in pairs:
        if group == "larger":
            if baseline != before or before != "tiled" or after != "reuse":
                raise ValueError("Mismatched full-table paths")
            label = "shared" if layout == "shared" else "separate"
            rows.append([f"{width} {label} · {keys:,} keys", 100, round(100 - float(times[6]), 2)])
    if len(pairs) != 45 or len(rows) != 6:
        raise ValueError("Incomplete full-table comparison")
    return rows


def pool_end_rows():
    root = BENCH / "pool-end"
    runpy.run_path(str(root / "verify.py"))["verify"](root, BENCH)
    with (root / "timings.csv").open(encoding="utf-8") as src:
        pairs = list(csv.DictReader(src))
    rows = []
    for n in (135094, 1048576):
        for width in (1, 2, 4):
            group = [p for p in pairs if p["limit"] == "80" and p["layout"] == "0"
                     and int(p["n"]) == n and int(p["queries"]) == int(p["sequences"]) == width]
            if len(group) != 8:
                raise ValueError("Incomplete CPU input comparison")
            times = [median(float(p[key]) for p in group) / 1000 for key in ("base_ns", "changed_ns")]
            rows.append([f"{width} × {n:,} positions", *[round(t, 2) for t in times]])
    return rows


def pool_integration_rows():
    root = BENCH / "pool-integration"
    proof = runpy.run_path(str(root / "verify.py"))
    rows = []
    for folder, label in (("", "Relinked"), ("static", "Standalone")):
        proof["verify"](BENCH, folder)
        with (root / folder / "cases.csv").open(encoding="utf-8") as src:
            steps = [r for r in csv.DictReader(src) if r["target"] == "1048576" and r["width"] == "4"]
        for order, keys in (("A then B", ("a1", "b1")), ("B then A", ("a2", "b2"))):
            pair = []
            for key in keys:
                values = [sum(int(r[k]) for k in ("prepare_ns", "fill_ns", "next_ns"))
                          for r in steps if r["run"] == key]
                if len(values) != 8:
                    raise ValueError("Expected eight CPU steps per arm")
                pair.append(round(median(values) / 1000, 2))
            rows.append([f"{label} · {order}", *pair])
    return rows


def span_rows(small=False):
    root = BENCH / "spans"
    if small:
        sweep = runpy.run_path(str(root / "range" / "verify.py"))["verify"]()["small"]
        pairs = [p for p in sweep if p["tokens"] == 256 and p["keys"] <= 4096]
        assert [p["keys"] for p in pairs] == [128, 256, 512, 768, 1024, 2048, 3072, 4096]
    else:
        pairs = runpy.run_path(str(root / "verify.py"))["verify"](root, BENCH)
    rows = []
    for p in pairs:
        a, _, b, c, _, d = p["us"]
        rows.append([f"{p['tokens']} queries · {p['keys']:,} keys", round((a + d) / 2, 2), round((b + c) / 2, 2)])
    return rows


def planning_rows():
    labels = {"module": "One file", "package": "Pi package", "scripts": "116 scripts",
              "every-file-edit": "Every script edited", "two-folders": "Four jobs in two folders"}
    with (SCRIPTS / "pi/planning.csv").open(encoding="utf-8") as f:
        times = list(csv.DictReader(f))
    if len(times) != 240 or {r["run"] for r in times} != {"1", "2"}:
        raise ValueError("Expected two complete planning runs")
    rows = []
    for name, label in labels.items():
        samples = [r for r in times if r["input"] == name]
        for run in ("1", "2"):
            group = [r for r in samples if r["run"] == run]
            if (sorted(int(v["round"]) for v in group) != list(range(24))
                    or sorted(v["first"] for v in group) != ["0"] * 12 + ["1"] * 12):
                raise ValueError(f"Incomplete order reversal for {name}")
        values = [[Decimal(r[k]) for r in samples] for k in ("python_ms", "node_ms")]
        if not all(t.is_finite() and t > 0 for series in values for t in series):
            raise ValueError(f"Invalid planner duration for {name}")
        rows.append([label, *(float(round(median(v), 2)) for v in values)])
    return rows


def rank_rows():
    times = runpy.run_path(str(BENCH / "rank-once" / "verify.py"))["verify"]()
    cases = [(8192, 8, 0), (33856, 8, 0), (33856, 24, 0), (1048640, 16, 0), (33856, 256, 4)]
    rows = []
    for shape in cases:
        columns, width, layout = shape
        a, b, c, d = times[shape]
        label = f"{columns:,} × {width}" + (" grouped" if layout == 4 else "")
        rows.append([label, round((a + d) / 2, 2), round((b + c) / 2, 2)])
    return rows


def phase_rows():
    rms, _ = runpy.run_path(str(BENCH / "rope-phase" / "verify.py"))["verify"]()
    labels = [("reduction", "Reduce the angle"), ("remainder", "Keep the remainder"),
              ("step", "Use a logarithmic step")]
    return [[label, round(100 * rms["rounding", 1048000], 4), round(100 * rms[tag, 1048000], 4)]
            for tag, label in labels]


def rotation_rows():
    with (BENCH / "rope-rounding/timings.csv").open(encoding="utf-8") as f:
        timings = list(csv.DictReader(f))
    cases = [(f"{kind}-{i}", n) for kind in ("partial", "full") for i in range(1, 5) for n in (1, 4, 33)]
    if [(r["run"], int(r["tokens"])) for r in timings] != cases:
        raise ValueError("Expected two complete rotation comparisons in both orders")
    rows = []
    for kind, width in (("partial", 64), ("full", 256)):
        for n in (1, 4, 33):
            times = [int(t["elapsed_ns"]) / int(t["iterations"]) / 1000 for t in timings
                     if t["run"].startswith(kind) and int(t["tokens"]) == n]
            if min(times) <= 0:
                raise ValueError("Nonpositive graph duration")
            # Handwritten, generated, generated, handwritten. Average each pair of runs equally.
            a, b, c, d = times
            rows.append([f"{width} dims · {n} token" + ("s" if n != 1 else ""),
                         round((a + d) / 2, 2), round((b + c) / 2, 2)])
    return rows


def charts():
    dual, wider = gather_heads()
    transitions, narrow = submission_pairs()
    with (BENCH / "timings.csv").open(encoding="utf-8") as src:
        times = list(csv.DictReader(src))

    def total(run, cells, queries, group="", slices=""):
        matches = [r for r in times if r["run"] == run and int(r["cells"]) == cells
                   and int(r["nb"]) == queries and r["group"] == group and r["slices"] == slices]
        if sorted(r["type"] for r in matches) != (["f16", "i32"] if group else ["q5_1"]):
            raise ValueError(f"Missing or duplicate shape for {run} at {cells}")
        return float(sum(Decimal(r["us"]) for r in matches))

    pairs = [[f"{n:,} cells", total("pair-control", n, 16, "2"), total("pair-staged", n, 16, "2")]
             for n in (32768, 131072, 1048576)]
    reads = [[f"{s} slices", total("fa-control", 32768, 2, slices=s), total("fa-staged", 32768, 2, slices=s)]
             for s in ("32", "64", "128")]
    runs = json.loads((BENCH / "codegen/runs.json").read_text(encoding="utf-8"))["runs"]
    compile_ms = [["Shader compiler", runs["control-perf"]["shader_ms"], runs["reuse-perf"]["shader_ms"]],
                  ["Pipeline creation", runs["control-perf"]["pipeline_ms"], runs["reuse-perf"]["pipeline_ms"]]]
    scores = runpy.run_path(str(BENCH / "indexer/verify.py"))["results"]()
    indexer = [[f"{n:,} pooled keys", float(a), float(b)] for (n, q), (a, b) in scores.items() if q == 2]
    graphs = runpy.run_path(str(BENCH / "gather/verify.py"))["results"](base=BENCH.parent.parent)
    gather = [[f"{n:,} pooled keys", float(a), float(b)] for (op, n, q), (a, b) in graphs.items()
              if op == "gather" and q == 2]
    crossover = [[f"{n:,} pooled keys", float(a), float(b)] for (op, n, q), (a, b) in graphs.items()
                 if op == "cross" and q == 2]
    host = runpy.run_path(str(BENCH / "compact/verify.py"))["verify"]()
    offsets = runpy.run_path(str(BENCH / "compact-offsets/verify.py"))["verify"](BENCH)
    marks = []
    for workload in ("prefill", "mixed", "decode"):
        for phase in ("step", "reuse"):
            saving = median(v for r in range(4) for v in offsets[workload, phase, r])
            state = "fresh" if phase == "step" else "retained"
            marks.append([f"{workload.title()}, {state}", 100, round(100 - saving, 2)])
    prefill = runpy.run_path(str(BENCH / "prefill/verify.py"))["results"]()
    selection = runpy.run_path(str(BENCH / "topk-masked/verify.py"))["results"]()
    pooled = runpy.run_path(str(BENCH / "pooled-decode/verify.py"))["results"]()
    register = runpy.run_path(str(BENCH / "topk-register/verify.py"))["results"](BENCH)
    packing = []
    for name, shape in (("Selector", ("picks", 262144, 1, 0)), ("Long graph", ("focus", 250112, 1, 0)),
                        ("Short control", ("focus", 8192, 1, 0)), ("Two queries", ("focus", 250432, 2, 1))):
        off1, on1, on2, off2 = register[shape]
        packing.extend([[f"{name}, first", off1, on1], [f"{name}, reverse", off2, on2]])
    long_graph, short_graph = [], []
    for (keys, n, skew), values in sorted(pooled.items()):
        label = "One query" if n == 1 else f"{n} equal shares"
        if skew:
            label = f"One long + {n - 1} short"
        rows = short_graph if keys == 8192 else long_graph
        rows.append([label, *(float(round(t, 2)) for t in values)])
    masked = [[f"{n} rows, {label}", *(float(round(t, 2)) for t in selection[262144, n, pattern])]
              for n in (2, 4) for pattern, label in ((0, "dense"), (1, "separate"), (5, "interleaved"))]
    compact = [[f"{n} active slot" + ("s" if n > 1 else ""), *host[4194304, 1, n, 131073, 131073, 4]]
               for n in (1, 2, 4)]
    return {
        **runpy.run_path(str(BENCH / "controls/verify.py"))["comparisons"](),
        "pi-planning": dict(title="Pi snapshot planning", unit="ms",
                            labels=["Python helper", "Node.js"], rows=planning_rows()),
        "pooled-long": dict(title="One million cache cells", unit="µs",
                            labels=["Control", "Gather build"], rows=long_graph),
        "pooled-short": dict(title="About 33K cache cells", unit="µs",
                             labels=["Control", "Gather build"], rows=short_graph),
        "register-pack": dict(title="Per-lane top-512 selection", unit="µs",
                              labels=["Control", "Opt-in"], rows=packing),
        "masked-selection": dict(title="Select 512 of 262,144 scores", unit="µs",
                                 labels=["Original", "Mask check"], rows=masked),
        "spans": dict(title="Reusing a Vulkan key tile", unit="µs", labels=["Original", "Four spans"], rows=span_rows()),
        "span-range": dict(title="Smaller key tables", unit="µs", labels=["Original", "Four spans"], rows=span_rows(small=True)),
        **{f"prefill-{keys}": dict(title=f"Prompt scoring at {keys:,} keys", unit="µs",
                                    labels=["Separate", "Tile of 8"],
                                    rows=[[f"{q} queries", float(round(a, 2)), float(round(b, 2))]
                                          for (k, q), (a, b, _) in prefill.items() if k == keys and q > 4])
           for keys in (32768, 262144)},
        "pool-end": dict(title="CPU input fill at limit 80", unit="µs", labels=["Copy", "Read in place"], rows=pool_end_rows()),
        "pool-integration": dict(title="CPU stages at four full histories", unit="µs", labels=["A · copy", "B · in place"], rows=pool_integration_rows()),
        "host-bookkeeping": dict(title="CPU work per cache step", unit="µs", labels=["Control", "Compact"], rows=compact),
        "inline-marks": dict(title="CPU time by batch and state", unit="% of 16", labels=["16 marks", "80 marks"], rows=marks),
        "tile-crossover": dict(title="Two queries on expanded keys", unit="µs", labels=["Eight positions", "Two positions"], rows=crossover),
        "direct-gather": dict(title="Gather and score two queries", unit="µs", labels=["Separate", "Fused"], rows=gather),
        "short-indexer": dict(title="Scoring two queries", unit="µs", labels=["Eight positions", "Two positions"], rows=indexer),
        "row-selection": dict(title="List and mask for 16 queries", unit="µs", labels=["Scan", "Paired"], rows=pairs),
        "kv-reads": dict(title="Attention over 32,768 cells", unit="µs", labels=["Control", "Direct"], rows=reads),
        "submit-pair": dict(title="Time for two graphs", unit="ms", labels=["Off", "On"], rows=transitions),
        "submit-first": dict(title="First graph in the pair", unit="ms", labels=["Off", "On"], rows=narrow),
        "gather-two": dict(title="Two queries in one graph", unit="µs", labels=["Separate heads", "Shared key"], rows=dual),
        "gather-wide": dict(title="Three or four queries", unit="µs", labels=["Separate heads", "Shared key"], rows=wider),
        "gather-guarded": dict(title="Graph time by query count", unit="% of stock",
                               labels=["Original", "Guarded"], rows=guarded_gather()),
        "gather-reuse": dict(title="Repeated rows in a graph", unit="% of baseline",
                             labels=["Baseline", "Probe"], rows=reused_rows()),
        "gather-full-table": dict(title="4,194,304 backing rows", unit="% of tiled",
                                  labels=["Tiled", "Check IDs"], rows=full_table_rows()),
        "rope-rounding": dict(title="Warm rotary graph time", unit="µs",
                              labels=["Handwritten", "Corrected"], rows=rotation_rows()),
        "rank-once": dict(title="Time to expand selected rows", unit="µs",
                          labels=["Original", "Rank once"], rows=rank_rows()),
        "rope-phase": dict(title="Error at position 1,048,000", unit="RMS %",
                           labels=["Rounding", "Next change"], rows=phase_rows()),
        "compiler": dict(title="First-use work in the test", unit="ms", labels=["Control", "Reuse"], rows=compile_ms),
        "slot-selection": dict(title="Mean remaining input", unit="positions",
                               labels=["Original", "Guarded"], rows=slot_rows()),
        "checkpoint-gaps": dict(title="Total gap on return", unit="positions",
                                labels=["Original", "Spread"], rows=checkpoint_rows()),
        "helper-batches": dict(title="Rows before the helper can reply", unit="rows",
                               labels=["Backfill", "Hold"], rows=list(helper_batches())),
        "file-prefixes": dict(title="Distinct file prefixes", unit="bytes", labels=["By name", "Grouped"], rows=list(file_cases())),
        "edits-three": dict(title="Three edited snapshots", unit="bytes", labels=["Grouped", "Aligned"],
                            rows=[[k, a, b] for k, (n, _, a, b) in EDITS[3].items() if n]),
        "edits-four": dict(title="Four edited snapshots", unit="bytes", labels=["Paired", "Aligned"],
                           rows=[[k, a, b] for k, (n, _, a, b) in EDITS[4].items() if n]),
        "four-snapshots": dict(title="Four consecutive revisions", unit="bytes", labels=["Grouped", "Paired"],
                               rows=[[key, before, after] for key, (count, _, before, after) in FOUR.items() if count]),
        "snapshot-history": dict(title="Text after the first change", unit="bytes",
                                 labels=["By name", "Unchanged first"],
                                 rows=[[name, base, stable] for project in (GUIDE, UPSTREAM)
                                       for name, _, base, stable, *_ in project[2].values()]),
        "edit-prefix": dict(title="Shared start after two edits", unit="bytes", labels=["By name", "Later edit first"], rows=list(paired_edits())),
    }


def svg(title, unit, labels, rows, goal, why, platform_label):
    # Both series start at zero. One scale per figure, including unchanged cases.
    height = 138 + 84 * len(rows)
    limit = max(max(a, b) for _, a, b in rows)
    colors = ["#232327", "#d9132a"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="448" height="{height}" viewBox="0 0 448 {height}" role="img" aria-labelledby="t d">',
             f'<title id="t">{escape(title)} ({escape(unit)})</title>',
             f'<desc id="d">{escape(platform_label)}. {escape(goal)}. {escape(why)} {escape(labels[0])} versus {escape(labels[1])}. ' +
             ". ".join(f"{escape(key)} {a:,} vs {b:,}" for key, a, b in rows) + ".</desc>",
             '<rect width="100%" height="100%" fill="#f6f6f7"/>',
             '<g fill="#0a0a0b" font-family="Inter,Arial,sans-serif" font-size="16">',
             f'<text x="16" y="27" font-weight="600" font-size="18">{escape(title)}</text>',
             f'<text x="432" y="27" text-anchor="end">{escape(unit)}</text>']
    for i, label in enumerate(labels):
        x = 16 + i * 142
        parts += [f'<rect x="{x}" y="44" width="15" height="10" fill="{colors[i]}"/>',
                  f'<text x="{x + 22}" y="55">{escape(label)}</text>']
    parts += ['<path d="M16 70H432" stroke="#d9d9de"/>',
              f'<text x="16" y="94" font-size="18" font-weight="600">{escape(goal)}</text>',
              f'<text x="432" y="94" text-anchor="end" fill="#3a3a40">{escape(platform_label)}</text>',
              f'<text x="16" y="115">{escape(why)}</text>']
    for i, (key, a, b) in enumerate(rows):
        y = 148 + 84 * i
        change = (b / a - 1) * 100 if a else 0
        amount = "<0.1%" if abs(change) < 0.05 else f"{abs(change):.1f}%"
        delta = "Unchanged" if a == b else amount + (" less" if b < a else " more")
        parts += [f'<path d="M16 {y - 22}H432" stroke="#d9d9de"/>',
                  f'<text x="16" y="{y}" font-weight="600">{escape(key)}</text>',
                  f'<text x="432" y="{y}" text-anchor="end">{escape(delta)}</text>']
        for j, val in enumerate((a, b)):
            top = y + 10 + j * 21
            value = f"{val:,}" if unit in ("bytes", "rows", "positions", "cases") else f"{val:,.2f}"
            parts += [f'<rect x="16" y="{top}" width="{300 * val / limit:.3f}" height="11" fill="{colors[j]}"/>',
                      f'<text x="432" y="{top + 11}" text-anchor="end">{value}</text>']
    return "\n".join(parts + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check generated files without writing")
    args = parser.parse_args()
    data = charts()
    assets = {}
    # The rendered guide check verifies the fragments against Jekyll's heading IDs.
    for guide in ("RESULTS", "SCHEDULING", "CONTROLS"):
        source = (OUT.parents[1] / (guide + ".md")).read_text(encoding="utf-8")
        section = ""
        for heading, key in re.findall(r"^#{2,3} (.+)$|\]\(assets/charts/([\w-]+)\.svg\)", source, re.M):
            if heading:
                section = re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
            elif section:
                data[key]["url"] = f"/{guide}.html#{section}"
    for key, chart in data.items():
        if "url" not in chart:
            raise ValueError(f"Missing chart reference: {key}")
        chart["direction"] = {"edit-prefix": "higher", "helper-batches": "tradeoff"}.get(key, "lower")
    goals = {"lower": "Lower is better", "higher": "Higher is better", "tradeoff": "Trade-off"}
    platforms = {
        "Windows · CPU": ("Windows", "CPU"),
        "Windows · CPU replay": ("Windows", "CPU replay"),
        "Windows · Vulkan": ("Windows", "Vulkan"),
        "Platform independent": ("Platform independent", "File layout"),
    }
    catalog = (OUT.parents[1] / "CHARTS.md").read_text(encoding="utf-8")
    topic = ""
    for line in catalog.splitlines():
        if line.startswith("## "):
            topic = line[3:]
        if not line.startswith("- ["):
            continue
        match = re.fullmatch(r"- \[(.+?)\]\(assets/charts/([\w-]+)\.svg\) · \*([^*]+)\* · (.+?) \*\*(.+?)\*\* · (.+?) \[Finding\]\((.+?)\)", line)
        if not match or not topic:
            raise ValueError(f"Invalid chart link: {line}")
        title, key, tag, note, goal, why, source = match.groups()
        platform, backend = platforms[tag]
        chart = data[key]
        if ("topic" in chart or chart["title"] != title
                or goal != goals[chart["direction"]] or not why.strip()
                or chart["url"] != "/" + source.replace(".md#", ".html#")):
            raise ValueError(f"Duplicate or mismatched chart: {key}")
        chart.update(topic=topic, note=note, goal=goal, why=why, platform=platform,
                     backend=backend, platform_label=tag)
        assets[key + ".svg"] = svg(title, chart["unit"], chart["labels"], chart["rows"], goal, why, tag)
    if any("topic" not in chart for chart in data.values()):
        raise ValueError("Chart missing from CHARTS.md")
    output = StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["chart", "title", "unit", "input", "control_label", "control",
                     "candidate_label", "candidate", "change_pct", "direction", "finding", "goal", "why",
                     "platform", "backend"])
    for key, chart in data.items():
        for name, a, b in chart["rows"]:
            if a < 0 or b < 0 or (not a and b):
                raise ValueError(f"Invalid denominator for {key}")
            change = round(100 * (b - a) / a, 6) if a else ""
            writer.writerow([key, chart["title"], chart["unit"], name, chart["labels"][0], a,
                             chart["labels"][1], b, change, chart["direction"], chart["url"], chart["goal"], chart["why"],
                             chart["platform"], chart["backend"]])
    assets["data.csv"] = output.getvalue()
    assets["data.json"] = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if not args.check:
        OUT.mkdir(parents=True, exist_ok=True)
    for name, content in assets.items():
        path = OUT / name
        if args.check:
            if path.read_text(encoding="utf-8") != content:
                raise SystemExit(f"Stale chart {name}. Run python scripts/benchmark_charts.py")
        else:
            path.write_text(content, encoding="utf-8", newline="\n")
    print("Checked" if args.check else "Wrote", len(data), "charts and data.json")
