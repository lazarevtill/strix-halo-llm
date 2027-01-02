"""Rebuild the final synthetic comparisons. No GPU, runtime or prompts required."""
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median

PIN = "00928c850cb3bbaa104d493bf76d7f5f6c0dd0b591b7f1a1654ed5ef7d0474e0"
TITLES = {
    "attention-short": "Small attention graphs",
    "attention-causal": "Causal attention at 64 queries",
    "grid-first": "One expert grid, first pass",
    "grid-repeat": "One expert grid, repeat",
    "grid-shared": "One grid, shared inputs",
    "direct-input": "Direct float inputs",
    "residual-mix": "Four-way residual mix",
    "paired-short": "Paired short grids",
    "paired-shared": "Paired shared inputs",
    "paired-long": "Paired wide grids",
    "paired-hot": "Paired repeated experts",
    "clone-dense": "Copy a dense index",
    "clone-scatter": "Copy scattered entries",
}


def require(ok, subject):
    if not ok:
        raise ValueError(f"Check {subject}")


def chart(title, unit, labels, rows):
    return dict(title=title, unit=unit, labels=labels, rows=rows)


def comparisons():
    text = Path(__file__).with_name("runs.json").read_text(encoding="utf-8")
    require(sha256(text.encode()).hexdigest() == PIN, "control records")
    data = json.loads(text)
    records = data["records"]
    require(records.keys() == TITLES.keys() and sum(map(len, records.values())) == 38, "groups")
    out = {}
    for key, runs in records.items():
        trial = {"residual-mix": "Fused", "direct-input": "Direct"}.get(
            key, "Mask check" if key.startswith("attention") else "Grouped")
        arm = {"Direct": "direct", "Mask check": "masked"}.get(trial, "grouped")
        clone, paired = key.startswith("clone"), key.startswith("paired")
        order = ["0"] if clone else ["stock", arm] if paired else ["stock", arm, arm, "stock"]
        require([run["arm"] for run in runs] == order, key)
        for run in runs:
            amd, win, gap, free, *_ = run["sensors"]
            require(min(amd, win) >= 2 and 0 < gap <= 10 and free > 4, key)
            require(len(run["inputs"]) == (5 if clone else 4), key)
        rows, release = [], []
        for case in zip(*(run["inputs"] for run in runs), strict=True):
            first = case[0]
            layout = first["layout"]
            require(all(r["layout"] == layout and min(r["adlx"], r["windows"]) >= 2 for r in case), key)
            if clone:
                name = f"{layout[1]:,} positions"
                rows.append([name, *first["copy_ms"]])
                release.append([name, *first["remove_ms"]])
                continue
            if key == "attention-short":
                name = f"{layout[0]}Q · {layout[3]} visible"
            elif key == "attention-causal":
                name = f"{layout[1]:,} KV · D{layout[2]}"
            else:
                name = f"Width {layout[1]}"
            if paired:
                ratios = []
                for run in case:
                    lanes = run["lanes"]
                    require(len(lanes) == len(run["us"]) == 16, key)
                    for i in range(0, 16, 2):
                        pair = dict(zip(lanes[i:i+2], run["us"][i:i+2]))
                        require(set(pair) == {0, 1} and min(pair.values()) > 0, key)
                        ratios.append(pair[1] / pair[0])
                rows.append([name, 100, round(median(ratios) * 100, 4)])
            else:
                # The second comparison ran in reverse. Keep each direction visible.
                for label, a, b in [("AB", case[0], case[1]), ("BA", case[3], case[2])]:
                    rows.append([f"{name} · {label}", round(a["us"], 2), round(b["us"], 2)])
        if clone:
            out[key] = chart(TITLES[key], "ms", ["Scan", "Clone"], rows)
            label = "dense" if key == "clone-dense" else "scattered"
            out["release-" + key[6:]] = chart(f"Release {label} entries", "ms",
                                             ["After scan", "After clone"], release)
        else:
            out[key] = chart(TITLES[key], "% of A" if paired else "µs", ["Original", trial], rows)
    original, candidate = data["mask"]
    require(original["comparisons"] == candidate["comparisons"] == [292] * 3, "mask counts")
    out["hidden-values"] = chart("Masked output changes", "cases", ["Original", "Grouped"],
                                 [[label, x, y] for label, x, y in zip(
                                     ["Negative zero", "Minus one half", "Plus one half"],
                                     original["changed"], candidate["changed"], strict=True)])
    # Transcribe the published release table directly, including the unchanged route.
    guide = (Path(__file__).resolve().parents[6] / "docs/RESULTS.md").read_text(encoding="utf-8")
    values = re.findall(r"^\| [\d,]+ \| (\d+) \| ([\d,]+\.\d\d) \| ([\d,]+\.\d\d) \|", guide, re.M)
    require([v[0] for v in values] == ["4", "8", "16", "64", "256"], "release table")
    out["expert-rows"] = chart("Rows per expert", "µs", ["Disabled", "Automatic"],
                               [[n + (" · fallback" if n == "256" else " rows"),
                                 float(a.replace(",", "")), float(b.replace(",", ""))] for n, a, b in values])
    return out


if __name__ == "__main__":
    figures = comparisons()
    print(f"Checked {len(figures)} charts across {sum(len(c['rows']) for c in figures.values())} rows")
