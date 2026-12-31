"""Render an unordered, authorized snapshot before each worker's complete changed files."""
from collections import Counter
from itertools import combinations
from os.path import commonprefix
import json


def prefix_bytes(blocks):
    """Count UTF-8 bytes once per distinct prefix of complete JSON file records."""
    root = {}
    size = 0
    for block in blocks:
        node = root
        for line in block.split("\n"):
            if not line:
                continue
            if line not in node:
                node[line] = {}
                size += len(line.encode("utf-8")) + 1
            node = node[line]
    return size


def _related_paths(paths, encoded):
    # At a binary split, each common record saves one more copy. Evaluate all
    # 15 nonempty subsets for four jobs. Sort by snapshot to keep ties stable.
    ids = sorted(range(len(paths)), key=paths.__getitem__)
    files = [set(path) for path in paths]
    sizes = {item: len(text.encode("utf-8")) for item, text in encoded.items()}
    plans = {}
    for width in range(1, len(paths) + 1):
        for group in combinations(ids, width):
            common = set.intersection(*(files[i] for i in group))
            saved, children = 0, ()
            for n in range(1, width):
                for left in combinations(group[1:], n):
                    right = tuple(i for i in group if i not in left)
                    gain = plans[left][0] + plans[right][0]
                    if not children or gain > saved:
                        saved, children = gain, (left, right)
            if children:
                saved += sum(sizes[item] for item in common)
            plans[group] = saved, common, children

    ordered = [[] for _ in paths]
    pending = [(tuple(ids), set())]
    while pending:
        group, prefix = pending.pop()
        _, shared, children = plans[group]
        added = sorted(shared - prefix)
        for i in group:
            ordered[i].extend(added)
        pending.extend((child, shared) for child in children)
    return ordered


def _align_first_pair(paths, encoded):
    if not all(paths):
        return

    def score(a, b):
        return len(commonprefix((a, b)).encode("utf-8"))

    # All identical files are already in the shared block. After that, the first
    # unequal record determines the remaining common prefix. Some best pair must
    # be adjacent in lexical order, since every shared prefix forms one interval.
    rows = sorted((encoded[item], side, item) for side, path in enumerate(paths) for item in path)
    best = score(encoded[paths[0][0]], encoded[paths[1][0]])
    move = ()
    for (a, i, left), (b, j, right) in zip(rows, rows[1:]):
        if i == j:
            continue
        size = score(a, b)
        if size > best:
            best = size
            move = ((i, left), (j, right))
    for side, first in move:
        paths[side].remove(first)
        paths[side].insert(0, first)


def advance_snapshot(previous, current):
    """Return the next ordered state and its full JSONL for one trusted workspace.

    Pass {} on the first call. The returned state contains current files only.
    Reordering assumes file order has no meaning to the task.
    """
    _validate(previous)
    _validate(current)
    steady, edited = [], []
    for name, body in previous.items():
        if name in current:
            (steady if body == current[name] else edited).append(name)
    added = sorted(current.keys() - previous.keys())
    state = {name: current[name] for name in steady + edited + added}
    return state, "".join(map(_record, state.items()))


def _record(item):
    return json.dumps(item, ensure_ascii=False) + "\n"


def _validate(files):
    if not isinstance(files, dict) or not all(
        isinstance(name, str) and name and isinstance(body, str)
        for name, body in files.items()
    ):
        raise ValueError("Expected a mapping of nonempty file names to text")


def split_snapshots(snapshots, *, group_related=False, align_pair=False):
    """Render complete files from authorized, unordered snapshots.

    With align_pair=True, keep identical files first and put the two remaining
    records with the longest shared text prefix next. This compares UTF-8 bytes
    of complete characters, not tokenizer output. Filename order wins ties.
    """
    if align_pair and len(snapshots) != 2:
        raise ValueError("align_pair requires exactly two snapshots")
    if not snapshots:
        raise ValueError("At least one file snapshot is required")
    for files in snapshots:
        _validate(files)

    counts = Counter(item for files in snapshots for item in files.items())
    same = {name for (name, _), count in counts.items() if count == len(snapshots)}

    encoded = {item: _record(item) for item in counts}
    shared = "".join(encoded[name, snapshots[0][name]] for name in sorted(same))
    paths = [[(name, files[name]) for name in sorted(files.keys() - same)] for files in snapshots]
    if align_pair:
        _align_first_pair(paths, encoded)
    tails = ["".join(map(encoded.get, path)) for path in paths]
    if group_related and any(1 < count < len(snapshots) for count in counts.values()):
        # Keep the frequency heuristic beyond four workers to bound the subset search.
        ordered = (_related_paths(paths, encoded) if len(paths) <= 4 else
                   [sorted(path, key=counts.get, reverse=True) for path in paths])
        grouped = ["".join(map(encoded.get, path)) for path in ordered]
        if prefix_bytes(grouped) < prefix_bytes(tails):
            tails = grouped
    return shared, tails
