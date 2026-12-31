"""Render an unordered, authorized snapshot before each worker's complete changed files."""
from collections import Counter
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


def split_snapshots(snapshots, *, group_related=False):
    """Optionally put files shared by a subset of workers before unique edits."""
    if not snapshots:
        raise ValueError("At least one file snapshot is required")
    for files in snapshots:
        if not isinstance(files, dict) or not all(
            isinstance(name, str) and name and isinstance(body, str)
            for name, body in files.items()
        ):
            raise ValueError("Expected a mapping of nonempty file names to text")

    counts = Counter(item for files in snapshots for item in files.items())
    same = {name for (name, _), count in counts.items() if count == len(snapshots)}

    encoded = {item: json.dumps(item, ensure_ascii=False) + "\n" for item in counts}
    shared = "".join(encoded[name, snapshots[0][name]] for name in sorted(same))
    paths = [[(name, files[name]) for name in sorted(files.keys() - same)] for files in snapshots]
    tails = ["".join(map(encoded.get, path)) for path in paths]
    if group_related and any(1 < count < len(snapshots) for count in counts.values()):
        # Stable ties keep filename order. A small popular file can split two larger prefixes.
        grouped = ["".join(encoded[item] for item in sorted(path, key=counts.get, reverse=True))
                   for path in paths]
        if prefix_bytes(grouped) < prefix_bytes(tails):
            tails = grouped
    return shared, tails
