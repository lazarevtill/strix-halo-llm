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


def _shared_bytes(a, b):
    """Count only complete UTF-8 characters. Skip long matching runs in C."""
    lo, hi = 0, min(len(a), len(b))
    while hi - lo > 64 and a[lo:lo + 64] == b[lo:lo + 64]:
        mid = (lo + hi + 1) // 2
        if a.startswith(b[lo:mid], lo):
            lo = mid
        else:
            hi = mid - 1
    lo += len(commonprefix((a[lo:lo + 64], b[lo:lo + 64])))
    return len(a[:lo].encode("utf-8"))


def _align_edits(paths, encoded):
    """Maximize the bytes shared by up to four streams of complete records."""
    # Stable worker IDs make equal-cost plans independent of the submission order.
    workers = sorted(range(len(paths)), key=paths.__getitem__)
    full = (1 << len(workers)) - 1
    files = {1 << i: set(paths[j]) for i, j in enumerate(workers)}
    members = {g: [bit for bit in files if bit & g] for g in range(1, full + 1)}
    shared = {g: set.intersection(*(files[b] for b in bits)) for g, bits in members.items()}
    items = sorted(set.union(*files.values()), key=encoded.get)
    size = {x: len(encoded[x].encode("utf-8")) for x in items}
    total = {g: sum(size[x] for x in items) for g, items in shared.items()}
    owners = {x: sum(bit for bit, values in files.items() if x in values) for x in items}
    depths = [_shared_bytes(encoded[a], encoded[b]) for a, b in zip(items, items[1:])]

    def merge(left, right, depth):
        # Disjoint workers can choose their first record on opposite sides of
        # this trie branch. The two streams then share exactly 'depth' bytes.
        out = dict(left)
        for a, (cost, plan) in right.items():
            if a not in out or cost > out[a][0]:
                out[a] = cost, plan
            for b, (other, previous) in left.items():
                if a & b:
                    continue
                score = cost + other + depth
                if (a | b) not in out or score > out[a | b][0]:
                    out[a | b] = score, previous + plan
        return out

    # Proper subgroups have smaller masks. Store the best saving after the
    # common files and the first record chosen by each child group.
    plans = {}
    for group, bits in members.items():
        # A common record can move to the front without shortening any
        # pairwise prefix. Only the first differing record couples subgroups.
        active = sum(b for b in bits if files[b] != shared[group])
        if not active:
            plans[group] = 0, ()
            continue
        # Adjacent records are in lexical order. Collapse the deepest
        # common prefixes first, without building a node per character.
        stack = []
        current = {}
        for i, item in enumerate(items):
            if i:
                depth = depths[i - 1]
                while stack and stack[-1][0] >= depth:
                    cut, left = stack.pop()
                    current = merge(left, current, cut)
                stack.append((depth, current))
            current = {}
            mask = owners[item] & group
            sub = mask if mask != group else 0
            while sub:
                gain = (len(members[sub]) - 1) * (total[sub] - total[group])
                current[sub] = plans[sub][0] + gain, ((sub, item),)
                sub = (sub - 1) & mask
        for cut, left in reversed(stack):
            current = merge(left, current, cut)
        plans[group] = current[active]

    ordered = [[] for _ in paths]

    def emit(group, parent, first=None):
        records = sorted(shared[group] - parent)
        if first is not None:
            records.remove(first)
            records.insert(0, first)
        for bit in members[group]:
            ordered[workers[bit.bit_length() - 1]].extend(records)
        for sub, item in plans[group][1]:
            emit(sub, shared[group], item)

    emit(full, set())
    return ordered


def _align_first_pair(paths, encoded):
    if not all(paths):
        return

    # All identical files are already in the shared block. After that, the first
    # unequal record determines the remaining common prefix. Some best pair must
    # be adjacent in lexical order, since every shared prefix forms one interval.
    rows = sorted((encoded[item], side, item) for side, path in enumerate(paths) for item in path)
    best = _shared_bytes(encoded[paths[0][0]], encoded[paths[1][0]])
    move = ()
    for (a, i, left), (b, j, right) in zip(rows, rows[1:]):
        if i == j:
            continue
        size = _shared_bytes(a, b)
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


def split_snapshots(snapshots, *, group_related=False, align_pair=False, align_edits=False):
    """Render complete files from authorized, unordered snapshots.

    With align_pair=True, keep identical files first and put the two remaining
    records with the longest shared text prefix next. This compares UTF-8 bytes
    of complete characters, not tokenizer output. Filename order wins ties.

    With align_edits=True, minimize distinct UTF-8 prefix bytes across two to
    four workers. This includes partial records and takes precedence over
    group_related. The result still contains every complete original file.
    """
    if align_pair and len(snapshots) != 2:
        raise ValueError("align_pair requires exactly two snapshots")
    if align_edits and len(snapshots) not in (2, 3, 4):
        raise ValueError("align_edits requires two to four snapshots")
    if not snapshots:
        raise ValueError("At least one file snapshot is required")
    for files in snapshots:
        _validate(files)

    counts = Counter(item for files in snapshots for item in files.items())
    same = {name for (name, _), count in counts.items() if count == len(snapshots)}

    encoded = {item: _record(item) for item in counts}
    shared = "".join(encoded[name, snapshots[0][name]] for name in sorted(same))
    paths = [[(name, files[name]) for name in sorted(files.keys() - same)] for files in snapshots]
    if align_edits and len(paths) > 2:
        if any(len(path) > 1 for path in paths):
            paths = _align_edits(paths, encoded)
    elif align_pair or align_edits:
        _align_first_pair(paths, encoded)
    tails = ["".join(map(encoded.get, path)) for path in paths]
    if group_related and not align_edits and any(1 < count < len(snapshots) for count in counts.values()):
        # Keep the frequency heuristic beyond four workers to bound the subset search.
        ordered = (_related_paths(paths, encoded) if len(paths) <= 4 else
                   [sorted(path, key=counts.get, reverse=True) for path in paths])
        grouped = ["".join(map(encoded.get, path)) for path in ordered]
        if prefix_bytes(grouped) < prefix_bytes(tails):
            tails = grouped
    return shared, tails
