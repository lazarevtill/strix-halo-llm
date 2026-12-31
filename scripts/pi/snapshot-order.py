"""Private pipe for planPiJobs. Return only local file indices, without any file data."""
import json
from pathlib import Path
import sys


def orders(entries):
    if not isinstance(entries, list) or len(entries) not in (2, 3, 4):
        raise ValueError()
    snapshots = []
    for rows in entries:
        if not isinstance(rows, list) or not all(
            isinstance(pair, list) and len(pair) == 2 and
            all(isinstance(s, str) for s in pair) for pair in rows
        ) or len(dict(rows)) != len(rows):
            raise ValueError()
        snapshots.append(dict(rows))

    if len(entries) == 4:
        shared, tails = split_four(snapshots)
    else:
        shared, tails = split_snapshots(
            snapshots, align_pair=len(entries) == 2, group_related=len(entries) == 3
        )

    result = []
    for files, tail in zip(snapshots, tails, strict=True):
        local = {item: i for i, item in enumerate(files.items())}
        # U+2028 and U+2029 may occur inside JSON strings. Split on LF only.
        items = [tuple(json.loads(line)) for line in (shared + tail).split("\n") if line]
        order = [local[item] for item in items]
        if sorted(order) != list(range(len(files))):
            raise ValueError()
        result.append(order)
    return result


if __name__ == "__main__":
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise SystemExit("Run through planPiJobs with isolated Python.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from four_snapshots import split_four
    from shared_context import split_snapshots

    try:
        orders_json = orders(json.loads(sys.stdin.buffer.read().decode("utf-8")))
        sys.stdout.buffer.write(json.dumps(orders_json).encode("ascii"))
    except Exception:
        raise SystemExit("Could not order these snapshots.") from None
